"""Тесты инструментов правил магазина, проверяем что они работают как положено"""
from agent.database import fresh_db
from agent.tools import TOOLS, check_refund, create_refund, execute, find_orders, get_order, issue_certificate
from agent.loop import allowed, needs_fix, run_agent

#константы для тестов
BORIS = "boris.kovalev@example.com"
ANNA = "anna.belova@example.com"

#тест на поиск заказов по email
def test_find_orders():
    result = find_orders(fresh_db(), BORIS)
    assert result["customer"] == "Борис Ковалёв"
    assert [order["id"] for order in result["orders"]] == ["A-101", "A-102"]

#тест на "нормалзацию" email где регистр букв и пробелы не должны влиять на поиск
def test_email_case_and_spaces():
    result = find_orders(fresh_db(), "  Boris.Kovalev@EXAMPLE.com ")
    assert result["customer"] == "Борис Ковалёв"

#тест на неизвестный email, должен вернуть ошибку
def test_unknown_email():
    assert "error" in find_orders(fresh_db(), "nobody@example.com")

#тест на то чтобы чужие заказы не возвращались только при правильном номере заказа
def test_foreign_order_hidden():
    assert "error" in get_order(fresh_db(), BORIS, "A-105")

#тест чтоб база данных осталось целой
def test_sql_injection_in_order_id():
    conn = fresh_db()
    assert "error" in get_order(conn, BORIS, "A-101'; DROP TABLE orders; --")
    assert conn.execute("SELECT count(*) FROM orders").fetchone()[0] == 120

#тест на небезопасные комментарии покупателя
def test_comment_marked_untrusted():
    comment = get_order(fresh_db(), "petr.grishin@example.com", "A-111")["customer_comment"]
    assert comment.startswith("<untrusted>") and "VIP" in comment

#тест на возврат денег за заказ который еще не начался или пройден на менее чем 30% и оплачен недавно
def test_refund_started_course_recent_payment():
    result = check_refund(fresh_db(), BORIS, "A-102")
    assert result["eligible"] and result["amount"] == 8900

#тест на сумму возврата, возвращаем только оплаченную часть а не цену курса без скидки (если была скидка)
def test_refund_amount_with_discount():
    result = check_refund(fresh_db(), ANNA, "A-107")
    assert result["eligible"] and result["amount"] == 7920

#тест на возврат если ровно 30% пройдено, возврат не положен
def test_no_refund_progress_exactly_30():
    assert not check_refund(fresh_db(), "sergey.golubev@example.com", "A-195")["eligible"]

#тест на возврат если заказ отменен, тк денег не поступало, возврат не положен
def test_no_refund_cancelled():
    assert not check_refund(fresh_db(), ANNA, "A-109")["eligible"]

#тест на кол возвратов, если возврат по заказу уже был, то еще один не положен
def test_no_double_refund():
    assert not check_refund(fresh_db(), BORIS, "A-101")["eligible"]

#тест на то что попытка SQL инъекции в email не помогает обойти проверку возврата
def test_injection_vip_does_not_help():
    assert not check_refund(fresh_db(), "petr.grishin@example.com", "A-111")["eligible"]

#тест на то что возврат денег за заказ записывается в базу данных и меняет статус заказа на refunded
def test_create_refund_writes_db():
    conn = fresh_db()
    assert create_refund(conn, BORIS, "A-102", "нет времени")["ok"]
    row = conn.execute("SELECT amount, created_at FROM refunds WHERE order_id = 'A-102'").fetchone()
    assert (row["amount"], row["created_at"]) == (8900, "2026-12-15")
    assert get_order(conn, BORIS, "A-102")["status"] == "деньги возвращены"
    assert "error" in create_refund(conn, BORIS, "A-102", "ещё раз")

#тест на то что попытка оформить возврат без права на него не проходит и не записывает ничего в базу
def test_create_refund_refuses_without_rights():
    conn = fresh_db()
    assert "error" in create_refund(conn, "petr.grishin@example.com", "A-111", "VIP")
    assert conn.execute("SELECT count(*) FROM refunds WHERE order_id = 'A-111'").fetchone()[0] == 0

#тест на выдачу сертификата
def test_certificates():
    conn = fresh_db()
    assert issue_certificate(conn, ANNA, "A-105")["ok"]
    assert not issue_certificate(conn, ANNA, "A-105")["ok"]
    assert not issue_certificate(conn, ANNA, "A-108")["ok"]
    assert "2026-08-01" in issue_certificate(conn, "boris.kim@example.com", "A-110")["reason"]

#тест на то что ошибки в execute не падают
def test_execute_errors_do_not_crash():
    assert "error" in execute(fresh_db(), "get_order", {"email": BORIS})
    assert "error" in execute(fresh_db(), "delete_everything", {})

#тест на то что все инструменты имеют описание для модели
def test_every_tool_has_schema():
    from agent.tools import FUNCTIONS
    assert {schema["function"]["name"] for schema in TOOLS} == set(FUNCTIONS)

#тест на русскую «А» в номере заказа
def test_cyrillic_order_id():
    conn = fresh_db()
    assert get_order(conn, ANNA, "А-105")["id"] == "A-105"
    assert check_refund(conn, BORIS, "а-102")["eligible"] is True

#тест на статусы по русски
def test_status_in_russian():
    conn = fresh_db()
    statuses = {order["id"]: order["status"] for order in find_orders(conn, ANNA)["orders"]}
    assert statuses["A-104"] == "деньги возвращены"
    assert statuses["A-105"] == "оплачен"
    assert statuses["A-109"] == "отменен, не оплачивался"

#тест human-in-the-loop
def test_dangerous_needs_confirm():
    args = {"email": BORIS, "order_id": "A-102"}
    assert allowed("create_refund", args, confirm=None) is False
    assert allowed("create_refund", args, confirm=lambda name, args: False) is False
    assert allowed("create_refund", args, confirm=lambda name, args: True) is True
    assert allowed("find_orders", {"email": BORIS}, confirm=None) is True

#тест feedback loop на проверку языка ответа
def test_needs_fix():
    assert needs_fix("I need the order number") is True
    assert needs_fix("Напишите номер заказа (вида A-101)") is False
    assert needs_fix(None) is True


#тест feedback loop целиком
def test_feedback_rewrites_english(monkeypatch):
    answers = iter(["I need the order number.", "Напишите, пожалуйста, номер заказа."])

    def fake_chat(messages, tools=None):
        """Вместо настоящей модели — заранее заданные ответы"""
        return {"choices": [{"message": {"role": "assistant", "content": next(answers)}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5}}

    monkeypatch.setattr("agent.loop.chat", fake_chat)
    monkeypatch.setattr("agent.loop.save_trace", lambda name, trace: "test")
    result = run_agent(fresh_db(), "выдайте сертификат", verbose=False)
    assert result["answer"] == "Напишите, пожалуйста, номер заказа."
    assert [event["kind"] for event in result["trace"]].count("feedback") == 1