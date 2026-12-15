# 📅 Il mio Google Calendar — app Streamlit (sola lettura) · versione 1.8.0

Il numero di versione è nel file `VERSION`, in cima alla barra laterale dell'app e nel nome dello zip; le novità di ogni versione sono in `CHANGELOG.md`.

> 📌 **PROMEMORIA — criteri di calcolo da rivedere.** I criteri con cui vengono calcolati i computi orari
> (Attività svolte sul progetto, Attività svolte su altri progetti, Attività ordinarie) sono una prima proposta: sono descritti, con i punti
> da verificare, in `computi.toml` e nella pagina *Compila file*. Finché non imposti `rivisto = true`
> l'app mostra il promemoria nella barra laterale.

Tre pagine, con login Google (OAuth 2.0 + PKCE). Nella barra laterale la lista **Calendari** decide da quali
calendari vengono caricati gli eventi: di default *Orario ufficiale corsi, Corsi, Didattica, Università,
Progetti Ricerca* (modificabili con `calendari_predefiniti` in `secrets.toml`); gli altri si aggiungono dalla lista.

- **⏱️ Timesheet progetto** (pagina iniziale): inserisci il nome del progetto e il mese; l'app cerca
  gli eventi del calendario *Progetti Ricerca* con quel nome nel titolo e restituisce giorni e ore al giorno.
- **📥 Compila file**: carichi il file Excel del timesheet, l'app individua mesi e righe e lo compila
  con i diversi computi orari.
- **🗓️ Agenda**: eventi di uno o più calendari in un periodo, con indicatori e tabella CSV.

## Compila file: come si usa

