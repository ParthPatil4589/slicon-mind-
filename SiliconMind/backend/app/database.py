"""Central SQLite store. All timestamps written after migration are UTC."""
import ast
import json
import math
import os
import shutil
import sqlite3
import threading
from contextlib import contextmanager, closing
from datetime import datetime, timezone, timedelta
from pathlib import Path

DATABASE_NAME = str(Path(os.getenv('SILICONMIND_DB_PATH', str(Path(__file__).resolve().parents[2] / 'silicon_mind.db'))).expanduser().resolve())
WRITE_LOCK = threading.RLock()
DEFAULTS = {'retention_days_raw': 7, 'retention_days_hourly': 90, 'retention_days_daily': 365,
            'retention_days_events': 180, 'storage_budget_mb': 100, 'maintenance_interval_hours': 1,
            'collection_interval_seconds': 5}
BOUNDS = {'retention_days_raw': (1, 30), 'retention_days_hourly': (30, 365), 'retention_days_daily': (90, 3650),
          'retention_days_events': (1, 3650), 'storage_budget_mb': (10, 4096),
          'maintenance_interval_hours': (1, 24), 'collection_interval_seconds': (2, 60)}
METRICS = {'cpu_usage_percent': 'avg_cpu_usage', 'memory_used_percent': 'avg_memory_used_percent',
           'storage_percent': 'avg_storage_percent', 'gpu_usage_percent': 'avg_gpu_usage',
           'gpu_temperature': 'avg_gpu_temperature', 'cpu_temperature': 'avg_cpu_temperature',
           'disk_read_bps': 'avg_disk_read_bps', 'disk_write_bps': 'avg_disk_write_bps'}
RAW_COLUMNS = ['cpu_usage_percent','cpu_count','cpu_freq_mhz','memory_total_gb','memory_available_gb','memory_used_percent','storage_total_gb','storage_used_gb','storage_free_gb','storage_percent','gpu_stats', 'gpu_usage_percent','gpu_temperature','cpu_temperature','disk_read_bps','disk_write_bps']

def utcstamp(dt=None):
    return (dt or datetime.now(timezone.utc)).astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%fZ')

def timestamp(value):
    dt = datetime.fromisoformat(str(value).replace('Z','+00:00'))
    if dt.tzinfo is None:
        offset = os.getenv('SILICONMIND_LEGACY_OFFSET_MINUTES')
        dt = dt.replace(tzinfo=timezone(timedelta(minutes=int(offset)))) if offset is not None else dt.astimezone()
    return utcstamp(dt)

def numeric(x):
    try:
        v = float(x)
        return v if math.isfinite(v) else None
    except (ValueError, TypeError, OverflowError):
        return None

def decode_gpu(value):
    if isinstance(value, (list, dict)):
        data = value
    else:
        try:
            data = json.loads(value or '[]')
        except (ValueError, TypeError):
            try:
                data = ast.literal_eval(value) if isinstance(value,str) and len(value) < 65536 else None
            except (ValueError, SyntaxError, TypeError, RecursionError):
                data = None
    if isinstance(data, dict): data = [data]
    if not isinstance(data, list): return []
    return [g for g in data if isinstance(g, dict)]

def gpu_metrics(gpus):
    def avg(key):
        vals = [n for g in gpus if (n := numeric(g.get(key))) is not None]
        return sum(vals)/len(vals) if vals else None
    return avg('usage_percent'), avg('temperature')

