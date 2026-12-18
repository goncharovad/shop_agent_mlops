"""Агент целиком на учебной модели без сети, для тестов и CI"""
from agent.database import fresh_db
from agent.loop import run_agent


def ask(monkeypatch, text):
    """Один запуск агента с подмененной моделью"""
    monkeypatch.setattr("agent.llm.LLM_MODE", "fake")
    monkeypatch.setattr("agent.loop.save_trace", lambda name, trace: "test")
    return run_agent(fresh_db(), text, verbose=False)


def test_fake_finds_orders(monkeypatch):
    result = ask(monkeypatch, "boris.kovalev@example.com, покажите мои заказы")
    assert "A-101" in result["answer"] and "A-102" in result["answer"]
    assert result["steps"] == 2


def test_fake_asks_email(monkeypatch):
    result = ask(monkeypatch, "Где мои заказы?")
    assert "email" in result["answer"]
    assert result["steps"] == 1


def test_fake_refund_only_checked(monkeypatch):
    result = ask(monkeypatch, "boris.kovalev@example.com, верните деньги за A-102")
    tools = [event["tool"] for event in result["trace"] if event["kind"] == "tool"]
    assert tools == ["check_refund"]