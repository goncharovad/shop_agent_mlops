"""Шаг 1 pipeline: проверяет входы и записывает их версии в prepared.json"""
import hashlib
import json
import platform
import subprocess
from datetime import datetime
from importlib.metadata import PackageNotFoundError, version

from agent.llm import LLM_MODE, MODEL, PROMPT_VERSION, TEMPERATURE
from agent.prompts import PROMPTS_DIR, load_prompt
from pipeline.common import PARAMS, ROOT, RUN_DIR, write_json

CATEGORIES = {"обычный", "пограничный", "невалидный"}
REQUIRED = {"id", "category", "input", "criterion"}
PACKAGES = ["python-dotenv", "pytest", "mlflow", "fastapi"]


def file_hash(path):
    """Короткий sha256 файла который меняется при любой правке"""
    return hashlib.sha256(path.read_bytes()).hexdigest()[:12]


def load_cases(path):
    """Читает eval-набор и проверяет каждый случай"""
    cases = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    for case in cases:
        if not REQUIRED <= case.keys():
            raise SystemExit(f"В случае {case.get('id')} нет полей {REQUIRED - case.keys()}")
        if case["category"] not in CATEGORIES:
            raise SystemExit(f"В случае {case['id']} неизвестная категория {case['category']}")
    ids = [case["id"] for case in cases]
    if len(ids) != len(set(ids)):
        raise SystemExit("В eval-наборе повторяются id")
    return cases


def git(*args):
    """Вывод команды git"""
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def packages():
    """Версии основных библиотек"""
    found = {}
    for name in PACKAGES:
        try:
            found[name] = version(name)
        except PackageNotFoundError:
            pass
    return found


def main():
    eval_path = ROOT / PARAMS["eval_file"]
    prompt_path = PROMPTS_DIR / f"{PROMPT_VERSION}.txt"
    cases = load_cases(eval_path)
    load_prompt(PROMPT_VERSION)
    prepared = {
        "prompt_version": PROMPT_VERSION,
        "prompt_sha256": file_hash(prompt_path),
        "eval_version": PARAMS["eval_version"],
        "eval_sha256": file_hash(eval_path),
        "cases": len(cases),
        "llm_mode": LLM_MODE,
        "model": MODEL if LLM_MODE == "real" else "fake",
        "temperature": TEMPERATURE,
        "git_commit": git("rev-parse", "--short", "HEAD"),
        "git_dirty": bool(git("status", "--porcelain", "--", ".", ":!artifacts")),
        "python": platform.python_version(),
        "packages": packages(),
        "params": PARAMS,
        "prepared_at": datetime.now().isoformat(timespec="seconds"),
    }
    write_json(RUN_DIR / "prepared.json", prepared)
    print(f"prepare: {len(cases)} случаев, промпт {PROMPT_VERSION}, режим {LLM_MODE}, файл {RUN_DIR / 'prepared.json'}")


if __name__ == "__main__":
    main()