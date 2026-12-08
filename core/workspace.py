"""Сохранённые диалоги и избранное, отдельно для каждого пользователя."""
import json
from .database import connect
from .exceptions import ValidationError

def init_workspace():
    with connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS chats(id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          title TEXT NOT NULL, updated_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS chat_messages(id INTEGER PRIMARY KEY, chat_id INTEGER NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
          role TEXT NOT NULL, content TEXT NOT NULL, result_json TEXT);
        CREATE TABLE IF NOT EXISTS favorites(user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
          device_id INTEGER REFERENCES devices(id) ON DELETE CASCADE, PRIMARY KEY(user_id, device_id));
        """)

def list_chats(uid):
    with connect() as db:
        return [dict(row) for row in db.execute("SELECT * FROM chats WHERE user_id=? ORDER BY updated_at DESC,id DESC",(uid,))]

def new_chat(uid,title="Новый чат"):
    with connect() as db:
        return db.execute("INSERT INTO chats(user_id,title) VALUES(?,?)",(uid,title)).lastrowid

def rename_chat(uid,cid,title):
    with connect() as db:
        db.execute("UPDATE chats SET title=? WHERE id=? AND user_id=?",(title.strip()[:100] or "Новый чат",cid,uid))

def delete_chat(uid,cid):
    with connect() as db:
        db.execute("DELETE FROM chats WHERE id=? AND user_id=?",(cid,uid))

def messages(uid,cid):
    with connect() as db:
        rows=db.execute("SELECT m.* FROM chat_messages m JOIN chats c ON c.id=m.chat_id WHERE c.id=? AND c.user_id=? ORDER BY m.id",(cid,uid))
        return [{**dict(row),"result":json.loads(row["result_json"]) if row["result_json"] else None} for row in rows]

def append_message(uid,cid,role,content,result=None):
    with connect() as db:
        if not db.execute("SELECT 1 FROM chats WHERE id=? AND user_id=?",(cid,uid)).fetchone():
            raise ValidationError("Чат не найден")
        db.execute("INSERT INTO chat_messages(chat_id,role,content,result_json) VALUES(?,?,?,?)",(cid,role,content,json.dumps(result,ensure_ascii=False) if result else None))
        db.execute("UPDATE chats SET updated_at=CURRENT_TIMESTAMP WHERE id=?",(cid,))

def favorite_ids(uid):
    with connect() as db:
        return [row[0] for row in db.execute("SELECT device_id FROM favorites WHERE user_id=?",(uid,))]

def toggle_favorite(uid,device_id):
    with connect() as db:
        if db.execute("DELETE FROM favorites WHERE user_id=? AND device_id=?",(uid,device_id)).rowcount:
            return False
        db.execute("INSERT INTO favorites VALUES(?,?)",(uid,device_id))
        return True
