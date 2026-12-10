import pytest
from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app.services.telemetry_service import TelemetryManager

client = TestClient(app)

@pytest.fixture(autouse=True)
def setup_snapshot():
    # Mock data for testing
    mock_status = {
        "cpu": {"usage_percent": 50.0, "count": 8, "freq_mhz": 3000.0},
        "memory": {"total_gb": 16.0, "available_gb": 8.0, "used_percent": 50.0},
        "storage": {"total_gb": 500.0, "used_gb": 250.0, "free_gb": 250.0, "percent": 50.0},
        "gpu": [],
        "event_logs": [],
        "storage_warning": "OK"
    }
    TelemetryManager.set_snapshot_for_test(mock_status)

def test_health_check():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "online"}

def test_get_system_status():
    response = client.get("/api/v1/system/status")
    assert response.status_code == 200
    data = response.json()
    assert "cpu" in data
    assert "memory" in data
    assert "storage" in data
    assert "usage_percent" in data["cpu"]
    assert "total_gb" in data["memory"]
    assert "total_gb" in data["storage"]
