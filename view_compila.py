"""Pagina Compila file: carica il timesheet Excel, associa i computi orari alle righe, scarica il file."""
from __future__ import annotations

import calendar
import hashlib
from datetime import date, datetime
from pathlib import Path

import pandas as pd
import streamlit as st

import common as c
import computi as cp
import excel_timesheet as xt
import reporting as rep
from view_timesheet import ROUNDING

NONE = "__none__"
MESI_CAP = [m.capitalize() for m in c.MESI_ESTESI]


@st.cache_data(show_spinner="Analizzo il file…", max_entries=5)
def _analyze(data: bytes) -> list[xt.Block]:
    return xt.analyze(data)


def _on_upload() -> None:
    ss = st.session_state
    for k in ("cf_bytes", "cf_name", "cf_output"):
        ss.pop(k, None)
    f = ss.get("cfu_file")
    if f is not None:
        ss["cf_bytes"], ss["cf_name"] = f.getvalue(), f.name


def reminder(cfg: cp.Config, expanded: bool = False) -> None:
    """Promemoria dei criteri di calcolo (da rivedere) definiti in computi.toml."""
    pending = cfg.pending()
    title = (f"📌 Promemoria: rivedi i criteri di calcolo ({len(pending)} da rivedere)"
             if pending else "✅ Criteri di calcolo (rivisti)")
    with st.expander(title, expanded=expanded):
        st.markdown(f"**Criteri comuni** — {'✅ rivisti' if cfg.generali_rivisti else '📌 da rivedere'}")
        st.markdown("\n".join(f"- {d}" for d in cfg.dubbi_generali))
        for comp in cfg.computi:
            st.markdown(
                f"**{comp.nome}** — {'✅ rivisto' if comp.rivisto else '📌 da rivedere'}  \n"
                f"{comp.criterio}  \nFonti: " + "; ".join(f.describe() for f in comp.fonti)
                + ("\n" + "\n".join(f"- {d}" for d in comp.dubbi) if comp.dubbi else "")
            )
        st.caption("Criteri e nuovi computi si modificano in `computi.toml`; "
                   "imposta `rivisto = true` per i punti verificati.")


