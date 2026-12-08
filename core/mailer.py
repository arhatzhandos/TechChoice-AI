import mimetypes, os, smtplib
from email.message import EmailMessage
from pathlib import Path
from .exceptions import MailError
from .validators import validate_email
from .exceptions import ValidationError

def send_email(to, subject, body, attachment=None):
    """Настройки через переменные окружения: SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD."""
    try:
        to = validate_email(to)
    except ValidationError as e:
        raise MailError(str(e))
    host, user, pwd = os.environ.get("SMTP_HOST", "smtp.gmail.com"), os.environ.get("SMTP_USER"), os.environ.get("SMTP_PASSWORD")
    port = int(os.environ.get("SMTP_PORT", "587"))
    if not user or not pwd:
        raise MailError("Почта не настроена. Откройте Настройки → Почта и укажите адрес и пароль приложения.")
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = user, to, subject
    msg.set_content(body)
    if attachment:
        p = Path(attachment)
        if not p.is_file(): raise MailError("Файл вложения не найден")
        ctype = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
        maintype, subtype = ctype.split("/", 1)
        msg.add_attachment(p.read_bytes(), maintype=maintype, subtype=subtype, filename=p.name)
    try:
        with smtplib.SMTP(host, port, timeout=15) as s:
            s.starttls(); s.login(user, pwd); s.send_message(msg)
    except smtplib.SMTPAuthenticationError:
        raise MailError("Ошибка авторизации почты (проверьте пароль приложения)")
    except (smtplib.SMTPException, OSError) as e:
        raise MailError("Не удалось отправить письмо. Проверьте соединение и настройки почты.")

def send_reset_code(to, code):
    send_email(to, "TechChoice AI: код восстановления пароля",
               f"Ваш код: {code}\nОн действует 10 минут.")

def test_connection(host,port,user,password):
    if not user or not password:
        raise MailError("Введите адрес отправителя и пароль приложения.")
    try:
        with smtplib.SMTP(host,int(port),timeout=15) as connection:
            connection.starttls()
            connection.login(user,password)
    except smtplib.SMTPAuthenticationError:
        raise MailError("Почта отклонила пароль. Проверьте адрес и пароль приложения.")
    except (smtplib.SMTPException,OSError,ValueError):
        raise MailError("Не удалось подключиться к почтовому серверу. Проверьте адрес, порт и интернет.")
