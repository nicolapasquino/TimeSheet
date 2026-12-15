"""Pagina Agenda: eventi di più calendari in un periodo, con indicatori e tabella."""
from __future__ import annotations

import html
from datetime import datetime, time, timedelta

import streamlit as st

import calendar_api as gcal
import common as c


def render() -> None:
    ctx = c.get_ctx()
    ss = st.session_state
    today = datetime.now(c.TZ).date()
    ss.setdefault("ag_period", (today, today + timedelta(days=6)))
    ss.setdefault("ag_query", "")
    ss.setdefault("ag_hide_declined", True)

    with st.sidebar:
        st.date_input("Periodo", format="DD/MM/YYYY", key="ag_period")
        st.text_input("Cerca", placeholder="titolo, luogo, descrizione…", key="ag_query")
        st.toggle("Nascondi eventi rifiutati", key="ag_hide_declined")

    period, selected = ss.ag_period, ctx.active
    if not isinstance(period, tuple) or len(period) != 2:
        st.info("Seleziona la data di inizio e quella di fine.")
        return
    start_d, end_d = period
    st.title("🗓️ Agenda")
    st.caption(f"{c.fmt_day(start_d)} → {c.fmt_day(end_d)} · fuso orario {c.TZ_NAME}")
    if not selected:
        st.info("Seleziona almeno un calendario nella barra laterale.")
        return

    t_min = datetime.combine(start_d, time.min, c.TZ)
    t_max = datetime.combine(end_d + timedelta(days=1), time.min, c.TZ)
    df = c.fetch_frame(ctx, selected, t_min, t_max)
    if ss.ag_hide_declined:
        df = df[df["response"] != "declined"]
    if q := ss.ag_query.strip():
        mask = (
            df["title"].str.contains(q, case=False, regex=False)
            | df["location"].str.contains(q, case=False, regex=False)
            | df["description"].str.contains(q, case=False, regex=False)
        )
        df = df[mask]
    if df.empty:
        st.info("Nessun evento nel periodo selezionato.")
        return

    # ---- indicatori
    upcoming = df[(~df["all_day"]) & (df["start"] >= datetime.now(c.TZ))]
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Eventi", len(df))
    m2.metric("Ore occupate", f"{gcal.busy_hours(df, t_min, t_max):.1f}".replace(".", ","))
    m3.metric("Giorni con impegni", df["start"].dt.date.nunique())
    if not upcoming.empty:
        nxt = upcoming.iloc[0]
        m4.metric("Prossimo", nxt["start"].strftime("%d/%m %H:%M"), nxt["title"][:40], delta_color="off")

    tab_agenda, tab_table = st.tabs(["🗓️ Giorno per giorno", "📋 Tabella"])
    with tab_agenda:
        for day, g in df.groupby(df["start"].dt.date, sort=True):
            st.markdown(f"#### {c.fmt_day(day).capitalize()}")
            lines = []
            for r in g.itertuples():
                if r.all_day:
                    days = (r.end - r.start).days
                    when = "Tutto il giorno" + (
                        f" (fino al {(r.end - timedelta(days=1)):%d/%m})" if days > 1 else ""
                    )
                elif r.end.date() != r.start.date():
                    when = f"{r.start:%H:%M} → {r.end:%d/%m %H:%M}"
                else:
                    when = f"{r.start:%H:%M}–{r.end:%H:%M}"
                title = c.md_safe(r.title)
                if r.link:
                    title = f'<a href="{html.escape(r.link, quote=True)}" target="_blank">{title}</a>'
                extra = f" · 📍 {c.md_safe(r.location)}" if r.location else ""
                if r.response == "tentative":
                    extra += " · ❔ forse"
                lines.append(
                    f'<span style="color:{html.escape(r.color)}">●</span> <b>{when}</b>&nbsp; '
                    f'{title} <span style="opacity:.6">· {c.md_safe(r.calendar)}{extra}</span>'
                )
            st.markdown("<br>".join(lines), unsafe_allow_html=True)

    with tab_table:
        table = df.assign(
            start=df["start"].dt.tz_localize(None), end=df["end"].dt.tz_localize(None)
        )[["start", "end", "all_day", "title", "calendar", "location", "link"]]
        st.dataframe(
            table, hide_index=True,
            column_config={
                "start": st.column_config.DatetimeColumn("Inizio", format="DD/MM/YYYY HH:mm"),
                "end": st.column_config.DatetimeColumn("Fine", format="DD/MM/YYYY HH:mm"),
                "all_day": st.column_config.CheckboxColumn("Tutto il giorno"),
                "title": "Titolo", "calendar": "Calendario", "location": "Luogo",
                "link": st.column_config.LinkColumn("Apri", display_text="↗"),
            },
        )
        st.download_button(
            "⬇️ Scarica CSV",
            table.to_csv(index=False, sep=";").encode("utf-8-sig"),
            file_name=f"eventi_{start_d:%Y%m%d}_{end_d:%Y%m%d}.csv",
            mime="text/csv",
        )
