import hashlib, hmac, os, secrets, sqlite3
from datetime import datetime, timedelta
from functools import wraps
from .database import connect
from .exceptions import AuthError, ValidationError
from .validators import validate_email, validate_name, validate_password

ITERATIONS = 200_000
RESET_TTL_MIN = 10

class Session:
    def __init__(self): self.current_user = None
    @property
    def is_authenticated(self): return self.current_user is not None

session = Session()

def login_required(func):
    @wraps(func)
    def wrapper(*a, **kw):
        if not session.is_authenticated:
            raise AuthError("Требуется авторизация")
        return func(*a, **kw)
    return wrapper

def _hash(password, salt: bytes = None):
    salt = salt or os.urandom(16)
    h = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)
    return h.hex(), salt.hex()

def _check(password, hash_hex, salt_hex):
    h, _ = _hash(password, bytes.fromhex(salt_hex))
    return hmac.compare_digest(h, hash_hex)

def email_exists(email) -> bool:
    with connect() as c:
        return c.execute("SELECT 1 FROM users WHERE email=?", (email.strip().lower(),)).fetchone() is not None

def register(full_name, email, password, password_repeat) -> int:
    full_name, email = validate_name(full_name), validate_email(email)
    validate_password(password)
    if password != password_repeat:
        raise ValidationError("Пароли не совпадают")
    if email_exists(email):
        raise ValidationError("Эта почта уже зарегистрирована")
    h, s = _hash(password)
    try:
        with connect() as c:
            return c.execute("INSERT INTO users(full_name,email,password_hash,salt) VALUES(?,?,?,?)",
                             (full_name, email, h, s)).lastrowid
    except sqlite3.IntegrityError:
        raise ValidationError("Эта почта уже зарегистрирована")

def login(email, password) -> dict:
    email = validate_email(email)
    with connect() as c:
        row = c.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    if row is None:
        raise AuthError("Пользователь не найден")
    if not _check(password, row["password_hash"], row["salt"]):
        raise AuthError("Неверный пароль")
    session.current_user = {"id": row["id"], "full_name": row["full_name"], "email": row["email"]}
    return session.current_user

def logout():
    session.current_user = None

@login_required
def get_profile() -> dict:
    with connect() as c:
        r = c.execute("SELECT id,full_name,email,created_at FROM users WHERE id=?",
                      (session.current_user["id"],)).fetchone()
    return dict(r)

@login_required
def update_profile(full_name, email) -> dict:
    full_name, email = validate_name(full_name), validate_email(email)
    uid = session.current_user["id"]
    try:
        with connect() as c:
            c.execute("UPDATE users SET full_name=?, email=? WHERE id=?", (full_name, email, uid))
    except sqlite3.IntegrityError:
        raise ValidationError("Эта почта уже используется")
    session.current_user.update(full_name=full_name, email=email)
    return get_profile()

@login_required
def change_password(old_password, new_password):
    validate_password(new_password)
    uid = session.current_user["id"]
    with connect() as c:
        r = c.execute("SELECT password_hash,salt FROM users WHERE id=?", (uid,)).fetchone()
        if not _check(old_password, r["password_hash"], r["salt"]):
            raise AuthError("Старый пароль введён неверно")
        h, s = _hash(new_password)
        c.execute("UPDATE users SET password_hash=?, salt=? WHERE id=?", (h, s, uid))

def request_reset_code(email) -> str:
    """Создаёт 6-значный код (10 минут). Вызывающий код отправляет его через mailer."""
    email = validate_email(email)
    with connect() as c:
        u = c.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()
        if u is None:
            raise AuthError("Пользователь не найден")
        code = f"{secrets.randbelow(10**6):06d}"
        exp = (datetime.now() + timedelta(minutes=RESET_TTL_MIN)).isoformat()
        c.execute("UPDATE reset_codes SET used=1 WHERE user_id=?", (u["id"],))
        c.execute("INSERT INTO reset_codes(user_id,code_hash,expires_at) VALUES(?,?,?)",
                  (u["id"], hashlib.sha256(code.encode()).hexdigest(), exp))
    return code

def reset_password(email, code, new_password):
    email = validate_email(email); validate_password(new_password)
    with connect() as c:
        u = c.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()
        if u is None:
            raise AuthError("Пользователь не найден")
        r = c.execute("SELECT * FROM reset_codes WHERE user_id=? AND used=0 ORDER BY id DESC LIMIT 1",
                      (u["id"],)).fetchone()
        ok = (r is not None and datetime.now() <= datetime.fromisoformat(r["expires_at"])
              and hmac.compare_digest(r["code_hash"], hashlib.sha256(code.strip().encode()).hexdigest()))
        if not ok:
            raise AuthError("Неверный или просроченный код")
        h, s = _hash(new_password)
        c.execute("UPDATE users SET password_hash=?, salt=? WHERE id=?", (h, s, u["id"]))
        c.execute("UPDATE reset_codes SET used=1 WHERE id=?", (r["id"],))
