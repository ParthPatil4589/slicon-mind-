import asyncio
import copy
import logging
import threading
import time
from backend.app import database as db
from backend.app.services.monitor_service import MonitorService

logger=logging.getLogger(__name__)
class TelemetryManager:
    _snapshot={}; _lock=threading.Lock(); _running=False
    @classmethod
    def get_snapshot(cls):
        with cls._lock: return copy.deepcopy(cls._snapshot)
    @classmethod
    def update_snapshot(cls,status):
        with cls._lock: cls._snapshot=copy.deepcopy(status)
    set_snapshot_for_test=update_snapshot

async def telemetry_collector_loop(interval=None, stop=None):
    with TelemetryManager._lock:
        if TelemetryManager._running: return
        TelemetryManager._running=True
    stop=stop or asyncio.Event()
    last_maintenance=-float('inf'); last_pressure=-float('inf'); last_logs=-float('inf'); logs=[]; previous_io=None
    try:
        while not stop.is_set():
            started=time.monotonic(); delay=interval or 5
            try:
                settings=await asyncio.to_thread(db.get_settings); delay=interval or settings['collection_interval_seconds']
                if started-last_logs>=60:
                    logs=await asyncio.to_thread(MonitorService.get_recent_event_logs); last_logs=started
                status=await asyncio.to_thread(MonitorService.get_system_status,False)
                status['event_logs']=logs; status['timestamp']=db.utcstamp()
                io=status.get('disk_activity',{}); t=time.monotonic()
                if previous_io:
                    old,old_t=previous_io
                    for key in ('read','write'):
                        if io.get(key+'_bytes') is not None and old.get(key+'_bytes') is not None:
                            io[key+'_bps']=max(0,(io[key+'_bytes']-old[key+'_bytes'])/max(t-old_t,.001))
                previous_io=(io.copy(),t)
                if started-last_maintenance>=settings['maintenance_interval_hours']*3600:
                    await asyncio.to_thread(db.perform_maintenance); last_maintenance=started
                space=await asyncio.to_thread(db.storage_status)
                if not space['can_write'] and started-last_pressure>=60:
                    last_pressure=started
                    if space['free_bytes']>16*1024**2: await asyncio.to_thread(db.perform_maintenance,True)
                    space=await asyncio.to_thread(db.storage_status)
                status['database']=space; status['storage_warning']='OK' if space['can_write'] else 'Telemetry storage paused: database budget or free disk limit reached'
                if space['can_write']:
                    try: await asyncio.to_thread(db.save_system_status,status)
                    except Exception: status['storage_warning']='Telemetry save failed'; logger.exception('Telemetry save failed')
                TelemetryManager.update_snapshot(status)
            except Exception:
                logger.exception('Telemetry collection failed; retrying')
                status=TelemetryManager.get_snapshot(); status['collector_error']='Collection failed; retrying'; TelemetryManager.update_snapshot(status)
            try: await asyncio.wait_for(stop.wait(),timeout=max(.05,delay-(time.monotonic()-started)))
            except asyncio.TimeoutError: pass
    finally:
        with TelemetryManager._lock: TelemetryManager._running=False
