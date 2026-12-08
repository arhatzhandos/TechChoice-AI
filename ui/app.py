"""TechChoice AI — десктопный интерфейс (Tkinter). Вся логика находится в core/."""
import os, queue, sys, threading, tkinter as tk
from functools import wraps
from pathlib import Path
from tkinter import ttk, messagebox, filedialog

from core import auth, devices, compare, analytics, ai_engine, history, reports, mailer
from core.database import CRITERIA, init_db
from core.exceptions import TechChoiceError, ValidationError
from core.validators import require_fields, validate_price

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "reports_out"
C = dict(bg="#f3f5fa", card="#ffffff", accent="#3b5bdb", accent_d="#2f4ac0", dark="#1b2540",
         text="#1f2937", muted="#6b7280", err="#d64545", ok="#2b9348", line="#dde2ee")
CRIT_LABEL = {n: l for n, l, _ in CRITERIA}
CRIT_DIR = {n: d for n, _, d in CRITERIA}
TYPE_LABEL = {"laptop": "Ноутбук", "phone": "Смартфон"}
ACTION_LABEL = {"ai_query": "ИИ-запрос", "compare": "Сравнение", "search": "Поиск"}
FONT = "Segoe UI" if os.name == "nt" else "Helvetica Neue" if sys.platform == "darwin" else "DejaVu Sans"


# ---------- вспомогательные функции ----------
def money(v): return f"{v:,.0f}".replace(",", " ") + " ₸"
def dev_name(d): return f"{d['brand']} {d['model']}"
def score_text(score): return '—' if score is None else f'{score:.4f}'

def num(s, name="значение"):
    s = (s or "").strip().replace(" ", "").replace(",", ".")
    if not s: return None
    try: return float(s)
    except ValueError: raise ValidationError(f"Поле «{name}» должно быть числом")

def guarded(method):
    """Показывает понятное сообщение вместо падения программы."""
    @wraps(method)
    def wrapper(self, *a, **k):
        try: return method(self, *a, **k)
        except TechChoiceError as e: self.app.error(e)
        except Exception as e: self.app.error(f"Непредвиденная ошибка: {e}")
    return wrapper

def lbl(parent, text, size=10, bold=False, color=None, bg=None, **kw):
    return tk.Label(parent, text=text, font=(FONT, size, "bold" if bold else "normal"),
                    fg=color or C["text"], bg=bg or parent.cget("bg"), **kw)

def btn(parent, text, cmd, kind=""):
    return ttk.Button(parent, text=text, command=cmd, style=f"{kind}.TButton" if kind else "TButton")

def card(parent, **kw):
    return tk.Frame(parent, bg=C["card"], highlightthickness=1, highlightbackground=C["line"], **kw)

def link(parent, text, cmd):
    l = tk.Label(parent, text=text, fg=C["accent"], bg=parent.cget("bg"), cursor="hand2", font=(FONT, 10, "underline"))
    l.bind("<Button-1>", lambda e: cmd()); return l

def make_tree(parent, cols, height=12, selectmode="extended"):
    box = tk.Frame(parent, bg=C["card"])
    tree = ttk.Treeview(box, columns=[c[0] for c in cols], show="headings", height=height, selectmode=selectmode)
    for cid, title, width, anchor in cols:
        tree.heading(cid, text=title); tree.column(cid, width=width, anchor=anchor, stretch=True)
    sb = ttk.Scrollbar(box, orient="vertical", command=tree.yview); tree.configure(yscrollcommand=sb.set)
    tree.pack(side="left", fill="both", expand=True); sb.pack(side="right", fill="y")
    return box, tree


class BarChart(tk.Canvas):
    """Горизонтальная столбчатая диаграмма без внешних библиотек."""
    def __init__(self, parent, **kw):
        super().__init__(parent, bg=C["card"], highlightthickness=1, highlightbackground=C["line"], **kw)
        self.labels, self.values, self.title, self.fmt = [], [], "", "{:.2f}"
        self.bind("<Configure>", lambda e: self.redraw())

    def set_data(self, labels, values, title="", fmt="{:.2f}"):
        self.labels, self.values, self.title, self.fmt = list(labels), list(values), title, fmt
        self.redraw()

    def redraw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        self.create_text(14, 16, text=self.title, anchor="w", font=(FONT, 11, "bold"), fill=C["text"])
        if not self.values:
            self.create_text(w / 2, h / 2, text="Нет данных", fill=C["muted"]); return
        n, left, top = len(self.values), 200, 38
        rowh = min(34, max(18, (h - top - 10) / n)); vmax = max(self.values) or 1
        for i, (lab, v) in enumerate(zip(self.labels, self.values)):
            y = top + i * rowh
            self.create_text(left - 10, y + rowh / 2, text=lab if len(lab) < 28 else lab[:26] + "…",
                             anchor="e", font=(FONT, 9), fill=C["text"])
            bw = max(2, (w - left - 90) * v / vmax)
            self.create_rectangle(left, y + 4, left + bw, y + rowh - 4, fill=C["accent"] if i == 0 else "#91a7ff", width=0)
            self.create_text(left + bw + 8, y + rowh / 2, text=self.fmt.format(v), anchor="w", font=(FONT, 9), fill=C["muted"])


# ---------- главное окно ----------
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("TechChoice AI — подбор ноутбуков и смартфонов")
        self.geometry("1180x720"); self.minsize(1000, 640); self.configure(bg=C["bg"])
        init_db(); self._style()
        self._q = queue.Queue(); self.compare_ids = []; self.last_result = None
        self.session_generation = 0
        box = tk.Frame(self, bg=C["bg"]); box.pack(fill="both", expand=True)
        box.grid_rowconfigure(0, weight=1); box.grid_columnconfigure(0, weight=1)
        self.frames = {}
        for F in (LoginFrame, RegisterFrame, ResetFrame, MainFrame):
            f = F(box, self); f.grid(row=0, column=0, sticky="nsew"); self.frames[F.__name__] = f
        self.show("LoginFrame"); self.after(100, self._poll)

    def _style(self):
        s = ttk.Style(self); s.theme_use("clam"); s.configure(".", font=(FONT, 10))
        s.configure("TEntry", padding=6, fieldbackground="white")
        s.configure("TCombobox", padding=5, fieldbackground="white")
        s.configure("TButton", padding=(12, 7), background="#e6eaf6", foreground=C["text"], borderwidth=0)
        s.map("TButton", background=[("active", "#d5dcf2"), ("disabled", "#eef0f6")])
        s.configure("Accent.TButton", background=C["accent"], foreground="white")
        s.map("Accent.TButton", background=[("active", C["accent_d"]), ("disabled", "#9fb0ee")])
        s.configure("Danger.TButton", background="#fde8e8", foreground=C["err"])
        s.map("Danger.TButton", background=[("active", "#f9d2d2")])
        s.configure("Treeview", rowheight=28, background="white", fieldbackground="white", borderwidth=0)
        s.configure("Treeview.Heading", font=(FONT, 10, "bold"), background="#e6eaf6", padding=6)
        s.map("Treeview", background=[("selected", C["accent"])], foreground=[("selected", "white")])
        s.configure("TNotebook", background=C["bg"], borderwidth=0); s.configure("TNotebook.Tab", padding=(14, 6))
        s.configure("Horizontal.TScale", background=C["card"])

    def show(self, name):
        f = self.frames[name]; f.tkraise()
        if hasattr(f, "on_show"): f.on_show()

    def notify(self, msg): messagebox.showinfo("Готово", msg, parent=self)
    def warn(self, msg): messagebox.showwarning("Внимание", msg, parent=self)
    def error(self, e):
        if isinstance(e, ValidationError): messagebox.showwarning("Проверьте данные", str(e), parent=self)
        else: messagebox.showerror("Ошибка", str(e), parent=self)

    def run_bg(self, work, done):
        """Выполняет долгую операцию (ИИ, почта) в потоке, чтобы окно не зависало."""
        def target():
            try: res = (work(), None)
            except Exception as e: res = (None, e)
            self._q.put((done, res))
        threading.Thread(target=target, daemon=True).start()

    def _poll(self):
        try:
            while True:
                done, (res, err) = self._q.get_nowait()
                try: done(res, err)
                except Exception as e: self.error(e)
        except queue.Empty:
            pass
        self.after(100, self._poll)


