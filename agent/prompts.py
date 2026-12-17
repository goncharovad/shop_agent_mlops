#берем из rules.md
"""Системный промпт агента, версии лежат в prompts/<версия>.txt"""
from pathlib import Path
from agent.llm import PROMPT_VERSION

PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"

def load_prompt(version):
    """Первая строка файла задает версию, остальное текст промпта"""
    lines = (PROMPTS_DIR / f"{version}.txt").read_text(encoding="utf-8").splitlines()
    if not lines or lines[0] != f"version: {version}":
        raise RuntimeError(f"В prompts/{version}.txt первая строка должна быть version: {version}")
    return "\n".join(lines[1:]).strip()

SYSTEM_PROMPT = load_prompt(PROMPT_VERSION)