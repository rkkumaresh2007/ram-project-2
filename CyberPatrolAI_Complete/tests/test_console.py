from fastapi.testclient import TestClient
from app.main import app

def test_officer_console_and_dashboard_summary():
    with TestClient(app) as client:
        page = client.get('/')
        assert page.status_code == 200
        assert 'CyberPatrol AI' in page.text
        assert client.get('/static/app.js').status_code == 200
        summary = client.get('/dashboard/summary')
        assert summary.status_code == 200
        assert {'complaints', 'indicators', 'correlations', 'evidence', 'reviews'} <= set(summary.json())

def test_agent_pipeline_endpoint():
    with TestClient(app) as client:
        response = client.post('/agents/run-all')
        assert response.status_code == 200
        data = response.json()
        assert data['pipeline'] == 'COMPLETED'
        assert data['human_approval_required'] is True
        assert data['external_actions_performed'] is False
