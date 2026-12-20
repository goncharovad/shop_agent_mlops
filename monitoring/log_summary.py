"""Сводка по журналу сервиса logs/service.log"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LINE = re.compile(r"request_id=(\w+) status=(\w+) prompt=(\w+)")
ERROR_RATE_LIMIT = 0.05  #доля 503 выше 5% — разбираемся, если держится более часа, то откат
P95_LIMIT_MS = 20000  #95% ответов должны укладываться в 20 секунд


def parse(path):
    """Строки журнала с request_id переводим в словари"""
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        match = LINE.search(line)
        if not match:
            continue
        row = {"time": line[:19], "request_id": match[1], "status": match[2], "prompt": match[3]}
        for key in ("processing_ms", "tokens", "steps"):
            found = re.search(rf"{key}=([\d.]+)", line)
            row[key] = float(found[1]) if found else None
        rows.append(row)
    return rows


def percentile(values, share):
    """Значение, меньше которого share доля всех значений"""
    values = sorted(values)
    return values[min(len(values) - 1, int(share * len(values)))]


def summarize(rows):
    """Сводка по одной версии промпта"""
    answered = [r for r in rows if r["status"] in ("ok", "error")]
    errors = sum(r["status"] == "error" for r in rows)
    ok_ms = [r["processing_ms"] for r in rows if r["status"] == "ok"]
    tokens = [r["tokens"] for r in rows if r["status"] == "ok"]
    error_rate = errors / len(answered) if answered else 0
    p95 = percentile(ok_ms, 0.95) if ok_ms else 0
    return {
        "requests": len(rows),
        "ok": sum(r["status"] == "ok" for r in rows),
        "error_503": errors,
        "invalid_422": sum(r["status"] == "invalid" for r in rows),
        "error_rate": round(error_rate, 3),
        "p50_ms": round(percentile(ok_ms, 0.5)) if ok_ms else 0,
        "p95_ms": round(p95),
        "avg_tokens": round(sum(tokens) / len(tokens)) if tokens else 0,
        "alert": error_rate > ERROR_RATE_LIMIT or p95 > P95_LIMIT_MS}


def main():
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "logs" / "service.log"
    rows = parse(path)
    print(f"Журнал {path.name}: {len(rows)} запросов, с {rows[0]['time']} по {rows[-1]['time']}")
    print(f"Пороги: доля 503 > {ERROR_RATE_LIMIT:.0%} или p95 > {P95_LIMIT_MS / 1000:.0f} с то разбор, при повторе откат")
    for prompt in sorted({r["prompt"] for r in rows}):
        summary = summarize([r for r in rows if r["prompt"] == prompt])
        print(f"  {prompt}: {summary}")


if __name__ == "__main__":
    main()