# ---------- вход, регистрация, восстановление ----------
class AuthFrame(tk.Frame):
    def __init__(self, parent, app, title, subtitle):
        super().__init__(parent, bg=C["bg"]); self.app = app
        self.card = tk.Frame(self, bg=C["card"], padx=38, pady=30, highlightthickness=1, highlightbackground=C["line"])
        self.card.place(relx=.5, rely=.5, anchor="center")
        lbl(self.card, "TechChoice AI", 11, True, C["accent"]).pack(anchor="w")
        lbl(self.card, title, 20, True).pack(anchor="w", pady=(4, 0))
        lbl(self.card, subtitle, 10, color=C["muted"]).pack(anchor="w", pady=(0, 6))

    def field(self, label, show=None):
        lbl(self.card, label, 9, color=C["muted"]).pack(anchor="w", pady=(10, 2))
        e = ttk.Entry(self.card, width=40, show=show or ""); e.pack(fill="x"); return e

    def make_msg(self):
        self.msg = tk.Label(self.card, text="", fg=C["err"], bg=C["card"], wraplength=330, justify="left", font=(FONT, 9))
        self.msg.pack(anchor="w", pady=(8, 2))

    def set_msg(self, text, ok=False): self.msg.config(text=text, fg=C["ok"] if ok else C["err"])


class LoginFrame(AuthFrame):
    def __init__(self, parent, app):
        super().__init__(parent, app, "Вход в приложение", "Войдите, чтобы подобрать устройство")
        self.email = self.field("Электронная почта"); self.pw = self.field("Пароль", "•")
        self.make_msg()
        ttk.Button(self.card, text="Войти", style="Accent.TButton", command=self.submit).pack(fill="x", pady=(4, 10))
        row = tk.Frame(self.card, bg=C["card"]); row.pack(fill="x")
        link(row, "Создать аккаунт", lambda: app.show("RegisterFrame")).pack(side="left")
        link(row, "Забыли пароль?", lambda: app.show("ResetFrame")).pack(side="right")
        self.email.bind("<Return>", lambda e: self.pw.focus()); self.pw.bind("<Return>", lambda e: self.submit())

    def on_show(self): self.pw.delete(0, "end"); self.set_msg(""); self.email.focus()

    def submit(self):
        email, pw = self.email.get().strip(), self.pw.get()
        if not email or not pw: self.set_msg("Заполните все поля"); return
        try: auth.login(email, pw)
        except TechChoiceError as e: self.set_msg(str(e)); return
        self.app.show("MainFrame")


class RegisterFrame(AuthFrame):
    def __init__(self, parent, app):
        super().__init__(parent, app, "Регистрация", "Создайте аккаунт за минуту")
        self.name = self.field("Аты-жөні / Имя и фамилия"); self.email = self.field("Электронная почта")
        self.pw = self.field("Пароль (от 8 символов, буквы и цифры)", "•"); self.pw2 = self.field("Повторите пароль", "•")
        self.show_pw = tk.BooleanVar()
        tk.Checkbutton(self.card, text="Показать пароль", variable=self.show_pw, bg=C["card"], activebackground=C["card"],
                       command=self.toggle).pack(anchor="w", pady=(6, 0))
        self.make_msg()
        ttk.Button(self.card, text="Зарегистрироваться", style="Accent.TButton", command=self.submit).pack(fill="x", pady=(4, 10))
        link(self.card, "← Уже есть аккаунт? Войти", lambda: app.show("LoginFrame")).pack(anchor="w")

    def toggle(self):
        for e in (self.pw, self.pw2): e.config(show="" if self.show_pw.get() else "•")

    def on_show(self):
        for e in (self.name, self.email, self.pw, self.pw2): e.delete(0, "end")
        self.set_msg("")

    def submit(self):
        vals = [self.name.get(), self.email.get(), self.pw.get(), self.pw2.get()]
        if not all(v.strip() for v in vals): self.set_msg("Заполните все поля"); return
        try: auth.register(*vals)
        except TechChoiceError as e: self.set_msg(str(e)); return
        email = self.email.get().strip()
        self.app.notify("Регистрация прошла успешно. Теперь войдите в аккаунт.")
        for entry in (self.name, self.email, self.pw, self.pw2):
            entry.delete(0, "end")
        self.app.show("LoginFrame")
        login_email = self.app.frames["LoginFrame"].email
        login_email.delete(0, "end")
        login_email.insert(0, email)


class ResetFrame(AuthFrame):
    def __init__(self, parent, app):
        super().__init__(parent, app, "Восстановление пароля", "Код придёт на вашу почту")
        self.email = self.field("Электронная почта")
        ttk.Button(self.card, text="Отправить код", command=self.send_code).pack(fill="x", pady=(8, 0))
        self.code = self.field("Код подтверждения (6 цифр)")
        self.pw = self.field("Новый пароль", "•"); self.pw2 = self.field("Повторите новый пароль", "•")
        self.make_msg()
        ttk.Button(self.card, text="Сменить пароль", style="Accent.TButton", command=self.confirm).pack(fill="x", pady=(4, 10))
        link(self.card, "← Назад ко входу", lambda: app.show("LoginFrame")).pack(anchor="w")

    def on_show(self):
        for e in (self.email, self.code, self.pw, self.pw2): e.delete(0, "end")
        self.set_msg("")

    def send_code(self):
        email = self.email.get().strip()
        if not email: self.set_msg("Введите адрес почты"); return
        try: code = auth.request_reset_code(email)
        except TechChoiceError as e: self.set_msg(str(e)); return
        self.set_msg("Отправляем код…", ok=True)

        def done(_, err):
            if err is None: self.set_msg("Код отправлен на почту. Он действует 10 минут.", ok=True)
            elif os.environ.get("TECHCHOICE_DEMO") == "1":
                self.set_msg(f"Демо-режим (почта не настроена). Ваш код: {code}", ok=True)
            else: self.set_msg(str(err))
        self.app.run_bg(lambda: mailer.send_reset_code(email, code), done)

    def confirm(self):
        email, code, pw, pw2 = self.email.get().strip(), self.code.get().strip(), self.pw.get(), self.pw2.get()
        if not (email and code and pw and pw2): self.set_msg("Заполните все поля"); return
        if pw != pw2: self.set_msg("Пароли не совпадают"); return
        try: auth.reset_password(email, code, pw)
        except TechChoiceError as e: self.set_msg(str(e)); return
        self.app.notify("Пароль изменён. Войдите с новым паролем.")
        self.app.show("LoginFrame")


