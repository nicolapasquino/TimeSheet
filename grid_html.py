"""Griglia del mese in HTML con un pulsante «Copia» per ogni riga (senza dipendenze da Streamlit).

Il pulsante copia negli appunti le ore della riga per i soli giorni effettivi del mese, separate
da TAB: incollate in Excel nella cella del giorno 1 riempiono la riga. Se il browser non consente
la copia, sotto la riga compare il testo già selezionato da copiare con Ctrl+C.
"""
from __future__ import annotations

import hashlib
import html
import json

import pandas as pd

import reporting as rep

_CSS = """
<style>
.tsg-wrap{overflow-x:auto;border:1px solid rgba(128,128,128,.30);border-radius:.5rem}
.tsg{border-collapse:collapse;font-size:.82rem;white-space:nowrap;width:100%}
.tsg th,.tsg td{padding:.28rem .42rem;text-align:center;border-bottom:1px solid rgba(128,128,128,.18)}
.tsg thead th{font-weight:600}
.tsg .lab{position:sticky;left:0;z-index:1;text-align:left;background:var(--tsg-bg);
          min-width:15rem;border-right:1px solid rgba(128,128,128,.30)}
.tsg .lab .name{display:inline-block;max-width:14rem;white-space:normal;vertical-align:middle;font-weight:600}
.tsg .we{background:rgba(128,128,128,.20)}
.tsg .hol{background:rgba(230,80,80,.22)}
.tsg .out{background:repeating-linear-gradient(45deg,rgba(128,128,128,.22) 0 3px,transparent 3px 7px);opacity:.75}
.tsg .tot{font-weight:700;border-left:1px solid rgba(128,128,128,.30)}
.tsg tr.total td,.tsg tr.total th{font-weight:700;border-top:2px solid rgba(128,128,128,.35)}
.tsg .wd{font-weight:400;opacity:.75;font-size:.75rem}
.tsg button.cp{margin-left:.5rem;padding:.1rem .5rem;font-size:.78rem;cursor:pointer;border-radius:.4rem;
               border:1px solid rgba(128,128,128,.45);background:transparent;color:inherit;vertical-align:middle}
.tsg button.cp:hover{border-color:#1a73e8;color:#1a73e8}
.tsg .ok{margin-left:.4rem;color:#21a366;font-weight:600;font-size:.78rem;display:none}
.tsg tr.fb{display:none}
.tsg tr.fb td{text-align:left;padding:.5rem}
.tsg tr.fb .fbbox{position:sticky;left:.5rem;width:min(46rem,80vw);white-space:normal}
.tsg tr.fb .fbbox div{font-size:.8rem;margin-bottom:.3rem}
.tsg tr.fb textarea{display:block;width:100%;height:2.4rem;font-family:monospace;font-size:.8rem}
</style>
"""

_JS = """
<script>
(() => {
  const root = document.getElementById("%(uid)s");
  if (!root || root.dataset.ready) return;
  root.dataset.ready = "1";
  root.querySelectorAll("button.cp").forEach((btn) => {
    btn.addEventListener("click", async () => {
      // le celle arrivano come elenco JSON: i TAB finali (giorni vuoti) non vanno persi
      const text = JSON.parse(btn.dataset.cells).join("\t");
      let ok = false;
      try { await navigator.clipboard.writeText(text); ok = true; } catch (e) {}
      if (!ok) {
        const ta = document.createElement("textarea");
        ta.value = text; ta.style.position = "fixed"; ta.style.opacity = "0";
        document.body.appendChild(ta); ta.select();
        try { ok = document.execCommand("copy"); } catch (e) {}
        ta.remove();
      }
      const row = btn.dataset.row;
      const okEl = root.querySelector('[data-ok="' + row + '"]');
      const fb = root.querySelector('[data-fb="' + row + '"]');
      if (ok) {
        root.querySelectorAll(".ok").forEach((el) => { el.style.display = "none"; });
        okEl.style.display = "inline";
        setTimeout(() => { okEl.style.display = "none"; }, 2500);
      } else {
        fb.style.display = "table-row";
        const t = fb.querySelector("textarea"); t.value = text; t.focus(); t.select();
      }
    });
  });
})();
</script>
"""


