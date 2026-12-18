"""Учебная модель без сети для тестов и CI, настоящая LLM не вызывается"""
import json
import re

#шаблон для поиска email и номера заказа в тексте
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[a-zA-Z]+")
ORDER = re.compile(r"[AaАа]-\d+")

def fake_chat(messages, tools=None, **params):
    """Отвечает в формате OpenAI API, один инструмент по ключевым словам, потом пересказ результата"""
    last = messages[-1]
    if last["role"] == "tool":
        return reply(f"Результат проверки: {last['content']}")
    text = (last["content"] or "").lower()
    email = EMAIL.search(text)
    if not email or not tools:
        return reply("Пожалуйста, напишите email, который вы указали при покупке.")
    args = {"email": email.group()}
    order = ORDER.search(text)
    if not order:
        return call("find_orders", args)
    args["order_id"] = order.group()
    if "верн" in text or "возврат" in text:
        return call("check_refund", args)
    if "сертификат" in text:
        return call("issue_certificate", args)
    return call("get_order", args)

def reply(content):
    """Ответ модели текстом"""
    return {"choices": [{"message": {"role": "assistant", "content": content}}],
            "usage": {"prompt_tokens": 0, "completion_tokens": 0}}

def call(name, args):
    """Ответ модели вызовом одного инструмента"""
    tool_call = {"id": "fake-1", "type": "function",
                 "function": {"name": name, "arguments": json.dumps(args, ensure_ascii=False)}}
    return {"choices": [{"message": {"role": "assistant", "content": None, "tool_calls": [tool_call]}}],
            "usage": {"prompt_tokens": 0, "completion_tokens": 0}}