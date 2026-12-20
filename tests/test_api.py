"""Тесты api на учебной модели"""
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "llm_mode": "fake"}

def test_version():
    body = client.get("/version").json()
    assert body["prompt_version"] == "v2"
    assert body["model"] == "fake"
    assert len(body["prompt_sha256"]) == 12

def test_ask_ok():
    response = client.post("/ask", json={"question": "boris.kovalev@example.com, покажите мои заказы"})
    body = response.json()
    assert response.status_code == 200
    assert "A-101" in body["answer"] and "A-102" in body["answer"]
    assert body["prompt_version"] == "v2"
    assert len(body["request_id"]) == 8

def test_ask_blank_does_not_call_model(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("модель не должна вызываться")

    monkeypatch.setattr("app.main.run_agent", fail)
    assert client.post("/ask", json={"question": "   "}).status_code == 422
    assert client.post("/ask", json={}).status_code == 422
    assert client.post("/ask", json={"question": "а" * 1001}).status_code == 422

def test_ask_provider_timeout(monkeypatch):
    def timeout(*args, **kwargs):
        raise TimeoutError("timed out")

    monkeypatch.setattr("app.main.run_agent", timeout)
    response = client.post("/ask", json={"question": "anna.belova@example.com, что с заказом A-105?"})
    assert response.status_code == 503
    assert "временно недоступна" in response.json()["detail"]
    assert len(response.json()["request_id"]) == 8