def render(rows: dict[str, pd.DataFrame], zero: str = "", dark: bool = False) -> str:
    """rows: nome riga -> ore giornaliere (reporting.daily_hours). Restituisce l'HTML della griglia."""
    first = next(iter(rows.values()))
    ndays = len(first)
    inside = first["in_period"].tolist() if "in_period" in first else [True] * ndays
    cls, tips = [], []
    for r, ok in zip(first.itertuples(), inside):
        cls.append("out" if not ok else ("hol" if r.holiday else ("we" if r.non_working else "")))
        tips.append(("fuori periodo" + (f" · {r.holiday}" if r.holiday else "")) if not ok else r.holiday)
    uid = "tsg-" + hashlib.sha1(repr([(n, d["hours"].tolist()) for n, d in rows.items()]
                                     + [cls, zero, dark]).encode()).hexdigest()[:10]
    bg = "#0e1117" if dark else "#ffffff"

    def cell(tag: str, content: str, c: str = "", title: str = "") -> str:
        attrs = (f' class="{c}"' if c else "") + (f' title="{html.escape(title)}"' if title else "")
        return f"<{tag}{attrs}>{content}</{tag}>"

    head1 = cell("th", "Giorno", "lab") + "".join(
        cell("th", str(r.date.day), cls[i], tips[i]) for i, r in enumerate(first.itertuples())
    ) + cell("th", "Tot", "tot")
    head2 = cell("th", "", "lab") + "".join(
        cell("th", r.weekday, f"{cls[i]} wd".strip(), tips[i]) for i, r in enumerate(first.itertuples())
    ) + cell("th", "", "tot")

    body = []
    total = None
    for i, (name, daily) in enumerate(rows.items()):
        cells = json.dumps(rep.excel_row(daily, zero).split("\t"), ensure_ascii=False)
        label = (f'<span class="name">{html.escape(name)}</span>'
                 f'<button class="cp" data-row="{i}" data-cells="{html.escape(cells, quote=True)}" '
                 f'title="Copia le ore dei {ndays} giorni del mese (vuoti i giorni fuori periodo), da incollare in Excel nella cella del giorno 1">'
                 f'📋 Copia</button><span class="ok" data-ok="{i}">Copiato ✓</span>')
        tds = "".join(cell("td", rep.fmt_hours(h), cls[j]) for j, h in enumerate(daily["hours"]))
        body.append(f"<tr>{cell('th', label, 'lab')}{tds}"
                    f"{cell('td', rep.fmt_hours(daily['hours'].sum(), '0'), 'tot')}</tr>")
        body.append(f'<tr class="fb" data-fb="{i}"><td colspan="{ndays + 2}">'
                    f'<div class="fbbox"><div>⚠️ Il browser non consente la copia automatica: '
                    f'il testo qui sotto è già selezionato, premi Ctrl+C (⌘C su Mac) e incolla in Excel.</div>'
                    f'<textarea readonly></textarea></div></td></tr>')
        total = daily["hours"] if total is None else total + daily["hours"]
    tds = "".join(cell("td", rep.fmt_hours(h), cls[j]) for j, h in enumerate(total))
    body.append(f'<tr class="total">{cell("th", "Totale", "lab")}{tds}'
                f'{cell("td", rep.fmt_hours(total.sum(), "0"), "tot")}</tr>')

    table = (f'<div class="tsg-wrap" id="{uid}" style="--tsg-bg:{bg}"><table class="tsg">'
             f"<thead><tr>{head1}</tr><tr>{head2}</tr></thead><tbody>{''.join(body)}</tbody>"
             f"</table></div>")
    return _CSS + table + (_JS % {"uid": uid})
