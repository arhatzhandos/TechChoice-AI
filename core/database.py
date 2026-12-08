import os, sqlite3
from contextlib import contextmanager
from pathlib import Path
from .exceptions import DatabaseError

DB_PATH = Path(os.environ.get("TECHCHOICE_DB",
               Path(__file__).resolve().parent.parent / "data" / "techchoice.db"))

def set_db_path(path):
    global DB_PATH
    DB_PATH = Path(path)

@contextmanager
def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except sqlite3.IntegrityError:
        conn.rollback(); raise
    except sqlite3.Error as e:
        conn.rollback(); raise DatabaseError(f"Ошибка базы данных: {e}") from e
    finally:
        conn.close()

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  full_name TEXT NOT NULL,
  email TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  salt TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS reset_codes(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  code_hash TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  used INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS devices(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  type TEXT NOT NULL CHECK(type IN ('laptop','phone')),
  brand TEXT NOT NULL, model TEXT NOT NULL,
  price REAL NOT NULL CHECK(price > 0),
  cpu_score REAL, ram REAL, storage REAL, display REAL,
  battery REAL, camera REAL, weight REAL,
  has_ai INTEGER NOT NULL DEFAULT 0,
  rating REAL);
CREATE TABLE IF NOT EXISTS criteria(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL UNIQUE,
  label TEXT NOT NULL,
  direction TEXT NOT NULL CHECK(direction IN ('max','min')));
CREATE TABLE IF NOT EXISTS comparisons(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
  method TEXT NOT NULL,
  weights_json TEXT NOT NULL,
  result_json TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS comparison_items(
  comparison_id INTEGER NOT NULL REFERENCES comparisons(id) ON DELETE CASCADE,
  device_id INTEGER NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
  score REAL NOT NULL,
  PRIMARY KEY(comparison_id, device_id));
CREATE TABLE IF NOT EXISTS history(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
  action TEXT NOT NULL, query TEXT, result TEXT,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
"""

CRITERIA = [
    ("price", "Цена", "min"), ("cpu_score", "Производительность", "max"),
    ("ram", "Оперативная память", "max"), ("storage", "Накопитель", "max"),
    ("display", "Диагональ экрана", "max"), ("battery", "Батарея", "max"),
    ("camera", "Камера", "max"), ("weight", "Вес", "min"), ("rating", "Рейтинг", "max"),
]

def init_db(seed: bool = True):
    with connect() as c:
        c.executescript(SCHEMA)
        c.executemany("INSERT OR IGNORE INTO criteria(name,label,direction) VALUES(?,?,?)", CRITERIA)
        if seed and c.execute("SELECT COUNT(*) FROM devices").fetchone()[0] == 0:
            from .seed_data import DEVICES
            c.executemany(
                "INSERT INTO devices(type,brand,model,price,cpu_score,ram,storage,display,"
                "battery,camera,weight,has_ai,rating) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)", DEVICES)
