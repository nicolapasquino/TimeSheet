"""Accesso a Google Calendar API v3 ed elaborazione degli eventi (senza dipendenze da Streamlit)."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
from googleapiclient.discovery import build

COLUMNS = [
    "start", "end", "all_day", "title", "calendar", "color", "location",
    "description", "response", "busy", "link", "id", "calendar_id",
]


# ---------------------------------------------------------------- API
def build_service(creds):
    return build("calendar", "v3", credentials=creds, cache_discovery=False)


def account_email(service) -> str:
    """Indirizzo dell'account collegato: è l'id del suo calendario principale."""
    return service.calendars().get(calendarId="primary").execute()["id"]


def list_calendars(service) -> list[dict]:
    """Tutti i calendari dell'utente (calendarList), con paginazione."""
    items, token = [], None
    while True:
        resp = service.calendarList().list(pageToken=token).execute()
        items += resp.get("items", [])
        token = resp.get("nextPageToken")
        if not token:
            return items


def list_events(service, calendar_id: str, time_min: str, time_max: str, tz: str) -> list[dict]:
    """Eventi (ricorrenze espanse) che si sovrappongono a [time_min, time_max), RFC3339."""
    items, token = [], None
    while True:
        resp = service.events().list(
            calendarId=calendar_id, timeMin=time_min, timeMax=time_max,
            singleEvents=True, orderBy="startTime", timeZone=tz,
            maxResults=2500, pageToken=token,
        ).execute()
        items += resp.get("items", [])
        token = resp.get("nextPageToken")
        if not token:
            return items


# ---------------------------------------------------------------- elaborazione
def _parse_when(w: dict, tz: ZoneInfo) -> tuple[datetime, bool]:
    if "dateTime" in w:
        return datetime.fromisoformat(w["dateTime"].replace("Z", "+00:00")), False
    return datetime.combine(date.fromisoformat(w["date"]), time.min, tz), True


def _my_response(ev: dict) -> str:
    for a in ev.get("attendees", []):
        if a.get("self"):
            return a.get("responseStatus", "")
    return ""


def events_to_frame(batches: list[tuple[dict, list[dict]]], tz: str) -> pd.DataFrame:
    """batches = [(voce di calendarList, [eventi]), ...] -> DataFrame ordinato per inizio."""
    zi = ZoneInfo(tz)
    rows = []
    for cal, events in batches:
        cal_name = cal.get("summaryOverride") or cal.get("summary", cal.get("id", ""))
        for ev in events:
            if ev.get("status") == "cancelled":
                continue
            start, all_day = _parse_when(ev["start"], zi)
            end, _ = _parse_when(ev["end"], zi)
            rows.append({
                "start": start, "end": end, "all_day": all_day,
                "title": ev.get("summary", "(senza titolo)"),
                "calendar": cal_name, "color": cal.get("backgroundColor", "#888888"),
                "location": ev.get("location", ""), "description": ev.get("description", ""),
                "response": _my_response(ev),
                "busy": ev.get("transparency") != "transparent",
                "link": ev.get("htmlLink", ""), "id": ev.get("id", ""),
                "calendar_id": cal.get("id", ""),
            })
    df = pd.DataFrame(rows, columns=COLUMNS)
    for col in ("start", "end"):
        df[col] = pd.to_datetime(df[col], utc=True).dt.tz_convert(tz)
    df["all_day"] = df["all_day"].astype(bool)
    df["busy"] = df["busy"].astype(bool)
    return df.sort_values(["start", "all_day"], ascending=[True, False], ignore_index=True)


def union_hours(intervals) -> float:
    """Ore coperte dall'unione di intervalli (start, end): le sovrapposizioni contano una volta."""
    total, cur_s, cur_e = timedelta(), None, None
    for s, e in sorted(intervals):
        if e <= s:
            continue
        if cur_e is None or s > cur_e:
            if cur_e is not None:
                total += cur_e - cur_s
            cur_s, cur_e = s, e
        else:
            cur_e = max(cur_e, e)
    if cur_e is not None:
        total += cur_e - cur_s
    return total.total_seconds() / 3600


def busy_hours(df: pd.DataFrame, t_min: datetime, t_max: datetime) -> float:
    """Ore occupate nell'intervallo: unione degli eventi a orario, 'occupato', non rifiutati."""
    # Timestamp pandas: le differenze sono calcolate in UTC (corrette anche al cambio d'ora)
    t_min, t_max = pd.Timestamp(t_min), pd.Timestamp(t_max)
    sel = df[~df["all_day"] & df["busy"] & (df["response"] != "declined")]
    return union_hours((max(s, t_min), min(e, t_max)) for s, e in zip(sel["start"], sel["end"]))
