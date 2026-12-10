from typing import List, Dict, Any
from backend.app.services.anomaly_detection import run_anomaly_detection
from backend.app.services.monitor_service import get_system_status
import datetime
import logging
import json
import statistics

logger = logging.getLogger(__name__)

class DiagnosticEngine:
    def __init__(self):
        pass

    def run_full_diagnostics(self) -> Dict[str, Any]:
        from backend.app.services.telemetry_service import TelemetryManager
        from backend.app.database import utcstamp, save_diagnostic
        from fastapi import HTTPException
        status = TelemetryManager.get_snapshot()
        if not status or status.get('collector_error'):
            raise HTTPException(503, 'Telemetry is not ready')
        anomaly = run_anomaly_detection(status)
        rules = self._run_rule_engine(status)
        recommendations = self._get_recommendations(rules)
        causes = self._rank_root_causes(anomaly, rules)
        for cause in causes:
            cause['heuristic_rank'] = cause.pop('confidence')
        result = {'timestamp': utcstamp(), 'anomaly_detection': anomaly,
                  'performance_stats': self._get_performance_stats(), 'rule_engine_results': rules,
                  'telemetry_correlation': self._correlate_logs_and_telemetry(status),
                  'root_causes': causes, 'recommendations': recommendations,
                  'summary': self._generate_summary(anomaly, rules, recommendations),
                  'explainability': anomaly.get('explainability', {}), 'current_status': status,
                  'event_logs': status.get('event_logs', []), 'system_health': 'attention' if rules or anomaly.get('anomaly') else 'monitoring'}
        save_diagnostic(result)
        return result

    def _get_recommendations(self, rules_results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        recommendations = []
        for rule in rules_results:
            rec = {
                "rule": rule["rule"],
                "recommendation": "General check required."
            }
            if rule["rule"] == "High CPU Usage":
                rec["recommendation"] = "Identify processes consuming high CPU resources using Task Manager or 'top' and terminate non-essential background tasks."
            elif rule["rule"] == "Low Memory":
                rec["recommendation"] = "Close unnecessary applications, check for memory leaks in high-usage processes, and consider increasing virtual memory (paging file)."
            elif rule["rule"] == "Low Disk Space":
                rec["recommendation"] = "Clear temporary files, empty the recycle bin, and move large files to external storage or cloud storage."
            elif rule["rule"] == "High GPU Temperature":
                rec["recommendation"] = "Ensure proper ventilation, check for dust buildup in the GPU fans, and monitor for thermal throttling."

            recommendations.append(rec)
        return recommendations

    def _generate_summary(self, anomaly_result: Dict[str, Any], rules_results: List[Dict[str, Any]], recommendations: List[Dict[str, Any]]) -> str:
        if anomaly_result.get("anomaly"):
            explanation = ""
            if "explainability" in anomaly_result:
                # Find the highest impact feature
                expl = anomaly_result["explainability"]
                high_impact = [f for f, data in expl.items() if data["impact"] == "high"]
                if high_impact:
                    explanation = f" (Main driver: {', '.join(high_impact)})"
            return f"System anomaly detected{explanation}. Review telemetry and event logs; this is not proof of a hardware fault."
        if rules_results:
            return f"Detected {len(rules_results)} potential issues based on system rules. Recommendations: {', '.join([r['recommendation'] for r in recommendations])}"
        return "No threshold warnings; learning baseline." if not anomaly_result.get("ready") else "No current warnings or statistical outliers."

    def _get_performance_stats(self) -> Dict[str, Any]:
        from backend.app.database import get_recent_history
        history = get_recent_history(limit=20)
        if not history:
            return {"cpu_trend": "unknown", "memory_trend": "unknown", "storage_trend": "unknown"}

        # The first record is the latest
        latest = history[0]
        cpu_val = latest.get("cpu_usage_percent", 0.0)
        mem_val = latest.get("memory_used_percent", 0.0)
        storage_val = latest.get("storage_percent", 0.0)

        # Calculate means of the rest of the history
        past_records = history[1:]
        if not past_records:
            return {"cpu_trend": "stable", "memory_trend": "stable", "storage_trend": "stable"}

        def mean_for(key):
            vals = [r[key] for r in past_records if r.get(key) is not None]
            return statistics.mean(vals) if vals else None
        cpu_mean = mean_for('cpu_usage_percent')
        mem_mean = mean_for('memory_used_percent')
        storage_mean = mean_for('storage_percent')

        def determine_trend(current, mean):
            if current is None or mean is None: return "unknown"
            if current > mean * 1.1:
                return "increasing"
            elif current < mean * 0.9:
                return "decreasing"
            else:
                return "stable"

        return {
            "cpu_trend": determine_trend(cpu_val, cpu_mean),
            "memory_trend": determine_trend(mem_val, mem_mean),
            "storage_trend": determine_trend(storage_val, storage_mean)
        }

    def _run_rule_engine(self, status: Dict[str, Any]) -> List[Dict[str, Any]]:
        results = []

        # Rule 1: High CPU usage
        cpu_usage = status.get("cpu", {}).get("usage_percent")
        if cpu_usage is not None and cpu_usage > 90:
            results.append({
                "rule": "High CPU Usage",
                "severity": "High",
                "message": "CPU usage exceeded 90%",
                "evidence": f"Current CPU usage is {cpu_usage}%"
            })

        # Rule 2: Low Memory
        mem_available = status.get("memory", {}).get("available_gb")
        if mem_available is not None and mem_available < 1.0:
            results.append({
                "rule": "Low Memory",
                "severity": "Critical",
                "message": "Available memory is below 1GB",
                "evidence": f"Available memory is {mem_available}GB"
            })

        # Rule 3: Low Disk Space
        storage_percent = status.get("storage", {}).get("percent")
        if storage_percent is not None and storage_percent > 95:
            results.append({
                "rule": "Low Disk Space",
                "severity": "High",
                "message": "Disk space is critically low",
                "evidence": f"Disk usage is {storage_percent}%"
            })

        # Rule 4: High GPU Temperature
        gpu_data = status.get("gpu", [])
        if gpu_data and any(gpu.get("temperature") is not None and gpu["temperature"] > 85 for gpu in gpu_data if "error" not in gpu):
            gpu_info = next(gpu for gpu in gpu_data if "error" not in gpu and gpu.get("temperature") is not None and gpu["temperature"] > 85)
            results.append({
                "rule": "High GPU Temperature",
                "severity": "Critical",
                "message": f"GPU {gpu_info.get('name')} has a high temperature",
                "evidence": f"Current GPU temperature is {gpu_info.get('temperature')}°C"
            })

        return results

    def _correlate_logs_and_telemetry(self, status: Dict[str, Any]) -> List[Dict[str, Any]]:
        correlations = []
        event_logs = status.get("event_logs", [])

        from datetime import datetime, timezone
        now = datetime.now(timezone.utc)
        rules = self._run_rule_engine(status)
        if not rules: return correlations
        for log in event_logs:
            if log.get('severity') not in ('Critical','Error','Warning'): continue
            try:
                dt = datetime.fromisoformat(log['timestamp'].replace('Z','+00:00'))
                age = (now-dt).total_seconds()
            except (ValueError, TypeError, KeyError): continue
            if 0 <= age <= 900:
                correlations.append({'log_id':log.get('record_id'), 'event_id':log.get('event_id'), 'message':log.get('message'), 'level':log.get('severity'), 'related_rules':[r['rule'] for r in rules], 'note':'Temporal association only; not proof of cause.'})
        return correlations

    def _rank_root_causes(self, anomaly_result: Dict[str, Any], rules_results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        causes = []
        if anomaly_result.get("anomaly"):
            evidence = "Current telemetry is outside the learned statistical baseline."

            # If explainability is available, append the main drivers to the evidence
            if "explainability" in anomaly_result:
                expl = anomaly_result["explainability"]
                high_impact = [f for f, data in expl.items() if data["impact"] == "high"]
                if high_impact:
                    evidence += f" Main drivers: {', '.join(high_impact)}."

                # Calculate a confidence score based on the highest z-score
                max_z = 0.0
                for f in high_impact:
                    if abs(expl[f]["z_score"]) > max_z:
                        max_z = abs(expl[f]["z_score"])
                # Map z-score to confidence (e.g., > 3 is very high confidence)
                confidence = min(1.0, max_z / 5.0)
            else:
                confidence = 0.85

            causes.append({
                "cause": "System Anomaly Detected",
                "confidence": round(confidence, 2),
                "evidence": evidence
            })

        for rule in rules_results:
            # Base confidence on severity
            severity_map = {
                "Critical": 0.95,
                "High": 0.85,
                "Warning": 0.70,
                "Information": 0.50
            }
            confidence = severity_map.get(rule.get("severity"), 0.80)

            causes.append({
                "cause": rule["rule"],
                "confidence": confidence,
                "evidence": rule["evidence"]
            })

        # Sort by confidence descending
        causes.sort(key=lambda x: x["confidence"], reverse=True)
        return causes


engine = DiagnosticEngine()