# ---------- рабочая область ----------
class MainFrame(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"]); self.app = app
        self.grid_rowconfigure(0, weight=1); self.grid_columnconfigure(1, weight=1)
        self.side = tk.Frame(self, bg=C["dark"], width=220); self.side.grid(row=0, column=0, sticky="ns")
        self.side.grid_propagate(False)
        lbl(self.side, "TechChoice AI", 15, True, "white").pack(anchor="w", padx=18, pady=(20, 18))
        right = tk.Frame(self, bg=C["bg"]); right.grid(row=0, column=1, sticky="nsew")
        right.grid_rowconfigure(1, weight=1); right.grid_columnconfigure(0, weight=1)
        head = tk.Frame(right, bg=C["card"], highlightthickness=1, highlightbackground=C["line"]); head.grid(row=0, column=0, sticky="ew")
        tk.Button(head, text="☰", relief="flat", bg=C["card"], font=(FONT, 13), cursor="hand2",
                  command=self.toggle_side).pack(side="left", padx=10, pady=8)
        self.title_lbl = lbl(head, "", 14, True); self.title_lbl.pack(side="left")
        self.user_lbl = lbl(head, "", 10, color=C["muted"]); self.user_lbl.pack(side="right", padx=16)
        self.body = tk.Frame(right, bg=C["bg"]); self.body.grid(row=1, column=0, sticky="nsew", padx=18, pady=16)
        defs = [("devices", "Каталог устройств", DevicesPage), ("compare", "Сравнение", ComparePage),
                ("ai", "ИИ-консультант", AIPage), ("stats", "Статистика", StatsPage),
                ("history", "История действий", HistoryPage), ("reports", "Отчёты и почта", ReportsPage),
                ("profile", "Мой профиль", ProfilePage), ("ai_settings", "Настройки ИИ", AISettingsPage)]
        self.pages, self.titles, self.nav, self.current = {}, {}, {}, None
        for key, title, cls in defs:
            self.pages[key] = cls(self.body, app); self.titles[key] = title
            b = tk.Button(self.side, text="  " + title, anchor="w", relief="flat", bg=C["dark"], fg="#c9d1ee",
                          activebackground="#2a3760", activeforeground="white", font=(FONT, 11), cursor="hand2",
                          padx=10, pady=9, command=lambda k=key: self.show_page(k))
            b.pack(fill="x", padx=10, pady=2); self.nav[key] = b
        tk.Button(self.side, text="  Выйти из аккаунта", anchor="w", relief="flat", bg=C["dark"], fg="#ff9b9b",
                  activebackground="#2a3760", activeforeground="#ffb3b3", font=(FONT, 11), cursor="hand2",
                  padx=10, pady=9, command=self.logout).pack(side="bottom", fill="x", padx=10, pady=14)

    def on_show(self):
        if not auth.session.is_authenticated: self.app.show("LoginFrame"); return
        u = auth.session.current_user; self.user_lbl.config(text=f"{u['full_name']} · {u['email']}")
        self.show_page(self.current or "devices")

    def toggle_side(self):
        if self.side.winfo_ismapped(): self.side.grid_remove()
        else: self.side.grid()

    def show_page(self, key):
        if not auth.session.is_authenticated: self.app.show("LoginFrame"); return
        if self.current: self.pages[self.current].pack_forget()
        self.current = key; page = self.pages[key]; page.pack(fill="both", expand=True)
        self.title_lbl.config(text=self.titles[key])
        for k, b in self.nav.items(): b.config(bg="#2a3760" if k == key else C["dark"], fg="white" if k == key else "#c9d1ee")
        if hasattr(page, "on_show"): page.on_show()

    def logout(self):
        if messagebox.askyesno("Выход", "Выйти из аккаунта?", parent=self.app):
            self.app.session_generation += 1
            self.app.compare_ids = []
            self.app.last_result = None
            self.pages["ai"].reset_chat()
            self.pages["compare"].reset_session()
            self.pages["reports"].reset_session()
            self.pages["devices"].reset()
            self.user_lbl.config(text="")
            history_page = self.pages["history"]
            history_page.q.delete(0, "end")
            history_page.action.set("Все")
            history_page.tree.delete(*history_page.tree.get_children())
            history_page.rows = {}
            profile = self.pages["profile"]
            for entry in (profile.name, profile.email, profile.old, profile.new, profile.new2):
                entry.config(state="normal")
                entry.delete(0, "end")
            profile.created.config(text="")
            for window in self.app.winfo_children():
                if isinstance(window, tk.Toplevel):
                    window.destroy()
            auth.logout()
            self.current = None
            self.app.show("LoginFrame")


class Page(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"]); self.app = app
    @property
    def uid(self): return auth.session.current_user["id"]


# ---------- каталог устройств ----------
SORTS = {"Цена": "price", "Производительность": "cpu_score", "ОЗУ": "ram", "Рейтинг": "rating", "Бренд": "brand", "Вес": "weight"}
TYPES = {"Все": None, "Ноутбуки": "laptop", "Смартфоны": "phone"}

class DevicesPage(Page):
    def __init__(self, parent, app):
        super().__init__(parent, app)
        bar = card(self, padx=12, pady=10); bar.pack(fill="x")
        self.q = ttk.Entry(bar, width=22); self.type_var = tk.StringVar(value="Все")
        self.pmin, self.pmax, self.brand = ttk.Entry(bar, width=10), ttk.Entry(bar, width=10), ttk.Entry(bar, width=12)
        self.sort_var = tk.StringVar(value="Цена"); self.desc = tk.BooleanVar()
        items = [("Поиск (бренд/модель)", self.q), ("Тип", ttk.Combobox(bar, textvariable=self.type_var, values=list(TYPES), width=11, state="readonly")),
                 ("Цена от", self.pmin), ("Цена до", self.pmax), ("Бренд", self.brand),
                 ("Сортировка", ttk.Combobox(bar, textvariable=self.sort_var, values=list(SORTS), width=18, state="readonly"))]
        for i, (t, w) in enumerate(items):
            lbl(bar, t, 9, color=C["muted"]).grid(row=0, column=i, sticky="w", padx=4); w.grid(row=1, column=i, padx=4, sticky="w")
        tk.Checkbutton(bar, text="По убыванию", variable=self.desc, bg=C["card"], activebackground=C["card"]).grid(row=1, column=6, padx=4)
        btn(bar, "Найти", lambda: self.search(True), "Accent").grid(row=1, column=7, padx=(10, 4))
        btn(bar, "Сбросить", self.reset).grid(row=1, column=8, padx=4)
        self.q.bind("<Return>", lambda e: self.search(True))
        cols = [("type", "Тип", 90, "w"), ("brand", "Бренд", 100, "w"), ("model", "Модель", 190, "w"), ("price", "Цена", 110, "e"),
                ("cpu", "Баллы", 80, "e"), ("ram", "ОЗУ, ГБ", 70, "e"), ("storage", "Память, ГБ", 90, "e"),
                ("battery", "Батарея", 80, "e"), ("rating", "Рейтинг", 70, "e")]
        box, self.tree = make_tree(self, cols, 14); box.pack(fill="both", expand=True, pady=10)
        self.tree.bind("<Double-1>", lambda e: self.edit())
        row = tk.Frame(self, bg=C["bg"]); row.pack(fill="x")
        btn(row, "＋ Добавить", self.add, "Accent").pack(side="left"); btn(row, "Изменить", self.edit).pack(side="left", padx=6)
        btn(row, "Удалить", self.delete, "Danger").pack(side="left")
        btn(row, "Добавить в сравнение →", self.to_compare).pack(side="right")
        self.count = lbl(row, "", 10, color=C["muted"]); self.count.pack(side="right", padx=14)

    def on_show(self): self.search()
    def reset(self):
        for e in (self.q, self.pmin, self.pmax, self.brand): e.delete(0, "end")
        self.type_var.set("Все"); self.sort_var.set("Цена"); self.desc.set(False); self.search()

    @guarded
    def search(self, log=False):
        b = self.brand.get().strip()
        rows = devices.search_devices(text=self.q.get().strip() or None, type=TYPES[self.type_var.get()],
                                      price_min=num(self.pmin.get(), "Цена от"), price_max=num(self.pmax.get(), "Цена до"),
                                      brand=f"%{b}%" if b else None, sort_by=SORTS[self.sort_var.get()], desc=self.desc.get())
        self.tree.delete(*self.tree.get_children())
        for d in rows:
            self.tree.insert("", "end", iid=str(d["id"]), values=(TYPE_LABEL[d["type"]], d["brand"], d["model"], money(d["price"]),
                             f"{d['cpu_score']:.0f}" if d["cpu_score"] else "—", f"{d['ram']:g}" if d["ram"] else "—",
                             f"{d['storage']:g}" if d["storage"] else "—", f"{d['battery']:g}" if d["battery"] else "—",
                             d["rating"] if d["rating"] else "—"))
        self.count.config(text=f"Найдено: {len(rows)}")
        if log and auth.session.is_authenticated:
            desc = ", ".join(x for x in (self.q.get().strip(), self.type_var.get(), self.pmax.get().strip() and "до " + self.pmax.get().strip()) if x)
            history.add_entry(self.uid, "search", desc or "все устройства", f"Найдено: {len(rows)}")

    def _selected(self): return [int(i) for i in self.tree.selection()]
    def catalog_changed(self):
        self.search()
        self.app.frames["MainFrame"].pages["compare"].refresh_list()

    def add(self): DeviceDialog(self.app, None, self.catalog_changed)

    @guarded
    def edit(self):
        sel = self._selected()
        if len(sel) != 1: self.app.warn("Выберите одно устройство в таблице"); return
        DeviceDialog(self.app, devices.get_devices(sel)[0], self.catalog_changed)

    @guarded
    def delete(self):
        sel = self._selected()
        if not sel: self.app.warn("Выберите устройства для удаления"); return
        if messagebox.askyesno("Удаление", f"Удалить выбранные устройства ({len(sel)})?", parent=self.app):
            for i in sel:
                devices.delete_device(i)
                if i in self.app.compare_ids: self.app.compare_ids.remove(i)
            self.catalog_changed(); self.app.notify("Устройства удалены")

    def to_compare(self):
        sel = self._selected()
        if not sel: self.app.warn("Выберите устройства в таблице"); return
        combined = list(dict.fromkeys([*self.app.compare_ids, *sel]))
        if len({d["type"] for d in devices.get_devices(combined)}) > 1:
            self.app.warn("Для сравнения выбирайте устройства одного типа. Очистите прежний список или выберите тот же тип.")
            return
        self.app.compare_ids = combined
        self.app.frames["MainFrame"].pages["compare"].refresh_list()
        self.app.notify(f"В сравнении устройств: {len(self.app.compare_ids)}")


class DeviceDialog(tk.Toplevel):
    FIELDS = [("brand", "Бренд"), ("model", "Модель"), ("price", "Цена, ₸"), ("cpu_score", "Производительность (балл)"),
              ("ram", "ОЗУ, ГБ"), ("storage", "Накопитель, ГБ"), ("display", "Диагональ, дюймы"),
              ("battery", "Батарея (Вт·ч / мА·ч)"), ("camera", "Камера, Мп (смартфон)"), ("weight", "Вес, кг"), ("rating", "Рейтинг (0–5)")]

    def __init__(self, app, device, on_saved):
        super().__init__(app); self.app, self.device, self.on_saved = app, device, on_saved
        self.title("Изменить устройство" if device else "Добавить устройство"); self.configure(bg=C["card"], padx=24, pady=18)
        self.transient(app); self.resizable(False, False)
        lbl(self, self.title(), 14, True).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 10))
        lbl(self, "Тип", 9, color=C["muted"]).grid(row=1, column=0, sticky="w")
        self.type_var = tk.StringVar(value=TYPE_LABEL[device["type"]] if device else "Ноутбук")
        ttk.Combobox(self, textvariable=self.type_var, values=list(TYPE_LABEL.values()), state="readonly", width=28).grid(row=1, column=1, pady=3, padx=(12, 0))
        self.entries = {}
        for i, (k, t) in enumerate(self.FIELDS, start=2):
            lbl(self, t, 9, color=C["muted"]).grid(row=i, column=0, sticky="w")
            e = ttk.Entry(self, width=31); e.grid(row=i, column=1, pady=3, padx=(12, 0))
            if device and device.get(k) is not None: e.insert(0, device[k])
            self.entries[k] = e
        self.ai = tk.BooleanVar(value=bool(device and device["has_ai"]))
        tk.Checkbutton(self, text="Есть ИИ-функции / NPU", variable=self.ai, bg=C["card"], activebackground=C["card"]).grid(row=len(self.FIELDS) + 2, column=1, sticky="w", padx=8)
        row = tk.Frame(self, bg=C["card"]); row.grid(row=len(self.FIELDS) + 3, column=0, columnspan=2, pady=(12, 0), sticky="e")
        btn(row, "Отмена", self.destroy).pack(side="left", padx=6); btn(row, "Сохранить", self.save, "Accent").pack(side="left")
        self.grab_set()

    def save(self):
        try:
            data = {"type": "laptop" if self.type_var.get() == "Ноутбук" else "phone", "has_ai": int(self.ai.get())}
            for k, t in self.FIELDS:
                v = self.entries[k].get().strip()
                data[k] = (v or None) if k in ("brand", "model") else num(v, t)
            require_fields(brand=data["brand"], model=data["model"], price=data["price"])
            data["price"] = validate_price(data["price"])
            if self.device: devices.update_device(self.device["id"], **data)
            else: devices.add_device(**data)
        except TechChoiceError as e:
            self.app.error(e); return
        self.on_saved(); self.destroy(); self.app.notify("Устройство сохранено")


