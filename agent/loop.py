"""Луп агента как у лектора в семинарском ноутбуке loop.ipynb"""
import json
import re
import time

from agent.llm import FEEDBACK, chat
from agent.prompts import SYSTEM_PROMPT
from agent.tools import TOOLS, execute
from agent.tracing import save_trace

MAX_STEPS = 8
DANGEROUS = {"create_refund"}  #подтверждает что человек отвечает за возврат денег
DENIED = {"error": "Покупатель не подтвердил действие, ничего не сделано"}
MAX_TOKENS = 30000  #лимит токенов за один запуск
FIX_REQUEST = "Твой ответ не на русском языке. Перепиши его на русском, смысл не меняй"
LIMIT_ANSWER = "Извините, не получилось решить задачу: {}. Напишите, пожалуйста, на support@example.com и вам поможет специалист"

#цикл диалога, вопросы покупателя и ответы агента, с вызовами инструментов и сохранением трейса
def run_agent(conn, task, history=None, max_steps=MAX_STEPS, trace_name="run", verbose=True, confirm=None, max_tokens=MAX_TOKENS):
    """Цикл диалога, вопросы покупателя и ответы агента, с вызовами инструментов и сохранением трейса"""
    started = time.time()
    messages = [{"role": "system", "content": SYSTEM_PROMPT}] + (history or []) + [{"role": "user", "content": task}]
    trace = [{"step": 0, "kind": "user", "content": task}]
    tokens_in=tokens_out = 0
    fixed = False  #просили ли уже переписать ответ

    for step in range(1, max_steps + 1):
        #лимит токенов проверяем до запроса
        if tokens_in + tokens_out > max_tokens:
            if verbose:
                print("остановлен: max_tokens")
            answer = LIMIT_ANSWER.format("превышен лимит токенов")
            return finish(answer, messages, trace, step - 1, tokens_in, tokens_out, started, trace_name, True)
        response = chat(messages, tools=TOOLS)
        usage = response["usage"]
        tokens_in += usage["prompt_tokens"]
        tokens_out += usage["completion_tokens"]
        message = response["choices"][0]["message"]
        messages.append(message)
        calls = message.get("tool_calls") or []
        trace.append({"step": step, "kind": "model", "content": message.get("content"),
                      "tool_calls": [call["function"]["name"] for call in calls],
                      "tokens_in": usage["prompt_tokens"], "tokens_out": usage["completion_tokens"]})
        #если модель не вызвала инструментов, значит она дала ответ на вопрос пользователя
        if not calls:
            #feedback loop: ответ без русских букв — просим модель переписать, один раз
            if FEEDBACK and not fixed and needs_fix(message["content"]):
                fixed = True
                messages.append({"role": "user", "content": FIX_REQUEST})
                trace.append({"step": step, "kind": "feedback", "content": FIX_REQUEST})
                if verbose:
                    print(f"{step}  не на русском, просим переписать")
                continue
            if verbose:
                print(f"{step}  ответ: {message['content']}")
            return finish(message["content"], messages, trace, step, tokens_in, tokens_out, started, trace_name, False)
        #если модель вызвала инструменты, то выполняем их и добавляем результаты в историю
        for call in calls:
            name = call["function"]["name"]
            try:
                args = json.loads(call["function"]["arguments"])
                result = execute(conn, name, args) if allowed(name, args, confirm) else DENIED
            except json.JSONDecodeError:
                args, result = call["function"]["arguments"], {"error": "Аргументы — не JSON"}
            trace.append({"step": step, "kind": "tool", "tool": name, "args": args, "result": result})
            if verbose:
                print(f"{step}  {name}({args}) → {result}")
            messages.append({"role": "tool", "tool_call_id": call["id"],
                             "content": json.dumps(result, ensure_ascii=False)})
    #если модель не дала ответа на вопрос пользователя за max_steps шагов, то возвращаем LIMIT_ANSWER
    if verbose:
        print("остановлен: max_steps")
    answer = LIMIT_ANSWER.format("превышен лимит шагов")
    return finish(answer, messages, trace, max_steps, tokens_in, tokens_out, started, trace_name, True)

#проверка результата: в ответе должны быть русские буквы
def needs_fix(answer):
    """Проверка если ответ на русском, если нет то надо переписать"""
    return not re.search("[а-яё]", (answer or "").lower())

#проверка перед вызовом инструмента
def allowed(name, args, confirm):
    """Можно ли выполнить инструмент, если dangerous то нужно подтверждение человека"""
    return name not in DANGEROUS or (confirm is not None and confirm(name, args))

#завершение прогона, сбор статистики и сохранение трейса
def finish(answer, messages, trace, steps, tokens_in, tokens_out, started, trace_name, stopped):
    """Собираем результат прогона и сохраняем трейс"""
    seconds = round(time.time() - started, 2)
    if stopped:
        messages.append({"role": "assistant", "content": answer})  #чтобы в истории чата был ответ агента
    trace.append({"kind": "final", "answer": answer, "steps": steps, "tokens_in": tokens_in,
                  "tokens_out": tokens_out, "seconds": seconds, "stopped_by_limit": stopped})
    return {
        "answer": answer,
        "history": messages[1:],
        "trace": trace,
        "steps": steps,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        "seconds": seconds,
        "stopped_by_limit": stopped,
        "trace_path": str(save_trace(trace_name, trace)),
    }