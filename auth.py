"""Autenticazione OAuth 2.0 con Google per Streamlit (client di tipo "Applicazione web").

Flusso:
  1. l'utente clicca "Accedi con Google" e viene mandato alla pagina di consenso;
  2. Google reindirizza a `redirect_uri` con ?code=...&state=...;
  3. l'app scambia il codice con i token, controlla che l'account sia tra gli `utenti_ammessi`
     e (opzionalmente) salva i token in token.json.

Il ritorno da Google apre una nuova sessione Streamlit. Per riconoscerlo, lo `state` OAuth contiene
l'ora di creazione ed è firmato con il client secret, da cui si ricava anche il `code_verifier` PKCE:
il server non deve ricordare i login in corso, che quindi si annullano solo per scadenza.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import html
import os
import secrets
import time
from pathlib import Path
from urllib.parse import urlsplit

import requests
import streamlit as st
from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow

import calendar_api as gcal

# Google può restituire gli scope in ordine diverso o aggiungerne altri già concessi.
os.environ.setdefault("OAUTHLIB_RELAX_TOKEN_SCOPE", "1")

# Per estendere l'app (es. creare eventi) basta cambiare gli scope:
# al primo avvio il vecchio token viene scartato e viene richiesto un nuovo consenso.
SCOPES = ["https://www.googleapis.com/auth/calendar.readonly"]

TOKEN_FILE = Path(__file__).parent / "token.json"
_CREDS_KEY = "_google_creds"
_EMAIL_KEY = "_google_email"
_REJECTED_KEY = "_google_rejected"
LOGIN_TTL = 12 * 3600  # secondi entro cui completare un login dopo l'apertura della schermata di accesso


# ---------------------------------------------------------------- configurazione
def _config() -> dict | None:
    try:
        g = st.secrets["google"]
        return {k: g[k] for k in ("client_id", "client_secret", "redirect_uri")}
    except Exception:
        return None


def is_configured() -> bool:
    return _config() is not None


def _app_setting(key: str):
    try:
        return st.secrets.get("app", {}).get(key)
    except Exception:
        return None


def _persist() -> bool:
    """Token su disco solo con `persist_token = true` esplicito: se la riga manca vale false."""
    return _app_setting("persist_token") is True


def allowed_users() -> set[str] | None:
    """Indirizzi in `utenti_ammessi`; None se la riga manca (nessun filtro).

    Se la riga c'è ma è vuota o scritta male non entra nessuno.
    """
    value = _app_setting("utenti_ammessi")
    if value is None:
        return None
    if isinstance(value, str):
        value = [value]
    try:
        return {v.strip().casefold() for v in value if isinstance(v, str) and v.strip()}
    except TypeError:
        return set()


def security_notices() -> list[str]:
    """Avvisi per l'app pubblicata online con impostazioni adatte solo all'uso in locale."""
    cfg = _config()
    host = urlsplit(str(cfg["redirect_uri"])).hostname if cfg else None
    if host in (None, "localhost", "127.0.0.1", "::1"):
        return []
    out = []
    if _persist():
        out.append("`persist_token = true` in un'app online: chiunque apra l'indirizzo entra con il tuo "
                   "account, senza login. Imposta `persist_token = false` nei secrets.")
    if allowed_users() is None:
        out.append("`utenti_ammessi` manca nei secrets: può entrare qualsiasi account accettato da Google.")
    return out


def _flow(state: str | None = None, code_verifier: str | None = None) -> Flow:
    cfg = _config()
    client_config = {
        "web": {
            "client_id": cfg["client_id"],
            "client_secret": cfg["client_secret"],
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [cfg["redirect_uri"]],
        }
    }
    return Flow.from_client_config(
        client_config, scopes=SCOPES, state=state, redirect_uri=cfg["redirect_uri"],
        code_verifier=code_verifier, autogenerate_code_verifier=False,
    )


# ---------------------------------------------------------------- login in corso
def _sign(purpose: str, payload: str) -> str:
    key = str(_config()["client_secret"]).encode()
    digest = hmac.new(key, f"{purpose}|{payload}".encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def _new_login() -> tuple[str, str]:
    """(state, code_verifier) di un nuovo login: state = ora.casuale.firma."""
    payload = f"{int(time.time())}.{secrets.token_urlsafe(24)}"
    return f"{payload}.{_sign('state', payload)}", _sign("pkce", payload)


def _check_login(state: str | None) -> str | None:
    """code_verifier del login che ha generato `state`; None se non valido o scaduto."""
    payload, _, signature = (state or "").rpartition(".")
    if not hmac.compare_digest(signature.encode(), _sign("state", payload).encode()):
        return None
    age = time.time() - int(payload.split(".")[0])
    return _sign("pkce", payload) if -60 <= age <= LOGIN_TTL else None


# ---------------------------------------------------------------- token
def _store(creds: Credentials) -> None:
    st.session_state[_CREDS_KEY] = creds
    if _persist():
        TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
        try:
            TOKEN_FILE.chmod(0o600)
        except OSError:
            pass


def _forget() -> None:
    st.session_state.pop(_CREDS_KEY, None)
    st.session_state.pop(_EMAIL_KEY, None)
    TOKEN_FILE.unlink(missing_ok=True)


def _load_saved() -> Credentials | None:
    if not (_persist() and TOKEN_FILE.exists()):
        return None
    try:
        return Credentials.from_authorized_user_file(str(TOKEN_FILE))
    except (ValueError, OSError):
        return None


def _revoke(creds: Credentials) -> None:
    try:
        requests.post(
            "https://oauth2.googleapis.com/revoke",
            params={"token": creds.refresh_token or creds.token},
            headers={"content-type": "application/x-www-form-urlencoded"},
            timeout=5,
        )
    except requests.RequestException:
        pass


# ---------------------------------------------------------------- utenti ammessi
def _rejected_email(creds: Credentials) -> str | None:
    """Indirizzo dell'account se NON è ammesso, None se può entrare.

    L'indirizzo viene chiesto a Google (id del calendario principale): se la richiesta fallisce
    l'eccezione passa al chiamante, che non deve far entrare l'utente.
    """
    allowed = allowed_users()
    if allowed is None:
        return None
    email = st.session_state.get(_EMAIL_KEY) or gcal.account_email(gcal.build_service(creds))
    if email.strip().casefold() not in allowed:
        return email
    st.session_state[_EMAIL_KEY] = email
    return None


def _show_rejected(email: str) -> None:
    st.session_state[_REJECTED_KEY] = True  # il prossimo login fa scegliere un altro account
    st.error(f"L'account `{email}` non è tra gli utenti ammessi a questa app.")


def get_credentials() -> Credentials | None:
    """Credenziali valide (rinnovate se scadute) di un utente ammesso, oppure None se serve il login."""
    creds = st.session_state.get(_CREDS_KEY) or _load_saved()
    if creds is None:
        return None
    if not creds.has_scopes(SCOPES):  # scope cambiati nel codice -> nuovo consenso
        _forget()
        return None
    if not creds.valid:
        if not creds.refresh_token:
            _forget()
            return None
        try:
            creds.refresh(Request())
        except RefreshError:  # token revocato o scaduto (es. app in modalità "Test")
            _forget()
            return None
        _store(creds)
    # ricontrollato a ogni esecuzione: chi viene tolto dall'elenco esce anche se era già collegato
    try:
        rejected = _rejected_email(creds)
    except Exception as exc:  # noqa: BLE001
        st.error(f"Impossibile verificare l'account Google: {exc}")
        st.stop()
    if rejected:
        _forget()
        _show_rejected(rejected)
        return None
    st.session_state[_CREDS_KEY] = creds
    return creds


# ---------------------------------------------------------------- UI helpers
def handle_oauth_callback() -> None:
    """Da chiamare all'inizio di ogni esecuzione: gestisce il ritorno da Google."""
    qp = st.query_params
    state = qp.get("state")
    if "error" in qp:
        st.query_params.clear()
        st.warning(f"Accesso non completato: {qp.get('error')}")
        return
    code = qp.get("code")
    if not code:
        return
    verifier = _check_login(state)
    if verifier is None:
        st.query_params.clear()
        st.error("Richiesta di accesso scaduta o non valida. Riprova.")
        return
    flow = _flow(state=state, code_verifier=verifier)
    try:
        flow.fetch_token(code=code)
    except Exception as exc:  # noqa: BLE001
        st.query_params.clear()
        st.error(f"Errore nello scambio del codice OAuth: {exc}")
        return
    creds = flow.credentials
    st.query_params.clear()
    # controllo PRIMA di salvare: i token di un account non ammesso non vengono mai conservati
    st.session_state.pop(_EMAIL_KEY, None)
    try:
        rejected = _rejected_email(creds)
    except Exception as exc:  # noqa: BLE001
        st.error(f"Impossibile verificare l'account Google: {exc}")
        return
    if rejected:
        _revoke(creds)
        _show_rejected(rejected)
        return
    st.session_state.pop(_REJECTED_KEY, None)
    _store(creds)
    st.rerun()