# ---------- сравнение ----------
DEFAULT_W = {"price": 3, "cpu_score": 3, "ram": 2, "storage": 1, "display": 1, "battery": 2, "camera": 2, "weight": 1, "rating": 2}

class ComparePage(Page):
    def __init__(self, parent, app):
        super().__init__(parent, app); self.ranking = self.weights = self.method = None
        self.result_ids = []
        self.grid_columnconfigure(1, weight=1); self.grid_rowconfigure(0, weight=1)
        left = card(self, padx=14, pady=12); left.grid(row=0, column=0, sticky="ns", padx=(0, 12))
        lbl(left, "Выбранные устройства", 11, True).pack(anchor="w")
        self.lb = tk.Listbox(left, height=6, width=34, relief="flat", highlightthickness=1, highlightbackground=C["line"], selectmode="extended")
        self.lb.pack(fill="x", pady=6)
        r = tk.Frame(left, bg=C["card"]); r.pack(fill="x")
        btn(r, "Убрать", self.remove).pack(side="left"); btn(r, "Очистить", self.clear).pack(side="left", padx=6)
        lbl(left, "Метод принятия решений", 11, True).pack(anchor="w", pady=(12, 2))
        self.method_var = tk.StringVar(value="TOPSIS")
        ttk.Combobox(left, textvariable=self.method_var, values=["TOPSIS", "Взвешенная сумма (WSM)"], state="readonly", width=30).pack(anchor="w")
        lbl(left, "Важность критериев (0–10)", 11, True).pack(anchor="w", pady=(12, 2))
        self.vars, self.vlabels = {}, {}
        for name, label, _ in CRITERIA:
            row = tk.Frame(left, bg=C["card"]); row.pack(fill="x", pady=1)
            lbl(row, label, 9, bg=C["card"], width=19, anchor="w").pack(side="left")
            v = tk.DoubleVar(value=DEFAULT_W[name]); self.vars[name] = v
            vl = lbl(row, str(DEFAULT_W[name]), 9, True, bg=C["card"], width=3); vl.pack(side="right"); self.vlabels[name] = vl
            ttk.Scale(row, from_=0, to=10, variable=v, length=110, command=lambda _x, n=name: self.vlabels[n].config(text=str(round(self.vars[n].get())))).pack(side="right")
        btn(left, "Сравнить", self.run, "Accent").pack(fill="x", pady=(12, 4))
        self.save_btn = btn(left, "Сохранить сравнение", self.save); self.save_btn.pack(fill="x")
        self.save_btn.config(state="disabled")
        right = tk.Frame(self, bg=C["bg"]); right.grid(row=0, column=1, sticky="nsew")
        self.best = lbl(right, "Добавьте 2 и более устройства одного типа и нажмите «Сравнить»", 13, True, C["accent"], wraplength=700, justify="left")
        self.best.pack(anchor="w"); self.note = lbl(right, "", 9, color=C["muted"]); self.note.pack(anchor="w", pady=(2, 8))
        nb = ttk.Notebook(right); nb.pack(fill="both", expand=True)
        t1, t2, t3, t4 = (tk.Frame(nb, bg=C["bg"], pady=8) for _ in range(4))
        nb.add(t1, text="Рейтинг"); nb.add(t2, text="Критерии"); nb.add(t3, text="График"); nb.add(t4, text="Объяснение")
        self.explanation = tk.Text(t4, wrap="word", font=(FONT, 10), padx=10, pady=8, state="disabled")
        scroll = ttk.Scrollbar(t4, command=self.explanation.yview)
        self.explanation.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y"); self.explanation.pack(fill="both", expand=True)
        b1, self.rank_tree = make_tree(t1, [("rank", "Место", 60, "center"), ("name", "Устройство", 260, "w"), ("price", "Цена", 120, "e"), ("score", "Оценка", 90, "e")], 10, "browse")
        b1.pack(fill="both", expand=True)
        b2, self.crit_tree = make_tree(t2, [("c", "Критерий", 220, "w"), ("goal", "Цель", 150, "w"), ("w", "Вес", 80, "e"), ("best", "Лучшее значение", 140, "e")], 10, "browse")
        b2.pack(fill="both", expand=True)
        self.chart = BarChart(t3, height=300); self.chart.pack(fill="both", expand=True)
        self.stats = lbl(right, "", 9, color=C["muted"]); self.stats.pack(anchor="w", pady=(6, 0))
        self.method_var.trace_add("write", lambda *_: self.invalidate())
        for var in self.vars.values():
            var.trace_add("write", lambda *_: self.invalidate())

    def set_explanation(self, text):
        self.explanation.config(state="normal")
        self.explanation.delete("1.0", "end")
        self.explanation.insert("1.0", text)
        self.explanation.config(state="disabled")

    def invalidate(self):
        if self.ranking is None:
            return
        if self.app.last_result and self.app.last_result["ranking"] is self.ranking:
            self.app.last_result = None
        self.ranking = self.weights = self.method = None
        self.result_ids = []
        self.best.config(text="Настройки изменились. Выполните сравнение заново.")
        self.note.config(text="")
        self.stats.config(text="")
        for tree in (self.rank_tree, self.crit_tree):
            tree.delete(*tree.get_children())
        self.chart.set_data([], [])
        self.set_explanation("")
        self.save_btn.config(state="disabled")

    def reset_session(self):
        self.invalidate()
        self.refresh_list()
        self.method_var.set("TOPSIS")
        for key, value in DEFAULT_W.items():
            self.vars[key].set(value)
            self.vlabels[key].config(text=str(value))
        self.best.config(text="Добавьте 2 и более устройства одного типа и нажмите «Сравнить»")

    def on_show(self): self.refresh_list()
    def refresh_list(self):
        self.lb.delete(0, "end")
        selected = devices.get_devices(self.app.compare_ids)
        for d in selected:
            self.lb.insert("end", f"{TYPE_LABEL[d['type']]}: {dev_name(d)}")
        self.app.compare_ids = [d["id"] for d in selected]
        if self.ranking and (self.app.compare_ids != self.result_ids or
                             {d["id"]: d for d in selected} != {r["device"]["id"]: r["device"] for r in self.ranking}):
            self.invalidate()

    def remove(self):
        for i in sorted(self.lb.curselection(), reverse=True): del self.app.compare_ids[i]
        self.refresh_list()
    def clear(self): self.app.compare_ids = []; self.refresh_list()

    @guarded
    def run(self):
        self.refresh_list()
        self.invalidate()
        ids = self.app.compare_ids
        if len(ids) < 2: self.app.warn("Добавьте в сравнение минимум 2 устройства (раздел «Каталог устройств»)"); return
        weights = {k: round(v.get()) for k, v in self.vars.items()}
        method = "topsis" if self.method_var.get() == "TOPSIS" else "wsm"
        res = compare.compare_methods(ids, weights); ranking = res[method]
        self.ranking, self.weights, self.method = ranking, weights, method
        self.result_ids = list(ids)
        self.save_btn.config(state="normal")
        best = ranking[0]["device"]
        prefix = "Один из лидеров" if ranking[0]["score"] == ranking[1]["score"] else "Лучший вариант"
        self.best.config(text=f"{prefix}: {dev_name(best)} — {money(best['price'])}")
        other = "wsm" if method == "topsis" else "topsis"
        if any(res[m][0]["score"] == res[m][1]["score"] for m in ("wsm", "topsis")):
            self.note.config(text="У одного из методов есть несколько вариантов с равной итоговой оценкой.")
        else:
            self.note.config(text=("Оба метода выбрали один и тот же вариант." if res["same_winner"] else
                                   f"Методы расходятся: {other.upper()} предпочёл {dev_name(res[other][0]['device'])}."))
        self.rank_tree.delete(*self.rank_tree.get_children())
        for r in ranking: self.rank_tree.insert("", "end", values=(r["rank"], dev_name(r["device"]), money(r["device"]["price"]), r["score"]))
        devs = [r["device"] for r in ranking]
        applied = compare.effective_weights(devs, weights)
        used = list(applied)
        self.crit_tree.delete(*self.crit_tree.get_children())
        for k in used:
            vals = [d[k] for d in devs]; bestv = min(vals) if CRIT_DIR[k] == "min" else max(vals)
            self.crit_tree.insert("", "end", values=(CRIT_LABEL[k], "меньше — лучше" if CRIT_DIR[k] == "min" else "больше — лучше",
                                                       f"{applied[k]:.1%}", f"{bestv:g}"))
        self.chart.set_data([dev_name(d) for d in devs], [r["score"] for r in ranking], f"Оценка ({method.upper()})", "{:.3f}")
        s = analytics.summary(ranking)
        self.stats.config(text=f"Устройств: {s['count']}  ·  средняя цена: {money(s['avg_price'])}  ·  от {money(s['min_price'])} до {money(s['max_price'])}")
        text = compare.explain_ranking(ranking, applied, method)
        skipped = [CRIT_LABEL[k] for k, value in weights.items() if value > 0 and k not in applied]
        if skipped:
            text += "\nКритерии без полных данных: " + ", ".join(skipped) + "."
        text += "\n" + ai_engine.LIMITS
        self.set_explanation(text)
        self.app.last_result = {"title": f"Сравнение ({method.upper()})", "ranking": ranking,
                                "explanation": text, "method": method, "weights": applied,
                                "candidate_count": len(ranking)}

    @guarded
    def save(self):
        self.refresh_list()
        if not self.ranking: self.app.warn("Сначала выполните сравнение"); return
        compare.save_comparison(self.uid, self.ranking, self.weights, self.method); self.app.notify("Сравнение сохранено в историю")


