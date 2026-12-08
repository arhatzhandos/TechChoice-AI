import csv
from datetime import datetime
from pathlib import Path

from .database import CRITERIA

COLS = [
    ("rank", "Место"), ("brand", "Бренд"), ("model", "Модель"), ("price", "Цена, ₸"),
    ("cpu_score", "Производительность, баллы"), ("ram", "ОЗУ, ГБ"), ("storage", "Память, ГБ"),
    ("display", "Экран, дюйм."), ("battery", "Батарея, Вт·ч / мА·ч"),
    ("camera", "Камера, Мп"), ("weight", "Вес, кг"), ("rating", "Рейтинг, из 5"),
    ("has_ai", "ИИ-функции"), ("score", "Оценка"),
]

LABELS = {key: label for key, label, _ in CRITERIA}
LABELS["camera"] = "Разрешение камеры"


def _safe_cell(value):
    # Текст из каталога и запросов остаётся текстом при открытии в Excel.
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def _headers(ranking):
    battery_unit = "Вт·ч" if ranking and ranking[0]["device"]["type"] == "laptop" else "мА·ч"
    return [f"Батарея, {battery_unit}" if key == "battery" else title for key, title in COLS]


def _rows(ranking):
    for row in ranking:
        values = {**row["device"], "rank": row["rank"], "score": row["score"]}
        values["has_ai"] = "Да" if values.get("has_ai") else "Нет"
        yield [_safe_cell(values.get(key)) for key, _ in COLS]


def _metadata(method, weights, candidate_count):
    if method is not None:
        yield ["Метод", method.upper()]
    elif weights is not None:
        yield ["Метод", "Подбор по фильтрам (рейтинг не рассчитывался)"]
    if candidate_count is not None:
        yield ["Устройств, учтённых при подборе", candidate_count]
    if weights:
        yield ["Критерий", "Применённый вес"]
        for key, weight in sorted(weights.items(), key=lambda item: item[1], reverse=True):
            yield [LABELS[key], f"{weight:.2%}"]


def _path(out_dir, ext):
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    return str(Path(out_dir) / f"report_{datetime.now():%Y%m%d_%H%M%S_%f}.{ext}")


def export_csv(ranking, out_dir="reports_out", explanation="", path=None, *,
               method=None, weights=None, candidate_count=None) -> str:
    p = path or _path(out_dir, "csv")
    with open(p, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(_headers(ranking))
        w.writerows(_rows(ranking))
        w.writerow([])
        w.writerows(_metadata(method, weights, candidate_count))
        if explanation:
            w.writerow([])
            w.writerow(["Объяснение результата", _safe_cell(explanation)])
    return p


def export_xlsx(ranking, out_dir="reports_out", explanation="", path=None, *,
                method=None, weights=None, candidate_count=None) -> str:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = "Сравнение"
    ws.append(_headers(ranking))
    for row in _rows(ranking):
        ws.append(row)
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="334EAC")
        cell.alignment = Alignment(wrap_text=True, vertical="center")
    ws.row_dimensions[1].height = 32
    ws.freeze_panes = "D2"
    ws.auto_filter.ref = ws.dimensions
    widths = [10, 16, 26, 16, 22, 13, 14, 15, 16, 14, 12, 14, 14, 12]
    for index, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(index)].width = width
    for index in range(2, ws.max_row + 1):
        ws.cell(index, 4).number_format = '#,##0'
        ws.cell(index, len(COLS)).number_format = '0.0000'

    details = wb.create_sheet("Объяснение")
    details.append(["Параметры и объяснение результата"])
    details["A1"].font = Font(bold=True, color="334EAC", size=14)
    details.column_dimensions["A"].width = 35
    details.column_dimensions["B"].width = 82
    for row in _metadata(method, weights, candidate_count):
        details.append(row)
    if explanation:
        details.append([])
        details.append(["Почему получен такой результат"])
        details.cell(details.max_row, 1).font = Font(bold=True)
        for paragraph in explanation.splitlines():
            details.append([None, _safe_cell(paragraph)])
            cell = details.cell(details.max_row, 2)
            cell.alignment = Alignment(wrap_text=True, vertical="top")
            details.row_dimensions[details.max_row].height = max(30, 16 * (len(paragraph) // 75 + 1))
    p = path or _path(out_dir, "xlsx")
    wb.save(p)
    return p


def export_report(ranking, fmt="xlsx", **kw) -> str:
    try:
        return export_xlsx(ranking, **kw) if fmt == "xlsx" else export_csv(ranking, **kw)
    except ImportError:
        return export_csv(ranking, **kw)
