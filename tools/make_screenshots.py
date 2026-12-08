"""Делает скриншоты окон для отчёта. Запуск: xvfb-run -a -s "-screen 0 1280x800x24" python tools/make_screenshots.py"""
import os, subprocess, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.pop("ANTHROPIC_API_KEY", None)
from tkinter import messagebox
from core import auth
from core.database import set_db_path
set_db_path(Path(tempfile.mkdtemp()) / "shots.db")
for n in ("showinfo", "showwarning", "showerror"): setattr(messagebox, n, lambda *a, **k: None)
from ui.app import App

OUT = Path(__file__).resolve().parent.parent / "docs" / "screenshots"; OUT.mkdir(parents=True, exist_ok=True)
app = App(); app.geometry("1180x720+0+0")

def pump(sec=0.4):
    end = time.time() + sec
    while time.time() < end: app.update(); time.sleep(0.02)
def shot(name):
    pump(0.3); subprocess.run(["import", "-window", "root", "-crop", "1180x720+0+0", "+repage", str(OUT / f"{name}.png")], check=True)

shot("01_login")
app.show("ResetFrame"); shot("02_reset_password")
app.show("RegisterFrame"); r = app.frames["RegisterFrame"]
for e, v in zip((r.name, r.email, r.pw, r.pw2), ("Айдана Серикова", "aidana@example.kz", "Passw0rd1", "Passw0rd1")): e.insert(0, v)
shot("03_register"); r.submit(); pump()
lf = app.frames["LoginFrame"]; lf.pw.insert(0, "Passw0rd1"); lf.submit(); pump()
main = app.frames["MainFrame"]
main.show_page("devices"); dev = main.pages["devices"]; dev.type_var.set("Ноутбуки"); dev.search(); shot("04_catalog")
dev.tree.selection_set(dev.tree.get_children()[1:5]); dev.to_compare()
main.show_page("compare"); main.pages["compare"].run(); shot("05_compare")
ai = main.pages["ai"]; main.show_page("ai"); ai.use("Нужен ноутбук для программирования до 500 000 ₸, лёгкий"); ai.ask()
for _ in range(100):
    pump(0.05)
    if ai.result: break
shot("06_ai")
main.show_page("stats"); shot("07_stats")
main.show_page("history"); shot("08_history")
main.show_page("reports"); shot("09_reports")
main.show_page("profile"); shot("10_profile")
print("ok", sorted(p.name for p in OUT.iterdir()))