# ---------- ИИ-консультант ----------
EXAMPLES = [("Ноутбук для кода", "Нужен ноутбук для программирования до 500 000 ₸, лёгкий"),
            ("Смартфон с камерой", "Смартфон с хорошей камерой до 400 000 ₸"),
            ("Ноутбук для учёбы", "Недорогой ноутбук для учёбы до 350 000")]

class AIPage(Page):
    def __init__(self, parent, app):
        super().__init__(parent, app)
        top = card(self, padx=16, pady=12); top.pack(fill="x")
        lbl(top, "Задайте любой вопрос или попросите подобрать технику", 11, True).pack(anchor="w")
        self.text = tk.Text(top, height=2, font=(FONT, 11), relief="flat", highlightthickness=1, highlightbackground=C["line"], wrap="word")
        self.text.pack(fill="x", pady=8)
        row = tk.Frame(top, bg=C["card"]); row.pack(fill="x")
        self.go = btn(row, "Отправить", self.ask, "Accent"); self.go.pack(side="left")
        for name, ex in reversed(EXAMPLES): btn(row, name, lambda e=ex: self.use(e)).pack(side="right", padx=3)
        self.status = lbl(top, "", 9, color=C["muted"], bg=C["card"], wraplength=700, justify="left")
        self.status.pack(anchor="w", pady=(4, 0))
        self.parsed = lbl(self, "", 9, color=C["muted"], wraplength=860, justify="left", anchor="w"); self.parsed.pack(anchor="w", pady=(10, 4))
        self.bind("<Configure>", lambda event: self.parsed.config(wraplength=max(300, event.width - 12)))
        self.results_split = ttk.Panedwindow(self, orient="vertical")
        self.results_split.pack(fill="both", expand=True)
        box, self.tree = make_tree(self.results_split, [("rank", "Место", 60, "center"), ("name", "Устройство", 280, "w"), ("price", "Цена", 120, "e"),
                                          ("score", "Оценка", 80, "e"), ("ai", "ИИ-функции", 90, "center")], 5, "browse")
        self.results_split.add(box, weight=1)
        self.answer_tabs = ttk.Notebook(self.results_split)
        self.results_split.add(self.answer_tabs, weight=2)
        self.chat_tab = tk.Frame(self.answer_tabs, bg=C["bg"])
        self.reason_tab = tk.Frame(self.answer_tabs, bg=C["bg"])
        self.answer_tabs.add(self.chat_tab, text="Диалог с ИИ")
        self.answer_tabs.add(self.reason_tab, text="Объяснение рейтинга")
        self.expl = self.make_text(self.chat_tab)
        self.reason = self.make_text(self.reason_tab)
        row2 = tk.Frame(self, bg=C["bg"]); row2.pack(side="bottom", fill="x", pady=(8, 0), before=self.results_split)
        btn(row2, "Добавить в сравнение", self.to_compare).pack(side="left")
        btn(row2, "Отчёт и отправка →", self.open_report).pack(side="left", padx=8)
        self.result = None
        self.conversation = []; self.generation = 0
        btn(row2, "Новый чат", self.reset_chat).pack(side="right", padx=5)
        btn(row2, "Настройки ИИ", lambda: self.app.frames["MainFrame"].show_page("ai_settings")).pack(side="right")

    def make_text(self, parent):
        text = tk.Text(parent, height=3, font=(FONT, 10), wrap="word", relief="flat",
                       state="disabled", padx=10, pady=8)
        scroll = ttk.Scrollbar(parent, command=text.yview)
        text.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        text.pack(fill="both", expand=True)
        return text

    def set_reason(self, message):
        self.reason.config(state="normal")
        self.reason.delete("1.0", "end")
        self.reason.insert("1.0", message)
        self.reason.config(state="disabled")

    def use(self, ex): self.text.delete("1.0", "end"); self.text.insert("1.0", ex)
    def set_expl(self, s):
        self.expl.config(state="normal"); self.expl.delete("1.0", "end"); self.expl.insert("1.0", s); self.expl.config(state="disabled")

    def reset_chat(self):
        self.generation += 1; self.conversation = []; self.result = None
        self.tree.delete(*self.tree.get_children()); self.set_expl("")
        self.set_reason("")
        self.answer_tabs.select(self.chat_tab)
        if self.app.last_result and self.app.last_result["title"] == "ИИ-подбор":
            self.app.last_result = None
        self.parsed.config(text=""); self.status.config(text=""); self.go.config(state="normal")
        self.text.delete("1.0", "end")

    def ask(self):
        q = self.text.get("1.0", "end").strip()
        if not q: self.app.warn("Введите запрос, например: «ноутбук для учёбы до 400 000»"); return
        self.go.config(state="disabled"); self.status.config(text="Анализирую запрос…"); uid = self.uid
        generation = self.generation; context = list(self.conversation)
        self.app.run_bg(lambda: ai_engine.converse(q, context, user_id=uid),
                        lambda res, err: self.done(res, err, q) if generation == self.generation else None)

    @staticmethod
    def _mode(p):
        if p["source"] == "llm": return f"{p.get('provider') or 'ИИ'} API"
        if p.get("error"):
            return "правила (ИИ недоступен)"
        return "правила (ключ ИИ не задан)"

    def done(self, res, err, q=""):
        self.go.config(state="normal"); self.status.config(text="")
        if err: self.app.error(err); return
        p = res["parsed"]
        answer = res["explanation"]
        if res["ranking"]:
            answer += "\n" + "\n".join(f"{r['rank']}. {dev_name(r['device'])} — {money(r['device']['price'])}, оценка {score_text(r['score'])}" for r in res["ranking"])
        self.conversation.append({"user": q, "assistant": answer})
        self.set_expl("\n\n".join("Вы: " + t["user"] + "\nИИ: " + t["assistant"] for t in self.conversation))
        self.expl.see("end"); self.text.delete("1.0", "end")
        self.answer_tabs.select(self.chat_tab)
        if p is None:
            self.status.config(text="Свободный диалог · " + res["provider"] + " API")
            return
        self.result = res
        self.tree.delete(*self.tree.get_children())
        self.set_reason(answer)
        self.answer_tabs.select(self.reason_tab)
        top = sorted(res["weights"].items(), key=lambda kv: kv[1], reverse=True)[:3]
        self.parsed.config(text=f"Распознано: {TYPE_LABEL[p['type']].lower()}, бюджет: {money(p['price_max']) if p['price_max'] is not None else 'не указан'}, "
                                f"приоритеты: {', '.join(CRIT_LABEL[k].lower() for k, _ in top) or 'рейтинг не рассчитан'}.  Режим: "
                                f"{self._mode(p)}. Найдено: {res['candidate_count']}. "
                                + " ".join(p["notes"]))
        for r in res["ranking"]:
            d = r["device"]; self.tree.insert("", "end", values=(r["rank"], dev_name(d), money(d["price"]), score_text(r["score"]), "да" if d["has_ai"] else "нет"))
        if res["ranking"]:
            self.set_report_result()
        elif self.app.last_result and self.app.last_result["title"] == "ИИ-подбор":
            self.app.last_result = None

    def set_report_result(self):
        result = self.result
        self.app.last_result = {"title": "ИИ-подбор", **{
            key: result[key] for key in ("ranking", "explanation", "method", "weights", "candidate_count")
        }}

    def open_report(self):
        if not self.result or not self.result["ranking"]:
            self.app.warn("Сначала получите рекомендации")
            return
        self.set_report_result()
        self.app.frames["MainFrame"].show_page("reports")

    def to_compare(self):
        if not self.result or not self.result["ranking"]: self.app.warn("Сначала получите рекомендации"); return
        dtype = self.result["ranking"][0]["device"]["type"]
        selected = devices.get_devices(self.app.compare_ids)
        if any(d["type"] != dtype for d in selected):
            if not messagebox.askyesno("Сравнение", "Заменить выбранные устройства результатами ИИ-подбора?", parent=self.app):
                return
            self.app.compare_ids = []
        for r in self.result["ranking"]:
            if r["device"]["id"] not in self.app.compare_ids:
                self.app.compare_ids.append(r["device"]["id"])
        self.app.frames["MainFrame"].show_page("compare")


