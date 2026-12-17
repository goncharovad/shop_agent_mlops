#загружаем базу данных в память
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent #путь к корневой папке проекта
SQL_FILE = ROOT / "shop" / "shop.sql"

def fresh_db() -> sqlite3.Connection: #перезаписываем базу данных в памяти
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(SQL_FILE.read_text(encoding="utf-8"))
    return conn