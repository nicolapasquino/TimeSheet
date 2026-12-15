"""Analisi e compilazione di file Excel di timesheet (openpyxl, senza Streamlit).

Analisi: in ogni foglio cerca le righe di intestazione con i giorni 1..31 (numeri o date in celle
consecutive). Ogni intestazione apre un "blocco" mensile; il mese/anno viene ricavato dalle date
dell'intestazione, dal testo nelle righe subito sopra (es. "Mese: novembre 2026") o dal nome del foglio.
Le righe sotto l'intestazione con un'etichetta a sinistra dei giorni sono le righe-attività.

Compilazione: scrive le ore nelle celle-giorno delle righe scelte, senza toccare formule e celle unite.
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from datetime import date, datetime

from openpyxl import load_workbook
from openpyxl.cell.cell import MergedCell

MAX_SCAN_ROWS = 3000
MONTH_LOOKBACK = 8      # righe sopra l'intestazione in cui cercare il mese
MAX_BLOCK_ROWS = 60     # righe sotto l'intestazione esaminate (se non c'è un blocco successivo)

_MONTHS = {
    "gennaio": 1, "febbraio": 2, "marzo": 3, "aprile": 4, "maggio": 5, "giugno": 6, "luglio": 7,
    "agosto": 8, "settembre": 9, "ottobre": 10, "novembre": 11, "dicembre": 12,
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6, "july": 7,
    "august": 8, "september": 9, "october": 10, "november": 11, "december": 12,
}
_MONTH_RE = re.compile(r"\b(" + "|".join(_MONTHS) + r")\b", re.IGNORECASE)
_NUM_MONTH_RE = re.compile(r"\b(0?[1-9]|1[0-2])\s*[/\-.]\s*(20\d\d)\b")
_YEAR_RE = re.compile(r"\b(20\d\d)\b")


@dataclass
class RowInfo:
    row: int
    label: str
    key: str               # etichetta normalizzata (per ritrovare la "stessa" riga in ogni blocco)
    formula_days: int = 0  # celle-giorno che contengono formule (non verranno sovrascritte)
    merged_days: int = 0   # celle-giorno unite ad altre (non scrivibili)

    @property
    def writable(self) -> bool:
        return self.formula_days + self.merged_days < 28


@dataclass
class Block:
    sheet: str
    header_row: int
    day_cols: dict[int, int]          # giorno -> colonna
    month: int | None = None
    year: int | None = None
    month_hint: str = ""              # da dove è stato ricavato il mese
    rows: list[RowInfo] = field(default_factory=list)

    def find_row(self, key: str) -> RowInfo | None:
        return next((r for r in self.rows if r.key == key), None)


# ---------------------------------------------------------------- utilità
def _is_formula(v) -> bool:
    return isinstance(v, str) and v.startswith("=")


def norm_label(s: str) -> str:
    s = re.sub(r"\s+", " ", str(s).casefold()).strip()
    s = re.sub(r"^\(?[0-9a-z]{1,2}[.)]\s+", "", s)      # "1. ", "a) "
    return re.sub(r"[\s:.\-–·]+$", "", s)


def _day_value(v):
    """(giorno, (anno, mese) | None) se il valore può essere un giorno dell'intestazione."""
    if isinstance(v, datetime) or isinstance(v, date):
        return v.day, (v.year, v.month)
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)) and float(v).is_integer() and 1 <= v <= 31:
        return int(v), None
    if isinstance(v, str) and v.strip().isdigit() and 1 <= int(v.strip()) <= 31:
        return int(v.strip()), None
    return None


def _day_run(cells_v, cells_f) -> tuple[dict[int, int], tuple | None] | None:
    """Sequenza 1,2,3,… (≥28 giorni) in colonne vicine; anche intestazioni a formule senza valori."""
    vals = [(c.column, _day_value(c.value)) for c in cells_v if c.value is not None]
    for i, (col, dv) in enumerate(vals):
        if not dv or dv[0] != 1:
            continue
        days, ym, last = {1: col}, dv[1], col
        for col2, dv2 in vals[i + 1:]:
            nxt = len(days) + 1
            if col2 - last > 3 or nxt > 31 or not dv2 or dv2[0] != nxt or dv2[1] != ym:
                break
            days[nxt], last = col2, col2
        if len(days) >= 28:
            return days, ym
    # intestazione del tipo  1 | =B5+1 | =C5+1 …  in un file mai ricalcolato da Excel
    fmap = {c.column: c.value for c in cells_f}
    for col, v in fmap.items():
        if _day_value(v) == (1, None):
            n = 1
            while n < 31 and _is_formula(fmap.get(col + n)):
                n += 1
            if n >= 28:
                return {d: col + d - 1 for d in range(1, n + 1)}, None
    return None


def _parse_month_text(s: str) -> tuple[int | None, int | None]:
    m = _MONTH_RE.search(s)
    if m:
        y = _YEAR_RE.search(s)
        return _MONTHS[m.group(1).lower()], int(y.group(1)) if y else None
    m = _NUM_MONTH_RE.search(s)
    if m:
        return int(m.group(1)), int(m.group(2))
    return None, None


def _merged_anchor_map(ws) -> dict[tuple[int, int], tuple[int, int]]:
    out = {}
    for rng in ws.merged_cells.ranges:
        for r in range(rng.min_row, rng.max_row + 1):
            for c in range(rng.min_col, rng.max_col + 1):
                out[(r, c)] = (rng.min_row, rng.min_col)
    return out


def _value(ws, r, c, anchors):
    r, c = anchors.get((r, c), (r, c))
    return ws.cell(r, c).value