class AISettingsPage(Page):
    def __init__(self, parent, app):
        super().__init__(parent, app)
        panel = card(self, padx=20, pady=20); panel.pack(fill="x")
        lbl(panel, "Google Gemini API", 16, True).pack(anchor="w")
        lbl(panel, "Настройки сохраняются локально для всего приложения. Запросы отправляются Google.", color=C["muted"], wraplength=700).pack(anchor="w", pady=8)
        lbl(panel, "API-ключ").pack(anchor="w")
        self.key = ttk.Entry(panel, show="*"); self.key.pack(fill="x", pady=5)
        self.visible = tk.BooleanVar(value=False)
        ttk.Checkbutton(panel, text="Показать ключ", variable=self.visible, command=lambda: self.key.configure(show="" if self.visible.get() else "*")).pack(anchor="w")
        lbl(panel, "Модель Gemini").pack(anchor="w", pady=(12, 0))
        self.model = ttk.Combobox(panel, values=ai_engine.GEMINI_FALLBACKS); self.model.pack(fill="x", pady=5)
        row = tk.Frame(panel, bg=C["card"]); row.pack(fill="x", pady=10)
        self.buttons = [btn(row, "Загрузить модели", self.fetch), btn(row, "Проверить подключение", self.test), btn(row, "Сохранить", self.save, "Accent"), btn(row, "Удалить ключ", self.clear)]
        for b in self.buttons: b.pack(side="left", padx=3)
        self.status = lbl(panel, "", color=C["muted"], wraplength=700, justify="left"); self.status.pack(anchor="w", pady=8)
        import webbrowser
        link(panel, "Получить API-ключ в Google AI Studio", lambda: webbrowser.open("https://aistudio.google.com/apikey")).pack(anchor="w")
        lbl(panel, "Ключ хранится в .env без шифрования. Не передавайте этот файл другим. Тариф и лимиты зависят от аккаунта Google.", color=C["muted"], wraplength=700, justify="left").pack(anchor="w", pady=10)

    def on_show(self):
        self.key.delete(0, "end"); self.key.insert(0, os.environ.get("GEMINI_API_KEY", ""))
        self.model.set(os.environ.get("GEMINI_MODEL") or "gemini-3.5-flash")
        self.visible.set(False); self.key.configure(show="*")
        self.status.config(text="Gemini настроен (связь не проверена)" if self.key.get() else "Ключ не задан")

    def work(self, fn, callback):
        for b in self.buttons: b.configure(state="disabled")
        self.status.config(text="Подключение к Google…")
        def done(result, err):
            for b in self.buttons: b.configure(state="normal")
            if err: self.status.config(text="Ошибка: " + str(err).replace(self.key.get(), "***") if self.key.get() else "Ошибка: " + str(err))
            else: callback(result)
        self.app.run_bg(fn, done)

    def fetch(self):
        key = self.key.get().strip()
        def done(models):
            self.model.configure(values=models)
            if models and self.model.get() not in models: self.model.set(next((m for m in models if "flash" in m and "image" not in m), models[0]))
            self.status.config(text=f"Найдено моделей: {len(models)}")
        self.work(lambda: ai_engine.list_gemini_models(key), done)

    def test(self):
        key, model = self.key.get().strip(), self.model.get().strip()
        self.work(lambda: ai_engine.test_gemini(key, model), lambda result: self.status.config(text="Подключение работает. Ответ: " + result[:200]))

    @guarded
    def save(self):
        from core.config import save_gemini
        save_gemini(self.key.get(), self.model.get())
        ai_engine._WORKING_GEMINI = None
        self.status.config(text="Настройки сохранены. Перезапуск не нужен.")

    def clear(self):
        if messagebox.askyesno("Удалить ключ", "Удалить сохранённый ключ Gemini?", parent=self.app):
            self.key.delete(0, "end"); self.model.set(""); self.save()


