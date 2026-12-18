"""Общие функции пайплайна, такие как чтение и запись json, пути к артефактам и параметры"""
import json
from pathlib import Path
from agent.llm import LLM_MODE, PROMPT_VERSION

ROOT = Path(__file__).resolve().parent.parent
PARAMS = json.loads((ROOT / "pipeline" / "params.json").read_text(encoding="utf-8"))
RUN_DIR = ROOT / "artifacts" / "eval" / f"{PROMPT_VERSION}_{LLM_MODE}"


def read_json(path):
    """Читает json файл"""
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, data):
    """Пишет во временный файл и переименовывает, чтобы не потерять данные при сбое"""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)