def render() -> None:
    ctx = c.get_ctx()
    ss = st.session_state
    cfg = cp.load_config()
    for k, v in (("ts_project", ""), ("ts_mode", rep.MATCH_MODES[0]),
                 ("ts_round", "Nessuno"), ("ts_zero", "Vuoto"), ("cf_overwrite", True)):
        ss.setdefault(k, v)

    st.title("📥 Compila il file timesheet")
    reminder(cfg)
    st.text_input("Progetto", key="ts_project", placeholder="es. SHINE_QC",
                  help="Cercato nel titolo degli eventi (stesso campo della pagina Timesheet).")
    st.file_uploader("Carica il file Excel da compilare", type=["xlsx", "xlsm"],
                     key="cfu_file", on_change=_on_upload)
    if not ss.get("cf_bytes"):
        st.info("Carica il file: l'app trova i blocchi mensili (righe con i giorni 1–31) "
                "e le righe delle attività, poi ti chiede dove inserire ciascun computo orario.")
        return
    data, name = ss["cf_bytes"], ss["cf_name"]
    fid = hashlib.sha1(data).hexdigest()[:10]
    col_n, col_x = st.columns([4, 1])
    col_n.caption(f"📄 {name}")
    if col_x.button("Rimuovi", key="cfb_remove"):
        _on_upload()
        st.rerun()

    try:
        blocks = _analyze(data)
    except Exception as e:  # noqa: BLE001
        st.error(f"Non riesco a leggere il file ({e}). Salvalo come .xlsx e riprova.")
        return
    if not blocks:
        st.error("Non ho trovato righe con i giorni 1–31 (numeri o date in celle consecutive).")
        return

    # ============================================================ 1. periodo e mesi
    st.subheader("1 · Periodo e mesi da compilare")
    today = datetime.now(c.TZ).date()
    known = sorted((b.year, b.month) for b in blocks if b.month and b.year)
    if known:
        p_start = date(known[0][0], known[0][1], 1)
        p_end = date(known[-1][0], known[-1][1], calendar.monthrange(*known[-1])[1])
    else:
        p_start = today.replace(day=1)
        p_end = today.replace(day=calendar.monthrange(today.year, today.month)[1])
    k_period = f"cf_period_{fid}"
    ss.setdefault(k_period, (p_start, p_end))
    st.date_input(
        "Periodo di rendicontazione", key=k_period, format="DD/MM/YYYY",
        help="Inizio e fine del conteggio; può comprendere più mesi. Nei giorni fuori periodo le ore "
             "non si contano: con «Sovrascrivi i valori già presenti» le loro celle vengono svuotate.",
    )
    period = ss[k_period]
    if not isinstance(period, (tuple, list)) or len(period) != 2:
        st.info("Nel calendario del campo Periodo scegli anche il giorno di fine.")
        return
    start, end = period

    def month_span(y: int, m: int) -> tuple[date, date]:
        return date(y, m, 1), date(y, m, calendar.monthrange(y, m)[1])

    def in_period_label(y, m) -> str:
        if not (y and m):
            return "—"
        a, b = month_span(int(y), int(m))
        if b < start or a > end:
            return "no"
        lo, hi = max(a, start), min(b, end)
        if (lo, hi) == (a, b):
            return "sì"
        return f"dal {lo:%d/%m}" if hi == b else (f"fino al {hi:%d/%m}" if lo == a else f"dal {lo:%d/%m} al {hi:%d/%m}")

    base = pd.DataFrame({
        "Compila": [bool(b.month and b.year and date(b.year, b.month, 1) <= today
                         and in_period_label(b.year, b.month) != "no") for b in blocks],
        "Foglio": [b.sheet for b in blocks],
        "Riga giorni": [b.header_row for b in blocks],
        "Mese": [MESI_CAP[b.month - 1] if b.month else None for b in blocks],
        "Anno": pd.array([b.year for b in blocks], dtype="Int64"),
        "Nel periodo": [in_period_label(b.year, b.month) for b in blocks],
        "Rilevato da": [b.month_hint or "non trovato: indicalo tu" for b in blocks],
    })
    edited = st.data_editor(
        base, key=f"cfe_months_{fid}_{start:%Y%m%d}_{end:%Y%m%d}", hide_index=True,
        disabled=["Foglio", "Riga giorni", "Nel periodo", "Rilevato da"],
        column_config={
            "Mese": st.column_config.SelectboxColumn(options=MESI_CAP),
            "Anno": st.column_config.NumberColumn(min_value=2000, max_value=2100, step=1, format="%d"),
        },
    )
    chosen, outside = [], []
    for i, r in edited.iterrows():
        if not (r["Compila"] and r["Mese"] in MESI_CAP and pd.notna(r["Anno"])):
            continue
        m, y = MESI_CAP.index(r["Mese"]) + 1, int(r["Anno"])
        a, b = month_span(y, m)
        if b < start or a > end:
            outside.append(f"{MESI_CAP[m - 1]} {y}")
        else:
            chosen.append((blocks[i], m, y))
    if outside:
        st.warning("Mesi fuori dal periodo, non verranno compilati: " + ", ".join(outside))
    st.caption(f"Mesi da compilare: {len(chosen)} su {len(blocks)}. Correggi mese/anno se non sono "
               "stati riconosciuti. Cambiando il periodo la tabella torna alle scelte predefinite.")

    # ============================================================ 2. righe
    st.subheader("2 · Dove inserire le ore")
    scope = [b for b, _, _ in chosen] or blocks
    labels: dict[str, str] = {}
    presence: dict[str, int] = {}
    for b in scope:
        for r in b.rows:
            if r.writable:
                labels.setdefault(r.key, r.label)
                presence[r.key] = presence.get(r.key, 0) + 1
    options = list(labels.items())

    def row_label(k: str) -> str:
        if k == NONE:
            return "— non inserire —"
        n = presence.get(k, 0)
        return labels.get(k, k) + ("" if n == len(scope) else f"  (in {n}/{len(scope)} mesi)")

    project = ss["ts_project"].strip()

    def find(name_: str) -> str | None:
        return ctx.find_calendar(name_, among=ctx.active)

    used: set[str] = set()
    mapping = {}
    for comp in cfg.computi:
        k_row = f"cf_row_{comp.id}_{fid}"
        extra = project.split("|") if comp.uses_project else []
        ss.setdefault(k_row, cp.suggest_row(comp, options, used, extra) or NONE)
        if ss[k_row] not in labels:
            ss[k_row] = NONE
        fonti = []
        for f in comp.fonti:
            cid = next((x for n in f.calendari if (x := find(n))), None)
            fonti.append(f.describe() if cid else f"⚠️ {' / '.join(f.calendari)}: non caricato")
        st.selectbox(f"{comp.nome}" + ("" if comp.rivisto else " 📌"), [NONE, *labels],
                     key=k_row, format_func=row_label, help="Fonti: " + "; ".join(fonti))
        if any(x.startswith("⚠️") for x in fonti):
            st.caption(" · ".join(x for x in fonti if x.startswith("⚠️"))
                       + " — aggiungilo nella barra laterale.")
        if ss[k_row] != NONE:
            used.add(ss[k_row])
        mapping[comp.id] = None if ss[k_row] == NONE else ss[k_row]

    with st.expander("⚙️ Opzioni di calcolo e scrittura"):
        st.radio("Confronto nome progetto / titolo", rep.MATCH_MODES, horizontal=True, key="ts_mode")
        st.radio("Arrotondamento ore giornaliere", list(ROUNDING), horizontal=True, key="ts_round")
        st.radio("Giorni senza ore", ["Vuoto", "0"], horizontal=True, key="ts_zero")
        st.checkbox("Sovrascrivi i valori già presenti nelle righe compilate", key="cf_overwrite")

    # ============================================================ 3. anteprima
    st.subheader("3 · Anteprima e compilazione")
    active = [comp for comp in cfg.computi if mapping[comp.id]]
    if not chosen or not active:
        st.info("Seleziona almeno un mese e almeno una riga del file.")
        return
    if not project:
        st.warning("Inserisci il nome del progetto: serve per separare le ore del progetto da quelle "
                   "degli altri progetti.")
        return

    starts = [datetime(y, m, 1, tzinfo=c.TZ) for _, m, y in chosen]
    ends = [datetime(y + (m == 12), m % 12 + 1, 1, tzinfo=c.TZ) for _, m, y in chosen]

    def load(cid: str) -> pd.DataFrame:
        return c.fetch_frame(ctx, [cid], min(starts), max(ends))

    events = {comp.id: cp.computo_events(comp, find, load, project, ss["ts_mode"], c.TZ_NAME).events
              for comp in active}
    act_map = {comp.id: mapping[comp.id] for comp in active}
    keys = list(dict.fromkeys(k for k in act_map.values()))

    step, patrono = ROUNDING[ss["ts_round"]], c.setting("patrono")
    preview, writes = [], []
    for blk, m, y in chosen:
        res = cp.month_rows(events, act_map, y, m, c.TZ_NAME, step, rep.italian_holidays(y, patrono))
        rec = {"Mese": f"{MESI_CAP[m - 1]} {y}", "Foglio": blk.sheet, "Nel periodo": in_period_label(y, m)}
        notes = []
        for k in keys:
            daily = rep.apply_period(res.rows[k], start, end)
            row = blk.find_row(k)
            if row is None:
                rec[labels[k]] = "riga assente"
                notes.append(f"riga «{labels[k]}» non trovata")
                continue
            rec[labels[k]] = rep.fmt_hours(daily["hours"].sum(), "0")
            inside = dict(zip((d.day for d in daily["date"]), daily["in_period"]))
            writes.append(xt.Write(
                blk.sheet, row.row, blk.day_cols,
                {d.day: h for d, h, ok in zip(daily["date"], daily["hours"], daily["in_period"]) if ok},
                {day for day, ok in inside.items() if not ok},
            ))
            if missing := [d.day for d in daily["date"] if d.day not in blk.day_cols]:
                notes.append(f"giorni {missing} assenti nell'intestazione")
        overlap = [d for d in res.overlap_days if start <= d <= end]
        off = [(d, w) for d, w in res.off_days if start <= d <= end]
        if overlap:
            notes.append("sovrapposizioni tra righe: " + ", ".join(f"{d:%d/%m}" for d in overlap))
        if off:
            notes.append("ore in giorni non lavorativi: " + ", ".join(f"{d:%d/%m} ({w})" for d, w in off))
        rec["Avvisi"] = " · ".join(notes)
        preview.append(rec)
    st.dataframe(pd.DataFrame(preview), hide_index=True,
                 column_config={"Avvisi": st.column_config.TextColumn(width="large")})
    st.caption(f"Ore totali per mese e riga, contate solo dal {start:%d/%m/%Y} al {end:%d/%m/%Y}. "
               "Giorni fuori periodo: con «Sovrascrivi i valori già presenti» le celle vengono svuotate, "
               "altrimenti restano come sono. Il dettaglio giornaliero è nella pagina Timesheet.")

    zero_blank, overwrite = ss["ts_zero"] == "Vuoto", ss["cf_overwrite"]
    signature = hashlib.sha1(repr((fid, [(w.sheet, w.row, sorted(w.values.items()), sorted(w.clear_days))
                                         for w in writes], zero_blank, overwrite)).encode()).hexdigest()
    if st.button("✍️ Compila il file", type="primary", key="cfb_fill"):
        out, report = xt.fill(data, writes, zero_blank=zero_blank, overwrite=overwrite,
                              keep_vba=name.lower().endswith(".xlsm"))
        p = Path(name)
        ss["cf_output"] = (signature, out, f"{p.stem}_compilato{p.suffix}", report)
    result = ss.get("cf_output")
    if result and result[0] == signature:
        _, out, out_name, report = result
        skipped = {k: v for k, v in report.items()
                   if k not in ("scritte", "svuotate fuori periodo") and v}
        st.success(f"Celle aggiornate: {report['scritte']}"
                   + (f" · svuotate fuori periodo: {report['svuotate fuori periodo']}"
                      if report["svuotate fuori periodo"] else "")
                   + ("" if not skipped else " · non toccate: "
                      + ", ".join(f"{v} {k}" for k, v in skipped.items())))
        st.download_button("⬇️ Scarica il file compilato", out, file_name=out_name,
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           type="primary", key="cfb_download")
        st.caption("All'apertura Excel ricalcola i totali. Controlla il file prima di consegnarlo: "
                   "eventuali forme o grafici presenti nell'originale potrebbero non essere conservati.")
    elif result:
        st.caption("Hai cambiato impostazioni: premi di nuovo «Compila il file».")