# ---------- статистика ----------
class StatsPage(Page):
    def __init__(self, parent, app):
        super().__init__(parent, app)
        bar = tk.Frame(self, bg=C["bg"]); bar.pack(fill="x")
        lbl(bar, "Тип устройств:", 10).pack(side="left"); self.type_var = tk.StringVar(value="Ноутбуки")
        cb = ttk.Combobox(bar, textvariable=self.type_var, values=["Ноутбуки", "Смартфоны"], state="readonly", width=14); cb.pack(side="left", padx=8)
        cb.bind("<<ComboboxSelected>>", lambda e: self.on_show())
        self.info = card(self, padx=14, pady=10); self.info.pack(fill="x", pady=10)
        self.info_lbl = lbl(self.info, "", 11, bg=C["card"], justify="left"); self.info_lbl.pack(anchor="w")
        nb = ttk.Notebook(self); nb.pack(fill="both", expand=True)
        t1, t2 = tk.Frame(nb, bg=C["bg"], pady=8), tk.Frame(nb, bg=C["bg"], pady=8)
        nb.add(t1, text="Выгода: баллы на 10 000 ₸"); nb.add(t2, text="Цены устройств")
        self.c1, self.c2 = BarChart(t1), BarChart(t2); self.c1.pack(fill="both", expand=True); self.c2.pack(fill="both", expand=True)

    @guarded
    def on_show(self):
        t = "laptop" if self.type_var.get() == "Ноутбуки" else "phone"; s = analytics.type_stats(t)
        self.info_lbl.config(text=f"Устройств: {s['n']}    Средняя цена: {money(s['avg_price'])}    Минимум: {money(s['min_price'])}    "
                                  f"Максимум: {money(s['max_price'])}    Средний рейтинг: {s['avg_rating']}")
        devs = devices.search_devices(type=t); pp = analytics.price_performance(devs)[:10]
        self.c1.set_data([x["name"] for x in pp], [x["value"] for x in pp], "Производительность на 10 000 ₸ (больше — выгоднее)", "{:.2f}")
        pr = sorted(devs, key=lambda d: d["price"], reverse=True)[:12]
        self.c2.set_data([dev_name(d) for d in pr], [d["price"] for d in pr], "Цена, ₸", "{:,.0f}")


# ---------- история ----------
class HistoryPage(Page):
    def __init__(self, parent, app):
        super().__init__(parent, app)
        bar = card(self, padx=12, pady=10); bar.pack(fill="x")
        self.action = tk.StringVar(value="Все"); self.q = ttk.Entry(bar, width=28)
        lbl(bar, "Действие", 9, color=C["muted"]).grid(row=0, column=0, sticky="w", padx=4); lbl(bar, "Текст", 9, color=C["muted"]).grid(row=0, column=1, sticky="w", padx=4)
        ttk.Combobox(bar, textvariable=self.action, values=["Все"] + list(ACTION_LABEL.values()), state="readonly", width=14).grid(row=1, column=0, padx=4)
        self.q.grid(row=1, column=1, padx=4); self.q.bind("<Return>", lambda e: self.on_show())
        btn(bar, "Показать историю", self.on_show, "Accent").grid(row=1, column=2, padx=8); btn(bar, "Очистить историю", self.clear, "Danger").grid(row=1, column=3)
        box, self.tree = make_tree(self, [("date", "Дата", 150, "w"), ("action", "Действие", 110, "w"), ("query", "Запрос", 380, "w"), ("result", "Результат", 300, "w")], 16, "browse")
        box.pack(fill="both", expand=True, pady=10); self.tree.bind("<Double-1>", self.detail); self.rows = {}

    @guarded
    def on_show(self):
        inv = {v: k for k, v in ACTION_LABEL.items()}
        rows = history.get_history(self.uid, action=inv.get(self.action.get()), text=self.q.get().strip() or None)
        self.tree.delete(*self.tree.get_children()); self.rows = {}
        for r in rows:
            iid = self.tree.insert("", "end", values=(r["created_at"], ACTION_LABEL.get(r["action"], r["action"]), r["query"] or "", r["result"] or "")); self.rows[iid] = r
        if not rows: self.tree.insert("", "end", values=("", "История пуста", "", ""))

    def detail(self, _):
        sel = self.tree.selection()
        if sel and sel[0] in self.rows:
            r = self.rows[sel[0]]; messagebox.showinfo("Запись истории", f"{r['created_at']}\n{ACTION_LABEL.get(r['action'], r['action'])}\n\nЗапрос: {r['query']}\n\nРезультат: {r['result']}", parent=self.app)

    @guarded
    def clear(self):
        if messagebox.askyesno("Очистка", "Удалить всю историю?", parent=self.app): history.clear_history(self.uid); self.on_show()


