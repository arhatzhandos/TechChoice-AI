import json
from .database import connect

def add_entry(user_id, action, query=None, result=None):
    if not isinstance(result, (str, type(None))):
        result = json.dumps(result, ensure_ascii=False, default=str)
    with connect() as c:
        c.execute("INSERT INTO history(user_id,action,query,result) VALUES(?,?,?,?)",
                  (user_id, action, query, result))

def get_history(user_id, action=None, text=None, limit=100) -> list:
    sql, p = "SELECT * FROM history WHERE user_id=?", [user_id]
    if action: sql += " AND action=?"; p.append(action)
    if text: sql += " AND (query LIKE ? OR result LIKE ?)"; p += [f"%{text}%"] * 2
    sql += " ORDER BY id DESC LIMIT ?"; p.append(limit)
    with connect() as c:
        return [dict(r) for r in c.execute(sql, p)]

def clear_history(user_id):
    with connect() as c:
        c.execute("DELETE FROM history WHERE user_id=?", (user_id,))
