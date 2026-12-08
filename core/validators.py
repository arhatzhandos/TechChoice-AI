import re
from .exceptions import ValidationError

_EMAIL = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")

def validate_email(email: str) -> str:
    email = (email or "").strip().lower()
    if not _EMAIL.match(email):
        raise ValidationError("Некорректный адрес электронной почты")
    return email

def validate_password(password: str) -> str:
    if not password or len(password) < 8:
        raise ValidationError("Пароль должен содержать не менее 8 символов")
    if not (any(c.isalpha() for c in password) and any(c.isdigit() for c in password)):
        raise ValidationError("Пароль должен содержать буквы и цифры")
    return password

def validate_name(name: str) -> str:
    name = (name or "").strip()
    if len(name) < 2:
        raise ValidationError("Введите имя (не менее 2 символов)")
    return name

def validate_price(value) -> float:
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise ValidationError("Цена должна быть числом")
    if v <= 0:
        raise ValidationError("Цена должна быть больше нуля")
    return v

def require_fields(**fields):
    empty = [k for k, v in fields.items() if v is None or str(v).strip() == ""]
    if empty:
        raise ValidationError("Заполните поля: " + ", ".join(empty))
