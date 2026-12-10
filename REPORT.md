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

