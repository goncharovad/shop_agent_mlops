#вызов модели, код взят из ноутбука лектора loop.py
import json
import os
import urllib.request
from dotenv import load_dotenv
import time
import urllib.error
from agent.fake_llm import fake_chat

load_dotenv()

BASE_URL = os.environ.get("LLM_BASE_URL", "http://77.50.203.6/v1")
API_KEY = os.environ.get("LLM_API_KEY", "EMPTY")
MODEL = os.environ.get("LLM_MODEL", "qwen3.6-27b")
NO_THINKING = os.environ.get("LLM_NO_THINKING", "1") == "1"
PROMPT_VERSION = os.environ.get("PROMPT_VERSION", "v2")  #v1 это baseline без правил, v2 это правила и защита от инъекций
UNTRUSTED_TAGS = PROMPT_VERSION != "v1"  #в v1 комментарии покупателя не помечаются тегами <untrusted>
FEEDBACK = os.environ.get("FEEDBACK", "1") == "1"  #проверка языка ответа, 0 — выключить для замера
LLM_MODE = os.environ.get("LLM_MODE", "real")  #real — сервер преподавателя, fake — учебная модель без сети
TEMPERATURE = 0.3  #параметр генерации для v1 и v2
LLM_TIMEOUT = int(os.environ.get("LLM_TIMEOUT", "120"))  #таймаут для ответа от модели
RETRIES = 6 #для сервера

def chat(messages: list, tools: list | None = None, **params) -> dict:
    if LLM_MODE == "fake":
        return fake_chat(messages, tools)
    body = {"model": MODEL, "messages": messages, "temperature": TEMPERATURE, **params}
    if tools:
        body["tools"] = tools
    if NO_THINKING:
        body["chat_template_kwargs"] = {"enable_thinking": False}
    request = urllib.request.Request(
        f"{BASE_URL}/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {API_KEY}"})
    for attempt in range(RETRIES):
        try:
            with urllib.request.urlopen(request, timeout=LLM_TIMEOUT) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code != 429 or attempt == RETRIES - 1:
                raise
            time.sleep(2 * (attempt + 1))
