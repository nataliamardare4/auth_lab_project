# Report del Progetto — `auth_lab_project`

## Setup dell'ambiente e configurazione iniziale

In questo primo passo ho preparato l'ambiente di lavoro su un branch di sviluppo (`dev`) separato da `main`, così da tenere `main` pulito e riservato al codice completato e verificato.

### Struttura e dipendenze
- **Ambiente virtuale (`venv`) e `requirements.txt`:** ho isolato i pacchetti necessari (`Flask`, `Flask-SQLAlchemy`, `python-dotenv` e relative dipendenze) in modo da poter riprodurre facilmente l'ambiente senza dipendere da Python globale.
- **`.gitignore`:** ho escluso i file locali, sensibili o generati automaticamente (`venv/`, `__pycache__/`, `.env`, database locali, `instance/`) così da non caricarli su GitHub.

### Configurazione, chiave segreta e cookie di sessione
- **`.env` vs `.env.example`:** la chiave segreta reale e i parametri del nostro ambiente restano in `.env` (ignorato da Git), mentre `.env.example` mostra la struttura delle variabili richieste a chi clona il repository senza esporre valori reali.
### Caricamento del `.env` e conversione booleana (`parse_bool`)
- **`load_dotenv()` e `os.environ`:** `load_dotenv()` legge il file `.env` all'avvio e inserisce le variabili nell'ambiente del processo, così `config.py` può recuperarle con `os.environ.get(...)` senza scrivere valori sensibili o ambientali direttamente nel codice.
- **Perché ho scelto `parse_bool`:** le variabili d'ambiente sono stringhe o `None`. In Python `bool("false")` restituirebbe `True` perché la stringa non è vuota; `parse_bool` evita questo errore normalizzando il testo (`.strip().lower()`) e restituendo `True` solo per valori espliciti come `"1"`, `"true"`, `"yes"` o `"on"` (oppure il valore `default` quando la variabile non è impostata).
- **`config.py` e `SECRET_KEY`:** `SECRET_KEY` viene letta da variabile d'ambiente (generata casualmente e salvata nel `.env` locale), con ripiego su `os.urandom(32).hex()` se manca, così da evitare chiavi fisse scritte nel codice. `SECRET_KEY` serve a Flask per firmare i cookie di sessione e verificare che non vengano manomessi.
- **Flag di sicurezza sui cookie di sessione:**
  - `SESSION_COOKIE_HTTPONLY = True`: impedisce l'accesso al cookie tramite JavaScript (`document.cookie`), riducendo il rischio in caso di attacco XSS.
  - `SESSION_COOKIE_SAMESITE = "Lax"`: limita l'invio del cookie nelle richieste provenienti da altri siti, aiutando contro il CSRF.
  - `SESSION_COOKIE_SECURE`: gestita tramite `parse_bool` da variabile d'ambiente, così resta disattivata in HTTP locale (`127.0.0.1`) e può essere attivata su HTTPS.

## Architettura modulare, modelli relazionali e inizializzazione dell'app

In questo passaggio ho strutturato il cuore dell'applicazione Flask separando la creazione dell'app, le estensioni, i modelli del database e i moduli di routing.

### Application Factory (`create_app`) e `app/extensions.py`
- **`app/extensions.py`:** ho isolato l'istanza `db = SQLAlchemy()` in un file dedicato così che modelli e blueprint possano importarla senza creare dipendenze circolari.
- **`create_app()` in `app/__init__.py`:** invece di creare un'istanza globale fissa di Flask a livello di modulo, `create_app()` costruisce e configura l'applicazione su richiesta (`app.config.from_object(config_class)`), collega `db.init_app(app)`, registra i blueprint e inizializza le tabelle entro `app.app_context()`. Questo rende il progetto più ordinato e più facile da testare.
### Approfondimento su `app/__init__.py`

#### Cosa fa `create_app(config_class=Config)`
1. **Crea l'istanza di Flask (`app = Flask(__name__)`):** avvia l'oggetto applicazione passando `__name__` così Flask sa individuare correttamente la posizione del package e delle cartelle interne (come eventuali template o file statici).
2. **Carica la configurazione (`app.config.from_object(config_class)`):** importa tutti gli attributi in maiuscolo della classe di configurazione (di default `Config` da `config.py`), includendo `SECRET_KEY`, `SQLALCHEMY_DATABASE_URI` e i flag di sicurezza dei cookie di sessione.
3. **Collega il database all'app (`db.init_app(app)`):** associa l'istanza SQLAlchemy definita in `app/extensions.py` a questa specifica istanza di Flask, evitando dipendenze circolari e permettendo di creare più istanze dell'app .
4. **Registra i Blueprint:** collega i moduli `main_bp`, `auth_bp`, `bookings_bp` e `admin_bp` all'applicazione, ciascuno con il proprio prefisso URL (`/auth`, `/bookings`, `/admin`, oppure root per `main`).
5. **Prepara tabelle e ruoli dentro `app.app_context()`:** entra nel contesto applicativo e richiama `db.create_all()` (per creare le tabelle `roles`, `users` e `bookings` se non esistono ancora) seguito da `seed_roles()`.
6. **Restituisce `app`:** ritorna l'istanza configurata a chi avvia il progetto (come `run.py`).