@contextmanager
def get_db_connection():
    conn = sqlite3.connect(DATABASE_NAME, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute('PRAGMA busy_timeout=10000')
        conn.execute('PRAGMA synchronous=NORMAL')
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()

def init_db():
    path = Path(DATABASE_NAME); path.parent.mkdir(parents=True, exist_ok=True)
    with WRITE_LOCK, get_db_connection() as c:
        c.execute('PRAGMA journal_mode=WAL')
        version = c.execute('PRAGMA user_version').fetchone()[0]
        old = c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='system_status'").fetchone()
        if old and version < 2:
            backup = path.with_suffix(path.suffix + '.pre-v2.bak')
            if not backup.exists():
                with closing(sqlite3.connect(backup)) as dest: c.backup(dest)
        c.execute('BEGIN IMMEDIATE')
        c.execute('CREATE TABLE IF NOT EXISTS system_status (id INTEGER PRIMARY KEY AUTOINCREMENT,timestamp TEXT NOT NULL,' + ','.join(k + (' TEXT' if k=='gpu_stats' else ' REAL') for k in RAW_COLUMNS) + ')')
        for name, key in [('hourly_summaries','hour_timestamp'),('daily_summaries','date_timestamp')]:
            c.execute(f'CREATE TABLE IF NOT EXISTS {name} (id INTEGER PRIMARY KEY AUTOINCREMENT,{key} TEXT UNIQUE,count INTEGER NOT NULL)')
            existing = {r['name'] for r in c.execute(f'PRAGMA table_info({name})')}
            for col in METRICS.values():
                if col not in existing: c.execute(f'ALTER TABLE {name} ADD COLUMN {col} REAL')
                if col+'_n' not in existing:
                    c.execute(f'ALTER TABLE {name} ADD COLUMN {col}_n INTEGER NOT NULL DEFAULT 0')
                    # Legacy GPU summaries used zero as a placeholder; treat as missing.
                    if col != 'avg_gpu_usage': c.execute(f'UPDATE {name} SET {col}_n=count WHERE {col} IS NOT NULL')
                    else: c.execute(f'UPDATE {name} SET {col}=NULL')
        existing = {r['name'] for r in c.execute('PRAGMA table_info(system_status)')}
        for col in RAW_COLUMNS:
            if col not in existing: c.execute(f'ALTER TABLE system_status ADD COLUMN {col} REAL')
        c.execute('CREATE TABLE IF NOT EXISTS diagnostic_events (id INTEGER PRIMARY KEY AUTOINCREMENT,timestamp TEXT,title TEXT,severity TEXT,evidence TEXT,causes TEXT,solutions TEXT,confidence REAL)')
        existing = {r['name'] for r in c.execute('PRAGMA table_info(diagnostic_events)')}
        for col, typ in [('sample_key','TEXT'),('score','REAL'),('anomaly','INTEGER')]:
            if col not in existing: c.execute(f'ALTER TABLE diagnostic_events ADD COLUMN {col} {typ}')
        c.execute('CREATE UNIQUE INDEX IF NOT EXISTS idx_diag_sample ON diagnostic_events(sample_key)')
        c.execute('CREATE INDEX IF NOT EXISTS idx_diag_time ON diagnostic_events(timestamp)')
        c.execute('CREATE INDEX IF NOT EXISTS idx_timestamp ON system_status(timestamp)')
        c.execute('CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY,value TEXT)')
        c.executemany('INSERT OR IGNORE INTO settings VALUES (?,?)', [(k,str(v)) for k,v in DEFAULTS.items()])
        if version < 2:
            for row in c.execute('SELECT id,timestamp,gpu_stats FROM system_status').fetchall():
                gpu = decode_gpu(row['gpu_stats']); usage,temp = gpu_metrics(gpu)
                c.execute('UPDATE system_status SET timestamp=?,gpu_stats=?,gpu_usage_percent=?,gpu_temperature=? WHERE id=?',(timestamp(row['timestamp']),json.dumps(gpu,default=str),usage,temp,row['id']))
            # Existing aggregate buckets are already summaries, not raw samples.
            for table,col in [('hourly_summaries','hour_timestamp'),('daily_summaries','date_timestamp'),('diagnostic_events','timestamp')]:
                for r in c.execute(f'SELECT id,{col} FROM {table}').fetchall():
                    if r[col]: c.execute(f'UPDATE {table} SET {col}=? WHERE id=?',(timestamp(r[col]),r['id']))
            c.execute('PRAGMA user_version=2')

def get_settings(conn=None):
    if conn is None:
        with get_db_connection() as c: return get_settings(c)
    out = DEFAULTS.copy()
    for r in conn.execute('SELECT key,value FROM settings'):
        if r['key'] in BOUNDS:
            try:
                v=int(r['value']); lo,hi=BOUNDS[r['key']]
                if lo<=v<=hi: out[r['key']]=v
            except (TypeError,ValueError): pass
    return out

def update_settings(values):
    for k,v in values.items():
        if k not in BOUNDS or type(v) is not int or not BOUNDS[k][0]<=v<=BOUNDS[k][1]: raise ValueError(f'Invalid setting: {k}')
    with WRITE_LOCK, get_db_connection() as c:
        c.execute('BEGIN IMMEDIATE'); out=get_settings(c); out.update(values)
        if not out['retention_days_raw']<=out['retention_days_hourly']<=out['retention_days_daily']: raise ValueError('Retention must be raw <= hourly <= daily')
        c.executemany('INSERT OR REPLACE INTO settings VALUES (?,?)',[(k,str(v)) for k,v in values.items()])
    return out

def flatten(status):
    cpu=status.get('cpu',{}); mem=status.get('memory',{}); storage=status.get('storage',{}); disk=status.get('disk_activity',{})
    gpu=decode_gpu(status.get('gpu')); gu,gt=gpu_metrics(gpu)
    return dict(zip(RAW_COLUMNS,[numeric(cpu.get('usage_percent')),numeric(cpu.get('count')),numeric(cpu.get('freq_mhz')),numeric(mem.get('total_gb')),numeric(mem.get('available_gb')),numeric(mem.get('used_percent')),numeric(storage.get('total_gb')),numeric(storage.get('used_gb')),numeric(storage.get('free_gb')),numeric(storage.get('percent')),json.dumps([{k:(None if isinstance(v,float) and not math.isfinite(v) else v) for k,v in g.items()} for g in gpu],default=str,allow_nan=False),gu,gt,numeric(cpu.get('temperature')),numeric(disk.get('read_bps')),numeric(disk.get('write_bps'))]))

def save_system_status(status):
    data=flatten(status)
    with WRITE_LOCK, get_db_connection() as c:
        c.execute('INSERT INTO system_status (timestamp,'+','.join(data)+') VALUES ('+','.join('?' for _ in range(len(data)+1))+')',[timestamp(status['timestamp']) if status.get('timestamp') else utcstamp(),*data.values()])

def get_recent_history(limit=10):
    with get_db_connection() as c: return [dict(r) for r in c.execute('SELECT * FROM system_status ORDER BY timestamp DESC,id DESC LIMIT ?',(limit,))]

def _rollup(c, source, source_key, target, target_key, cutoff, pattern, raw):
    cols=['count']; expressions=['COUNT(*)' if raw else 'SUM(count)']; updates=['count=count+excluded.count']
    for field,col in METRICS.items():
        n=col+'_n'; cols.extend([col,n]); expressions.extend([f'AVG({field})' if raw else f'SUM({col}*{n})/NULLIF(SUM({n}),0)', f'COUNT({field})' if raw else f'SUM({n})'])
        updates.extend([f'{col}=(COALESCE({target}.{col}*{target}.{n},0)+COALESCE(excluded.{col}*excluded.{n},0))/NULLIF({target}.{n}+excluded.{n},0)',f'{n}={target}.{n}+excluded.{n}'])
    # Complete UTC buckets only; transaction makes rollover exactly once.
    c.execute(f"INSERT INTO {target} ({target_key},{','.join(cols)}) SELECT strftime('{pattern}',{source_key}),{','.join(expressions)} FROM {source} WHERE {source_key} < ? GROUP BY 1 ON CONFLICT({target_key}) DO UPDATE SET {','.join(updates)}",(cutoff,))
    c.execute(f'DELETE FROM {source} WHERE {source_key} < ?',(cutoff,))

def db_size_bytes():
    total=0
    for suffix in ('','-wal'):
        try: total+=Path(DATABASE_NAME+suffix).stat().st_size
        except FileNotFoundError: pass
    return total

def _compact():
    with get_db_connection() as c:
        c.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchall()
        free=c.execute('PRAGMA freelist_count').fetchone()[0]
        if free: c.execute('VACUUM')
        c.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchall()

def perform_maintenance(pressure=False, now=None):
    now=now or datetime.now(timezone.utc)
    with WRITE_LOCK:
        with get_db_connection() as c:
            c.execute('BEGIN IMMEDIATE'); s=get_settings(c)
            hour=lambda dt: utcstamp(dt.replace(minute=0,second=0,microsecond=0))
            day=lambda dt: utcstamp(dt.replace(hour=0,minute=0,second=0,microsecond=0))
            raw_cut=hour(now if pressure else now-timedelta(days=s['retention_days_raw']))
            _rollup(c,'system_status','timestamp','hourly_summaries','hour_timestamp',raw_cut,'%Y-%m-%dT%H:00:00.000000Z',True)
            _rollup(c,'hourly_summaries','hour_timestamp','daily_summaries','date_timestamp',day(now-timedelta(days=s['retention_days_hourly'])),'%Y-%m-%dT00:00:00.000000Z',False)
            c.execute('DELETE FROM daily_summaries WHERE date_timestamp < ?',(day(now-timedelta(days=s['retention_days_daily'])),))
            c.execute('DELETE FROM diagnostic_events WHERE timestamp < ?',(utcstamp(now-timedelta(days=s['retention_days_events'])),))
        if pressure: _compact()

def cleanup_old_data(): perform_maintenance()

def storage_status():
    settings=get_settings(); budget=settings['storage_budget_mb']*1024**2; size=db_size_bytes()
    free=shutil.disk_usage(Path(DATABASE_NAME).parent).free
    return {'bytes':size,'budget_bytes':budget,'free_bytes':free,'can_write':size+65536<budget and free>max(16*1024**2,min(budget,64*1024**2))}

def get_history(hours=1, limit=360):
    now=datetime.now(timezone.utc); since=utcstamp(now-timedelta(hours=hours)); bucket=max(5,math.ceil(hours*3600/limit)) if hours<=24 else 3600
    # Union disjoint raw and rolled-up samples, weighted by valid readings.
    with get_db_connection() as c:
        select=['timestamp AS ts','1 AS count'];
        for field,col in METRICS.items(): select.extend([f'{field} AS {field}',f'({field} IS NOT NULL) AS {field}_n'])
        queries=['SELECT '+','.join(select)+' FROM system_status WHERE timestamp >= ?']; params=[since]
        for table,key in [('hourly_summaries','hour_timestamp'),('daily_summaries','date_timestamp')]:
            cols=[f'{key} AS ts','count']
            for field,col in METRICS.items(): cols.extend([f'{col} AS {field}',f'{col}_n AS {field}_n'])
            queries.append('SELECT '+','.join(cols)+f' FROM {table} WHERE {key} >= ?'); params.append(since)
        agg=[f'SUM({f}*{f}_n)/NULLIF(SUM({f}_n),0) AS {f}' for f in METRICS]
        sql="WITH samples AS ("+' UNION ALL '.join(queries)+f") SELECT strftime('%Y-%m-%dT%H:%M:%SZ',CAST(strftime('%s',ts) AS INTEGER)/{bucket}*{bucket},'unixepoch') AS timestamp,SUM(count) AS count,"+','.join(agg)+' FROM samples GROUP BY 1 ORDER BY 1'
        return [dict(r) for r in c.execute(sql,params)]

def save_diagnostic(result):
    a=result['anomaly_detection']; rules=result['rule_engine_results']; status=result['current_status']; key=status.get('timestamp')
    if not key or not (a.get('ready') or rules): return
    if not storage_status()['can_write']: return
    severity='Critical' if any(r['severity']=='Critical' for r in rules) else 'High' if rules else 'Warning' if a.get('anomaly') else 'Information'
    with WRITE_LOCK,get_db_connection() as c:
        c.execute('INSERT OR IGNORE INTO diagnostic_events(timestamp,title,severity,evidence,causes,solutions,confidence,sample_key,score,anomaly) VALUES (?,?,?,?,?,?,?,?,?,?)',(result['timestamp'],result['summary'],severity,json.dumps(rules),json.dumps(result['root_causes']),json.dumps(result['recommendations']),None,key,a.get('score'),int(bool(a.get('anomaly')))))

def get_diagnostic_history(hours=24,limit=500):
    with get_db_connection() as c:
        return [dict(r) for r in c.execute('SELECT timestamp,title,severity,score,anomaly FROM diagnostic_events WHERE timestamp >= ? ORDER BY timestamp DESC LIMIT ?',(utcstamp(datetime.now(timezone.utc)-timedelta(hours=hours)),limit))][::-1]
