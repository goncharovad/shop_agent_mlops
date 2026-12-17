#Сохранение трейса прогона в файл, как в detective.ipynb
import json
from datetime import datetime
from pathlib import Path

TRACES_DIR = Path(__file__).resolve().parent.parent / "traces"

def save_trace(name, trace):
    """Запись списка событий прогона в traces/<время>_<name>.json, на выходе путь к файлу"""
    TRACES_DIR.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    path = TRACES_DIR / f"{stamp}_{name}.json"
    path.write_text(json.dumps(trace, ensure_ascii=False, indent=1), encoding="utf-8")
    return path