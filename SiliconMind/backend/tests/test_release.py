import asyncio
import concurrent.futures
import json
import sqlite3
import time
from datetime import datetime,timedelta,timezone
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from backend.app import database as db
from backend.app.main import app
from backend.app.services.monitor_service import MonitorService
from backend.app.services.telemetry_service import TelemetryManager,telemetry_collector_loop
from backend.app.services.anomaly_detection import AnomalyDetector
from backend.app.services.diagnostic_engine import engine

@pytest.fixture
def store(tmp_path,monkeypatch):
    monkeypatch.setattr(db,'DATABASE_NAME',str(tmp_path/'test.db')); db.init_db(); return tmp_path

def sample(cpu=30,stamp=None):
    return {'timestamp':stamp or db.utcstamp(),'cpu':{'usage_percent':cpu,'count':8,'freq_mhz':3500,'temperature':None},'memory':{'total_gb':16,'available_gb':8,'used_percent':50},'storage':{'total_gb':512,'used_gb':200,'free_gb':312,'percent':39},'gpu':[{'usage_percent':20,'temperature':None}], 'disk_activity':{},'event_logs':[], 'uptime_seconds':100,'active_processes':100}

def test_migration(tmp_path,monkeypatch):
    path=tmp_path/'legacy.db'; monkeypatch.setattr(db,'DATABASE_NAME',str(path)); monkeypatch.setenv('SILICONMIND_LEGACY_OFFSET_MINUTES','330')
    with sqlite3.connect(path) as c:
        c.execute('CREATE TABLE system_status(id INTEGER PRIMARY KEY,timestamp TEXT,gpu_stats TEXT)');c.execute('INSERT INTO system_status VALUES (1,?,?)',('2026-12-04T18:00:00',"[{'usage_percent': 20}]"))
    db.init_db(); db.init_db(); row=db.get_recent_history()[0]
    assert row['timestamp']=='2026-12-04T12:30:00.000000Z' and json.loads(row['gpu_stats'])[0]['usage_percent']==20 and row['gpu_usage_percent']==20
    assert Path(str(path)+'.pre-v2.bak').exists()

def test_concurrency_800(store):
    def work(i):
        if i%4==0: db.save_system_status(sample(i%100)); return 'write'
        db.get_recent_history(10); return 'read'
    with concurrent.futures.ThreadPoolExecutor(max_workers=16) as pool: result=list(pool.map(work,range(800)))
    assert result.count('write')==200 and result.count('read')==600
    with db.get_db_connection() as c: assert c.execute('select count(*) from system_status').fetchone()[0]==200 and c.execute('pragma integrity_check').fetchone()[0]=='ok'

def test_retention_weighted_idempotent(store):
    now=datetime.now(timezone.utc); old=(now-timedelta(days=8)).replace(minute=0,second=0,microsecond=0)
    db.save_system_status(sample(30,db.utcstamp(old))); db.save_system_status(sample(20)); db.perform_maintenance(now=now)
    db.save_system_status(sample(90,db.utcstamp(old+timedelta(minutes=10)))); db.perform_maintenance(now=now);db.perform_maintenance(now=now)
    with db.get_db_connection() as c:
        row=c.execute('select * from hourly_summaries').fetchone(); assert row['count']==2 and row['avg_cpu_usage']==60 and row['avg_gpu_temperature'] is None
        assert c.execute('select count(*) from system_status').fetchone()[0]==1
    assert any(r['cpu_usage_percent']==60 for r in db.get_history(720))
    db.perform_maintenance(now=now+timedelta(days=100)); db.perform_maintenance(now=now+timedelta(days=100))
    with db.get_db_connection() as c:
        rows=c.execute('select * from daily_summaries').fetchall(); assert sum(r['count'] for r in rows)==3
        assert sum(r['avg_cpu_usage']*r['count'] for r in rows)==140

def test_storage_pressure_aggregates_before_delete(store):
    old=datetime.now(timezone.utc)-timedelta(hours=2)
    for i in range(10): db.save_system_status(sample(i,db.utcstamp(old+timedelta(seconds=i))))
    db.perform_maintenance(pressure=True)
    with db.get_db_connection() as c: assert c.execute('select sum(count) from hourly_summaries').fetchone()[0]==10 and c.execute('select count(*) from system_status').fetchone()[0]==0
    assert db.storage_status()['can_write']

