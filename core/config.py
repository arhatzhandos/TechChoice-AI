"""Читает файл .env в корне проекта (если есть) и кладёт значения в переменные окружения."""
import os
from pathlib import Path

def load_env(path=None):
    p = Path(path or Path(__file__).resolve().parent.parent / ".env")
    if not p.is_file(): return
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            if v.strip(): os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def save_gemini(key, model, path=None):
    """Update only Gemini settings, retaining unrelated .env entries."""
    import re
    key, model = key.strip(), model.strip().removeprefix('models/')
    if key and (not key.isascii() or any(ord(c) < 33 or ord(c) > 126 for c in key) or key[0] in '\"\'' or key[-1] in '\"\''):
        raise ValueError('Некорректный формат API-ключа')
    if model and not re.fullmatch(r'[A-Za-z0-9_.-]+', model):
        raise ValueError('Некорректное имя модели')
    p = Path(path or Path(__file__).resolve().parent.parent / '.env')
    values = {'GEMINI_API_KEY': key, 'GEMINI_MODEL': model}
    lines = p.read_text(encoding='utf-8').splitlines() if p.exists() else []
    lines = [line for line in lines if line.partition('=')[0].strip() not in values]
    lines.extend(f'{k}={v}' for k, v in values.items())
    tmp = p.with_name(p.name + '.tmp')
    tmp.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    if os.name != 'nt': tmp.chmod(0o600)
    tmp.replace(p)
    os.environ.update(values)

def save_mail(host, port, user, password, path=None):
    host, user = host.strip(), user.strip()
    port = int(port)
    if not host or not 1 <= port <= 65535 or any(c in host+user+password for c in "\r\n"):
        raise ValueError("Проверьте настройки почты.")
    p = Path(path or Path(__file__).resolve().parent.parent / ".env")
    values = {"SMTP_HOST":host,"SMTP_PORT":str(port),"SMTP_USER":user,"SMTP_PASSWORD":password}
    lines = p.read_text(encoding="utf-8").splitlines() if p.exists() else []
    lines = [line for line in lines if line.partition("=")[0].strip() not in values]
    tmp = p.with_name(p.name+".tmp")
    tmp.write_text("\n".join(lines + [f"{k}={v}" for k,v in values.items()])+"\n",encoding="utf-8")
    if os.name != "nt": tmp.chmod(0o600)
    tmp.replace(p)
    os.environ.update(values)
