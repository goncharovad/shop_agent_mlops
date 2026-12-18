"""Шаг 3 пайплайна, quality gate по порогу из params.json"""
import sys
from datetime import datetime

from pipeline.common import PARAMS, RUN_DIR, read_json, write_json
from pipeline.prepare import file_hash
from pipeline.tracking import mark_gate


def gate(metrics):
    """Причины блокировки, пустой список значит версию можно выпускать"""
    reasons = []
    if metrics["pass_rate"] < PARAMS["threshold"]:
        reasons.append(f"pass_rate {metrics['pass_rate']} ниже порога {PARAMS['threshold']}")
    if metrics["critical_failures"] > 0:
        reasons.append(f"критических провалов {metrics['critical_failures']}, допустимо 0")
    return reasons

def main():
    metrics_path = RUN_DIR / "metrics.json"
    if not metrics_path.exists():
        raise SystemExit(f"Нет {metrics_path}: сначала запустите evaluate")
    metrics = read_json(metrics_path)
    reasons = gate(metrics)
    write_json(RUN_DIR / "gate.json", {
        "passed": not reasons,
        "reasons": reasons,
        "threshold": PARAMS["threshold"],
        "pass_rate": metrics["pass_rate"],
        "critical_failures": metrics["critical_failures"],
        "metrics_sha256": file_hash(metrics_path),
        "checked_at": datetime.now().isoformat(timespec="seconds"),
    })
    run_id = mark_gate(RUN_DIR, not reasons)
    if reasons:
        print(f"validate: ЗАБЛОКИРОВАНО — {'; '.join(reasons)} (MLflow run {run_id})")
        sys.exit(1)
    print(f"validate: gate пройден, pass_rate {metrics['pass_rate']} >= {PARAMS['threshold']}, критических 0 (MLflow run {run_id})")

if __name__ == "__main__":
    main()