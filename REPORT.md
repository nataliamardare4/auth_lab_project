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

## Delay anti-enumerazione, pagina 403 e test via `curl`

### Delay su utente inesistente in `/auth/login`
- Quando l'identificativo inserito non corrisponde ad alcun utente nel database, viene introdotto un breve delay (`time.sleep` con un intervallo casuale contenuto) per uniformare i tempi di risposta ed evitare differenze evidenti rispetto ai casi in cui viene eseguita la verifica della password.
- **Compromesso tecnico:** in un server sincrono `time.sleep` trattiene il worker per la durata della pausa, quindi va mantenuto breve e considerato una misura complementare (non sostitutiva del messaggio di errore generico).

### Gestione esplicita dell'errore `403` (`app/templates/errors/403.html`)
- Aggiunto il template `app/templates/errors/403.html` e l'handler `@app.errorhandler(403)` in `create_app()`, collegato ad `abort(403)` in `role_required` quando un utente autenticato tenta di accedere a una rotta riservata a un ruolo diverso.
- **Verifica web:** confermato il funzionamento della pagina `403` da browser/web.

### Test da prompt e note di esecuzione
- Eseguendo i comandi dal Prompt dei comandi (`cmd.exe`) anziché da PowerShell, i cmdlet `Measure-Command` e `Remove-Item` non sono stati riconosciuti (`not recognized as an internal or external command`), mentre le chiamate `curl.exe` hanno restituito `Access is denied.` (da rieseguire nella cartella del progetto con il server Flask attivo su `127.0.0.1:5000`, usando `del cookies.txt` su `cmd.exe` oppure `Measure-Command` e `Remove-Item` su PowerShell).

## Test HTTP da terminale con `curl.exe` (`cmd.exe` e PowerShell)

Abbiamo verificato il comportamento HTTP dell'applicazione direttamente da riga di comando tramite `curl.exe` verso `http://127.0.0.1:5000`, confrontando la sintassi per **Prompt dei comandi (`cmd.exe`)** e **PowerShell** (dove `Measure-Command` e `Remove-Item` sono cmdlet nativi, mentre su `cmd.exe` si usa `del cookies.txt`).

### Confronto dei tempi di risposta: login regolare vs login con delay simulato

Confrontare i tempi di risposta tra **utente inesistente (con delay simulato)**, **utente esistente con password errata** e **login regolare riuscito** permette di osservare concretamente come si comporta l'endpoint `/auth/login` nei diversi rami di esecuzione. In ambito security, questo esperimento aiuta a ragionare sui *timing side-channel* (differenze temporali tra risposte) e a valutare il compromesso tra simulazione del tempo di elaborazione, uniformità della risposta e tenuta del server sotto carico.

#### Come dimostrare la differenza in modo riproducibile
Su PowerShell è possibile eseguire più ripetizioni per ciascuno dei tre scenari e confrontare i tempi in millisecondi tramite `Measure-Command` e `curl.exe`:

