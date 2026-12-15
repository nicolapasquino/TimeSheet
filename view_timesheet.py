"""Pagina Timesheet: ore al giorno sul progetto, su altri progetti e in attività ordinarie."""
from __future__ import annotations

import calendar
from datetime import date, datetime, timedelta

import pandas as pd
import streamlit as st

import common as c
import computi as cp
import grid_html
import reporting as rep

ROUNDING = {"Nessuno": 0.0, "Mezz'ora": 0.5, "Ora intera": 1.0}


def _titles_table(t: pd.DataFrame) -> None:
    if t.empty:
        st.caption("Nessun evento a orario nel mese.")
        return
    st.dataframe(t.assign(Ore=t["Ore"].map(lambda h: rep.fmt_hours(h, "0"))), hide_index=True)


def _voci(ev: pd.DataFrame) -> pd.DataFrame:
    """Voci (calendario + titolo) di un insieme di eventi a orario, con eventi e ore."""
    t = ev[~ev["all_day"]]
    if t.empty:
        return pd.DataFrame({"Calendario": [], "Voce": [], "Eventi": [], "Ore": []})
    h = (t["end"] - t["start"]).dt.total_seconds() / 3600
    out = (t.assign(_h=h).groupby(["calendar", "title"])
           .agg(Eventi=("id", "size"), Ore=("_h", "sum")).reset_index()
           .rename(columns={"calendar": "Calendario", "title": "Voce"}))
    return out.sort_values(["Calendario", "Ore"], ascending=[True, False], ignore_index=True)


def _days(n: int) -> str:
    return f"{n} giorno" if n == 1 else f"{n} giorni"


