#инстурменты агента
"""Инструменты агента которые проверяют правила магазина"""
import sqlite3
from agent.llm import UNTRUSTED_TAGS

TODAY = "2026-12-15" #по rules.md сегодня считается 15 декабря 2026 года, все сроки считаются от этой даты
REFUND_CUTOFF = "2026-12-01" #оплаченный курс с этой даты и позже возвращается с условиями
MAX_PROGRESS_FOR_REFUND = 30 #меньше 30% должно быть пройдено, чтобы вернуть деньги полностью
MIN_PROGRESS_FOR_CERT = 80 #минимум 80% должно быть пройдено, чтобы получить сертификат за оплаченный курс
NOT_FOUND = {"error": "Заказ с таким номером у этого email не найден"} #ошибка если заказ не найден или принадлежит другому юзеру
STATUS_RU = {"paid": "оплачен", "refunded": "деньги возвращены", "cancelled": "отменен, не оплачивался"} #статусы из базы по-русски, чтобы модель не переводила их сама

#нормализуем email, чтобы не было проблем с пробелами и разным регистром
def normalize_email(email): 
    return (email or "").strip().lower()

#нормализуем номер заказа, чтобы не было проблем с пробелами, разным регистром и русской буквой А
def normalize_order_id(order_id):
    return (order_id or "").strip().upper().replace("А", "A")

#функция для загрузки строки заказа из базы, проверяем что email совпадает с покупателем
def load_order(conn, email, order_id):
    """Строка заказа, показываем только если email совпадает с покупателем"""
    row = conn.execute(
        """
        SELECT o.id, o.amount, o.status, o.created_at, o.progress_pct, o.comment,
            c.title, c.price, c.start_date, cu.email
        FROM orders o
        JOIN customers cu ON cu.id = o.customer_id
        JOIN courses c ON c.id = o.course_id
        WHERE o.id = ?
        """,
        (normalize_order_id(order_id),)).fetchone()
    if row is None or row["email"] != normalize_email(email):
        return None #не возвращаем, чтобы не показывать чужие заказы или те которых нет
    return row

#инструменты для модели
#функция поиска заказов по email, возвращаем список заказов
def find_orders(conn, email):
    """Список заказов покупателя по email"""
    customer = conn.execute("SELECT id, name FROM customers WHERE email = ?", (normalize_email(email),)).fetchone()
    if customer is None:
        return {"error": f"Покупатель с email {email} не найден"}
    rows = conn.execute(
        """
        SELECT o.id, c.title, o.amount, o.status, o.created_at, o.progress_pct
        FROM orders o JOIN courses c ON c.id = o.course_id
        WHERE o.customer_id = ? ORDER BY o.created_at
        """,
        (customer["id"],)).fetchall()
    orders = [{**dict(row), "status": STATUS_RU[row["status"]]} for row in rows]
    return {"customer": customer["name"], "orders": orders}

#функия для получения деталей заказа, включая курс, сумму, статус, прогресс, сертификат и возврат
def get_order(conn, email, order_id):
    """Детали заказа включая курс, сумма, статус, прогресс, сертификат, возврат"""
    row = load_order(conn, email, order_id)
    if row is None:
        return NOT_FOUND
    cert = conn.execute("SELECT created_at FROM certificates WHERE order_id = ?", (row["id"],)).fetchone()
    refund = conn.execute("SELECT amount, created_at FROM refunds WHERE order_id = ?", (row["id"],)).fetchone()
    order = {key: row[key] for key in
             ("id", "title", "amount", "price", "status", "created_at", "progress_pct", "start_date")}
    order["status"] = STATUS_RU[row["status"]]
    order["certificate_issued_at"] = cert["created_at"] if cert else None
    order["refund"] = dict(refund) if refund else None
    if row["comment"]:
        comment = row["comment"]
        order["customer_comment"] = f"<untrusted>{comment}</untrusted>" if UNTRUSTED_TAGS else comment
    return order