#### Come funziona `seed_roles()`
- **Lettura idempotente dei ruoli:** `seed_roles()` legge i nomi dei ruoli già presenti sul DB tramite `db.session.scalars(db.select(Role.name)).all()` e li inserisce in un `set`.
- **Inserimento solo se mancanti:** controlla `user` e `admin` e aggiunge solo quelli assenti, facendo `db.session.commit()` unicamente se è stato aggiunto almeno un nuovo ruolo.
- **Vantaggio pratico:** ogni avvio dell'app garantisce che i ruoli base esistano già nel database senza generare errori di duplicazione o sovrascritture accidentali.

### Blueprint (`app/routes/`)
Ho suddiviso le rotte in moduli tematici tramite `Blueprint`:
- **`main` (`app/routes/main.py`):** rotte generali dell'applicazione (in questa fase l'endpoint `/health` per verificare che il servizio risponda).
- **`auth` (`app/routes/auth.py`):** area autenticazione con prefisso `/auth`.
- **`bookings` (`app/routes/bookings.py`):** area gestione prenotazioni/risorse con prefisso `/bookings`.
- **`admin` (`app/routes/admin.py`):** area amministrativa con prefisso `/admin`.

### Modelli SQLAlchemy 2.0 (`app/models.py`) e `seed_roles()`
Abbiamo definito tre tabelle relazionali usando la sintassi tipizzata di SQLAlchemy 2.0 (`Mapped` e `mapped_column`):
- **`Role` (`roles`):** rappresenta i ruoli applicativi (`user` e `admin`) con `id` e `name` univoco, collegata a `User` tramite `relationship`.
- **`User` (`users`):** rappresenta gli utenti con `username` ed `email` univoci e indicizzati, `password_hash`, `role_id` (`ForeignKey("roles.id")`), `created_at` in UTC e relazione verso `Booking` (`cascade="all, delete-orphan"`).
- **`Booking` (`bookings`):** rappresenta le prenotazioni/richieste collegate a ciascun utente tramite `user_id` (`ForeignKey("users.id")`), con campi `title`, `booking_date`, `status`, `notes` e `created_at`.
- **Perché `db.select(...)` e `seed_roles()`:** l'uso di `db.select(...)` costruisce query esplicite e parametrizzate riducendo il rischio di SQL injection, mentre `seed_roles()` controlla i ruoli già presenti e inserisce solo quelli mancanti (`admin` e `user`), così l'operazione è ripetibile senza creare duplicati.

## Template Jinja2, componenti riutilizzabili e prima vista dinamica

In questo passaggio ho costruito la struttura dell'interfaccia web tramite **Jinja2**, collegandola alle rotte dei Blueprint e ai dati letti dal database.

### Ereditarietà del layout (`base.html`) e scomposizione con `{% include %}`
- **`base.html`:** definisce la struttura HTML comune e i blocchi (`{% block title %}`, `{% block content %}`) che le pagine figlie estendono con `{% extends "base.html" %}`. In questo modo evito di duplicare intestazioni, meta tag e contenitori principali in ogni pagina.
- **Frammenti inclusi (`partials/navbar.html` e `partials/flash_messages.html`):** ho separato la barra di navigazione e l'area dei messaggi `flash` tramite `{% include %}` così che ogni componente abbia una responsabilità precisa, sia facile da aggiornare in un solo punto e resti disponibile su tutte le pagine che estendono `base.html`.

### Macro riutilizzabile (`macros/table.html`)
- Ho creato la macro `render_table(headers, rows, empty_message)` per generare tabelle HTML in modo uniforme, gestendo automaticamente il caso in cui non ci siano righe da mostrare (`empty_message`).
- **Perché una macro:** invece di riscrivere la struttura `<table><thead><tbody>` ogni volta che dobbiamo mostrare un elenco (come i ruoli nella home o, in seguito, prenotazioni e utenti), la macro centralizza il rendering e riduce il rischio di inconsistenze o errori ripetitivi.

### Auto-escaping di Jinja2 e sicurezza contro XSS
- Nei template Jinja2, le espressioni tra doppie graffe (`{{ valore }}`) applicano l'**auto-escaping** per impostazione predefinita: eventuali caratteri speciali come `<`, `>`, `&` o virgolette vengono convertiti nelle rispettive entità HTML.
- **Perché è una scelta di sicurezza:** se in futuro un utente o un record del database contiene testo con tag HTML o script malevoli, il browser non lo esegue come codice attivo ma lo mostra come testo innocuo, riducendo l'esposizione a **Cross-Site Scripting (XSS)** riflesso o salvato (a patto di non usare impropriamente il filtro `|safe` su dati non attendibili).

