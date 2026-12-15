"""Timesheet di progetto: selezione degli eventi, ore per giorno, festività (senza Streamlit)."""
from __future__ import annotations

import calendar as _cal
import math
import re
from datetime import date, timedelta

import pandas as pd

from calendar_api import union_hours

GIORNI_BREVI = ["lun", "mar", "mer", "gio", "ven", "sab", "dom"]
MATCH_MODES = ["Contiene", "Parola intera", "Uguale"]


# ---------------------------------------------------------------- selezione eventi
def match_events(df: pd.DataFrame, query: str, mode: str = "Contiene") -> pd.DataFrame:
    """Eventi il cui titolo corrisponde al progetto. Alternative separate da '|'."""
    terms = [t.strip() for t in (query or "").split("|") if t.strip()]
    if not terms or df.empty:
        return df.iloc[0:0]
    titles = df["title"].fillna("").astype(str)
    if mode == "Uguale":
        mask = titles.str.strip().str.casefold().isin({t.casefold() for t in terms})
    elif mode == "Parola intera":
        pattern = "|".join(rf"(?<!\w){re.escape(t)}(?!\w)" for t in terms)
        mask = titles.str.contains(pattern, case=False, regex=True)
    else:
        mask = pd.Series(False, index=df.index)
        for t in terms:
            mask |= titles.str.contains(t, case=False, regex=False)
    return df[mask]


def titles_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Voci (titoli) presenti negli eventi a orario, con numero di eventi e ore."""
    t = df[~df["all_day"]]
    if t.empty:
        return pd.DataFrame({"Voce": [], "Eventi": [], "Ore": []})
    hours = (t["end"] - t["start"]).dt.total_seconds() / 3600
    out = (
        t.assign(_h=hours).groupby("title")
        .agg(Eventi=("id", "size"), Ore=("_h", "sum"))
        .reset_index().rename(columns={"title": "Voce"})
    )
    return out.sort_values(["Ore", "Voce"], ascending=[False, True], ignore_index=True)


# ---------------------------------------------------------------- festività
def easter(year: int) -> date:
    """Domenica di Pasqua (calendario gregoriano, algoritmo di Meeus/Jones/Butcher)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = (h + l - 7 * m + 114) % 31 + 1
    return date(year, month, day)


def italian_holidays(year: int, patrono: str | None = None) -> dict[date, str]:
    """Festività nazionali italiane (+ patrono locale opzionale, formato 'MM-GG')."""
    fixed = {
        (1, 1): "Capodanno", (1, 6): "Epifania", (4, 25): "Liberazione",
        (5, 1): "Festa del lavoro", (6, 2): "Festa della Repubblica",
        (8, 15): "Ferragosto", (11, 1): "Ognissanti", (12, 8): "Immacolata",
        (12, 25): "Natale", (12, 26): "Santo Stefano",
    }
    if year >= 2026:  # L. 151/2025
        fixed[(10, 4)] = "San Francesco d'Assisi"
    hol = {date(year, m, d): name for (m, d), name in fixed.items()}
    e = easter(year)
    hol[e] = "Pasqua"
    hol[e + timedelta(days=1)] = "Lunedì dell'Angelo"
    if patrono:
        m, d = (int(x) for x in patrono.split("-"))
        hol.setdefault(date(year, m, d), "Santo patrono")
    return hol


# ---------------------------------------------------------------- ore per giorno
def round_hours(h: float, step: float) -> float:
    return math.floor(h / step + 0.5 + 1e-9) * step if step else h


def daily_hours(events: pd.DataFrame, year: int, month: int, tz: str,
                step: float = 0.0, holidays: dict[date, str] | None = None) -> pd.DataFrame:
    """Una riga per ogni giorno del mese: ore dedicate (unione degli eventi, spezzati a mezzanotte)."""
    holidays = holidays or {}
    ndays = _cal.monthrange(year, month)[1]
    days = [date(year, month, d) for d in range(1, ndays + 1)]
    bounds = {d: (pd.Timestamp(d).tz_localize(tz),
                  pd.Timestamp(d + timedelta(days=1)).tz_localize(tz)) for d in days}
    ivals = {d: [] for d in days}
    labels = {d: [] for d in days}
    for r in events[~events["all_day"]].itertuples():
        d, last = r.start.date(), (r.end - pd.Timedelta(microseconds=1)).date()
        while d <= last:
            if d in bounds:
                lo, hi = bounds[d]
                s, e = max(r.start, lo), min(r.end, hi)
                if e > s:
                    ivals[d].append((s, e))
                    labels[d].append(f"{s:%H:%M}–{e:%H:%M} {r.title}")
            d += timedelta(days=1)
    rows = []
    for d in days:
        raw = union_hours(ivals[d])
        rows.append({
            "date": d, "weekday": GIORNI_BREVI[d.weekday()],
            "non_working": d.weekday() >= 5 or d in holidays,
            "holiday": holidays.get(d, ""),
            "hours_raw": raw, "hours": round_hours(raw, step),
            "n_events": len(ivals[d]), "activities": "; ".join(sorted(labels[d])),
        })
    return pd.DataFrame(rows)


def fmt_hours(h: float, zero: str = "") -> str:
    """2 -> '2', 1.5 -> '1,5', 0 -> zero."""
    if abs(h) < 1e-9:
        return zero
    return f"{h:.2f}".rstrip("0").rstrip(".").replace(".", ",")


def month_grid(rows: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Griglia come nel foglio timesheet: riga 'Giorno', una riga per computo, 'Totale';
    una colonna per ogni giorno effettivo del mese + 'Tot'."""
    first = next(iter(rows.values()))
    data, index, total = [first["weekday"].tolist() + [""]], ["Giorno"], None
    for name, daily in rows.items():
        data.append([fmt_hours(h) for h in daily["hours"]] + [fmt_hours(daily["hours"].sum(), "0")])
        index.append(name)
        total = daily["hours"] if total is None else total + daily["hours"]
    data.append([fmt_hours(h) for h in total] + [fmt_hours(total.sum(), "0")])
    index.append("Totale")
    return pd.DataFrame(data, index=index, columns=[str(d.day) for d in first["date"]] + ["Tot"])


def apply_period(daily: pd.DataFrame, start: date, end: date) -> pd.DataFrame:
    """Limita il conteggio al periodo [start, end]: i giorni fuori periodo restano nella tabella
    (tutti i giorni del mese) ma con ore azzerate, senza attività e in_period = False."""
    d = daily.copy()
    inside = d["date"].map(lambda x: start <= x <= end).astype(bool)
    d["in_period"] = inside
    d.loc[~inside, ["hours", "hours_raw"]] = 0.0
    d.loc[~inside, "n_events"] = 0
    d.loc[~inside, "activities"] = ""
    return d


def excel_row(daily: pd.DataFrame, zero: str = "") -> str:
    """Un valore per ogni giorno effettivo del mese, separati da TAB (si incolla dal giorno 1).
    I giorni fuori dal periodo di conteggio sono sempre vuoti, anche se zero = "0"."""
    inside = daily["in_period"] if "in_period" in daily else [True] * len(daily)
    return "\t".join(fmt_hours(h, zero) if ok else "" for h, ok in zip(daily["hours"], inside))
