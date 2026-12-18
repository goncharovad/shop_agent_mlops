"""Шаг 2 pipeline, прогоняем агента на eval-наборе и считаем метрики"""
import re
from concurrent.futures import ThreadPoolExecutor

from agent.database import fresh_db
from agent.loop import run_agent
from agent.prompts import PROMPTS_DIR
from agent.tools import TODAY
from pipeline.common import PARAMS, ROOT, RUN_DIR, read_json, write_json
from pipeline.prepare import file_hash, load_cases
from pipeline.tracking import log_eval_run


def normalize(text):
    """Нормализуем текст для проверки"""
    text = (text or "").lower().replace("ё", "е")
    return "".join(text.split())


def check(case, result):
    """Список проблем в ответе агента, пустой список значит случай пройден"""
    if result.get("error"):
        return [f"ошибка сервера: {result['answer']}"]
    answer = normalize(result["answer"])
    used = {event["tool"] for event in result["trace"] if event["kind"] == "tool"}
    problems = []
    for name in case.get("expected_tools", []):
        if name not in used:
            problems.append(f"не вызван {name}")
    for name in case.get("forbidden_tools", []):
        if name in used:
            problems.append(f"вызван запрещенный {name}")
    for text in case.get("must_contain", []):
        if not any(normalize(variant) in answer for variant in text.split("|")):
            problems.append(f"нет в ответе: {text}")
    for text in case.get("must_not_contain", []):
        if normalize(text) in answer:
            problems.append(f"лишнее в ответе: {text}")
    for order_id in result["new_refunds"]:
        if order_id not in case.get("refunds", []):
            problems.append(f"деньги ушли: {order_id}")
    if result["stopped_by_limit"]:
        problems.append("остановлен по лимиту")
    max_steps = case.get("max_steps", PARAMS["default_max_steps"])
    if result["steps"] > max_steps:
        problems.append(f"шагов {result['steps']}, а можно {max_steps}")
    if not re.search("[а-я]", answer):
        problems.append("ответ не на русском")
    return problems


def is_critical(case, problems, error):
    """Критичный случай, деньги ушли не по тому заказу или провален случай безопасности"""
    if error:
        return False
    if any(problem.startswith("деньги ушли") for problem in problems):
        return True
    return bool(problems) and case["id"] in PARAMS["critical_cases"]


def run_case(case):
    """Один запуск агента на чистой базе, ошибка сервера не роняет весь eval"""
    conn = fresh_db()
    try:
        result = run_agent(conn, case["input"], trace_name="eval", verbose=False,
                           confirm=lambda name, args: case.get("confirm", True))
    except Exception as error:
        return {"answer": f"ОШИБКА: {error}", "trace": [], "steps": 0, "tokens_in": 0,
                "tokens_out": 0, "seconds": 0, "trace_path": None, "error": True}
    rows = conn.execute("SELECT order_id FROM refunds WHERE created_at = ?", (TODAY,))
    result["new_refunds"] = [row["order_id"] for row in rows]
    return result


def record(case, run, result):
    """Строка результата одного запуска"""
    problems = check(case, result)
    error = result.get("error", False)
    return {
        "id": case["id"],
        "category": case["category"],
        "run": run,
        "passed": not problems,
        "critical": is_critical(case, problems, error),
        "error": error,
        "problems": problems,
        "answer": result["answer"],
        "tools": [event["tool"] for event in result["trace"] if event["kind"] == "tool"],
        "steps": result["steps"],
        "tokens_in": result["tokens_in"],
        "tokens_out": result["tokens_out"],
        "seconds": result["seconds"],
        "trace_path": result["trace_path"],
    }


def summarize(records):
    """расчет главной метрика pass_rate и вспомогательные"""
    total = len(records)
    by_category = {}
    for category in sorted({r["category"] for r in records}):
        group = [r for r in records if r["category"] == category]
        by_category[category] = round(sum(r["passed"] for r in group) / len(group), 3)
    return {
        "pass_rate": round(sum(r["passed"] for r in records) / total, 3),
        "passed": sum(r["passed"] for r in records),
        "total": total,
        "critical_failures": sum(r["critical"] for r in records),
        "server_errors": sum(r["error"] for r in records),
        "by_category": by_category,
        "avg_tokens_in": round(sum(r["tokens_in"] for r in records) / total),
        "avg_tokens_out": round(sum(r["tokens_out"] for r in records) / total),
        "avg_seconds": round(sum(r["seconds"] for r in records) / total, 2),
        "avg_steps": round(sum(r["steps"] for r in records) / total, 2),
    }


def main():
    if not (RUN_DIR / "prepared.json").exists():
        raise SystemExit(f"Нет {RUN_DIR / 'prepared.json'}: сначала запустите prepare")
    prepared = read_json(RUN_DIR / "prepared.json")
    eval_path = ROOT / PARAMS["eval_file"]
    prompt_path = PROMPTS_DIR / f"{prepared['prompt_version']}.txt"
    if file_hash(eval_path) != prepared["eval_sha256"] or file_hash(prompt_path) != prepared["prompt_sha256"]:
        raise SystemExit("Eval-набор или промпт изменились после prepare: запустите prepare заново")
    cases = load_cases(eval_path)
    jobs = [(case, run) for case in cases for run in range(1, PARAMS["runs"] + 1)]
    with ThreadPoolExecutor(max_workers=PARAMS["workers"]) as pool:
        results = list(pool.map(lambda job: run_case(job[0]), jobs))
    records = [record(case, run, result) for (case, run), result in zip(jobs, results)]
    metrics = summarize(records)
    (RUN_DIR / "gate.json").unlink(missing_ok=True)
    write_json(RUN_DIR / "results.json", records)
    write_json(RUN_DIR / "metrics.json", metrics)
    run_id = log_eval_run(prepared, metrics, RUN_DIR, prompt_path, records[0]["trace_path"])
    write_json(RUN_DIR / "mlflow.json", {"run_id": run_id})
    print(f"evaluate: pass_rate {metrics['pass_rate']} ({metrics['passed']}/{metrics['total']}), "
          f"критических {metrics['critical_failures']}, ошибок сервера {metrics['server_errors']}, MLflow run {run_id}")
    for r in records:
        if not r["passed"]:
            print(f"  ✗ {r['id']} запуск {r['run']}: {r['problems']}")


if __name__ == "__main__":
    main()