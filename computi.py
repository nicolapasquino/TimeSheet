"""Computi orari (righe del timesheet) definiti in computi.toml e calcolo delle ore."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Callable

import pandas as pd

import reporting as rep
from calendar_api import events_to_frame

try:
    import tomllib
except ModuleNotFoundError:  # Python < 3.11
    import tomli as tomllib

CONFIG_FILE = Path(__file__).parent / "computi.toml"
PROJECT = "@progetto"


@dataclass
class Fonte:
    calendari: list[str]
    filtro: str = ""
    modalita: str = "Contiene"
    escludi: list[str] = field(default_factory=list)
    escludi_modalita: str = "Uguale"

    def describe(self) -> str:
        cal = " / ".join(self.calendari)
        what = {"": "tutti gli eventi", PROJECT: "eventi del progetto"}.get(
            self.filtro, f"titolo «{self.filtro}» ({self.modalita.lower()})")
        ex = [("eventi del progetto" if e == PROJECT else f"«{e}»") for e in self.escludi]
        return f"{cal}: {what}" + (f", esclusi {', '.join(ex)}" if ex else "")


@dataclass
class Computo:
    id: str
    nome: str
    fonti: list[Fonte]
    sigla: str = ""
    righe_suggerite: list[str] = field(default_factory=list)
    criterio: str = ""
    dubbi: list[str] = field(default_factory=list)
    rivisto: bool = False

    @property
    def uses_project(self) -> bool:
        return any(f.filtro == PROJECT for f in self.fonti)


@dataclass
class Config:
    computi: list[Computo]
    dubbi_generali: list[str]
    generali_rivisti: bool

    def pending(self) -> list[str]:
        out = [] if self.generali_rivisti else ["criteri comuni"]
        return out + [c.nome for c in self.computi if not c.rivisto]

    def calendar_names(self) -> list[str]:
        return list(dict.fromkeys(n for c in self.computi for f in c.fonti for n in f.calendari))


def load_config(path: Path = CONFIG_FILE) -> Config:
    with open(path, "rb") as fh:
        raw = tomllib.load(fh)
    gen = raw.get("generale", {})
    f_fields, c_fields = Fonte.__dataclass_fields__, Computo.__dataclass_fields__
    computi = []
    for c in raw.get("computo", []):
        fonti = [Fonte(**{k: v for k, v in f.items() if k in f_fields}) for f in c.get("fonte", [])]
        computi.append(Computo(fonti=fonti, **{k: v for k, v in c.items()
                                              if k in c_fields and k != "fonti"}))
    return Config(computi, gen.get("dubbi", []), bool(gen.get("rivisto", False)))


# ---------------------------------------------------------------- selezione eventi
def select_events(df: pd.DataFrame, fonte: Fonte, project: str, project_mode: str) -> pd.DataFrame:
    df = df[df["response"] != "declined"]
    if fonte.filtro == PROJECT:
        df = rep.match_events(df, project, project_mode)       # vuoto se il progetto è vuoto
    elif fonte.filtro:
        df = rep.match_events(df, fonte.filtro, fonte.modalita)
    for ex in fonte.escludi:
        if df.empty:
            break
        if ex == PROJECT:
            if project.strip():
                df = df.drop(rep.match_events(df, project, project_mode).index)
        else:
            df = df.drop(rep.match_events(df, ex, fonte.escludi_modalita).index)
    return df


@dataclass
class ComputoEvents:
    events: pd.DataFrame                 # eventi selezionati (tutte le fonti)
    missing: list[str]                   # fonti senza calendario caricato
    cal_ids: list[str]                   # calendari usati


def computo_events(comp: Computo, find: Callable[[str], str | None],
                   load: Callable[[str], pd.DataFrame], project: str, project_mode: str,
                   tz: str) -> ComputoEvents:
    """find(nome) -> id calendario caricato | None;  load(id) -> eventi del periodo."""
    frames, missing, ids = [], [], []
    for f in comp.fonti:
        cid = next((x for n in f.calendari if (x := find(n))), None)
        if cid is None:
            missing.append(" / ".join(f.calendari))
            continue
        ids.append(cid)
        sel = select_events(load(cid), f, project, project_mode)
        if not sel.empty:
            frames.append(sel)
    ev = pd.concat(frames, ignore_index=True) if frames else events_to_frame([], tz)
    return ComputoEvents(ev, missing, list(dict.fromkeys(ids)))


def suggest_row(comp: Computo, options: list[tuple[str, str]], used: set[str],
                extra_terms: list[str] = ()) -> str | None:
    """Prima riga (chiave) la cui etichetta contiene una parola suggerita; preferisce righe libere."""
    terms = [t.casefold() for t in [*extra_terms, *comp.righe_suggerite] if t.strip()]
    for prefer_free in (True, False):
        for t in terms:
            for key, _label in options:
                if t in key and (not prefer_free or key not in used):
                    return key
    return None


# ---------------------------------------------------------------- ore per riga
@dataclass
class MonthResult:
    rows: dict[str, pd.DataFrame]           # chiave riga -> ore giornaliere (reporting.daily_hours)
    overlap_days: list[date]                # giorni con sovrapposizioni tra righe diverse
    off_days: list[tuple[date, str]]        # giorni non lavorativi con ore


def month_rows(events: dict[str, pd.DataFrame], mapping: dict[str, str | None],
               year: int, month: int, tz: str, step: float,
               holidays: dict[date, str]) -> MonthResult:
    """events: id computo -> eventi; mapping: id computo -> chiave riga (più computi possono
    andare nella stessa riga: si uniscono gli orari)."""
    empty = events_to_frame([], tz)
    groups: dict[str, list[str]] = {}
    for cid, key in mapping.items():
        if key:
            groups.setdefault(key, []).append(cid)
    rows, raw_sum, all_ev = {}, None, []
    for key, ids in groups.items():
        frames = [events[i] for i in ids if i in events and not events[i].empty]
        ev = pd.concat(frames, ignore_index=True) if frames else empty
        all_ev += frames
        daily = rep.daily_hours(ev, year, month, tz, step, holidays)
        rows[key] = daily
        raw_sum = daily["hours_raw"] if raw_sum is None else raw_sum + daily["hours_raw"]
    overlap, off = [], []
    if rows:
        union = rep.daily_hours(pd.concat(all_ev, ignore_index=True) if all_ev else empty,
                                year, month, tz, 0.0, holidays)
        overlap = list(union.loc[raw_sum - union["hours_raw"] > 1e-6, "date"])
        busy = union[(union["hours_raw"] > 0) & union["non_working"]]
        off = [(r.date, r.holiday or r.weekday) for r in busy.itertuples()]
    return MonthResult(rows, overlap, off)