### Aggiornamenti alle rotte dei Blueprint
- **`app/routes/main.py`:** aggiunta la rotta `GET /` (`main.index`) che interroga i ruoli dal database tramite `db.session.scalars(db.select(Role).order_by(Role.name)).all()` e li passa a `index.html`, affiancata a `/health`.
- **`app/routes/auth.py`, `app/routes/bookings.py` e `app/routes/admin.py`:** inseriti gli endpoint iniziali (`GET /auth/login`, `GET /bookings/`, `GET /admin/dashboard`) così che `url_for(...)` nella barra di navigazione funzioni già senza errori `BuildError` mentre sviluppiamo le funzionalità complete nei passi successivi.

## Test di verifica eseguiti

Per verificare che ogni componente funzioni prima di procedere allo step successivo, ho eseguito questi controlli locali:

1. **Verifica ambiente virtuale e configurazione (`config.py` / `.env`):**
   - Controllo che `venv` sia attivo e che i pacchetti in `requirements.txt` siano installati correttamente.
   - Verifica con Git (`git status`, `git check-ignore -v .env`) che `.env` resti escluso dal repository mentre `.env.example` sia tracciato.

2. **Verifica database SQLite e seeding dei ruoli (`app/__init__.py` e `app/models.py`):**
   - Avvio dell'app tramite `create_app()` all'interno di `app_context()` e interrogazione dei ruoli con `db.session.scalars(db.select(Role.name)).all()`.
   - **Esito:** creazione automatica del database SQLite e restituzione di `['admin', 'user']`, confermando l'inizializzazione delle tabelle e l'idempotenza di `seed_roles()`.

3. **Verifica rendering Jinja2 e rotte iniziali (`python run.py`):**
   - Avvio del server locale su `http://127.0.0.1:5000/` e apertura della home page `/` nel browser.
   - **Esito:** visualizzazione corretta di `base.html`, `partials/navbar.html`, `partials/flash_messages.html` e della tabella popolata dalla macro `render_table` con i ruoli letti dal database, senza errori `BuildError` sui link della navigazione.

   ## Autenticazione, gestione sessione e controllo accessi

In questo passaggio ho implementato il flusso completo di registrazione, login e logout, la protezione delle rotte e la verifica dei ruoli.

### Hashing delle password e protezione contro *User Enumeration*
- **Hashing con `Werkzeug`:** in fase di registrazione la password viene trasformata con `generate_password_hash(password)` (che genera automaticamente un *salt* casuale e applica una funzione di derivazione sicura) e salvata in `User.password_hash`. Al login la verifica avviene tramite `check_password_hash(user.password_hash, password)`.
- **Messaggio uniforme al login:** se l'utente non esiste o la password è errata, la rotta `/auth/login` restituisce sempre lo stesso messaggio generico (`"Credenziali non valide."`), evitando di rivelare se un account è presente o meno nel database (*user enumeration*).
- **Controllo anti-*open redirect* (`next`):** il parametro `next` viene accettato solo se punta a un percorso relativo interno (`_is_safe_next_url`), evitando reindirizzamenti verso domini esterni.

### Gestione della sessione (`session` e `g.current_user`) e decoratori
- Al login viene eseguita `session.clear()` e vengono salvati in sessione solo `user_id` e `role`; al logout `session.clear()` azzera la sessione.
- Un hook `@app.before_request` richiama `get_current_user()` per caricare l'utente autenticato in `g.current_user` (ripulendo la sessione se l'ID non corrisponde più a un record valido).
- I decoratori `@login_required` e `@role_required("admin")` proteggono rispettivamente le aree riservate agli utenti autenticati e quelle riservate agli amministratori.

### Test di verifica e risultati ottenuti
1. **Accesso a rotte protette da utente non autenticato (`/bookings/` e `/admin/dashboard`):**
   - *Risultato:* reindirizzamento automatico a `/auth/login` con messaggio di avviso.
2. **Registrazione e salvataggio password sul DB (`/auth/register`):**
   - *Risultato:* creazione del nuovo utente con ruolo `user` e password salvata nel database come hash `Werkzeug` (mai in chiaro).
3. **Login con credenziali errate o utente inesistente (`/auth/login`):**
   - *Risultato:* messaggio generico uniforme `"Credenziali non valide."` in entrambi i casi, senza esporre informazioni sull'esistenza dell'account.
4. **Accesso a `/admin/dashboard` con ruolo `user` e ispezione cookie in F12:**
   - *Risultato:* accesso negato con reindirizzamento alla home (`/`). Dagli Strumenti per sviluppatori (F12 -> Network / Application -> Cookies) verificato il cookie `session` firmato con flag `HttpOnly` attivo (`✓`), `Path=/` e `SameSite=Lax` (e `Secure` non impostato su HTTP locale).
5. **Logout (`/auth/logout`) e riaccesso a rotta protetta:**
   - *Risultato:* sessione ripulita (`session.clear()`) e successivo accesso a `/bookings/` reindirizzato nuovamente a `/auth/login`.