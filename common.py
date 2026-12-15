"""Elementi condivisi tra le pagine: impostazioni, formattazione, cache delle chiamate API."""
from __future__ import annotations

import html
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st
from google.auth.exceptions import RefreshError
from googleapiclient.errors import HttpError

import auth
import calendar_api as gcal

VERSION = (Path(__file__).parent / "VERSION").read_text(encoding="utf-8").strip()

GIORNI = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"]
MESI = ["gen", "feb", "mar", "apr", "mag", "giu", "lug", "ago", "set", "ott", "nov", "dic"]
MESI_ESTESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio",
               "agosto", "settembre", "ottobre", "novembre", "dicembre"]


def setting(key: str, default=None):
    """Valore della sezione [app] di secrets.toml."""
    try:
        return st.secrets.get("app", {}).get(key, default)
    except Exception:
        return default


# Calendari caricati di default (gli altri si aggiungono dalla lista nella barra laterale)
DEFAULT_CALENDARS = ["Orario ufficiale corsi", "Corsi", "Didattica", "Università", "Progetti Ricerca"]

TZ_NAME = setting("timezone", "Europe/Rome")
TZ = ZoneInfo(TZ_NAME)


def fmt_day(d: date) -> str:
    return f"{GIORNI[d.weekday()]} {d.day} {MESI[d.month - 1]} {d.year}"


_MD_SPECIAL = {ord(c): f"&#{ord(c)};" for c in "*_`$[]~#|\\"}


def md_safe(s: str) -> str:
    """Testo sicuro dentro st.markdown con HTML (niente tag, né markdown/LaTeX involontari)."""
    return html.escape(s or "", quote=False).translate(_MD_SPECIAL)


# ---------------------------------------------------------------- contesto di sessione
@dataclass
class Ctx:
    service: object
    account: str
    calendars: list[dict]
    active: list[str] = field(default_factory=list)   # calendari scelti nella barra laterale
    cal_by_id: dict = field(init=False)

    def __post_init__(self):
        self.cal_by_id = {c["id"]: c for c in self.calendars}

    @property
    def primary(self) -> dict | None:
        return next((c for c in self.calendars if c.get("primary")), None)

    def cal_name(self, cal_id: str) -> str:
        c = self.cal_by_id.get(cal_id, {})
        return c.get("summaryOverride") or c.get("summary", cal_id)

    def find_calendar(self, name: str, among: list[str] | None = None) -> str | None:
        name = name.strip().casefold()
        ids = self.cal_by_id if among is None else among
        return next((cid for cid in ids if self.cal_name(cid).strip().casefold() == name), None)

    def resolve(self, names: list[str]) -> tuple[list[str], list[str]]:
        """Nomi di calendario -> (id trovati, senza duplicati; nomi non trovati)."""
        found, missing = [], []
        for n in dict.fromkeys(names):
            cid = self.find_calendar(n)
            if cid is None:
                missing.append(n)
            elif cid not in found:
                found.append(cid)
        return found, missing


def get_ctx() -> Ctx:
    return st.session_state["_ctx"]


# ---------------------------------------------------------------- API con cache
@st.cache_data(ttl=600, show_spinner="Carico i calendari…")
def load_calendars(_service, account: str) -> list[dict]:
    return gcal.list_calendars(_service)


@st.cache_data(ttl=300, show_spinner="Carico gli eventi…")
def load_events(_service, account: str, cal_id: str, t_min: str, t_max: str, tz: str) -> list[dict]:
    return gcal.list_events(_service, cal_id, t_min, t_max, tz)


def clear_cache() -> None:
    load_calendars.clear()
    load_events.clear()


def api_call(fn, *args):
    try:
        return fn(*args)
    except RefreshError:
        auth.logout(revoke=False)
        st.rerun()
    except HttpError as e:
        st.error(f"Errore Google Calendar API ({e.resp.status}): {getattr(e, 'reason', e)}")
        st.stop()
    except Exception as e:  # rete assente, proxy, timeout…
        st.error(f"Impossibile contattare Google Calendar: {e}")
        st.stop()


def fetch_frame(ctx: Ctx, cal_ids: list[str], t_min: datetime, t_max: datetime) -> pd.DataFrame:
    batches = [
        (ctx.cal_by_id[cid], api_call(load_events, ctx.service, ctx.account, cid,
                                      t_min.isoformat(), t_max.isoformat(), TZ_NAME))
        for cid in cal_ids
    ]
    return gcal.events_to_frame(batches, TZ_NAME)


def keep_widget_state(*prefixes: str) -> None:
    """Conserva i valori dei widget quando si cambia pagina (Streamlit li cancellerebbe)."""
    for k in list(st.session_state.keys()):
        if isinstance(k, str) and k.startswith(prefixes):
            st.session_state[k] = st.session_state[k]