1. Inserisci il progetto e carica il file `.xlsx`/`.xlsm` (l'originale non viene modificato: scarichi una copia).
2. **Periodo e mesi**: il campo **Periodo di rendicontazione** (inizio e fine del conteggio) può comprendere più
   mesi, ad esempio dal 03/06/2025 al 31/05/2026; di default va dal primo all'ultimo mese trovati nel file.
   L'app cerca in ogni foglio le righe con i giorni 1–31 (numeri o date): ogni riga così apre un blocco mensile;
   il mese è ricavato dalle date, dal testo sopra la riga dei giorni (es. «Mese: novembre 2026», «Novembre» +
   «Anno 2026») o dal nome del foglio. Nella tabella puoi correggere mese/anno e scegliere quali mesi compilare;
   la colonna «Nel periodo» indica se il mese è dentro il periodo (sì / dal… / fino al… / no). I mesi interamente
   fuori dal periodo non vengono compilati. Nei mesi compilati le ore si contano solo nei giorni del periodo:
   con «Sovrascrivi i valori già presenti» le celle dei giorni fuori periodo vengono **svuotate**, altrimenti
   restano come sono.
3. **Dove inserire le ore**: per ogni computo (Attività svolte sul progetto, Attività svolte su altri progetti,
   Attività ordinarie) scegli
   la riga del file; i calendari sono quelli indicati in `computi.toml`, presi dalla lista laterale. L'app propone la riga
   cercando parole chiave nelle etichette (colonne a sinistra dei giorni, celle unite comprese);
   la scelta vale per tutti i mesi del file. Righe con formule (totali) non sono proponibili.
   Più computi nella stessa riga si sommano senza contare due volte le ore sovrapposte.
4. **Anteprima**: ore per mese e riga, con avvisi (sovrapposizioni tra righe, ore in giorni non lavorativi,
   righe assenti in qualche mese). Poi **Compila il file** e scarica la copia compilata.

Durante la scrittura non vengono toccate celle con formule né celle unite; i totali si ricalcolano
all'apertura in Excel. Opzione per non sovrascrivere valori già presenti.

## Computi orari (`computi.toml`)

Ogni computo indica calendario, filtro sul titolo, eventuali esclusioni, parole chiave per proporre la riga,
criterio e dubbi da verificare, e il flag `rivisto`. Per aggiungere un nuovo computo basta copiare
un blocco `[[computo]]`.

## Timesheet: come si usa

1. Scrivi il progetto (es. `SHINE_QC`) e scegli il **Periodo** nel calendario: giorno di inizio e giorno di fine
   del conteggio, nello stesso mese (predefinito: il mese in corso per intero). La griglia mostra comunque tutti
   i giorni del mese: quelli fuori dal periodo sono tratteggiati, restano vuoti (anche con l'opzione «0»)
   e non entrano nei totali, per tutte le righe. Se il periodo comprende giorni di due mesi, l'app lo segnala.
2. La pagina mostra tre righe di ore, più il totale:
   - **Attività svolte sul progetto**: eventi di *Progetti Ricerca* il cui titolo corrisponde al progetto;
   - **Attività svolte su altri progetti**: gli altri eventi di *Progetti Ricerca*, esclusi quelli dal titolo «Ricerca»;
   - **Attività ordinarie**: ricerca generica (eventi «Ricerca») + *Università* + *Didattica* +
     *Orario ufficiale corsi* + *Corsi*.
   Un evento del progetto non viene mai contato in altre righe.
3. Controlla **Voci del progetto** e, nell'espansione 🔎, le voci incluse in ciascuna riga.
   In ⚙️ *Opzioni* puoi passare da **Contiene** a **Parola intera** (`SMART` non trova `TooSMART`) o **Uguale**.
   Più nomi alternativi: `MES&QT|MESQT`.
4. La **griglia** ha una colonna per ogni giorno effettivo del mese (sabato/domenica in grigio, festività in rosso,
   tratteggio per i giorni fuori periodo).
5. **📋 Copia** (accanto a ogni riga della griglia): copia le ore della riga, una cella per ogni giorno del mese.
   In Excel seleziona la cella del giorno 1 della riga corrispondente e incolla. Se il browser non consente la copia
   automatica, sotto la riga compare il testo già selezionato: premi Ctrl+C (⌘C su Mac).
6. Il **dettaglio** mostra per ogni giorno le ore delle tre righe e gli eventi, con le sigle
   [P] progetto, [AP] altri progetti, [AO] attività ordinarie; il CSV contiene l'intero mese.

Regole di calcolo: eventi sovrapposti contano una volta; un evento a cavallo della mezzanotte viene diviso
tra i due giorni; eventi rifiutati ed eventi «tutto il giorno» sono esclusi (questi ultimi vengono segnalati);
la durata è calcolata correttamente anche nei giorni del cambio d'ora. Arrotondamento giornaliero facoltativo
(mezz'ora / ora intera). Viene segnalato se ci sono ore in giorni non lavorativi (weekend, festività nazionali
— incluso il 4 ottobre dal 2026 — e santo patrono impostato in `secrets.toml`).

## 1. Configurazione su Google Cloud (una tantum, ~5 minuti)

1. Vai su <https://console.cloud.google.com/> e crea un progetto (es. `gcal-streamlit`).
2. **API e servizi → Libreria**: cerca **Google Calendar API** e clicca **Abilita**.
3. **Google Auth Platform** (o *Schermata consenso OAuth*):
   - **Branding**: nome app ed email di supporto.
   - **Pubblico/Audience**: tipo **Esterno** e aggiungi il tuo indirizzo tra gli **utenti di test**.
     Con un account Google Workspace (es. d'ateneo) puoi scegliere **Interno**.
   - **Accesso ai dati**: aggiungi lo scope `.../auth/calendar.readonly`.
4. **Client → Crea client**: tipo **Applicazione web**;
   in **URI di reindirizzamento autorizzati** inserisci `http://localhost:8501`.
5. Copia **ID client** e **Client secret**.

> ⚠️ Con un'app *Esterna* in stato **Test**, Google fa scadere il refresh token dopo 7 giorni:
> ogni settimana ti chiederà di nuovo l'accesso. Con tipo *Interno* (Workspace) non succede.

## 2. Avvio in locale

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .streamlit/secrets.toml.example .streamlit/secrets.toml   # poi inserisci client_id e client_secret
streamlit run app.py
```

Si apre `http://localhost:8501` → **Accedi con Google** → consenso → torni all'app già autenticato.
Il token viene salvato in `token.json` (con `persist_token = true`), quindi ai riavvii non serve rifare il login;
se la riga manca vale `false` e il login va rifatto a ogni sessione.
**Esci** revoca il token e cancella `token.json`.

**Chi può entrare.** Con `utenti_ammessi = ["nome.cognome@gmail.com"]` nella sezione `[app]` entrano solo gli account
in elenco (maiuscole e minuscole non contano); gli altri vengono respinti subito dopo il login, prima di leggere i
calendari e senza conservarne i token. L'indirizzo da scrivere è quello mostrato in «Connesso come». Se la riga manca non
c'è filtro; se l'elenco è vuoto non entra nessuno.

## 3. Struttura

| File | Contenuto |
|---|---|
| `app.py` | avvio: login, navigazione tra le pagine, barra laterale comune |
| `view_timesheet.py` | pagina Timesheet di progetto |
| `grid_html.py` | griglia del mese in HTML con i pulsanti 📋 Copia |
| `view_compila.py` | pagina Compila file (upload, mesi, righe, anteprima, download) |
| `view_agenda.py` | pagina Agenda |
| `excel_timesheet.py` | analisi della struttura del file Excel e scrittura delle ore (openpyxl) |
| `computi.py` + `computi.toml` | definizione dei computi orari e calcolo delle ore per riga |
| `common.py` | impostazioni, formattazione, cache delle chiamate API |
| `auth.py` | OAuth: login, callback, utenti ammessi, rinnovo e salvataggio token, logout. Gli scope sono in `SCOPES` |
| `calendar_api.py` | chiamate a Calendar API v3 e trasformazione degli eventi in `DataFrame` |
| `reporting.py` | logica del timesheet: selezione eventi, ore per giorno, festività (senza Streamlit, testabile) |

Per estendere l'app con funzioni di scrittura (creare/modificare eventi) basta
sostituire lo scope in `auth.SCOPES` con `https://www.googleapis.com/auth/calendar.events`
(e aggiungerlo in *Accesso ai dati*): il vecchio token viene scartato e Google chiede un nuovo consenso.

## 4. Pubblicazione online su Streamlit Community Cloud (facoltativa)

> **Login online (dalla versione 1.6.1).** Su Community Cloud l'app è mostrata dentro un riquadro (iframe) e la
> pagina di accesso di Google non si lascia aprire in un riquadro. Per questo il pulsante «Accedi con Google» apre
> Google nella finestra intera oppure, se il riquadro non lo consente, in una **nuova scheda**: in quel caso completa
> il login lì e continua a usare l'app in quella scheda. In locale il pulsante funziona come prima.

Cosa cambia rispetto all'uso in locale:

| Aspetto | In locale | Online |
|---|---|---|
| Indirizzo | `http://localhost:8501` | `https://<nome-scelto>.streamlit.app` |
| Credenziali OAuth | `.streamlit/secrets.toml` | campo «Secrets» nelle impostazioni dell'app |
| Login Google | una volta (resta in `token.json`) | a ogni sessione (`persist_token = false`) |
| Disponibilità | quando lanci `streamlit run app.py` | sempre; dopo 12 ore senza visite va in sospensione e si riattiva con un clic |
| Chi può entrare | solo tu | solo gli account in `utenti_ammessi` (e, se l'app è privata, solo le persone invitate) |

**Passo 1 · GitHub.** Crea un repository **privato** (es. `gcal-timesheet`) e caricaci il contenuto di questa
cartella, **senza** `.streamlit/secrets.toml`, `token.json` e `.venv`. Con git il `.gitignore` incluso li esclude:

```bash
git init
git add .
git status          # secrets.toml e token.json NON devono comparire
git commit -m "Webapp timesheet"
git branch -M main
git remote add origin https://github.com/<tuo-utente>/gcal-timesheet.git
git push -u origin main
```

**Passo 2 · Streamlit Community Cloud** (share.streamlit.io).
1. «Workspaces» → «Connect GitHub account» → «Authorize streamlit». Per i repository privati: nome utente →
   «Settings» → «Linked accounts» → «Source control» → «Connect here» → «Authorize streamlit».
2. «Create app» → «Yup, I have an app» → repository, branch `main`, file `app.py`; in «App URL» scegli il nome
   (es. `timesheet-pasquino` → `https://timesheet-pasquino.streamlit.app`).
3. «Advanced settings»: Python 3.12; nel campo «Secrets» incolla (con i tuoi valori):

```toml
[google]
client_id = "XXXX.apps.googleusercontent.com"
client_secret = "GOCSPX-XXXX"
redirect_uri = "https://timesheet-pasquino.streamlit.app"

[app]
timezone = "Europe/Rome"
calendari_predefiniti = ["Orario ufficiale corsi", "Corsi", "Didattica", "Università", "Progetti Ricerca"]
patrono = "09-19"
utenti_ammessi = ["nome.cognome@gmail.com"]
persist_token = false
```

   `redirect_uri` = indirizzo esatto dell'app (`https`, senza `/` finale). `persist_token = false` è
   **obbligatorio** online: altrimenti il token resterebbe sul server e chiunque apra l'app vedrebbe il tuo calendario,
   anche con `utenti_ammessi` (entrerebbe con il tuo account). In `utenti_ammessi` metti il tuo indirizzo Google.
   Se una delle due impostazioni non va bene per l'uso online, l'app lo segnala nella barra laterale.
   I secrets si modificano anche dopo da «App settings» → «Secrets».
4. «Deploy»: al primo avvio vengono installate le librerie di `requirements.txt` (qualche minuto).

**Passo 3 · Google Cloud.** Google Auth Platform → Client → il client «Applicazione web» → «URI di reindirizzamento
autorizzati» → aggiungi `https://timesheet-pasquino.streamlit.app` (identico a `redirect_uri`), lascia
`http://localhost:8501` e salva. Se il pubblico è «Esterno», il tuo indirizzo deve essere tra gli utenti di test.

**Passo 4 · App privata o pubblica, e verifica.** Impostazioni dell'app → «Sharing» → «Who can view this app»:
- **Privata** («Only specific people can view this app», con il tuo indirizzo): prima Streamlit chiede chi sei, poi
  «Accedi con Google» dà all'app il permesso di leggere il calendario. Community Cloud consente una sola app privata.
- **Pubblica**: chiunque abbia l'indirizzo vede la schermata di accesso, ma entra solo chi è in `utenti_ammessi`. Passa a
  pubblica solo dopo aver impostato `utenti_ammessi` e `persist_token = false`. Il repository può restare privato.

Verifica: dopo il login la barra laterale mostra la versione, «Connesso come» e nessun avviso «Sicurezza». Poi apri
l'indirizzo in una finestra anonima: deve comparire la schermata di accesso, non il tuo calendario.

**Aggiornamenti e problemi.**
- Nuova versione: carica i file nuovi nel repository; se l'app non si aggiorna, «Reboot» dal menu dell'app.
- Pulsante 📋 Copia: dentro il riquadro di Community Cloud la copia automatica può essere bloccata; compare allora
  il testo già selezionato da copiare con Ctrl+C (⌘C su Mac).
- `redirect_uri_mismatch` → indirizzo diverso tra Google e secrets.
- «Credenziali OAuth mancanti» → secrets assenti o con errori di formato.
- Accesso rifiutato da Google (`access_denied`) → indirizzo non tra gli utenti di test.
- «L'account … non è tra gli utenti ammessi» → aggiungi quell'indirizzo a `utenti_ammessi` oppure accedi con un altro
  account (il pulsante ti fa scegliere quale).
- «Richiesta di accesso scaduta o non valida» → schermata di accesso aperta da più di 12 ore, oppure client secret
  cambiato nel frattempo: ripeti l'accesso.
- Il login si apre in una nuova scheda → comportamento previsto quando il riquadro di Community Cloud non consente
  di aprire Google a tutta finestra: continua nella nuova scheda. Se la scheda non si apre (popup bloccati), usa il
  link che compare sotto il pulsante.

Documentazione: [Deploy](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy) ·
[GitHub](https://docs.streamlit.io/deploy/streamlit-community-cloud/get-started/connect-your-github-account) ·
[Secrets](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management) ·
[Condivisione](https://docs.streamlit.io/deploy/streamlit-community-cloud/share-your-app) ·
[Gestione e sospensione](https://docs.streamlit.io/streamlit-community-cloud/manage-your-app)
