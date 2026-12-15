# Changelog — webapp timesheet (Streamlit)

Numerazione `MAGGIORE.MINORE.CORRETTIVA`: correttiva = correzioni e testi; minore = nuove funzioni
compatibili; maggiore = cambi che richiedono di rifare la configurazione.

## 1.8.0 — 15/12/2026 (versione attuale)
- Nuova impostazione `utenti_ammessi` nella sezione `[app]` dei secrets: entrano solo gli account Google in elenco.
  Gli altri vengono respinti subito dopo il login, prima di leggere i calendari e senza conservarne i token. Chi viene
  tolto dall'elenco esce anche se è già collegato. Se la riga manca non c'è filtro (come prima); se è vuota non
  entra nessuno.
- `persist_token`: se la riga manca vale `false` (prima `true`). Il token resta su disco solo con `persist_token = true`
  esplicito. In locale, se nel tuo `secrets.toml` la riga non c'è, aggiungila per non rifare il login a ogni avvio.
- Login in corso annullati solo per scadenza (12 ore dall'apertura della schermata di accesso), non più per numero
  di visite. Non si perdono più nemmeno se l'app viene riavviata durante il login.
- Avviso di sicurezza nella barra laterale se l'app è online con `persist_token = true` o senza `utenti_ammessi`.
- File modificati: `auth.py`, `calendar_api.py`, `app.py`, `secrets.toml.example`, README. Nessun nuovo permesso Google.

## 1.7.0 — 14/12/2026
- Pagina «Compila file»: campo «Periodo di rendicontazione» (inizio e fine), anche su più mesi; predefinito dal
  primo all'ultimo mese trovati nel file. La tabella dei mesi resta e ha la colonna «Nel periodo».
- Mesi interamente fuori dal periodo: non compilati (deselezionati; avviso se selezionati a mano).
- Nei mesi compilati le ore si contano solo nei giorni del periodo, per tutte le righe; anteprima e avvisi
  limitati al periodo.
- Giorni fuori periodo: con «Sovrascrivi i valori già presenti» le celle vengono svuotate; senza, restano come
  sono. Il resoconto della compilazione indica quante celle sono state svuotate o lasciate.

## 1.6.1 — 14/12/2026
- Correzione del pulsante «Accedi con Google» per l'uso online: se l'app è mostrata in un riquadro (iframe),
  come su Streamlit Community Cloud, Google si apre nella finestra intera o, se il riquadro non lo consente,
  in una nuova scheda, con un messaggio e un link di riserva se i popup sono bloccati. In locale invariato.
- README: paragrafo 4 aggiornato di conseguenza.

## 1.6.0 — 14/12/2026
- Pagina Timesheet: campo «Periodo» con calendario (giorno di inizio e di fine del conteggio) al posto
  dei campi Mese e Anno, sulla stessa riga del Progetto; predefinito il mese intero.
- La griglia e la copia per Excel contengono sempre tutti i giorni del mese; i giorni fuori dal periodo sono
  tratteggiati, vuoti (anche con l'opzione «0») ed esclusi dai totali, per tutte le righe.
- Avvisi (sovrapposizioni, giorni non lavorativi), voci, dettaglio e CSV limitati al periodo; il CSV ha la colonna
  «Nel periodo».
- Avviso se il periodo comprende giorni di due mesi o se manca il giorno di fine.
- Se nel periodo non ci sono eventi del progetto la pagina mostra comunque le altre righe, con un avviso.
- README (aggiornato il 14/12/2026, codice invariato): guida alla pubblicazione su Streamlit Community Cloud.

## 1.5.0 — 14/12/2026
- Nuovi nomi delle righe: «Attività svolte sul progetto», «Attività svolte su altri progetti»,
  «Attività ordinarie» (ovunque: indicatori, griglia, dettaglio, CSV, Compila file, promemoria).
- Sigle brevi nel dettaglio giornaliero: [P], [AP], [AO] (campo `sigla` in `computi.toml`).
- Griglia del mese in HTML con pulsante 📋 Copia su ogni riga: copia le ore dei giorni effettivi del mese,
  pronte da incollare in Excel; se il browser blocca gli appunti mostra il testo già selezionato.
  Sostituisce i blocchi «Righe per Excel».
- Numero di versione in cima alla barra laterale, in tutte le pagine e nella schermata di accesso
  (menu delle pagine spostato sotto il numero di versione).

## 1.4.0 — 25/11/2026
- Pagina Timesheet con tre righe: Progetto, Altri progetti finanziati, Altre attività, più Totale.
- Colonne e righe per Excel con i soli giorni effettivi del mese.
- Computi in `computi.toml` con più fonti per riga; pagina Compila file allineata alle tre righe.
- Avvisi per sovrapposizioni tra righe, ore in giorni non lavorativi, calendari non caricati.

## 1.3.0 — 25/11/2026
- Lista «Calendari» nella barra laterale, comune a tutte le pagine: di default Orario ufficiale corsi,
  Corsi, Didattica, Università, Progetti Ricerca; gli altri si aggiungono dalla lista.

## 1.2.0 — 22/11/2026
- Pagina Compila file: caricamento del timesheet Excel, rilevamento automatico di mesi e righe,
  compilazione e download della copia compilata.
- Computi orari configurabili in `computi.toml` e promemoria dei criteri da rivedere.

## 1.1.0 — 21/11/2026
- Pagina Timesheet di progetto: ore al giorno del progetto, griglia del mese, riga per Excel, CSV.
- Festività italiane (incluso il 4 ottobre dal 2026) e santo patrono configurabile.

## 1.0.0 — 21/11/2026
- Login Google (OAuth 2.0 + PKCE), sola lettura di Google Calendar.
- Pagina Agenda: eventi per periodo, indicatori, tabella e CSV.