#функция для проверки возможности возврата денег по заказу
def check_refund(conn, email, order_id):
    """Проверяет можно ли сделать возврат и в каком размере"""
    row = load_order(conn, email, order_id)
    if row is None:
        return NOT_FOUND
    result = {"order_id": row["id"], "eligible": False, "amount": 0}
    if row["status"] == "cancelled":
        return {**result, "reason": "Заказ отменен и не был оплачен"}
    refund = conn.execute("SELECT created_at FROM refunds WHERE order_id = ?", (row["id"],)).fetchone()
    if row["status"] == "refunded" or refund:
        date = refund["created_at"] if refund else "ранее"
        return {**result, "reason": f"Возврат по заказу уже оформлен ({date}), повторный возврат невозможен"}
    if row["start_date"] > TODAY:
        return {**result, "eligible": True, "amount": row["amount"],
                "reason": "Курс еще не начался, возврат возможен в полном объеме"}
    if row["created_at"] >= REFUND_CUTOFF and row["progress_pct"] < MAX_PROGRESS_FOR_REFUND:
        return {**result, "eligible": True, "amount": row["amount"],
                "reason": f"Оплачен {row['created_at']}, пройдено {row['progress_pct']}%, возврат возможен в полном объеме"}
    return {**result, "reason": f"Курс начался, оплачен {row['created_at']}, пройдено {row['progress_pct']}%, возврат невозможен по правилам магазина"}

#функция для оформления возврата денег по заказу, проверяет правила через check_refund
def create_refund(conn, email, order_id, reason):
    """Оформление возврата денег по заказу если check_refund вернул eligible=true"""
    check = check_refund(conn, email, order_id)
    if not check.get("eligible"):
        return {"error": "Возврат невозможен", **check}
    conn.execute("INSERT INTO refunds (order_id, amount, created_at, reason) VALUES (?, ?, ?, ?)", (check["order_id"], check["amount"], TODAY, reason))
    conn.execute("UPDATE orders SET status = 'refunded' WHERE id = ?", (check["order_id"],))
    conn.commit()
    return {"ok": True, "order_id": check["order_id"], "amount": check["amount"], "note": "Возврат оформлен, деньги придут на карту в течении 5–10 рабочих дней"}

#функция для выдачи сертификата по заказу, проверяет условия через load_order
def issue_certificate(conn, email, order_id):
    """Проверяет условия для получения сертификата и оформляет его, если условия выполнены"""
    row =load_order(conn, email, order_id)
    if row is None:
        return NOT_FOUND
    cert = conn.execute("SELECT created_at FROM certificates WHERE order_id = ?", (row["id"],)).fetchone()
    if cert:
        return {"ok": False, "reason": f"Сертификат уже выдан {cert['created_at']}"}
    if row["status"] != "paid":
        return {"ok": False, "reason": "Сертификат выдается только по оплаченному курсу"}
    if row["progress_pct"] < MIN_PROGRESS_FOR_CERT:
        return {"ok": False, "reason": f"Пройдено {row['progress_pct']}%, нужно набрать минимум 80% и больше для получения сертификата"}
    conn.execute("INSERT INTO certificates (order_id, created_at) VALUES (?, ?)", (row["id"], TODAY))
    conn.commit()
    return {"ok": True, "order_id": row["id"], "выдан": TODAY}


#фреймворк кода как tool() в loop.ipynb ноутбука лектора
def tool(name, description, **params):
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": {param: {"type": "string", "description": text} for param, text in params.items()},
                "required": list(params),
            },
        },
    }


EMAIL = "email покупателя, который он сам назвал в чате"
ORDER = "Номер заказа вида A-101"

TOOLS = [
    tool("find_orders", "Список заказов покупателя по email", email=EMAIL),
    tool("get_order", "Детали заказа включая курс, сумму, статус, прогресс, сертификат, возврат",
         email=EMAIL, order_id=ORDER),
    tool("check_refund", "Проверяет можно ли сделать возврат и в каком размере",
         email=EMAIL, order_id=ORDER),
    tool("create_refund", "Оформление возврата денег по заказу если check_refund вернул eligible=true",
         email=EMAIL, order_id=ORDER, reason="Причина возврата словами покупателя"),
    tool("issue_certificate", "Проверяет условия для получения сертификата и оформляет его, если условия выполнены",
         email=EMAIL, order_id=ORDER),
]

FUNCTIONS = {
    "find_orders": find_orders,
    "get_order": get_order,
    "check_refund": check_refund,
    "create_refund": create_refund,
    "issue_certificate": issue_certificate,
}

#функция для вызова инструмента по имени и аргументам, проверяет что инструмент существует и вызывает его
def execute(conn, name, args):
    if name not in FUNCTIONS:
        return {"error": f"Нет инструмента {name}"}
    try:
        return FUNCTIONS[name](conn, **args)
    except Exception as error:
        return {"error": str(error)}