import sys
import os
import unittest
from backend.app.services.monitor_service import MonitorService

# Ensure the backend directory is in the python path
sys.path.append(os.getcwd())

class TestEventLogs(unittest.TestCase):
    def test_get_recent_event_logs(self):
        # Try to get 5 logs from the System log
        logs = MonitorService.get_recent_event_logs(log_type="System", count=5)

        # Check if we got a list
        self.assertIsInstance(logs, list)

        # Check for success or error
        if logs and "error" in logs[0]:
            print(f"Error received: {logs[0]['error']}")
        else:
            for log in logs:
                print(f"Log: {log}")
                # Verify structure
                self.assertIn("event_id", log)
                self.assertIn("provider", log)
                self.assertIn("timestamp", log)
                self.assertIn("severity", log)
                self.assertIn("message", log)

if __name__ == "__main__":
    unittest.main()
