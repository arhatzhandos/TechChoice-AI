from .database import connect
from .validators import validate_price, require_fields
from .exceptions import ValidationError

FIELDS = ["type","brand","model","price","cpu_score","ram","storage","display",
          "battery","camera","weight","has_ai","rating"]
SORTABLE = {"price","cpu_score","ram","storage","battery","camera","weight","rating","brand","model"}

def search_devices(text=None, type=None, price_min=None, price_max=None, brand=None,
                   ram_min=None, has_ai=None, sort_by="price", desc=False, limit=200) -> list:
    sql, p = ["SELECT * FROM devices WHERE 1=1"], []
    if text:
        sql.append("AND (brand LIKE ? OR model LIKE ?)"); p += [f"%{text}%"] * 2
    if type:
        sql.append("AND type=?"); p.append(type)
    if price_min is not None:
        sql.append("AND price>=?"); p.append(price_min)
    if price_max is not None:
        sql.append("AND price<=?"); p.append(price_max)
    if brand:
        sql.append("AND brand LIKE ?"); p.append(brand)
    if ram_min is not None:
        sql.append("AND ram>=?"); p.append(ram_min)
    if has_ai is not None:
        sql.append("AND has_ai=?"); p.append(int(bool(has_ai)))
    if sort_by not in SORTABLE:
        raise ValidationError("Недопустимое поле сортировки")
    sql.append(f"ORDER BY {sort_by} {'DESC' if desc else 'ASC'} LIMIT ?"); p.append(limit)
    with connect() as c:
        return [dict(r) for r in c.execute(" ".join(sql), p)]

def get_devices(ids) -> list:
    if not ids: return []
    with connect() as c:
        q = ",".join("?" * len(ids))
        rows = {r["id"]: dict(r) for r in c.execute(f"SELECT * FROM devices WHERE id IN ({q})", list(ids))}
    return [rows[i] for i in ids if i in rows]

def list_brands(type=None) -> list:
    with connect() as c:
        sql, p = "SELECT DISTINCT brand FROM devices", []
        if type: sql += " WHERE type=?"; p.append(type)
        return [r[0] for r in c.execute(sql + " ORDER BY brand", p)]

def add_device(**d) -> int:
    require_fields(type=d.get("type"), brand=d.get("brand"), model=d.get("model"))
    d["price"] = validate_price(d.get("price"))
    if d["type"] not in ("laptop", "phone"):
        raise ValidationError("Тип: laptop или phone")
    vals = [d.get(f) for f in FIELDS]
    vals[FIELDS.index("has_ai")] = int(bool(d.get("has_ai")))
    with connect() as c:
        return c.execute(f"INSERT INTO devices({','.join(FIELDS)}) VALUES({','.join('?'*len(FIELDS))})",
                         vals).lastrowid

def update_device(device_id, **changes):
    changes = {k: v for k, v in changes.items() if k in FIELDS}
    if not changes: return
    if "price" in changes: changes["price"] = validate_price(changes["price"])
    with connect() as c:
        c.execute(f"UPDATE devices SET {','.join(k+'=?' for k in changes)} WHERE id=?",
                  [*changes.values(), device_id])

def delete_device(device_id):
    with connect() as c:
        c.execute("DELETE FROM devices WHERE id=?", (device_id,))

def import_xlsx(path):
    """Импорт каталога с заголовками из FIELDS. Сохранение одним транзакционным блоком."""
    from math import isfinite
    from openpyxl import load_workbook
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        rows = iter(workbook.active.values)
        header = [str(value or "").strip().lower() for value in next(rows, ())]
        required = {"type", "brand", "model", "price"}
        if not required.issubset(header):
            raise ValidationError("В Excel нужны столбцы type, brand, model, price.")
        records = []
        for number, row in enumerate(rows, 2):
            if not any(value is not None for value in row):
                continue
            data = dict(zip(header, row))
            try:
                require_fields(**{key: data.get(key) for key in required})
                dtype = str(data["type"]).strip().lower()
                dtype = {"ноутбук":"laptop","смартфон":"phone"}.get(dtype, dtype)
                if dtype not in ("laptop", "phone"):
                    raise ValueError()
                data["type"] = dtype
                data["price"] = validate_price(data["price"])
                for key in FIELDS:
                    if key not in ("type","brand","model","has_ai") and data.get(key) is not None:
                        data[key] = float(data[key])
                        if not isfinite(data[key]) or data[key] < 0:
                            raise ValueError()
                data["has_ai"] = int(str(data.get("has_ai","")).lower() in ("1","true","да","yes"))
                records.append([data.get(key) for key in FIELDS])
            except (ValidationError, ValueError, TypeError):
                raise ValidationError(f"Некорректные данные в строке {number}.")
        with connect() as db:
            db.executemany(f"INSERT INTO devices({','.join(FIELDS)}) VALUES({','.join('?'*len(FIELDS))})", records)
        return len(records)
    finally:
        workbook.close()