def _find_month(ws, r, first_col, last_col, top, anchors, header_ym):
    if header_ym:
        return header_ym[1], header_ym[0], "date nell'intestazione"
    month = year = None
    hint = ""
    for rr in range(r, max(top, r - MONTH_LOOKBACK) - 1, -1):
        for cc in range(1, last_col + 2):
            if rr == r and cc >= first_col:
                break
            v = _value(ws, rr, cc, anchors)
            if v is None:
                continue
            if isinstance(v, (datetime, date)):
                if month is None:
                    month, hint = v.month, f"cella {ws.cell(rr, cc).coordinate}"
                    year = year or v.year
            elif isinstance(v, str):
                m, y = _parse_month_text(v)
                if m and month is None:
                    month, hint = m, f"«{v.strip()[:40]}»"
                if y and year is None:
                    year = y
                elif year is None and (yy := _YEAR_RE.search(v)):
                    year = int(yy.group(1))
            elif isinstance(v, (int, float)) and 2000 <= v <= 2100 and year is None:
                year = int(v)
        if month and year:
            break
    if month is None:  # nome del foglio, es. "Novembre 2026" o "11-2026"
        m, y = _parse_month_text(ws.title)
        if m:
            month, hint = m, f"nome del foglio «{ws.title}»"
            year = year or y
    if year is None and (yy := _YEAR_RE.search(ws.title)):
        year = int(yy.group(1))
    return month, year, hint


def _label(ws, r, first_col, anchors) -> str:
    parts = []
    for cc in range(1, first_col):
        v = _value(ws, r, cc, anchors)
        if isinstance(v, str) and v.strip():
            t = re.sub(r"\s+", " ", v).strip()
            if not parts or parts[-1] != t:
                parts.append(t)
    return " · ".join(parts)


# ---------------------------------------------------------------- analisi
def analyze(data: bytes) -> list[Block]:
    wb_v = load_workbook(io.BytesIO(data), data_only=True)   # valori calcolati
    wb_f = load_workbook(io.BytesIO(data), data_only=False)  # formule
    blocks: list[Block] = []
    for ws in wb_v.worksheets:
        ws_f = wb_f[ws.title]
        anchors = _merged_anchor_map(ws)
        max_row = min(ws.max_row, MAX_SCAN_ROWS)
        headers = []
        for cells_v, cells_f in zip(ws.iter_rows(min_row=1, max_row=max_row),
                                    ws_f.iter_rows(min_row=1, max_row=max_row)):
            if run := _day_run(cells_v, cells_f):
                headers.append((cells_v[0].row, *run))
        for i, (r, day_cols, ym) in enumerate(headers):
            first_col, last_col = min(day_cols.values()), max(day_cols.values())
            top = headers[i - 1][0] + 1 if i else 1
            month, year, hint = _find_month(ws, r, first_col, last_col, top, anchors, ym)
            end = headers[i + 1][0] - 1 if i + 1 < len(headers) else min(ws.max_row, r + MAX_BLOCK_ROWS)
            rows = []
            for rr in range(r + 1, end + 1):
                label = _label(ws, rr, first_col, anchors)
                if not label:
                    continue
                f_days = sum(_is_formula(ws_f.cell(rr, c).value) for c in day_cols.values())
                m_days = sum((rr, c) in anchors and anchors[(rr, c)] != (rr, c) for c in day_cols.values())
                rows.append(RowInfo(rr, label, norm_label(label), f_days, m_days))
            blocks.append(Block(ws.title, r, day_cols, month, year, hint, rows))
    return blocks


# ---------------------------------------------------------------- compilazione
@dataclass
class Write:
    sheet: str
    row: int
    day_cols: dict[int, int]
    values: dict[int, float]   # giorno -> ore (0 = nessuna ora); giorni assenti = non toccare
    clear_days: set[int] = field(default_factory=set)   # giorni fuori dal periodo di conteggio


def fill(data: bytes, writes: list[Write], *, zero_blank: bool = True,
         overwrite: bool = True, keep_vba: bool = False) -> tuple[bytes, dict]:
    wb = load_workbook(io.BytesIO(data), keep_vba=keep_vba)
    rep = {"scritte": 0, "svuotate fuori periodo": 0, "fuori periodo lasciate": 0,
           "formule": 0, "unite": 0, "già compilate": 0}
    for w in writes:
        ws = wb[w.sheet]
        # giorni fuori periodo: svuotati se si sovrascrive, altrimenti lasciati come sono
        for day in sorted(w.clear_days):
            col = w.day_cols.get(day)
            if col is None:
                continue
            cell = ws.cell(w.row, col)
            if isinstance(cell, MergedCell) or _is_formula(cell.value) or cell.value in (None, ""):
                continue
            if overwrite:
                cell.value = None
                rep["svuotate fuori periodo"] += 1
            else:
                rep["fuori periodo lasciate"] += 1
        for day, col in w.day_cols.items():
            if day not in w.values:
                continue
            cell = ws.cell(w.row, col)
            if isinstance(cell, MergedCell):
                rep["unite"] += 1
                continue
            if _is_formula(cell.value):
                rep["formule"] += 1
                continue
            if not overwrite and cell.value not in (None, ""):
                rep["già compilate"] += 1
                continue
            h = w.values[day]
            if abs(h) < 1e-9:
                cell.value = None if zero_blank else 0
            else:
                cell.value = int(round(h)) if abs(h - round(h)) < 1e-9 else round(h, 2)
            rep["scritte"] += 1
    wb.calculation.fullCalcOnLoad = True   # Excel ricalcola i totali all'apertura
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue(), rep
