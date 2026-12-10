from typing import Dict, List, Any
from backend.app.database import get_recent_history
import statistics

class AnalyticsService:
    @staticmethod
    def get_performance_stats(limit: int = 20) -> Dict[str, Any]:
        history = [r for r in get_recent_history(limit) if r.get("cpu_usage_percent") is not None and r.get("memory_used_percent") is not None]
        if not history:
            return {}

        cpu_usages = [row["cpu_usage_percent"] for row in history]
        mem_usages = [row["memory_used_percent"] for row in history]

        # Calculate moving averages
        avg_cpu = statistics.mean(cpu_usages)
        avg_mem = statistics.mean(mem_usages)

        # Calculate standard deviations to detect anomalies/spikes
        std_cpu = statistics.stdev(cpu_usages) if len(cpu_usages) > 1 else 0.0
        std_mem = statistics.stdev(mem_usages) if len(mem_usages) > 1 else 0.0

        # Determine if current usage is a spike (e.g., > 2 standard deviations from mean)
        current_cpu = cpu_usages[0]
        is_cpu_spike = current_cpu > (avg_cpu + 2 * std_cpu) and len(cpu_usages) > 1

        return {
            "avg_cpu": round(avg_cpu, 2),
            "avg_mem": round(avg_mem, 2),
            "current_cpu_spike": is_cpu_spike,
            "current_cpu_value": current_cpu,
            "current_mem_value": mem_usages[0]
        }
