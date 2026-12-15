"""Il mio Google Calendar — web app Streamlit (sola lettura).

Avvio:  streamlit run app.py
Pagine: Timesheet di progetto (default) · Compila file · Agenda
"""
from __future__ import annotations

import hashlib

import streamlit as st

import auth
import calendar_api as gcal
import common as c
import computi as cp
import view_agenda
import view_compila
import view_timesheet

st.set_page_config(page_title="Il mio calendario", page_icon="📅", layout="wide")

# Numero di versione: primo elemento della barra laterale, in tutte le pagine (anche prima del login)
st.sidebar.markdown(f"**📅 Timesheet** &nbsp; `v{c.VERSION}`")

# ================================================================ autenticazione
if not auth.is_configured():
    st.error(
        "Credenziali OAuth mancanti: crea `.streamlit/secrets.toml` partendo da "
        "`secrets.toml.example` (vedi README)."
    )
    st.stop()

auth.handle_oauth_callback()
creds = auth.get_credentials()
if creds is None:
    st.title("📅 Il mio Google Calendar")
    st.write("Accedi con il tuo account Google per consultare i calendari (sola lettura).")
    auth.login_button()
    st.stop()

service = gcal.build_service(creds)
account = hashlib.sha256((creds.refresh_token or creds.token or "").encode()).hexdigest()[:16]
calendars = c.api_call(c.load_calendars, service, account)
st.session_state["_ctx"] = c.Ctx(service=service, account=account, calendars=calendars)
c.keep_widget_state("app_", "ts_", "ag_", "cf_")

# ================================================================ navigazione
PAGES = [
    st.Page(view_timesheet.render, title="Timesheet progetto", icon="⏱️",
            url_path="timesheet", default=True),
    st.Page(view_compila.render, title="Compila file", icon="📥", url_path="compila"),
    st.Page(view_agenda.render, title="Agenda", icon="🗓️", url_path="agenda"),
]
# menu delle pagine disegnato a mano, così sta sotto il numero di versione
pages = st.navigation(PAGES, position="hidden")

with st.sidebar:
    for p in PAGES:
        st.page_link(p)
    st.divider()
    ctx = c.get_ctx()
    if ctx.primary:
        st.caption(f"Connesso come **{ctx.primary['id']}**")

    # ---- calendari da cui caricare gli eventi (predefiniti + eventuali altri)
    defaults, missing = ctx.resolve(c.setting("calendari_predefiniti", c.DEFAULT_CALENDARS))
    if not defaults and ctx.primary:
        defaults = [ctx.primary["id"]]
    ordered = defaults + [cid for cid in ctx.cal_by_id if cid not in defaults]
    ss = st.session_state
    ss.setdefault("app_cals", defaults)
    ss["app_cals"] = [cid for cid in ss["app_cals"] if cid in ctx.cal_by_id]
    st.multiselect("Calendari", ordered, key="app_cals", format_func=ctx.cal_name,
                   help="Eventi caricati solo da questi calendari. Aggiungi gli altri dalla lista.")
    if missing:
        st.caption("Predefiniti non trovati: " + ", ".join(f"«{m}»" for m in missing))
    if ss["app_cals"] != defaults:
        st.button("↺ Solo predefiniti", width="stretch",
                  on_click=lambda: ss.__setitem__("app_cals", defaults))
    ctx.active = [cid for cid in ordered if cid in ss["app_cals"]]
    b1, b2 = st.columns(2)
    if b1.button("🔄 Aggiorna", width="stretch", help="Rilegge i dati da Google"):
        c.clear_cache()
        st.rerun()
    if b2.button("Esci", width="stretch"):
        auth.logout()
        st.rerun()
    for notice in auth.security_notices():
        st.error(f"🔓 **Sicurezza**: {notice}")
    if pending := cp.load_config().pending():
        st.warning("📌 **Promemoria**: rivedi i criteri di calcolo — " + ", ".join(pending)
                   + ". Dettagli nella pagina *Compila file*.")
    st.divider()

pages.run()