# ---------- отчёты и почта ----------
class ReportsPage(Page):
    def __init__(self, parent, app):
        super().__init__(parent, app)
        c = card(self, padx=18, pady=14); c.pack(fill="x")
        lbl(c, "Результат для отчёта", 12, True).pack(anchor="w")
        self.info = lbl(c, "", 10, color=C["muted"], wraplength=900, justify="left"); self.info.pack(anchor="w", pady=4)
        row = tk.Frame(c, bg=C["card"]); row.pack(fill="x", pady=(6, 0))
        lbl(row, "Формат:", 10, bg=C["card"]).pack(side="left"); self.fmt = tk.StringVar(value="xlsx")
        ttk.Combobox(row, textvariable=self.fmt, values=["xlsx", "csv"], state="readonly", width=7).pack(side="left", padx=8)
        btn(row, "Сохранить как…", self.save, "Accent").pack(side="left"); btn(row, "Просмотр отчёта", self.preview).pack(side="left", padx=8)
        m = card(self, padx=18, pady=14); m.pack(fill="x", pady=14)
        lbl(m, "Отправить отчёт на электронную почту", 12, True).pack(anchor="w")
        lbl(m, "Адрес получателя", 9, color=C["muted"], bg=C["card"]).pack(anchor="w", pady=(8, 2))
        self.to = ttk.Entry(m, width=44); self.to.pack(anchor="w")
        r2 = tk.Frame(m, bg=C["card"]); r2.pack(fill="x", pady=10)
        self.send_btn = btn(r2, "Отправить отчёт", self.send, "Accent"); self.send_btn.pack(side="left")
        self.msg = lbl(r2, "", 10, bg=C["card"], wraplength=700, justify="left"); self.msg.pack(side="left", padx=12)

    def reset_session(self):
        self.to.delete(0, "end")
        self.fmt.set("xlsx")
        self.info.config(text="")
        self.msg.config(text="")
        self.send_btn.config(state="normal")

    @staticmethod
    def export_options(result):
        return {key: result[key] for key in ("explanation", "method", "weights", "candidate_count")}

    def on_show(self):
        r = self.app.last_result
        self.info.config(text=(f"{r['title']}. В отчёте: {len(r['ranking'])} устройств. Первый вариант — {dev_name(r['ranking'][0]['device'])}." if r else
                               "Сначала выполните сравнение или ИИ-подбор — результат появится здесь."))
        if not self.to.get(): self.to.insert(0, auth.session.current_user["email"])
        if self.send_btn.instate(["!disabled"]):
            self.msg.config(text="")

    def _result(self):
        if not self.app.last_result: self.app.warn("Нет результата для отчёта. Выполните сравнение или ИИ-подбор."); return None
        return self.app.last_result

    @guarded
    def save(self):
        r = self._result()
        if not r: return
        ext = self.fmt.get()
        path = filedialog.asksaveasfilename(parent=self.app, defaultextension=f".{ext}", initialfile=f"techchoice_report.{ext}",
                                            filetypes=[("Excel", "*.xlsx"), ("CSV", "*.csv")])
        if not path: return
        if path.lower().endswith(".csv"): reports.export_csv(r["ranking"], path=path, **self.export_options(r))
        else: reports.export_xlsx(r["ranking"], path=path, **self.export_options(r))
        self.app.notify(f"Отчёт сохранён:\n{path}")

    def preview(self):
        r = self._result()
        if not r: return
        w = tk.Toplevel(self.app); w.title("Просмотр отчёта"); w.configure(bg=C["bg"], padx=16, pady=14); w.geometry("820x460")
        lbl(w, r["title"], 14, True).pack(anchor="w")
        cols = [("rank", "Место", 60, "center"), ("name", "Устройство", 240, "w"), ("price", "Цена", 110, "e"), ("cpu", "Баллы", 80, "e"), ("rating", "Рейтинг", 70, "e"), ("score", "Оценка", 80, "e")]
        box, tree = make_tree(w, cols, 8, "browse"); box.pack(fill="x", pady=8)
        for x in r["ranking"]:
            d = x["device"]; tree.insert("", "end", values=(x["rank"], dev_name(d), money(d["price"]), d["cpu_score"] or "—", d["rating"] or "—", score_text(x["score"])))
        t = tk.Text(w, height=8, wrap="word", font=(FONT, 10), relief="flat", padx=8, pady=6); t.insert("1.0", r["explanation"]); t.config(state="disabled"); t.pack(fill="both", expand=True)

    @guarded
    def send(self):
        r = self._result()
        if not r: return
        to = self.to.get().strip()
        if not to: self.app.warn("Введите адрес получателя"); return
        try: path = reports.export_report(r["ranking"], self.fmt.get(), out_dir=str(OUT_DIR), **self.export_options(r))
        except TechChoiceError as e: self.app.error(e); return
        self.send_btn.config(state="disabled"); self.msg.config(text="Отправляем…", fg=C["muted"])
        body = f"Отчёт TechChoice AI: {r['title']}\n\n{r['explanation']}"

        generation = self.app.session_generation

        def done(_, err):
            if generation != self.app.session_generation:
                return
            self.send_btn.config(state="normal")
            if err is None: self.msg.config(text=f"Отчёт успешно отправлен на {to}", fg=C["ok"])
            else: self.msg.config(text=f"Не удалось отправить: {err}", fg=C["err"])
        self.app.run_bg(lambda: mailer.send_email(to, "Отчёт TechChoice AI", body, attachment=path), done)


# ---------- профиль ----------
class ProfilePage(Page):
    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.grid_columnconfigure((0, 1), weight=1, uniform="a")
        c1 = card(self, padx=20, pady=16); c1.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        lbl(c1, "Личные данные", 13, True).pack(anchor="w")
        self.name = self._field(c1, "Имя и фамилия"); self.email = self._field(c1, "Электронная почта")
        self.created = lbl(c1, "", 9, color=C["muted"], bg=C["card"]); self.created.pack(anchor="w", pady=8)
        self.edit_btn = btn(c1, "Редактировать профиль", self.toggle_edit); self.edit_btn.pack(anchor="w")
        self.save_btn = btn(c1, "Сохранить изменения", self.save, "Accent"); self.editing = False
        c2 = card(self, padx=20, pady=16); c2.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        lbl(c2, "Смена пароля", 13, True).pack(anchor="w")
        self.old = self._field(c2, "Текущий пароль", "•"); self.new = self._field(c2, "Новый пароль", "•"); self.new2 = self._field(c2, "Повторите новый пароль", "•")
        btn(c2, "Сменить пароль", self.change_pw, "Accent").pack(anchor="w", pady=14)

    def _field(self, p, t, show=None):
        lbl(p, t, 9, color=C["muted"], bg=C["card"]).pack(anchor="w", pady=(10, 2)); e = ttk.Entry(p, width=38, show=show or ""); e.pack(anchor="w"); return e

    @guarded
    def on_show(self):
        p = auth.get_profile(); self.editing = False; self.save_btn.pack_forget()
        for e, v in ((self.name, p["full_name"]), (self.email, p["email"])):
            e.config(state="normal"); e.delete(0, "end"); e.insert(0, v); e.config(state="disabled")
        self.created.config(text=f"Дата регистрации: {p['created_at']}")
        for e in (self.old, self.new, self.new2): e.delete(0, "end")

    def toggle_edit(self):
        self.editing = True
        for e in (self.name, self.email): e.config(state="normal")
        self.save_btn.pack(anchor="w", pady=(8, 0))

    @guarded
    def save(self):
        auth.update_profile(self.name.get(), self.email.get()); self.on_show()
        u = auth.session.current_user; self.app.frames["MainFrame"].user_lbl.config(text=f"{u['full_name']} · {u['email']}")
        self.app.notify("Профиль обновлён")

    @guarded
    def change_pw(self):
        if not (self.old.get() and self.new.get() and self.new2.get()): self.app.warn("Заполните все поля пароля"); return
        if self.new.get() != self.new2.get(): self.app.warn("Новые пароли не совпадают"); return
        auth.change_password(self.old.get(), self.new.get())
        for e in (self.old, self.new, self.new2): e.delete(0, "end")
        self.app.notify("Пароль успешно изменён")


def run():
    App().mainloop()