_LOGIN_HTML = """
<a id="gauth-login" href="%(url)s" target="_self"
   style="display:inline-block;padding:.55em 1.2em;border-radius:.5em;background:#1a73e8;
          color:#fff;text-decoration:none;font-weight:600">🔐 %(label)s</a>
<div id="gauth-note" style="display:none;margin-top:.7rem;font-size:.92rem;line-height:1.4">
  L'accesso a Google si è aperto in una <b>nuova scheda</b>: completa lì il login e continua a usare
  l'app in quella scheda.
  <span id="gauth-blocked" style="display:none"><br>Se la scheda non si è aperta (finestre popup bloccate),
  <a href="%(url)s" target="_blank" rel="noopener">apri l'accesso a Google da qui</a>.</span>
</div>
<script>
(() => {
  const a = document.getElementById("gauth-login");
  if (!a || a.dataset.ready) return;
  a.dataset.ready = "1";
  a.addEventListener("click", (ev) => {
    // In locale l'app è la pagina principale: il link si apre normalmente nella stessa scheda.
    if (window.self === window.top) return;
    // Online (es. Streamlit Community Cloud) l'app è dentro un riquadro e Google non si lascia
    // aprire in un riquadro: si apre nella finestra intera o, se non consentito, in una nuova scheda.
    ev.preventDefault();
    try { window.top.location.href = a.href; return; } catch (e) { /* navigazione bloccata */ }
    const w = window.open(a.href, "_blank");
    document.getElementById("gauth-note").style.display = "block";
    if (!w) document.getElementById("gauth-blocked").style.display = "inline";
  });
})();
</script>
"""


def login_button(label: str = "Accedi con Google") -> None:
    """Link-pulsante verso la pagina di consenso Google.

    In locale si apre nella stessa scheda. Se l'app è mostrata dentro un riquadro (iframe), come su
    Streamlit Community Cloud, Google viene aperto nella finestra intera o, se il riquadro non lo
    consente, in una nuova scheda: la pagina di accesso di Google non si lascia aprire in un riquadro.
    """
    state, verifier = _new_login()
    url, _ = _flow(code_verifier=verifier).authorization_url(
        state=state, access_type="offline", include_granted_scopes="true",
        prompt="select_account consent" if st.session_state.get(_REJECTED_KEY) else "consent",
    )
    st.html(_LOGIN_HTML % {"url": html.escape(url, quote=True),
                           "label": html.escape(label)},
            unsafe_allow_javascript=True)


def logout(revoke: bool = True) -> None:
    creds = st.session_state.get(_CREDS_KEY) or _load_saved()
    if revoke and creds is not None:
        _revoke(creds)
    _forget()
