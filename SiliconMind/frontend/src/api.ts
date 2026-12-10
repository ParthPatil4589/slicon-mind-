export interface GPU {id?:number; name?:string; usage_percent?:number|null; temperature?:number|null; memory_used_mb?:number|null; memory_total_mb?:number|null; error?:string}
export interface EventLog {timestamp?:string; event_id?:string; record_id?:string; provider?:string; severity?:string; message?:string; error?:string}
export interface Status {timestamp:string; cpu:{usage_percent:number|null; count:number|null; freq_mhz:number|null; temperature?:number|null}; memory:{used_percent:number|null; available_gb:number|null; total_gb:number|null}; storage:{percent:number|null; free_gb:number|null; total_gb:number|null; path?:string}; gpu:GPU[]; disk_activity:{read_bps?:number; write_bps?:number}; event_logs:EventLog[]; uptime_seconds:number; active_processes:number; storage_warning?:string; database?:{bytes:number; budget_bytes:number; free_bytes:number; can_write:boolean}}
export interface Diagnostic {timestamp:string; summary:string; system_health:string; anomaly_detection:{ready:boolean; anomaly:boolean; score:number|null; message:string; explainability?:Record<string,{value:number;mean:number;z_score:number;impact:string}>}; rule_engine_results:{rule:string;severity:string;message:string;evidence:string}[]; recommendations:{rule:string;recommendation:string}[]; root_causes:{cause:string;heuristic_rank:number;evidence:string}[]; telemetry_correlation:{event_id:string;message:string;level:string;related_rules:string[];note:string}[]; current_status:Status; event_logs:EventLog[]}
export interface HistoryPoint {timestamp:string; cpu_usage_percent:number|null;memory_used_percent:number|null;storage_percent:number|null;gpu_usage_percent:number|null;gpu_temperature:number|null;cpu_temperature:number|null;disk_read_bps:number|null;disk_write_bps:number|null;count:number}
export interface DiagnosticPoint {timestamp:string;title:string;severity:string;score:number|null;anomaly:number|null}
export type Settings = Record<string,number>;
export async function api<T>(path:string, options:RequestInit={}, externalSignal?:AbortSignal):Promise<T>{
  const controller=new AbortController(); const abort=()=>controller.abort();
  if(externalSignal?.aborted) controller.abort(); else externalSignal?.addEventListener('abort',abort,{once:true});
  const timer=window.setTimeout(abort,15000);
  try {const response=await fetch('/api/v1'+path,{...options,signal:controller.signal}); if(!response.ok){let detail=`HTTP ${response.status}`; try {const data=await response.json(); if(typeof data.detail==='string') detail=data.detail;} catch {} throw new Error(detail);} return await response.json() as T;}
  finally{window.clearTimeout(timer);externalSignal?.removeEventListener('abort',abort);}
}