def render() -> None:
    ctx = c.get_ctx()
    ss = st.session_state
    cfg = cp.load_config()
    today = datetime.now(c.TZ).date()
    month_start = today.replace(day=1)
    month_end = today.replace(day=calendar.monthrange(today.year, today.month)[1])
    for k, v in (("ts_project", ""), ("ts_period", (month_start, month_end)),
                 ("ts_mode", rep.MATCH_MODES[0]), ("ts_round", "Nessuno"), ("ts_zero", "Vuoto")):
        ss.setdefault(k, v)

    st.title("⏱️ Timesheet di progetto")
    if not ctx.active:
        st.info("Seleziona almeno un calendario nella barra laterale.")
        return
    col_p, col_d = st.columns([2, 1])
    col_p.text_input(
        "Progetto", key="ts_project", placeholder="es. SHINE_QC",
        help="Cercato nel titolo degli eventi di «Progetti Ricerca». "
             "Più alternative separate da | (es. MES&QT|MESQT).",
    )
    col_d.date_input(
        "Periodo", key="ts_period", format="DD/MM/YYYY",
        help="Giorno di inizio e di fine del conteggio, nello stesso mese. "
             "La griglia mostra comunque tutto il mese: i giorni fuori periodo restano vuoti.",
    )
    with st.expander("⚙️ Opzioni"):
        st.radio("Confronto nome progetto / titolo", rep.MATCH_MODES, horizontal=True, key="ts_mode",
                 help="«Parola intera» evita che SMART trovi anche TooSMART.")
        st.radio("Arrotondamento ore giornaliere", list(ROUNDING), horizontal=True, key="ts_round")
        st.radio("Giorni senza ore nella copia per Excel", ["Vuoto", "0"], horizontal=True, key="ts_zero")

    # ---- periodo di conteggio (dentro un solo mese)
    period = ss["ts_period"]
    if not isinstance(period, (tuple, list)) or len(period) != 2:
        st.info("Nel calendario del campo Periodo scegli anche il giorno di fine del conteggio.")
        return
    start, end = period
    if (start.year, start.month) != (end.year, end.month):
        st.warning(f"Il periodo deve essere compreso in un solo mese (hai scelto dal {start:%d/%m/%Y} "
                   f"al {end:%d/%m/%Y}): il timesheet è mensile.")
        return
    year, month = start.year, start.month
    ndays_month = calendar.monthrange(year, month)[1]
    full_month = start.day == 1 and end.day == ndays_month
    month_label = f"{c.MESI_ESTESI[month - 1]} {year}"
    period_label = month_label if full_month else f"dal {start:%d/%m} al {end:%d/%m/%Y}"
    when = f"a {month_label}" if full_month else period_label
    # eventi del solo periodo
    t_min = datetime.combine(start, datetime.min.time(), c.TZ)
    t_max = datetime.combine(end + timedelta(days=1), datetime.min.time(), c.TZ)
    project = ss["ts_project"].strip()

    def find(name: str) -> str | None:
        return ctx.find_calendar(name, among=ctx.active)

    def load(cid: str) -> pd.DataFrame:
        return c.fetch_frame(ctx, [cid], t_min, t_max)

    results = {comp.id: cp.computo_events(comp, find, load, project, ss["ts_mode"], c.TZ_NAME)
               for comp in cfg.computi}
    for comp in cfg.computi:
        if results[comp.id].missing:
            st.warning(f"{comp.nome}: calendari non caricati ({', '.join(results[comp.id].missing)}). "
                       "Aggiungili nella barra laterale.")

    proj = next((comp for comp in cfg.computi if comp.uses_project), None)
    pr_cal = next((cid for f in (proj.fonti if proj else []) for n in f.calendari if (cid := find(n))), None)
    pr_titles = rep.titles_summary(load(pr_cal)[lambda d: d["response"] != "declined"]) if pr_cal else None

    if proj and not project:
        st.info(f"Inserisci il nome del progetto. Voci presenti in «Progetti Ricerca» {when}:")
        if pr_titles is not None:
            _titles_table(pr_titles)
        return
    no_project_events = bool(proj and results[proj.id].events.empty and pr_cal)

    # ---- ore giornaliere per riga
    holidays = rep.italian_holidays(year, c.setting("patrono"))
    step = ROUNDING[ss["ts_round"]]
    res = cp.month_rows({k: r.events for k, r in results.items()},
                        {comp.id: comp.id for comp in cfg.computi},
                        year, month, c.TZ_NAME, step, holidays)
    # tutti i giorni del mese restano; fuori periodo: ore azzerate e celle vuote
    rows = {comp.nome: rep.apply_period(res.rows[comp.id], start, end) for comp in cfg.computi}
    overlap_days = [d for d in res.overlap_days if start <= d <= end]
    off_days = [(d, w) for d, w in res.off_days if start <= d <= end]
    first = next(iter(rows.values()))
    ndays = len(first)
    total = sum(d["hours"] for d in rows.values())

    st.subheader(f"{project} · {period_label}" if project else period_label.capitalize())
    cols = st.columns(len(rows) + 1)
    for col, (name, daily) in zip(cols, rows.items()):
        days = int((daily["hours"] > 0).sum())
        col.metric(name, rep.fmt_hours(daily["hours"].sum(), "0") + " h", _days(days), delta_color="off")
    cols[-1].metric("Totale", rep.fmt_hours(total.sum(), "0") + " h", _days(int((total > 0).sum())),
                    delta_color="off")

    if no_project_events:
        st.warning(f"Nessun evento corrisponde a «{project}» ({ss['ts_mode'].lower()}) {when}. "
                   "Se il nome è sbagliato, le sue ore finiscono tra gli altri progetti: controlla le voci "
                   "di «Progetti Ricerca» in fondo alla pagina.")
    elif proj:
        inc = rep.titles_summary(results[proj.id].events)
        st.markdown(
            '<span style="opacity:.7">Voci del progetto: '
            + " · ".join(f"{c.md_safe(v)} ({rep.fmt_hours(h, '0')} h)" for v, h in zip(inc["Voce"], inc["Ore"]))
            + "</span>", unsafe_allow_html=True,
        )
    n_all_day = sum(int(r.events["all_day"].sum()) for r in results.values())
    if n_all_day:
        st.info(f"{n_all_day} eventi «tutto il giorno» ignorati: non hanno un orario.")
    if overlap_days:
        st.warning("Sovrapposizioni tra righe diverse (stesse ore in due righe): "
                   + ", ".join(f"{d:%d/%m}" for d in overlap_days))
    if off_days:
        st.warning("Ore in giorni non lavorativi: "
                   + ", ".join(f"{d:%d/%m} ({w})" for d, w in off_days))
    raw_total = sum(d["hours_raw"].sum() for d in rows.values())
    if step and abs(total.sum() - raw_total) > 1e-9:
        st.caption(f"Totale senza arrotondamento: {rep.fmt_hours(raw_total, '0')} h")

    # ---- griglia del mese con pulsante «Copia» per ogni riga
    zero = "" if ss["ts_zero"] == "Vuoto" else "0"
    dark = getattr(getattr(st.context, "theme", None), "type", None) == "dark"
    st.html(grid_html.render(rows, zero, dark), unsafe_allow_javascript=True)
    legend = f"{ndays} giorni · grigio: sabato e domenica · rosso: festività · "
    if not full_month:
        legend += "tratteggio: fuori periodo (celle vuote) · "
    st.caption(legend + f"📋 Copia: copia le ore della riga ({ndays} celle); in Excel seleziona "
               "la cella del giorno 1 della riga corrispondente e incolla.")

    # ---- verifica
    with st.expander("🔎 Voci incluse in ciascuna riga"):
        for comp in cfg.computi:
            st.markdown(f"**{comp.nome}** — " + "; ".join(f.describe() for f in comp.fonti))
            _titles_table(_voci(results[comp.id].events))

    tags = {comp.nome: comp.sigla or comp.nome[:2].upper() for comp in cfg.computi}
    detail = pd.DataFrame({
        "Data": [f"{d:%d/%m/%Y}" for d in first["date"]],
        "Giorno": first["weekday"],
        "Festività": first["holiday"],
        "Nel periodo": ["sì" if x else "no" for x in first["in_period"]],
        **{name: [rep.fmt_hours(h) for h in daily["hours"]] for name, daily in rows.items()},
        "Totale": [rep.fmt_hours(h) for h in total],
        "Eventi": [" · ".join(f"[{tags[n]}] {d.at[i, 'activities']}" for n, d in rows.items()
                              if d.at[i, "activities"]) for i in range(ndays)],
    })
    st.markdown("**Dettaglio giorni con ore** — " + ", ".join(f"[{t}] {n}" for n, t in tags.items()))
    st.dataframe(detail[total > 0].drop(columns=["Festività", "Nel periodo"]), hide_index=True,
                 column_config={"Eventi": st.column_config.TextColumn(width="large")})
    st.download_button(
        "⬇️ Scarica CSV del mese",
        detail.assign(**{n: [rep.fmt_hours(h, "0") if ok else "" for h, ok in zip(d["hours"], d["in_period"])]
                         for n, d in rows.items()},
                      Totale=[rep.fmt_hours(h, "0") if ok else "" for h, ok in zip(total, first["in_period"])])
        .to_csv(index=False, sep=";").encode("utf-8-sig"),
        file_name=f"timesheet_{project.replace('|', '_').replace(' ', '_')}_{start:%Y%m%d}_{end:%Y%m%d}.csv",
        mime="text/csv",
    )

    if pr_titles is not None:
        with st.expander(f"Tutte le voci di «Progetti Ricerca» {when}"):
            _titles_table(pr_titles)