```powershell
# Scenario A: utente inesistente (attiva il delay simulato)
1..5 | ForEach-Object {
  (Measure-Command {
    curl.exe -s -o NUL -w "%{http_code}\n" -X POST -d "identifier=inesistente@test.it&password=Password123!" [http://127.0.0.1:5000/auth/login](http://127.0.0.1:5000/auth/login)
  }).TotalMilliseconds
}

# Scenario B: utente esistente con password errata (esegue check_password_hash con esito negativo)
1..5 | ForEach-Object {
  (Measure-Command {
    curl.exe -s -o NUL -w "%{http_code}\n" -X POST -d "identifier=mario@test.it&password=PasswordSbagliata!" [http://127.0.0.1:5000/auth/login](http://127.0.0.1:5000/auth/login)
  }).TotalMilliseconds
}

# Scenario C: login regolare riuscito (utente esistente con password corretta)
1..5 | ForEach-Object {
  (Measure-Command {
    curl.exe -s -o NUL -w "%{http_code}\n" -X POST -d "identifier=mario@test.it&password=Password123!" [http://127.0.0.1:5000/auth/login](http://127.0.0.1:5000/auth/login)
  }).TotalMilliseconds
}
```
#### Analisi e conclusioni tecniche
- **Allineamento dei tempi medi:** grazie al delay introdotto quando l'utente non esiste nel database, il tempo medio per un account inesistente (`~255.33 ms`) risulta praticamente sovrapponibile a quello per un account esistente con password errata (`~251.67 ms`) e molto vicino al login regolare riuscito (`~280.91 ms`, che include anche scrittura della sessione e redirect `302`). Si evita così una risposta troppo rapida che rivelerebbe subito l'assenza dell'account.
- **Variabilità naturale delle misurazioni:** le oscillazioni tra le singole ripetizioni derivano sia dal jitter casuale (`random.uniform`), sia dal sovraccarico locale del test (avvio del processo `curl.exe` ad ogni ciclo, stack di rete loopback `127.0.0.1` e calcolo crittografico dell'hash).

#### Opzioni per rendere ancora più omogenei i rami di fallimento
Se si desidera rendere i due rami di fallimento (`user is None` vs password errata) ancora più omogenei senza affidarsi solo a una pausa fissa:
1. **Calibrare l'intervallo di `time.sleep`:** misurare la differenza tra i due rami sulla macchina target e regolare gli estremi di `random.uniform(min_s, max_s)` in modo che la media dei due casi converga sullo stesso valore.
2. **Eseguire una verifica hash fittizia (*Dummy Hash Check*):** invece di usare solo `time.sleep`, quando `user is None` si può eseguire `check_password_hash(DUMMY_HASH, password)` su un hash pre-generato con lo stesso algoritmo e costo di `Werkzeug`. In questo modo la CPU svolge esattamente la stessa operazione crittografica di derivazione della chiave sia quando l'utente esiste sia quando non esiste, adattandosi automaticamente alla potenza della macchina su cui gira l'app.

#### Raccomandazioni operative
- **Il messaggio uniforme resta obbligatorio:** il controllo del tempo è solo una difesa accessoria; il presidio fondamentale contro la *user enumeration* è restituire sempre lo stesso messaggio (`"Credenziali non valide."`) e lo stesso status code (`401`) per ogni errore di autenticazione.
- **Attenzione ai thread bloccati (`time.sleep`):** in un server WSGI sincrono ogni `time.sleep` occupa un worker per l'intera durata della pausa; sotto traffico elevato o attacchi automatizzati questo può ridurre la disponibilità del servizio.
- **Difese complementari in produzione:** abbinare sempre **rate limiting** (es. limiti per IP/account su `/auth/login`), logging degli accessi falliti e protezione **CSRF** sui form POST.

### Allineamento dei tempi al login tramite verifica hash fittizia (senza `time.sleep`)

A seguito del confronto con il docente, ho sostituito il `time.sleep` artificiale con una verifica password su hash fittizio (`DUMMY_PASSWORD_HASH`) quando l'utente non viene trovato nel database.

#### Perché è preferibile rispetto a `time.sleep`
- **Nessun blocco del worker:** `time.sleep` trattiene il thread/worker per tutta la durata della pausa, penalizzando la concorrenza sotto carico; la verifica dell'hash svolge lavoro computazionale reale senza pause artificiali bloccanti.
- **Coerenza con l'hardware e l'algoritmo:** eseguire `check_password_hash(DUMMY_PASSWORD_HASH, password)` riproduce lo stesso tipo di elaborazione crittografica del caso in cui l'utente esiste ma la password è errata, adattandosi naturalmente alle prestazioni della macchina.
- **Sicurezza dell'account finto:** mantenendo `DUMMY_PASSWORD_HASH` come hash di fallback a livello applicativo (senza creare un account attivo con credenziali note nel database), non si introduce alcun utente finto utilizzabile per autenticarsi.

## Validazione della verifica con hash fittizio (`DUMMY_PASSWORD_HASH`)

Dopo aver sostituito `time.sleep` con la verifica tramite hash fittizio (`check_password_hash(DUMMY_PASSWORD_HASH, password)`) in caso di utente inesistente, abbiamo eseguito una serie di controlli per validare uniformità del messaggio, tempi di risposta e assenza di utenti fittizi nel database.

### 1. Verifica uniformità status code e messaggio di errore
Abbiamo inviato richieste `POST` a `/auth/login` sia per un utente inesistente sia per un utente esistente con password errata:
- **Utente inesistente (`inesistente@test.it`):** `HTTP/1.1 401 UNAUTHORIZED` con messaggio `Credenziali non valide.`.
- **Utente esistente con password errata (`testutente@gmail.com`):** `HTTP/1.1 401 UNAUTHORIZED` con messaggio `Credenziali non valide.`.

### 2. Confronto dei tempi di risposta (senza `time.sleep`, con `DUMMY_PASSWORD_HASH`)
Abbiamo misurato 5 ripetizioni per ciascuno dei tre scenari tramite `Measure-Command` e `curl.exe` su PowerShell:

| Scenario | Rilevazioni (ms) | Intervallo (ms) | Media (ms) |
| :--- | :--- | :--- | :--- |
| **Utente inesistente (`DUMMY_PASSWORD_HASH`)** | `170.48`, `154.91`, `151.21`, `136.02`, `143.05` | `136.02 – 170.48` | `~151.13` |
| **Utente esistente + password sbagliata** | `172.38`, `142.07`, `141.06`, `183.65`, `163.53` | `141.06 – 183.65` | `~160.54` |
| **Login regolare riuscito** | `179.38`, `163.92`, `159.11`, `284.98`, `142.00` | `142.00 – 284.98` | `~185.88` |

#### Confronto tra configurazione precedente (`time.sleep`) e attuale (`DUMMY_PASSWORD_HASH`)
| Aspetto | Con `time.sleep` (precedente) | Con `DUMMY_PASSWORD_HASH` (attuale) |
| :--- | :--- | :--- |
| **Media utente inesistente** | `~255.33 ms` | `~151.13 ms` |
| **Media utente esistente + password errata** | `~251.67 ms` | `~160.54 ms` |
| **Media login regolare riuscito** | `~280.91 ms` | `~185.88 ms` |
| **Blocco worker/thread** | Sì (trattiene il worker per tutta la durata della pausa) | No (esegue solo elaborazione CPU reale di verifica hash) |
| **Adattamento all'hardware** | Dipende da valori impostati manualmente | Segue il costo computazionale reale della macchina |

### 3. Verifica utenti nel database e nota sull'esecuzione `python -c`
- Il comando `python -c "from app import create_app; ..."` eseguito nella directory del progetto (`auth_lab_flask`) ha restituito `ModuleNotFoundError: No module named 'app'` perché l'esecuzione con `-c` non include automaticamente la cartella di lavoro corrente in `sys.path` (per ispezionare rapidamente il DB da riga di comando senza aggiungere `sys.path` si può usare `python -m ...` o aggiungere `import sys; sys.path.insert(0, '.')`).
- `DUMMY_PASSWORD_HASH` è mantenuto come hash di fallback a livello applicativo e non inserisce alcun utente finto nella tabella `users`.

### Conclusioni della validazione
- **Efficacia senza `time.sleep`:** eliminando `time.sleep` e usando `DUMMY_PASSWORD_HASH`, i tempi medi restano ravvicinati tra i tre scenari (`~151.13 ms` su utente inesistente, `~160.54 ms` su password errata, `~185.88 ms` sul login riuscito) senza bloccare i worker del server.
- **Coerenza della risposta:** in entrambi i casi di credenziali non valide la risposta resta `401 UNAUTHORIZED` con lo stesso messaggio `"Credenziali non valide."`.

## Difese complementari su `/auth/login`: rate limiting, CSRF e logging

Per rafforzare il flusso di login oltre al messaggio uniforme (`"Credenziali non valide."`) e alla verifica con `DUMMY_PASSWORD_HASH`, ho aggiunto tre misure complementari:

- **Protezione CSRF sui form POST:** generazione di un token per sessione (`generate_csrf_token()`) inserito nei form di login, registrazione e logout e verificato con `hmac.compare_digest` prima dell'elaborazione della richiesta.
- **Rate limiting a finestra scorrevole:** contatore in memoria (`LoginRateLimiter`) per chiave `IP + identificativo` (massimo 5 tentativi falliti in 60 secondi), con risposta `429` al superamento della soglia e reset del contatore dopo un login valido.
- **Monitoraggio dei tentativi falliti:** registrazione di avvisi (`app.logger.warning`) sui tentativi di login non riusciti, sui blocchi per rate limit e sulle anomalie CSRF, senza esporre dettagli sensibili nella risposta all'utente.

### Verifica utenti nel database (nota su `python -c`)
- Eseguendo `python -c "..."` senza aggiungere la directory corrente a `sys.path`, Python può restituire `ModuleNotFoundError: No module named 'app'`. Aggiungendo `import sys; sys.path.insert(0, '.')` (oppure usando `python -m flask shell`) nella root del progetto la query funziona regolarmente.

### Test del rate limiter su `/auth/login` e interazione con CSRF

- **Prima esecuzione (senza `csrf_token`):**
```powershell
1..6 | ForEach-Object {
  $code = curl.exe -s -o NUL -w "%{http_code}" -X POST -d "identifier=inesistente@test.it&password=Password123!" [http://127.0.0.1:5000/auth/login](http://127.0.0.1:5000/auth/login)
  "Tentativo $_ -> HTTP $code"
}
```
  Inviando 6 richieste `POST` con `curl.exe` prive di `csrf_token`, i tentativi hanno restituito `HTTP 400`, dimostrando che il controllo CSRF intercetta e blocca le richieste `POST` non autorizzate a monte della logica di login e del rate limiter.

- **Esecuzione con `csrf_token` valido e cookie di sessione:**
  1. Richiesta `GET` su `/auth/login` salvando il cookie di sessione in `csrf_cookies.txt` ed estraendo il valore di `csrf_token` dall'HTML:
```powershell
curl.exe -s -c csrf_cookies.txt [http://127.0.0.1:5000/auth/login](http://127.0.0.1:5000/auth/login) -o login_page.html
$token = ([regex]::Match((Get-Content login_page.html -Raw), 'name="csrf_token"\s+value="([^"]+)"')).Groups[1].Value
$token
```
  2. Esecuzione delle richieste `POST` includendo `csrf_token=$token` nei dati e `-b csrf_cookies.txt`:
```powershell
1..6 | ForEach-Object {
  $code = curl.exe -s -o NUL -w "%{http_code}" -b csrf_cookies.txt -X POST -d "csrf_token=$token&identifier=inesistente@test.it&password=Password123!" [http://127.0.0.1:5000/auth/login](http://127.0.0.1:5000/auth/login)
  "Tentativo $_ -> HTTP $code"
}
```
  3. **Risultati osservati:** i tentativi falliti hanno restituito `HTTP 401` (`Tentativo 2 -> HTTP 401`, `Tentativo 3 -> HTTP 401`, `Tentativo 4 -> HTTP 401`, `Tentativo 5 -> HTTP 401`) fino al raggiungimento della soglia, con blocco `HTTP 429` al `Tentativo 6 -> HTTP 429`.
  4. **Pulizia dei file temporanei:**
```powershell
Remove-Item csrf_cookies.txt, login_page.html -ErrorAction SilentlyContinue
```

- **Verifica log applicativi e utenti in `users`:**
  - La verifica sulla tabella `users` ha confermato la presenza dei soli account di test (`['testUtente', 'mario_test']`), senza utenti fittizi.
  - Sul terminale del server Flask vengono registrati i warning applicativi (`app.logger.warning`) in corrispondenza dei tentativi falliti e del superamento della soglia di rate limiting.### Perché non abbiamo usato direttamente `request.remote_addr`

Come osservazione facoltativa, ho preferito non usare unicamente `request.remote_addr` in modo diretto. Per questo ho incapsulato la risoluzione introducendo l'helper `get_client_ip()`:

- **Limite dietro reverse proxy / load balancer:** `request.remote_addr` indica l'IP dell'ultimo hop di rete che si collega all'applicazione. Se l'app sta dietro un reverse proxy o un bilanciatore, tutti gli utenti possono apparire con lo stesso `remote_addr`, rendendo il rate limiting per IP meno preciso.
- **Estensibilità con fallback sicuro:** `get_client_ip()` legge l'eventuale primo indirizzo in `X-Forwarded-For` e ripiega su `request.remote_addr` quando l'header non è presente.
- **Nota di sicurezza per la produzione:** l'header `X-Forwarded-For` può essere falsificato dal client se esposto direttamente senza un reverse proxy fidato; in produzione va quindi considerato affidabile solo dopo aver configurato correttamente il proxy/middleware (es. `Werkzeug` `ProxyFix`).

### Perché non ho usato direttamente `request.remote_addr`

- **Limite dietro reverse proxy / load balancer:** `request.remote_addr` indica l'IP dell'ultimo hop di rete che si collega all'applicazione. Se l'app sta dietro un reverse proxy o un bilanciatore, più client possono apparire con lo stesso `remote_addr`, rendendo il rate limiting per IP meno preciso.
- **Risoluzione con `X-Forwarded-For` e fallback:** `get_client_ip()` legge l'eventuale primo indirizzo in `X-Forwarded-For` e ripiega su `request.remote_addr` quando l'header non è presente.
- **Nota di sicurezza per la produzione:** l'header `X-Forwarded-For` può essere falsificato dal client se esposto direttamente senza un reverse proxy fidato; in produzione va quindi considerato affidabile solo dopo aver configurato correttamente il proxy/middleware (es. `Werkzeug` `ProxyFix`).

#### Dimostrazione pratica con `curl.exe` su PowerShell

1. Ottenimento del cookie di sessione e del `csrf_token`:
```powershell
curl.exe -s -c csrf_cookies.txt [http://127.0.0.1:5000/auth/login](http://127.0.0.1:5000/auth/login) -o login_page.html
$token = ([regex]::Match((Get-Content login_page.html -Raw), 'name="csrf_token"\s+value="([^"]+)"')).Groups[1].Value
```

2. Primi 5 tentativi falliti simulando `X-Forwarded-For: 10.0.0.1` (`HTTP 401`):
```powershell
1..5 | ForEach-Object {
  $code = curl.exe -s -o NUL -w "%{http_code}" -b csrf_cookies.txt -H "X-Forwarded-For: 10.0.0.1" -X POST -d "csrf_token=$token&identifier=inesistente@test.it&password=Password123!" [http://127.0.0.1:5000/auth/login](http://127.0.0.1:5000/auth/login)
  "IP 10.0.0.1 - Tentativo $_ -> HTTP$code"
}
```

3. 6° tentativo con lo stesso `X-Forwarded-For: 10.0.0.1` (superamento soglia -> `HTTP 429`):
```powershell
curl.exe -s -o NUL -w "IP 10.0.0.1 - Tentativo 6 -> HTTP %{http_code}`n" -b csrf_cookies.txt -H "X-Forwarded-For: 10.0.0.1" -X POST -d "csrf_token=$token&identifier=inesistente@test.it&password=Password123!" [http://127.0.0.1:5000/auth/login](http://127.0.0.1:5000/auth/login)
```

4. Verifica con un secondo IP simulato (`X-Forwarded-For: 10.0.0.2`) sullo stesso identificativo e stessa connessione loopback (`127.0.0.1`):
```powershell
curl.exe -s -o NUL -w "IP 10.0.0.2 - HTTP %{http_code}`n" -b csrf_cookies.txt -H "X-Forwarded-For: 10.0.0.2" -X POST -d "csrf_token=$token&identifier=inesistente@test.it&password=Password123!" [http://127.0.0.1:5000/auth/login](http://127.0.0.1:5000/auth/login)
```
Poiché `get_client_ip()` restituisce `10.0.0.2`, la chiave di rate limiting `build_login_rate_key()` risulta distinta da quella di `10.0.0.1`, quindi la richiesta non è bloccata con `429` (`HTTP 401`), dimostrando concretamente come `get_client_ip()` differenzia gli indirizzi rispetto al solo `request.remote_addr`.

5. Pulizia dei file temporanei:
```powershell
Remove-Item csrf_cookies.txt, login_page.html -ErrorAction SilentlyContinue
```


## CRUD delle prenotazioni (`Booking`), proprietà (*ownership*) e validazione

### Controllo di proprietà (*ownership*) e validazione degli input
- **Proprietà della risorsa:** ogni operazione di lettura, modifica o cancellazione su una prenotazione verifica che l'utente autenticato sia il proprietario della `Booking` (oppure disponga dei permessi previsti dal ruolo, restituendo `403` in caso di accesso non autorizzato).
- **Validazione degli input:** controllo rigoroso di campi obbligatori, formati/tipi di dato, date e stati/quantità lato server prima della persistenza su database, con feedback chiaro all'utente e senza `500` su input malformati.
- **Protezione CSRF sulle mutazioni:** tutte le azioni `POST` (creazione, aggiornamento, cancellazione) includono il `csrf_token` valido.

### Verifica utenti nel database (nota su `python -c`)

- Eseguendo `python -c "..."` senza aggiungere la directory corrente a `sys.path`, Python può restituire `ModuleNotFoundError: No module named 'app'`. Aggiungendo `import sys; sys.path.insert(0, '.')` (oppure usando `python -m flask shell`) nella root del progetto l'ispezione del database funziona regolarmente.
- **Risultato verifica utenti:** la query su `User.username` e `User.email` ha restituito `['testUtente', 'mario_test']`, confermando la presenza dei soli account di test e l'assenza di utenti finti.

### Test del rate limiter su `/auth/login` e interazione con CSRF

- **Prima esecuzione (senza `csrf_token`):**
```powershell
1..6 | ForEach-Object {
  $code = curl.exe -s -o NUL -w "%{http_code}" -X POST -d "identifier=inesistente@test.it&password=Password123!" [http://127.0.0.1:5000/auth/login](http://127.0.0.1:5000/auth/login)
  "Tentativo $_ -> HTTP $code"
}
```
  Le richieste `POST` prive di `csrf_token` hanno restituito `HTTP 400`, confermando che il controllo CSRF blocca le mutazioni non autorizzate a monte del rate limiter.

- **Esecuzione con `csrf_token` valido e cookie di sessione:**
```powershell
curl.exe -s -c csrf_cookies.txt [http://127.0.0.1:5000/auth/login](http://127.0.0.1:5000/auth/login) -o login_page.html
$token = ([regex]::Match((Get-Content login_page.html -Raw), 'name="csrf_token"\s+value="([^"]+)"')).Groups[1].Value

1..6 | ForEach-Object {
  $code = curl.exe -s -o NUL -w "%{http_code}" -b csrf_cookies.txt -X POST -d "csrf_token=$token&identifier=inesistente@test.it&password=Password123!" [http://127.0.0.1:5000/auth/login](http://127.0.0.1:5000/auth/login)
  "Tentativo $_ -> HTTP $code"
}

Remove-Item csrf_cookies.txt, login_page.html -ErrorAction SilentlyContinue
```
  I tentativi falliti hanno restituito `HTTP 401` fino al superamento della soglia e `HTTP 429` al 6° tentativo (`Tentativo 6 -> HTTP 429`), con registrazione dei warning nei log applicativi.

### Perché non abbiamo usato direttamente `request.remote_addr` e dimostrazione pratica

- **Limite dietro reverse proxy / load balancer:** `request.remote_addr` rappresenta l'indirizzo dell'ultimo hop di rete connesso all'app. Dietro un proxy o un bilanciatore, più client possono condividere lo stesso `remote_addr`, riducendo la precisione del rate limiting per singolo IP.
- **Risoluzione con `X-Forwarded-For` e fallback:** `get_client_ip()` legge l'eventuale primo indirizzo in `X-Forwarded-For` e ripiega su `request.remote_addr` quando l'header manca.
- **Nota di sicurezza per la produzione:** `X-Forwarded-For` può essere manipolato da un client se esposto senza proxy fidati; in produzione va considerato attendibile solo dopo aver configurato correttamente il reverse proxy o `ProxyFix`.

1. Ottenimento di cookie e `csrf_token`:
```powershell
curl.exe -s -c csrf_cookies.txt [http://127.0.0.1:5000/auth/login](http://127.0.0.1:5000/auth/login) -o login_page.html
$token = ([regex]::Match((Get-Content login_page.html -Raw), 'name="csrf_token"\s+value="([^"]+)"')).Groups[1].Value
```
2. Primi 5 tentativi su `X-Forwarded-For: 10.0.0.1` (`HTTP 401`):
```powershell
1..5 | ForEach-Object {
  $code = curl.exe -s -o NUL -w "%{http_code}" -b csrf_cookies.txt -H "X-Forwarded-For: 10.0.0.1" -X POST -d "csrf_token=$token&identifier=inesistente@test.it&password=Password123!" [http://127.0.0.1:5000/auth/login](http://127.0.0.1:5000/auth/login)
  "IP 10.0.0.1 - Tentativo $_ -> HTTP $code"
}
```
3. 6° tentativo su `X-Forwarded-For: 10.0.0.1` (`HTTP 429`):
```powershell
curl.exe -s -o NUL -w "IP 10.0.0.1 - Tentativo 6 -> HTTP %{http_code}`n" -b csrf_cookies.txt -H "X-Forwarded-For: 10.0.0.1" -X POST -d "csrf_token=$token&identifier=inesistente@test.it&password=Password123!" [http://127.0.0.1:5000/auth/login](http://127.0.0.1:5000/auth/login)
```
4. Richiesta successiva con `X-Forwarded-For: 10.0.0.2` sullo stesso identificativo e stessa connessione loopback (`127.0.0.1`):
```powershell
curl.exe -s -o NUL -w "IP 10.0.0.2 - HTTP %{http_code}`n" -b csrf_cookies.txt -H "X-Forwarded-For: 10.0.0.2" -X POST -d "csrf_token=$token&identifier=inesistente@test.it&password=Password123!" [http://127.0.0.1:5000/auth/login](http://127.0.0.1:5000/auth/login)
```
  Il risultato `HTTP 401` (non `429`) mostra che `get_client_ip()` distingue la chiave di rate limit in base all'indirizzo inoltrato rispetto al solo `request.remote_addr`.

5. Pulizia file temporanei:
```powershell
Remove-Item csrf_cookies.txt, login_page.html -ErrorAction SilentlyContinue
```

### CRUD delle prenotazioni (`Booking`), proprietà (*ownership*) e validazione

- **Controllo di proprietà e ruoli:** `GET /bookings/` mostra tutte le prenotazioni solo ad `admin` e filtra su `Booking.user_id == g.current_user.id` per gli utenti standard; le azioni su singolo record (`detail`, `edit`, `delete`) verificano `_can_manage_booking(booking)` e restituiscono `403` in caso di accesso non autorizzato. `user_id` viene assegnato lato server in creazione.
- **Validazione lato server:** controllo di `title` (obbligatorio, massimo 100 caratteri), `booking_date` (obbligatorio, formato ISO `YYYY-MM-DD`, non nel passato), `status` (`pending`, `confirmed`, `cancelled`) e `notes` (opzionale, massimo 1000 caratteri), con riproposizione del form e status `400` in caso di errori.
- **Protezione CSRF:** ogni form `POST` (creazione, modifica ed eliminazione) include `<input type="hidden" name="csrf_token" value="{{ csrf_token() }}">`.