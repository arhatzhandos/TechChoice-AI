"""Запуск TechChoice AI: python app.py"""
from core.config import load_env
load_env()
from ui.modern import run

if __name__ == "__main__":
    run()
