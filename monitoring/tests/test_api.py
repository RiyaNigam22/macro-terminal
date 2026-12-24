import pytest
pytest.importorskip('fastapi')
from fastapi.testclient import TestClient
from monitoring.api.router import create_router
from monitoring.service import MonitoringService
from monitoring.config import Config
from fastapi import FastAPI

def test_api_routes(tmp_path):
    app=FastAPI()
    app.include_router(create_router(MonitoringService(Config(tmp_path))))
    client=TestClient(app)
    for endpoint in ('health','alerts','database','executions'):
        r=client.get('/api/v1/monitoring/'+endpoint)
        assert r.status_code==200
    assert client.get('/api/v1/monitoring/health').json()['overall_status']=='CRITICAL'
