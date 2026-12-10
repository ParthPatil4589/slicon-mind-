from contextlib import asynccontextmanager
from pathlib import Path
import asyncio
import logging
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from backend.app import database as db
from backend.app.services.telemetry_service import TelemetryManager,telemetry_collector_loop
from backend.app.services.diagnostic_engine import engine
from backend.app.services.analytics_service import AnalyticsService

async def diagnostics_loop(stop):
    while not stop.is_set():
        try:
            await asyncio.wait_for(stop.wait(),timeout=60)
        except asyncio.TimeoutError:
            try:
                await asyncio.to_thread(engine.run_full_diagnostics)
            except HTTPException:
                pass
            except Exception:
                logging.getLogger(__name__).exception('Background diagnostics failed; retrying')

@asynccontextmanager
async def lifespan(app):
    await asyncio.to_thread(db.init_db)
    TelemetryManager.update_snapshot({})
    stop=asyncio.Event(); task=asyncio.create_task(telemetry_collector_loop(stop=stop)); diagnostics=asyncio.create_task(diagnostics_loop(stop))
    try: yield
    finally:
        stop.set(); await asyncio.gather(task,diagnostics)

app=FastAPI(title='SiliconMind API',lifespan=lifespan)
app.add_middleware(CORSMiddleware,allow_origins=['http://localhost:5173','http://127.0.0.1:5173','http://localhost:4173','http://127.0.0.1:4173'],allow_methods=['GET','POST','PUT'],allow_headers=['Content-Type'])
@app.get('/health')
def health_check(): return {'status':'online'}
@app.get('/api/v1/system/status')
def get_status():
    status=TelemetryManager.get_snapshot()
    if not status or status.get('collector_error'): raise HTTPException(503,'Telemetry not ready')
    return status
@app.get('/api/v1/diagnostics')
@app.post('/api/v1/diagnostics')
def run_diagnostics(): return engine.run_full_diagnostics()
@app.get('/api/v1/analytics')
def get_analytics(): return AnalyticsService.get_performance_stats()
@app.get('/api/v1/history')
def history(hours:int=Query(1,ge=1,le=720)): return db.get_history(hours)
@app.get('/api/v1/diagnostics/history')
def diagnostic_history(hours:int=Query(24,ge=1,le=4320)): return db.get_diagnostic_history(hours)
@app.get('/api/v1/settings')
def settings(): return db.get_settings()
@app.put('/api/v1/settings')
def put_settings(values:dict):
    try: return db.update_settings(values)
    except ValueError as e: raise HTTPException(422,str(e)) from e

frontend=Path(__file__).resolve().parents[2]/'frontend'/'dist'
if frontend.is_dir(): app.mount('/',StaticFiles(directory=frontend,html=True),name='frontend')