def test_settings(store):
    assert db.update_settings({'collection_interval_seconds':3})['collection_interval_seconds']==3
    assert db.get_settings()['collection_interval_seconds']==3
    with pytest.raises(ValueError): db.update_settings({'storage_budget_mb':-1})
    with pytest.raises(ValueError): db.update_settings({'unknown':1})
    with pytest.raises(ValueError): db.update_settings({'retention_days_raw':30,'retention_days_hourly':30,'retention_days_daily':1})

def test_ml_missing_and_outlier(store):
    d=AnomalyDetector(); assert not d.train([]); assert not d.predict({})['ready'];
    rows=[db.flatten(sample(20+i%8)) for i in range(80)]; rows.append({'cpu_usage_percent':float('inf')})
    assert d.train(rows,db.flatten(sample(90))); assert d.predict(db.flatten(sample(90)))['ready']
    assert d.predict(db.flatten(sample(90)))['anomaly']; assert not d.predict({})['ready']
    assert 'gpu_temperature' not in d.features

def test_event_xml_and_correlation(store):
    xml='<Event xmlns="http://schemas.microsoft.com/win/2004/08/events/event"><System><Provider Name="Test"/><EventID>51</EventID><EventRecordID>5</EventRecordID><Level>2</Level><TimeCreated SystemTime="'+db.utcstamp()+'"/></System><EventData><Data>Disk warning</Data></EventData></Event>'
    event=MonitorService.parse_event_xml(xml); assert event['event_id']=='51' and event['severity']=='Error' and event['message']=='Disk warning'
    s=sample(99);s['event_logs']=[event]; assert engine._correlate_logs_and_telemetry(s)[0]['event_id']=='51'

def test_collector_recovery_and_multiple_writes(store,monkeypatch):
    calls=0
    def get_status(include_events=False):
        nonlocal calls; calls+=1
        if calls==1: raise RuntimeError('simulated startup failure')
        return sample()
    monkeypatch.setattr(MonitorService,'get_system_status',get_status);monkeypatch.setattr(MonitorService,'get_recent_event_logs',lambda:[])
    async def run():
        stop=asyncio.Event(); t=asyncio.create_task(telemetry_collector_loop(.05,stop));await asyncio.sleep(.38);stop.set();await t
        assert not TelemetryManager._running; assert len(db.get_recent_history(100))>=3
        stop=asyncio.Event();t=asyncio.create_task(telemetry_collector_loop(.05,stop));await asyncio.sleep(.13);stop.set();await t
        assert not TelemetryManager._running
    asyncio.run(run())

def test_live_api_and_history(store,monkeypatch):
    monkeypatch.setattr(MonitorService,'get_system_status',lambda include_events=False: sample(99));monkeypatch.setattr(MonitorService,'get_recent_event_logs',lambda:[])
    with TestClient(app) as client:
        for _ in range(100):
            response=client.get('/api/v1/system/status')
            if response.status_code==200: break
            time.sleep(.02)
        assert response.status_code==200
        assert client.get('/health').status_code==200
        diag=client.post('/api/v1/diagnostics'); assert diag.status_code==200 and diag.json()['rule_engine_results'][0]['rule']=='High CPU Usage'
        assert client.post('/api/v1/diagnostics').status_code==200
        assert len(client.get('/api/v1/diagnostics/history').json())==1
        assert client.get('/api/v1/history').json()
        assert client.put('/api/v1/settings',json={'collection_interval_seconds':4}).status_code==200
        assert client.put('/api/v1/settings',json={'collection_interval_seconds':0}).status_code==422
        assert client.get('/api/v1/settings').json()['collection_interval_seconds']==4
    assert not TelemetryManager._running

def test_budget_recovery_when_physically_full(store):
    db.update_settings({'storage_budget_mb':10})
    old=db.utcstamp(datetime.now(timezone.utc)-timedelta(hours=3))
    with db.get_db_connection() as c:
        c.execute('INSERT INTO system_status(timestamp,cpu_usage_percent,gpu_stats) VALUES (?,?,?)',(old,42,'x'*(11*1024**2)))
    assert not db.storage_status()['can_write']
    db.perform_maintenance(pressure=True)
    assert db.storage_status()['can_write']
    with db.get_db_connection() as c: assert c.execute('select avg_cpu_usage,count from hourly_summaries').fetchone()[:]==(42,1)
    db.save_system_status(sample()); assert len(db.get_recent_history())==1
