"""Read-only host telemetry. Optional sensors fail independently."""
import os
import time
import psutil
import xml.etree.ElementTree as ET
try:
    import pynvml
except ImportError:
    pynvml=None
try:
    import win32evtlog
except ImportError:
    win32evtlog=None

def optional(fn):
    try: return fn()
    except Exception: return None

class MonitorService:
    @staticmethod
    def get_cpu_usage():
        freq=optional(psutil.cpu_freq)
        temps=optional(lambda: psutil.sensors_temperatures()) or {}
        readings=[x.current for k,v in temps.items() if k.lower() in ('coretemp','k10temp','cpu_thermal','zenpower') for x in v if x.current is not None]
        return {'usage_percent':psutil.cpu_percent(interval=.25),'count':psutil.cpu_count(),'freq_mhz':freq.current if freq else None,'temperature':max(readings) if readings else None}
    @staticmethod
    def get_memory_usage():
        m=psutil.virtual_memory(); return {'total_gb':round(m.total/1024**3,2),'available_gb':round(m.available/1024**3,2),'used_percent':m.percent}
    @staticmethod
    def get_storage_usage():
        root=os.environ.get('SystemDrive','C:')+'\\' if os.name=='nt' else '/'; d=psutil.disk_usage(root)
        return {'total_gb':round(d.total/1024**3,2),'used_gb':round(d.used/1024**3,2),'free_gb':round(d.free/1024**3,2),'percent':d.percent,'path':root}
    @staticmethod
    def get_disk_activity():
        io=optional(psutil.disk_io_counters)
        return {k:getattr(io,k,None) for k in ('read_count','write_count','read_bytes','write_bytes')}
    @staticmethod
    def get_gpu_usage():
        if pynvml is None: return [{'error':'NVIDIA NVML unavailable'}]
        initialized=False
        try:
            pynvml.nvmlInit(); initialized=True; result=[]
            for i in range(pynvml.nvmlDeviceGetCount()):
                h=pynvml.nvmlDeviceGetHandleByIndex(i); name=optional(lambda:pynvml.nvmlDeviceGetName(h)); mem=optional(lambda:pynvml.nvmlDeviceGetMemoryInfo(h)); util=optional(lambda:pynvml.nvmlDeviceGetUtilizationRates(h))
                result.append({'id':i,'name':name.decode(errors='replace') if isinstance(name,bytes) else name,'usage_percent':util.gpu if util else None,'memory_used_mb':round(mem.used/1024**2,2) if mem else None,'memory_total_mb':round(mem.total/1024**2,2) if mem else None,'temperature':optional(lambda:pynvml.nvmlDeviceGetTemperature(h,pynvml.NVML_TEMPERATURE_GPU))})
            return result
        except Exception as e: return [{'error':f'NVIDIA telemetry unavailable: {e}'}]
        finally:
            if initialized: optional(pynvml.nvmlShutdown)
    @staticmethod
    def parse_event_xml(xml):
        root=ET.fromstring(xml); ns={'e':'http://schemas.microsoft.com/win/2004/08/events/event'}
        # Windows Event XML is normally namespaced.
        if not root.tag.startswith('{'): ns={}; p=''
        else: p='e:'
        def find(path): return root.find('/'.join(p+x for x in path.split('/')),ns)
        def txt(path):
            el=find(path); return el.text if el is not None else None
        def attr(path,key):
            el=find(path); return el.get(key) if el is not None else None
        data=find('EventData'); message=txt('RenderingInfo/Message') or ('; '.join(x.text for x in data.iter() if x.text and x.text.strip()) if data is not None else '')
        level={'1':'Critical','2':'Error','3':'Warning','4':'Info','5':'Verbose'}.get(txt('System/Level'),'Info')
        return {'event_id':txt('System/EventID'),'record_id':txt('System/EventRecordID'),'provider':attr('System/Provider','Name'),'timestamp':attr('System/TimeCreated','SystemTime'),'severity':level,'message':message[:2000] or 'No rendered message available'}
    @staticmethod
    def get_recent_event_logs(log_type='System',count=20):
        if win32evtlog is None: return [{'error':'Windows Event Logs unavailable on this system'}]
        query=None; logs=[]
        try:
            query=win32evtlog.EvtQuery(log_type,win32evtlog.EvtQueryChannelPath|win32evtlog.EvtQueryReverseDirection,'*[System[(Level=1 or Level=2 or Level=3)]]')
            for _ in range(min(count,100)):
                try: events=win32evtlog.EvtNext(query,1,0,0)
                except Exception as e:
                    if getattr(e,'winerror',None) in (259,1460): break
                    raise
                if not events: break
                for event in events:
                    try: logs.append(MonitorService.parse_event_xml(win32evtlog.EvtRender(event,win32evtlog.EvtRenderEventXml)))
                    finally: optional(event.Close) if hasattr(event,'Close') else None
            return logs
        except Exception as e: return [{'error':f'Windows Event Logs unavailable: {e}'}]
        finally:
            if query is not None and hasattr(query,'Close'): optional(query.Close)
    @staticmethod
    def get_system_status(include_events=True):
        return {'cpu':MonitorService.get_cpu_usage(),'memory':MonitorService.get_memory_usage(),'storage':MonitorService.get_storage_usage(),'disk_activity':MonitorService.get_disk_activity(),'gpu':MonitorService.get_gpu_usage(),'event_logs':MonitorService.get_recent_event_logs() if include_events else [],'uptime_seconds':max(0,int(time.time()-psutil.boot_time())),'active_processes':len(psutil.pids())}

def get_system_status(): return MonitorService.get_system_status()
