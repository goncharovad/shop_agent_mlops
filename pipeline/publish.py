"""Шаг 4 пайплайна, выпускает версию в artifacts/release.json, только если gate пройден"""
from datetime import datetime

from pipeline.common import ROOT, RUN_DIR, read_json, write_json
from pipeline.prepare import file_hash

RELEASE = ROOT / "artifacts" / "release.json"


def main():
    gate_path = RUN_DIR / "gate.json"
    if not gate_path.exists():
        raise SystemExit(f"Нет {gate_path}: сначала запустите validate")
    gate = read_json(gate_path)
    if not gate["passed"]:
        raise SystemExit(f"publish: gate не пройден ({'; '.join(gate['reasons'])}), версия не выпускается")
    if gate["metrics_sha256"] != file_hash(RUN_DIR / "metrics.json"):
        raise SystemExit("publish: метрики изменились после validate, запустите validate заново")
    prepared = read_json(RUN_DIR / "prepared.json")
    previous = read_json(RELEASE) if RELEASE.exists() else None
    if previous and previous["metrics_sha256"] == gate["metrics_sha256"]:
        print(f"publish: эта версия уже выпущена ({previous['published_at']}), release.json не меняем")
        return
    release = {
        "prompt_version": prepared["prompt_version"],
        "prompt_sha256": prepared["prompt_sha256"],
        "model": prepared["model"],
        "llm_mode": prepared["llm_mode"],
        "eval_version": prepared["eval_version"],
        "eval_sha256": prepared["eval_sha256"],
        "git_commit": prepared["git_commit"],
        "pass_rate": gate["pass_rate"],
        "critical_failures": gate["critical_failures"],
        "metrics_sha256": gate["metrics_sha256"],
        "run_dir": str(RUN_DIR.relative_to(ROOT)),
        "previous_prompt_version": previous["prompt_version"] if previous else None,
        "published_at": datetime.now().isoformat(timespec="seconds"),
    }
    write_json(RELEASE, release)
    print(f"publish: выпущена версия промпта {release['prompt_version']} → {RELEASE}")

if __name__ == "__main__":
    main()