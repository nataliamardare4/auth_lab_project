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

### Confronto dei tempi di risposta: login regolare vs login con delay simulato

Confrontare i tempi di risposta tra **utente inesistente (con delay simulato)**, **utente esistente con password errata** e **login regolare riuscito** permette di osservare concretamente come si comporta l'endpoint `/auth/login` nei diversi rami di esecuzione. In ambito security, questo esperimento aiuta a ragionare sui *timing side-channel* (differenze temporali tra risposte) e a valutare il compromesso tra simulazione del tempo di elaborazione, uniformità della risposta e tenuta del server sotto carico.

#### Come dimostrare la differenza in modo riproducibile
Su PowerShell è possibile eseguire più ripetizioni per ciascuno dei tre scenari e confrontare i tempi in millisecondi tramite `Measure-Command` e `curl.exe`:

```powershell
# Scenario A: utente inesistente (attiva il delay simulato)
1..5 | ForEach-Object {
  (Measure-Command {
    curl.exe -s -o NUL -w "%{http_code}\n" -X POST -d "identifier=inesistente@test.it&password=Password123!" [http://127.0.0.1:5000/](http://127.0.0.1:5000/)
  }).TotalMilliseconds
}

# Scenario B: utente esistente con password errata (esegue check_password_hash con esito negativo)
1..5 | ForEach-Object {
  (Measure-Command {
    curl.exe -s -o NUL -w "%{http_code}\n" -X POST -d "identifier=mario@test.it&password=PasswordSbagliata!" [http://127.0.0.1:5000/](http://127.0.0.1:5000/)
  }).TotalMilliseconds
}

# Scenario C: login regolare riuscito (utente esistente con password corretta)
1..5 | ForEach-Object {
  (Measure-Command {
    curl.exe -s -o NUL -w "%{http_code}\n" -X POST -d "identifier=mario@test.it&password=Password123!" [http://127.0.0.1:5000/](http://127.0.0.1:5000/)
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
- **Risultato verifica utenti:** la query su `User.username` e `User.email` ha restituito `['testUtente', 'mario_test']`, confermando la presenza dei soli account di test e l'assenza di utenti finti.

### Conclusioni della validazione
- **Efficacia senza `time.sleep`:** eliminando `time.sleep` e usando `DUMMY_PASSWORD_HASH`, i tempi medi restano ravvicinati tra i tre scenari (`~151.13 ms` su utente inesistente, `~160.54 ms` su password errata, `~185.88 ms` sul login riuscito) senza bloccare i worker del server.
- **Coerenza della risposta:** in entrambi i casi di credenziali non valide la risposta resta `401 UNAUTHORIZED` con lo stesso messaggio `"Credenziali non valide."`.

## Difese complementari su `/auth/login`: rate limiting, CSRF e logging

Per rafforzare il flusso di login oltre al messaggio uniforme (`"Credenziali non valide."`) e alla verifica con `DUMMY_PASSWORD_HASH`, ho aggiunto tre misure complementari:

- **Protezione CSRF sui form POST:** generazione di un token per sessione (`generate_csrf_token()`) inserito nei form di login, registrazione e logout e verificato con `hmac.compare_digest` prima dell'elaborazione della richiesta.
- **Rate limiting a finestra scorrevole:** contatore in memoria (`LoginRateLimiter`) per chiave `IP + identificativo` (massimo 5 tentativi falliti in 60 secondi), con risposta `429` al superamento della soglia e reset del contatore dopo un login valido.
- **Monitoraggio dei tentativi falliti:** registrazione di avvisi (`app.logger.warning`) sui tentativi di login non riusciti, sui blocchi per rate limit e sulle anomalie CSRF, senza esporre dettagli sensibili nella risposta all'utente.


### Test del rate limiter su `/auth/login` e interazione con CSRF

- **Prima esecuzione (senza `csrf_token`):**
```powershell
1..6 | ForEach-Object {
  $code = curl.exe -s -o NUL -w "%{http_code}" -X POST -d "identifier=inesistente@test.it&password=Password123!" [http://127.0.0.1:5000/](http://127.0.0.1:5000/)
  "Tentativo $_ -> HTTP $code"
}
```
  Inviando 6 richieste `POST` con `curl.exe` prive di `csrf_token`, i tentativi hanno restituito `HTTP 400`, dimostrando che il controllo CSRF intercetta e blocca le richieste `POST` non autorizzate a monte della logica di login e del rate limiter.

- **Esecuzione con `csrf_token` valido e cookie di sessione:**
  1. Richiesta `GET` su `/auth/login` salvando il cookie di sessione in `csrf_cookies.txt` ed estraendo il valore di `csrf_token` dall'HTML:
```powershell
curl.exe -s -c csrf_cookies.txt [http://127.0.0.1:5000/](http://127.0.0.1:5000/) -o login_page.html
$token = ([regex]::Match((Get-Content login_page.html -Raw), 'name="csrf_token"\s+value="([^"]+)"')).Groups[1].Value
$token
```
  2. Esecuzione delle richieste `POST` includendo `csrf_token=$token` nei dati e `-b csrf_cookies.txt`:
```powershell
1..6 | ForEach-Object {
  $code = curl.exe -s -o NUL -w "%{http_code}" -b csrf_cookies.txt -X POST -d "csrf_token=$token&identifier=inesistente@test.it&password=Password123!" [http://127.0.0.1:5000/](http://127.0.0.1:5000/)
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
  - Sul terminale del server Flask vengono registrati i warning applicativi (`app.logger.warning`) in corrispondenza dei tentativi falliti e del superamento della soglia di rate limiting.
  
### Perché non abbiamo usato direttamente `request.remote_addr`

Come osservazione facoltativa, ho preferito non usare unicamente `request.remote_addr` in modo diretto. Per questo ho incapsulato la risoluzione introducendo l'helper `get_client_ip()`:

- **Limite dietro reverse proxy / load balancer:** `request.remote_addr` indica l'IP dell'ultimo hop di rete che si collega all'applicazione. Se l'app sta dietro un reverse proxy o un bilanciatore, tutti gli utenti possono apparire con lo stesso `remote_addr`, rendendo il rate limiting per IP meno preciso.
- **Estensibilità con fallback sicuro:** `get_client_ip()` legge l'eventuale primo indirizzo in `X-Forwarded-For` e ripiega su `request.remote_addr` quando l'header non è presente.
- **Nota di sicurezza per la produzione:** l'header `X-Forwarded-For` può essere falsificato dal client se esposto direttamente senza un reverse proxy fidato; in produzione va quindi considerato affidabile solo dopo aver configurato correttamente il proxy/middleware (es. `Werkzeug` `ProxyFix`).

#### Dimostrazione pratica con `curl.exe` su PowerShell

1. Ottenimento del cookie di sessione e del `csrf_token`:
```powershell
curl.exe -s -c csrf_cookies.txt [http://127.0.0.1:5000/](http://127.0.0.1:5000/) -o login_page.html
$token = ([regex]::Match((Get-Content login_page.html -Raw), 'name="csrf_token"\s+value="([^"]+)"')).Groups[1].Value
```

2. Primi 5 tentativi falliti simulando `X-Forwarded-For: 10.0.0.1` (`HTTP 401`):
```powershell
1..5 | ForEach-Object {
  $code = curl.exe -s -o NUL -w "%{http_code}" -b csrf_cookies.txt -H "X-Forwarded-For: 10.0.0.1" -X POST -d "csrf_token=$token&identifier=inesistente@test.it&password=Password123!" [http://127.0.0.1:5000/](http://127.0.0.1:5000/)
  "IP 10.0.0.1 - Tentativo $_ -> HTTP$code"
}
```

3. 6° tentativo con lo stesso `X-Forwarded-For: 10.0.0.1` (superamento soglia -> `HTTP 429`):
```powershell
curl.exe -s -o NUL -w "IP 10.0.0.1 - Tentativo 6 -> HTTP %{http_code}`n" -b csrf_cookies.txt -H "X-Forwarded-For: 10.0.0.1" -X POST -d "csrf_token=$token&identifier=inesistente@test.it&password=Password123!" [http://127.0.0.1:5000/](http://127.0.0.1:5000/)
```

4. Verifica con un secondo IP simulato (`X-Forwarded-For: 10.0.0.2`) sullo stesso identificativo e stessa connessione loopback (`127.0.0.1`):
```powershell
curl.exe -s -o NUL -w "IP 10.0.0.2 - HTTP %{http_code}`n" -b csrf_cookies.txt -H "X-Forwarded-For: 10.0.0.2" -X POST -d "csrf_token=$token&identifier=inesistente@test.it&password=Password123!" [http://127.0.0.1:5000/](http://127.0.0.1:5000/)
```
Poiché `get_client_ip()` restituisce `10.0.0.2`, la chiave di rate limiting `build_login_rate_key()` risulta distinta da quella di `10.0.0.1`, quindi la richiesta non è bloccata con `429` (`HTTP 401`), dimostrando concretamente come `get_client_ip()` differenzia gli indirizzi rispetto al solo `request.remote_addr`.

5. Pulizia dei file temporanei:
```powershell
Remove-Item csrf_cookies.txt, login_page.html -ErrorAction SilentlyContinue
```

## CRUD delle prenotazioni (`Booking`)

### Controllo di proprietà (*ownership*) e validazione degli input

- **Proprietà della risorsa:** ogni operazione di lettura, modifica o cancellazione su una prenotazione verifica che l'utente autenticato sia il proprietario della `Booking` (oppure disponga dei permessi previsti dal ruolo, restituendo `403` in caso di accesso non autorizzato).
- **Validazione degli input:** controllo rigoroso di campi obbligatori, formati/tipi di dato, date e stati/quantità lato server prima della persistenza su database, con feedback chiaro all'utente e senza `500` su input malformati.
- **Protezione CSRF sulle mutazioni:** tutte le azioni `POST` (creazione, aggiornamento, cancellazione) includono il `csrf_token` valido.

### Test del rate limiter su `/auth/login` e interazione con CSRF

- **Prima esecuzione (senza `csrf_token`):**
```powershell
1..6 | ForEach-Object {
  $code = curl.exe -s -o NUL -w "%{http_code}" -X POST -d "identifier=inesistente@test.it&password=Password123!" [http://127.0.0.1:5000/](http://127.0.0.1:5000/)
  "Tentativo $_ -> HTTP $code"
}
```
  Le richieste `POST` prive di `csrf_token` hanno restituito `HTTP 400`, confermando che il controllo CSRF blocca le mutazioni non autorizzate a monte del rate limiter.

- **Esecuzione con `csrf_token` valido e cookie di sessione:**
```powershell
curl.exe -s -c csrf_cookies.txt [http://127.0.0.1:5000/](http://127.0.0.1:5000/) -o login_page.html
$token = ([regex]::Match((Get-Content login_page.html -Raw), 'name="csrf_token"\s+value="([^"]+)"')).Groups[1].Value

1..6 | ForEach-Object {
  $code = curl.exe -s -o NUL -w "%{http_code}" -b csrf_cookies.txt -X POST -d "csrf_token=$token&identifier=inesistente@test.it&password=Password123!" [http://127.0.0.1:5000/](http://127.0.0.1:5000/)
  "Tentativo $_ -> HTTP $code"
}

Remove-Item csrf_cookies.txt, login_page.html -ErrorAction SilentlyContinue
```
  I tentativi falliti hanno restituito `HTTP 401` fino al superamento della soglia e `HTTP 429` al 6° tentativo (`Tentativo 6 -> HTTP 429`), con registrazione dei warning nei log applicativi.

## CRUD delle prenotazioni (`Booking`), proprietà (*ownership*), validazione e test end-to-end

### 1. Architettura del modulo e controllo di proprietà (*ownership*)
- **Modello e relazione (`app/models.py`):** la risorsa `Booking` è associata a `User` tramite `user_id` (`ForeignKey("users.id")`, indicizzato) e include `title` (`String(100)`, obbligatorio), `booking_date` (`String(20)`, obbligatorio), `status` (`String(20)`, default `"pending"`, obbligatorio), `notes` (`Text`, opzionale) e `created_at` (`DateTime(timezone=True)` in UTC).
- **Autenticazione e visibilità (`GET /bookings/`):** tutte le rotte del blueprint `bookings` sono protette da `@login_required`. Nella vista elenco (`index`), un utente con ruolo `admin` visualizza tutte le prenotazioni, mentre un utente standard visualizza esclusivamente le proprie (`Booking.user_id == g.current_user.id`).
- **Verifica di proprietà e ruoli (`_can_manage_booking`):** sulle operazioni riferite a una singola prenotazione (`detail`, `edit`, `delete`), il record viene recuperato con `db.get_or_404(Booking, booking_id)` e verificato tramite `_can_manage_booking(booking)` (vero solo se `booking.user_id == g.current_user.id` oppure ruolo `admin`). In caso di accesso non autorizzato la rotta invoca `abort(403)`, attivando l'handler dedicato (`app/templates/errors/403.html`).
- **Assegnazione sicura dell'autore:** in creazione (`POST /bookings/new`), `user_id` viene sempre assegnato lato server a `g.current_user.id`, ignorando qualsiasi eventuale parametro esterno.

### 2. Validazione degli input lato server e protezione CSRF
- **Validazione centralizzata (`_parse_and_validate_booking_form`):** prima di scrivere o aggiornare il database, i campi del form vengono normalizzati (`.strip()`) e controllati lato server:
  - `title`: obbligatorio e lunghezza massima di `100` caratteri.
  - `booking_date`: obbligatorio, lunghezza massima `20` caratteri, formato ISO `YYYY-MM-DD` valido (`date.fromisoformat`) e non antecedente alla data odierna (`date.today()`).
  - `status`: ammesso unicamente all'interno dell'insieme controllato `ALLOWED_STATUSES = {"pending", "confirmed", "cancelled"}`.
  - `notes`: opzionale, normalizzato a `None` se vuoto e limitato a `1000` caratteri.
  - In presenza di errori di validazione, vengono emessi messaggi `flash` di categoria `"danger"`, il form viene riproposto mantenendo i dati inseriti e la risposta restituisce status `HTTP 400`.
- **Protezione CSRF sulle mutazioni:** ogni form `POST` nei template (`index.html`, `form.html`, `detail.html`) include `<input type="hidden" name="csrf_token" value="{{ csrf_token() }}">` e viene validato preventivamente a monte tramite `validate_csrf_token()` registrato su `@app.before_request`.

### 3. Template Jinja2 (`app/templates/bookings/`)
Tutti i template estendono `base.html` (riutilizzando `partials/navbar.html` e `partials/flash_messages.html`):
- **`index.html`:** visualizza l'elenco delle prenotazioni accessibili all'utente, il link a `bookings.create` e, per ciascun record, i collegamenti a `bookings.detail`, `bookings.edit` e il form `POST` verso `bookings.delete` protetto da `csrf_token()`.
- **`form.html`:** gestisce in modo unificato creazione (`bookings.create`) e modifica (`bookings.edit`), precompilando i campi con i valori inviati in caso di errore (`400`) o con i dati esistenti della prenotazione in modifica.
- **`detail.html`:** espone i dettagli completi della prenotazione (`title`, `booking_date`, `status`, proprietario, `notes`) insieme alle azioni di modifica, eliminazione (`POST`) e ritorno all'elenco.

### 4. Esecuzione dei test end-to-end via `curl.exe` su PowerShell

#### Sequenza di verifica eseguita
1. **Registrazione e autenticazione del proprietario (`utente_uno`):**
   - `POST /auth/register` con token CSRF di sessione -> `HTTP 302`.
   - `POST /auth/login` con cookie di sessione persistente (`u1_cookies.txt`) -> `HTTP 302`.
2. **Validazione negativa e creazione (`POST /bookings/new`):**
   - Tentativo con `booking_date` nel passato -> `HTTP 400` (`Data passata -> HTTP 400`).
   - Tentativo con `title` vuoto -> `HTTP 400` (`Titolo vuoto -> HTTP 400`).
   - Invio valido (`title`, data futura, `status=confirmed`, `notes`) -> `HTTP 302` (`Creazione valida -> HTTP 302`).
3. **Lettura elenco, dettaglio e modifica (`GET` / `POST /bookings/2/edit`):**
   - Individuazione della risorsa creata (`ID prenotazione trovata: 2`).
   - `GET /bookings/2` -> `HTTP 200` (`Dettaglio /bookings/2 -> HTTP 200`).
   - `POST /bookings/2/edit` con token CSRF aggiornato -> `HTTP 302` (`Modifica /bookings/2/edit -> HTTP 302`).
4. **Verifica *ownership* con secondo utente (`utente_due`):**
   - Registrazione e login di `utente_due` (`u2_cookies.txt`) -> `HTTP 302`.
   - Richiesta `GET /bookings/2` -> `HTTP 403` (`Ownership GET /bookings/2 -> HTTP 403`).
   - Richiesta `GET /bookings/2/edit` -> `HTTP 403` (`Ownership GET /bookings/2/edit -> HTTP 403`).
5. **Eliminazione e verifica post-cancellazione (`POST /bookings/2/delete`):**
   - Invio `POST /bookings/2/delete` con sessione di `utente_uno` e token CSRF -> `HTTP 302` (`Eliminazione /bookings/2/delete -> HTTP 302`).
   - Successiva richiesta `GET /bookings/2` -> `HTTP 404` (`Verifica post-delete /bookings/2 -> HTTP 404`).

#### Riepilogo dei risultati

| Fase di verifica | Endpoint / Azione | Esito osservato | Esito atteso |
| :--- | :--- | :--- | :--- |
| Registrazione e login `utente_uno` | `POST /auth/register`, `POST /auth/login` | `HTTP 302` | `HTTP 302` |
| Validazione data passata | `POST /bookings/new` (`booking_date` passato) | `HTTP 400` | `HTTP 400` |
| Validazione titolo vuoto | `POST /bookings/new` (`title` vuoto) | `HTTP 400` | `HTTP 400` |
| Creazione prenotazione | `POST /bookings/new` (dati validi) | `HTTP 302` | `HTTP 302` |
| Dettaglio e modifica | `GET /bookings/2`, `POST /bookings/2/edit` | `HTTP 200` / `HTTP 302` | `HTTP 200` / `HTTP 302` |
| Controllo *ownership* (`utente_due`) | `GET /bookings/2`, `GET /bookings/2/edit` | `HTTP 403` | `HTTP 403` |
| Eliminazione e verifica finale | `POST /bookings/2/delete`, `GET /bookings/2` | `HTTP 302` / `HTTP 404` | `HTTP 302` / `HTTP 404` |

#### Comandi di test riproducibili su PowerShell (`curl.exe`)

> **Prerequisito:** server Flask avviato in locale su `http://127.0.0.1:5000` e comandi eseguiti nella root del progetto (`auth_lab_project`) mantenendo lo stesso file cookie (`-c` / `-b`) per ciascuna sessione utente.

```powershell
$baseUrl = "[http://127.0.0.1:5000](http://127.0.0.1:5000)"
$tomorrow = (Get-Date).AddDays(1).ToString("yyyy-MM-dd")
$yesterday = (Get-Date).AddDays(-1).ToString("yyyy-MM-dd")

# 1. Registrazione e login di utente_uno (proprietario)
curl.exe -s -c u1_cookies.txt "$baseUrl/auth/register" -o reg1.html
$csrfReg1 = ([regex]::Match((Get-Content reg1.html -Raw), 'name="csrf_token"\s+value="([^"]+)"')).Groups[1].Value

curl.exe -s -o NUL -w "Registrazione utente_uno -> HTTP %{http_code}`n" `
  -b u1_cookies.txt -c u1_cookies.txt -X POST `
  -d "csrf_token=$csrfReg1&username=utente_uno&email=utente_uno@test.it&password=TestPass123!" `
  "$baseUrl/auth/register"

curl.exe -s -b u1_cookies.txt -c u1_cookies.txt "$baseUrl/auth/login" -o log1.html
$csrfLog1 = ([regex]::Match((Get-Content log1.html -Raw), 'name="csrf_token"\s+value="([^"]+)"')).Groups[1].Value

curl.exe -s -o NUL -w "Login utente_uno -> HTTP %{http_code}`n" `
  -b u1_cookies.txt -c u1_cookies.txt -X POST `
  -d "csrf_token=$csrfLog1&identifier=utente_uno&password=TestPass123!" `
  "$baseUrl/auth/login"

# 2. Validazione negativa (400) e creazione prenotazione valida (302)
curl.exe -s -b u1_cookies.txt -c u1_cookies.txt "$baseUrl/bookings/new" -o new_b.html
$csrfNew = ([regex]::Match((Get-Content new_b.html -Raw), 'name="csrf_token"\s+value="([^"]+)"')).Groups[1].Value

curl.exe -s -o NUL -w "Data passata -> HTTP %{http_code}`n" `
  -b u1_cookies.txt -c u1_cookies.txt -X POST `
  -d "csrf_token=$csrfNew&title=Test+Passato&booking_date=$yesterday&status=pending&notes=Errore" `
  "$baseUrl/bookings/new"

curl.exe -s -o NUL -w "Titolo vuoto -> HTTP %{http_code}`n" `
  -b u1_cookies.txt -c u1_cookies.txt -X POST `
  -d "csrf_token=$csrfNew&title=&booking_date=$tomorrow&status=pending&notes=Errore" `
  "$baseUrl/bookings/new"

curl.exe -s -o NUL -w "Creazione valida -> HTTP %{http_code}`n" `
  -b u1_cookies.txt -c u1_cookies.txt -X POST `
  -d "csrf_token=$csrfNew&title=Prenotazione+Utente+Uno&booking_date=$tomorrow&status=confirmed&notes=Nota+CLI" `
  "$baseUrl/bookings/new"

# 3. Lettura elenco/dettaglio (200) e modifica (302)
curl.exe -s -b u1_cookies.txt -c u1_cookies.txt "$baseUrl/bookings/" -o list_b.html
$bookingId = ([regex]::Match((Get-Content list_b.html -Raw), 'href="/bookings/(\d+)"')).Groups[1].Value

curl.exe -s -o NUL -w "Dettaglio /bookings/$bookingId -> HTTP %{http_code}`n" `
  -b u1_cookies.txt -c u1_cookies.txt "$baseUrl/bookings/$bookingId"

curl.exe -s -b u1_cookies.txt -c u1_cookies.txt "$baseUrl/bookings/$bookingId/edit" -o edit_b.html
$csrfEdit = ([regex]::Match((Get-Content edit_b.html -Raw), 'name="csrf_token"\s+value="([^"]+)"')).Groups[1].Value

curl.exe -s -o NUL -w "Modifica /bookings/$bookingId/edit -> HTTP %{http_code}`n" `
  -b u1_cookies.txt -c u1_cookies.txt -X POST `
  -d "csrf_token=$csrfEdit&title=Prenotazione+Modificata+CLI&booking_date=$tomorrow&status=pending&notes=Aggiornata" `
  "$baseUrl/bookings/$bookingId/edit"

# 4. Controllo ownership (403) con secondo utente autenticato (utente_due)
curl.exe -s -c u2_cookies.txt "$baseUrl/auth/register" -o reg2.html
$csrfReg2 = ([regex]::Match((Get-Content reg2.html -Raw), 'name="csrf_token"\s+value="([^"]+)"')).Groups[1].Value

curl.exe -s -o NUL -b u2_cookies.txt -c u2_cookies.txt -X POST `
  -d "csrf_token=$csrfReg2&username=utente_due&email=utente_due@test.it&password=TestPass123!" `
  "$baseUrl/auth/register"

curl.exe -s -b u2_cookies.txt -c u2_cookies.txt "$baseUrl/auth/login" -o log2.html
$csrfLog2 = ([regex]::Match((Get-Content log2.html -Raw), 'name="csrf_token"\s+value="([^"]+)"')).Groups[1].Value

curl.exe -s -o NUL -b u2_cookies.txt -c u2_cookies.txt -X POST `
  -d "csrf_token=$csrfLog2&identifier=utente_due&password=TestPass123!" `
  "$baseUrl/auth/login"

curl.exe -s -o NUL -w "Ownership GET /bookings/$bookingId -> HTTP %{http_code}`n" `
  -b u2_cookies.txt -c u2_cookies.txt "$baseUrl/bookings/$bookingId"

curl.exe -s -o NUL -w "Ownership GET /bookings/$bookingId/edit -> HTTP %{http_code}`n" `
  -b u2_cookies.txt -c u2_cookies.txt "$baseUrl/bookings/$bookingId/edit"

# 5. Eliminazione (302) da parte del proprietario e verifica post-delete (404)
curl.exe -s -b u1_cookies.txt -c u1_cookies.txt "$baseUrl/bookings/$bookingId" -o del_b.html
$csrfDel = ([regex]::Match((Get-Content del_b.html -Raw), 'name="csrf_token"\s+value="([^"]+)"')).Groups[1].Value

curl.exe -s -o NUL -w "Eliminazione /bookings/$bookingId/delete -> HTTP %{http_code}`n" `
  -b u1_cookies.txt -c u1_cookies.txt -X POST `
  -d "csrf_token=$csrfDel" `
  "$baseUrl/bookings/$bookingId/delete"

curl.exe -s -o NUL -w "Verifica post-delete /bookings/$bookingId -> HTTP %{http_code}`n" `
  -b u1_cookies.txt -c u1_cookies.txt "$baseUrl/bookings/$bookingId"

# 6. Pulizia file temporanei di test
Remove-Item u1_cookies.txt, u2_cookies.txt, reg1.html, log1.html, reg2.html, log2.html, new_b.html, list_b.html, edit_b.html, del_b.html -ErrorAction SilentlyContinue

```
### 5. Conclusioni
-L'intero ciclo **CRUD** su `Booking` funziona in modo coerente con i requisiti di sicurezza e integrità dei dati: ogni operazione su singolo record è subordinata a sessione autenticata, controllo di proprietà (`403` su risorse altrui), validazione rigorosa lato server (`400` su input non validi, nessun `500` applicativo) e verifica CSRF su tutte le richieste `POST`.
-L'uso di cookie di sessione persistenti (`-c` / `-b`) e l'estrazione dinamica del `csrf_token` per ciascun form garantiscono la coerenza crittografica tra sessione e token durante i test automatizzati da riga di comando.

## Area amministrativa (`/admin/dashboard`)
### Implementazione della dashboard amministrativa (`app/routes/admin.py`, `app/templates/admin/dashboard.html`)
- ho aggiornato la rotta `GET /admin/dashboard` (protetta da `@role_required("admin")`) affinché interroghi utenti, ruoli e prenotazioni tramite `db.session.scalars(db.select(...))` e renderizzi il nuovo template `app/templates/admin/dashboard.html` estendendo `base.html`.
- la rotta iniziale restituiva solo una stringa statica; collegare i dati reali dal database e mostrare una tabella riepilogativa di utenti e prenotazioni rende la vista amministrativa concreta mantenendo il blocco `403` per i ruoli non autorizzati e il redirect al login per gli utenti non autenticati.

### Verifica accessi su `/admin/dashboard`
- assegnato il ruolo `admin` all'account `testadmin` tramite script CLI su database SQLite e verificati i tre scenari di accesso su `/admin/dashboard`: utente non autenticato, utente con ruolo `user` e utente autenticato con ruolo `admin`.
- conferma end-to-end che la protezione basata su `@role_required("admin")` reindirizza al login chi non è autenticato (`302`), blocca gli utenti standard (`403`) e consente l'accesso alla dashboard con query reali solo agli amministratori (`200`), senza alterare la regola di registrazione pubblica che assegna sempre il ruolo `user`.


#### Conferma password in registrazione (`app/routes/auth.py`, `app/templates/auth/register.html`)
- aggiunto il campo `confirm_password` ("Ripeti password") nel form di registrazione e controllato lato server in `POST /auth/register` che sia compilato e identico a `password` (restituendo `HTTP 400` con messaggio `flash` `"danger"` in caso contrario).
- riduce il rischio che l'utente completi la registrazione con un refuso nella password senza accorgersene, mantenendo la verifica definitiva e sicura lato server anche se la validazione HTML viene aggirata.

### Correzione link registrazione e visibilità voce `Admin` nella navbar (`app/templates/partials/navbar.html`)
- corretto il link `Registrati` per utenti non autenticati affinché punti a `url_for('auth.register')` anziché a `url_for('admin.dashboard')`, e condizionata la visualizzazione del link `Admin` ai soli utenti autenticati con ruolo `admin`.
- il link errato reindirizzava a `/auth/login?next=/admin/dashboard` quando si cliccava su `Registrati`, mentre mostrare `Admin` agli utenti standard esponeva un collegamento riservato nell'interfaccia pur restando protetto lato server da `@role_required("admin")`. La separazione dei ruoli in registrazione mantiene invariato l'assegnazione automatica del ruolo `user` secondo il principio del minimo privilegio.

## Flusso di recupero password e simulazione invio email

### Rotte, template e simulazione email (`app/password_reset.py`, `app/routes/auth.py`, `app/templates/auth/`)
- aggiunto `send_password_reset_email` in `app/password_reset.py` per registrare il link di reset tramite logger applicativo, implementate le rotte `/auth/forgot-password` e `/auth/reset-password/<token>` in `app/routes/auth.py` e creati i template `forgot_password.html` e `reset_password.html` con protezione CSRF e validazione della nuova password.
- consente di testare l'intero ciclo di recupero password in locale senza un server SMTP reale, mantenendo una risposta uniforme in richiesta reset (per non rivelare l'esistenza di un account), verificando validità e scadenza del token e invalidandolo automaticamente dopo l'aggiornamento dell'hash password.

- **Aggiornamento pagina di login (`app/templates/auth/login.html`):** aggiunto il collegamento a `url_for('auth.forgot_password')` nella vista di login così l'utente può avviare il recupero password direttamente dall'interfaccia senza dover digitare l'URL manualmente.

### Suite di test automatizzati con `pytest` per il flusso di recupero password (`tests/test_password_reset.py`)

- **Impostazioni:**
  - Configurato `pytest` (`pytest-9.2.0`) nell'ambiente virtuale `venv` del progetto (`auth_lab_project`) e creata la suite di test in `tests/test_password_reset.py` con database SQLite temporaneo isolato tramite `tmp_path` e `test_client()` di Flask.
  - Verificata la rotta `/auth/forgot-password` (`GET` e `POST`) controllando la risposta uniforme anti-enumerazione per email esistenti e non esistenti, nonché l'invocazione della simulazione email (`send_password_reset_email` tramite `monkeypatch`) solo in presenza di un account valido.
  - Verificata la rotta `/auth/reset-password/<token>` (`GET` e `POST`) per i casi di token non valido/alterato (`400`), token scaduto (`max_age`), password non coincidente o non conforme ai requisiti di robustezza (`400` con hash invariato), aggiornamento riuscito della password (`302` verso login e verifica tramite `check_password_hash`) e invalidazione del token dopo l'uso (`400` al riutilizzo).

```powershell
python -m pytest tests\test_password_reset.py -v -s
```
  - Consente di validare in modo automatico, isolato e ripetibile il comportamento funzionale e i requisiti di sicurezza del recupero password senza dover rieseguire manualmente le richieste HTTP ad ogni modifica né dipendere da un server SMTP esterno.
  - Garantisce che il database di sviluppo non venga alterato durante i test e che i casi limite (token manomessi, scaduti, riutilizzati o password deboli) restino coperti nel tempo.

- **Criticità riscontrate durante l'impostazione e l'esecuzione, cause e soluzioni:**
  - **`pytest` non trovato / `No module named pytest`:** al primo avvio `pytest` non era ancora installato nel `venv` attivo; risolto installandolo nell'ambiente virtuale (`python -m pip install pytest`) e avviando la suite con `python -m pytest tests\test_password_reset.py -v` per includere correttamente il percorso del progetto.
  - **Scadenza del token non deterministica con `time.sleep(1.1)` e `max_age=1`:** poiché `itsdangerous.timed` gestisce i timestamp a secondi interi, un breve `sleep` poteva risultare non ancora scaduto rispetto a `max_age=1`; risolto simulando l'avanzamento temporale tramite `monkeypatch`.
  - **`AttributeError: 'function' object has no attribute 'time'`:** sostituendo `itsdangerous.timed.time` con una funzione `lambda`, la chiamata interna `time.time()` del modulo `itsdangerous` ha tentato di accedere a `.time` su una funzione; risolto salvando il riferimento originale (`real_time = time.time`) e applicando `monkeypatch.setattr("time.time", lambda: real_time() + 10)`.



  ![Risultati esecuzione pytest](docs/images/pytest_password_reset.png)
  1. `test_forgot_password_uniform_response_and_email_simulation`: conferma la risposta uniforme su `/auth/forgot-password` e l'invio simulato dell'email solo per account esistenti.
  2. `test_reset_password_invalid_and_expired_token`: verifica il rifiuto (`400`) di token alterati o scaduti.
  3. `test_reset_password_validation_and_token_invalidation_after_use`: conferma la validazione della nuova password, l'aggiornamento dell'hash nel database e l'invalidazione immediata del token dopo il primo utilizzo.


### Verifica del contenuto dell'email simulata e rifinitura della suite `pytest` (`tests/test_password_reset.py`)
  - Aggiornato `tests/test_password_reset.py` per importare `send_password_reset_email` direttamente da `app.password_reset` e verificare tramite la fixture `caplog` (`caplog.set_level("INFO")`) che il logger applicativo registri effettivamente il blocco `[SIMULATED EMAIL]`, l'indirizzo del destinatario e il link di ripristino password.
  - Allineati i commenti di test in `test_reset_password_invalid_and_expired_token` alla soglia effettivamente usata (`max_age=5` con simulazione temporale tramite `monkeypatch` su `time.time`) e ripuliti i controlli sul flusso di recupero password.

  - Evita di lasciare fixture o configurazioni di log (`caplog`) non verificate da asserzioni esplicite e assicura che la simulazione testuale dell'email di recupero/ripristino password sia coperta in modo automatico e leggibile nella suite di test.

### Verifica da terminale della simulazione email, notifiche e token (`pytest -s` e `python run.py`)

  - Verificata la visualizzazione nel terminale del contenuto completo dell'email fittizia di recupero password, del link con token firmato `/auth/reset-password/<token>`, della scadenza e del flusso di notifica/redirect tramite due metodi complementari: esecuzione automatizzata con `pytest -s` e avvio interattivo dell'applicazione con `python run.py` su database reale (con utente `mario@example.com`).
  - Documentato il perché della doppia stampa osservata con `python run.py`: la presenza simultanea di `current_app.logger.info(...)` (con livello `INFO` attivo su logger/handler) e di `print(..., flush=True)` in `send_password_reset_email` fa comparire il blocco sia tramite il logger formattato (`INFO in password_reset: ...`) sia come stampa diretta su `stdout`.


  - Permette di ispezionare in modo trasparente e immediato il testo ricevuto dall'utente nella simulazione email, verificare che il token venga generato solo per account esistenti e controllare il comportamento delle risposte/notifiche (`302` verso `/auth/login`, messaggio uniforme e `400` su token non validi, scaduti o riutilizzati).
  - Chiarisce la differenza tra l'ambiente di test isolato (`pytest`, su SQLite temporaneo in `tmp_path`) e l'esecuzione live dell'app (`python run.py`, sul database del progetto).

## Metodo 1 — con `pytest -s` (database temporaneo isolato)
In modalità verbosa (-v) disabilitando la cattura dell'output (-s), così stdout e i log vengono mostrati in diretta nel terminale senza alterare il database reale.
```powershell
python -m pytest tests\test_password_reset.py -v -s
```
#### Metodo 2 — Verifica interattiva con `python run.py` (database reale e flusso end-to-end)

-  verificato l'intero flusso di recupero e reimpostazione password dal vivo avviando l'applicazione Flask sul database reale (`mario@example.com`), ispezionando in console la generazione del link firmato `/auth/reset-password/<token>`, il testo dell'email simulata, i codici di stato HTTP (`302` -> `200`) e le notifiche (`flash`) nell'interfaccia.
- consente di validare il comportamento reale dell'applicazione end-to-end (dal form `/auth/forgot-password` al reindirizzamento su `/auth/login` e all'apertura del link con token), verificando che la simulazione email avvenga solo per account esistenti senza dipendere da un server SMTP esterno.
![Risultati reset password](docs/images/test_reset_pass_link.png)
1. Avvia l'applicazione in modalità debug (con ricaricamento automatico alle modifiche e livello di log `INFO` attivo su `app.logger`):

```powershell
$env:FLASK_DEBUG="1"
python run.py
```
![Risultati reset password](docs/images/test_link_scaduto.png)


### Endpoint di verifica token (`/auth/verify-token/<string:activation_token>`)
  - Introdotto un endpoint `GET` dedicato alla validazione esplicita di un token firmato ricevuto nell'URL, separando l'operazione di verifica/attivazione da quella di reimpostazione password.
  - Utilizzato un `salt` applicativo dedicato (`auth-lab-account-activation-v1`) rispetto al reset password (`auth-lab-password-reset-v1`) e una scadenza temporale (`max_age`), impedendo qualsiasi riutilizzo incrociato dei token tra contesti diversi e garantendo risposte uniformi (`400`) in caso di token alterati, malformati o scaduti.

  - `app/password_reset.py`: implementate `generate_activation_token(user)` e `verify_activation_token(token, max_age)` tramite `URLSafeTimedSerializer`, con validazione della firma, del `purpose` nel payload e dell'esistenza dell'utente a database.
  - `app/routes/auth.py`: aggiunta la rotta `GET /auth/verify-token/<string:activation_token>` (`verify_token`), che restituisce `400` con messaggio uniforme su token non valido/scaduto oppure reindirizza (`302`) a `/auth/login` con notifica `flash` di conferma.
  - `tests/test_password_reset.py`: aggiunto `test_verify_activation_token_valid_invalid_and_expired` per verificare token errati (`400`), validi (`302` -> `200`) e scaduti (`None` su `max_age` superato).

- **Conclusioni:**
  - L'endpoint completa la gestione sicura dei token firmati lato server e supera i test automatizzati `pytest` senza dipendenze esterne.

### Cambio ruolo attivo in sessione senza logout (`User <-> Role`)

- **Alleniamento Ruoli, Permessi e Sessioni**
  - Consentire a un account multi-ruolo (come `mario` con `user` e `admin`) di passare da un ruolo all'altro nella sessione corrente senza effettuare `logout` e nuovo `login` rende più fluida la verifica dei permessi in fase di test e utilizzo.
  - Mantenere `active_role` in sessione ma validarlo sempre lato server contro i ruoli effettivamente assegnati all'utente nel database previene l'escalation di privilegi via manipolazione della richiesta o della sessione.

- **Aggiornamenti e inserimenti:**
  - `app/models.py`: introdotta la tabella associativa `user_roles` e la relazione multi `roles` su `User`, con i metodi `role_names()` e `has_role()`.
  - `app/auth_utils.py`: aggiunto `get_active_role(user)` con validazione e fallback sicuro su ruolo assegnato, aggiornando `role_required` affinché controlli il ruolo attivo.
  - `app/routes/auth.py`: inizializzato `active_role` al login e aggiunta la rotta `POST /auth/switch-role` con controllo autorizzazione, log di audit e redirect sicuro.
  - `app/routes/bookings.py`: allineato `_is_admin()` al ruolo attivo e ai ruoli posseduti dall'utente.
  - `tests/test_role_switch.py`: aggiunti test per il cambio ruolo senza logout (`user` -> `admin` -> `user`) e per il rifiuto (`403`) di ruoli non assegnati.

- **Conclusioni:**
  - Il cambio ruolo avviene istantaneamente nella stessa sessione senza perdere l'autenticazione, rispettando i vincoli di autorizzazione `403` e risultando coperto da test `pytest`.

**Testiamo il cambio  attivo User-Roles in isolamento su SQLite temporaneo**
- Creamo `test_role_switch.py` per verificare l'utente con entrambi ruoli (`user`e `admin`) che fa login, accede ad `/admin/dashboard` dopo aver switchato nella sessione corrente ad `admin`senza logout, e nuovo `login` rende più fluida la verifica dei permessi in fase di test e utilizzo
- Mantenere `active_role` in sessione ma validarlo sempre lato server contro i ruoli effettivamente assegnati all'utente nel database. Tentativo di switch verso un ruolo non posseduto**, bloccato con `403`e `active_role` invariato.

- **Verifica CSRF nei test del cambio ruolo:**
  - Durante l'esecuzione di `tests/test_role_switch.py`, le richieste `POST` verso `/auth/login` e `/auth/switch-role` hanno restituito `400` (`CSRF token mancante`) perché la protezione CSRF applicativa (`security_utils.py`) valida il token indipendentemente da `WTF_CSRF_ENABLED`.
  - Aggiornati gli helper del test per estrarre e inviare `csrf_token` nelle richieste `POST`, allineando i test al comportamento di sicurezza reale dell'applicazione.

- **Errori riscontrati:**
  - **Import circolare in raccolta test (`ImportError`):** `get_active_role` veniva importato in modo circolare in `app/routes/auth.py`; risolto importandolo direttamente da `app.auth_utils`.
  - **Token CSRF mancante (`400 Bad Request`):** le `POST` nei test verso `/auth/login` e `/auth/switch-role` venivano rifiutate dal controllo CSRF applicativo; risolto estraendo e includendo `csrf_token` tramite helper `_extract_csrf_token`.
  - **Risposta `None` nella view e refusi nei test (`TypeError` / `400`):** verificato che `auth.switch_role` restituisca sempre una risposta HTTP valida e corretti refusi nei test (`session_transaction`, `follow_redirects`, `assert` finale e invio del token CSRF anche sul test di ruolo non assegnato).

- **Conclusioni:**
  - L'iterazione di test ha evidenziato vincoli reali di importazione, protezione CSRF e gestione delle risposte HTTP, portando a una base più solida e verificabile.

- **Risultati ottenuti:**
  - Tutti i test della suite (`test_password_reset.py` e `test_role_switch.py`) sono terminati con esito positivo (`PASSED` al 100%).

![Risultato esecuzione pytest per il cambio ruolo senza logout](docs/images/pytest_role_switch_passed.png)

- **Conclusioni:**
  - Il flusso di cambio ruolo senza logout è validato sia sul piano funzionale sia su quello della sicurezza (controllo lato server dei ruoli assegnati e protezione CSRF).

  ### Correzione e sostituzione di `switch_role` in `app/routes/auth.py`
  - La rotta `POST /auth/switch-role` deve aggiornare `session["active_role"]` e `session["role"]` solo dopo aver verificato lato server che il ruolo richiesto esista ed appartenga davvero all'utente autenticato (`user.role_names()`), restituendo `403` in caso di ruolo non valido o non assegnato ed effettuando un redirect (`302`) verso la destinazione prevista in caso di esito positivo.
  - **Sostituzione in `app/routes/auth.py`:**
  - Sostituita la `switch_role()` con un controllo esplicito su `target_role in assigned_roles`:
    - **Blocco non autorizzato (`403`):** in caso di `target_role` vuoto o assente da `assigned_roles`, registra un avviso nei log, mostra un messaggio `flash` di errore e chiama `abort(403)` senza modificare la sessione.
    - **Cambio ruolo valido (`302`):** aggiorna `session["active_role"]` e `session["role"]` con `target_role`, registra l'evento informativo nel log, mostra conferma tramite `flash` e reindirizza in modo sicuro (`_is_safe_next_url(next_url)` oppure verso `admin.dashboard` se `target_role == "admin"` o `main.index` negli altri casi).

- **Errore riscontrato:**
  - Nella versione precedente di `switch_role()`, la condizione `if not target_role or target_role not in assigned_roles:` eseguiva il cambio ruolo proprio sui ruoli non assegnati e restituiva status `403` anche sui redirect di successo, causando fallimenti in `pytest` (`403` invece di `302` e assenza di blocco su ruolo non posseduto).

- **Conclusioni:**
  - La sostituzione ha allineato codici di stato HTTP, gestione della sessione e controllo autorizzativo lato server, permettendo ai test in `tests/test_role_switch.py` di superare tutte le verifiche.

### Campo "tipo servizio" (`service_type`) nel modello e nelle viste di `Booking`
  - Rendere esplicita la tipologia di prestazione associata a una prenotazione (`service_type`) tramite un insieme controllato di valori (`ALLOWED_SERVICE_TYPES`) evita stringhe libere incoerenti e impedisce l'inserimento di valori non previsti tramite validazione lato server.

  - `app/models.py`: aggiunto il campo `service_type` su `Booking` con valore predefinito `"standard"`.
  - `app/routes/bookings.py`: introdotta `ALLOWED_SERVICE_TYPES` e validato `service_type` in `_parse_and_validate_booking_form`, salvandolo e aggiornandolo nelle rotte `create` ed `edit`.
  - `templates/bookings/form.html` e template di dettaglio: aggiunto il selettore `service_type` nel form e la visualizzazione del tipo servizio nel dettaglio prenotazione.
  - `tests/test_booking_service_type.py`: aggiunti test per creazione, visualizzazione nel dettaglio, modifica del tipo servizio e rifiuto (`400`) di valori non ammessi.

- **Conclusioni:**
  - Il ciclo completo di creazione, lettura del dettaglio, modifica e validazione del tipo servizio è integrato nell'applicazione e verificato con `pytest`.

  ### Verifica interfaccia web, cambio ruolo (`mario` vs `luigi`) e ottimizzazione UI
  
  - **Verifica `403` su `/admin/dashboard`:** l'accesso a `/admin/dashboard` con ruolo attivo `user` (sia per `luigi` sia per `mario` prima dello switch) restituisce `403 — Accesso negato` tramite `@role_required("admin")` e l'handler `403`, confermando la protezione delle rotte amministrative.
  - **Visibilità del controllo di switch:**  in `app/templates/base.html` è stato inserito il form `POST /auth/switch-role` con `csrf_token` condizionato a `g.current_user and g.current_user.role_names()|length > 1`; verificato a DB che `mario` possiede `['user', 'admin']` (pulsante visibile) e `luigi` possiede `['user']` (pulsante assente).
- **Conclusioni:**
  - Il comportamento lato web rispecchia i vincoli di autorizzazione.

  ### Rifinitura UI: barra di navigazione (`navbar.html`), layout base (`base.html`) e cambio ruolo attivo
  - **`app/templates/base.html`:** rimosso il form isolato del cambio ruolo dal corpo principale e introdotto un foglio di stile interno (`<style>`) per spaziature, allineamento flexbox della navbar, pulsanti uniformi (`.btn-switch`), pannelli richiudibili (`.sys-details`) e tabelle (`.data-table`).
  - **`app/templates/partials/navbar.html`:**
    - Calcolato il ruolo attivo corrente (`current_r = session.get('active_role') or session.get('role') or 'user'`) e il ruolo alternativo (`next_r`).
    - Mostrato il link `Admin` solo quando `current_r == 'admin'` (principio del minimo privilegio sincronizzato con la sessione attiva).
    - Integrato il badge `Utente: <username> (<current_r>)` e, solo per utenti multi-ruolo (`g.current_user.role_names()|length > 1`), il form `POST /auth/switch-role` con `csrf_token` e pulsante dinamico (`Passa a admin` / `Passa a user`).
    - Allineati nella stessa barra il pulsante `Logout` (per utenti autenticati) o i link `Login` / `Registrati` (per utenti anonimi).
- **Conclusioni:**
  - L'interfaccia web riflette in tempo reale il ruolo attivo della sessione (`user` o `admin`), espone il pulsante di switch solo agli account abilitati (`mario -> ['user', 'admin']`) e mantiene tutti gli 8 test `pytest` verdi.

### — Sicurezza di autenticazione, sessione, rate limiting e CSRF
  - Consolidare le difese applicative (controllo ruoli attivi, limitazione dei tentativi di accesso, protezione CSRF e flag dei cookie di sessione) e verificare che l'entrypoint dell'applicazione esponga correttamente l'istanza `Flask` prima di procedere alle aree successive.

- **Aggiornamenti effettuati:**
  - **Annotazione di ritorno su `get_active_role`:** aggiornata la firma in `str | None` per allineare il tipo dichiarato al valore effettivamente restituito (già committato e pushato in precedenza).
  - **Riorganizzazione e mascheramento IP in `app/security_utils.py`:** strutturato il modulo in sezioni logiche distinte (*Rate Limiting login* e *Protezione CSRF*) e introdotta `mask_ip()` per mascherare l'ultimo ottetto IPv4 nei log di avviso CSRF (già committato e pushato in precedenza; ora allineata la formattazione del modulo).
  - **Verifica `run.py` e tipo di `run.app`:** controllato l'entrypoint `run.py` e verificato tramite `python -c "import run; print(type(run.app))"` che `run.app` restituisce `<class 'flask.app.Flask'>`.
  - **Suite di test dedicata (`tests/test_auth_and_session_security.py`):** aggiunti test sui flag dei cookie di sessione (`SESSION_COOKIE_HTTPONLY`, `SESSION_COOKIE_SAMESITE`, `SESSION_COOKIE_SECURE`), sul comportamento di `LoginRateLimiter` e `mask_ip()`, e sul rifiuto (`400`) delle richieste `POST` prive di token CSRF valido.
  - **Riorganizzazione e `mask_ip()` in `app/security_utils.py`:** suddiviso il modulo in sezioni logiche (*Rate Limiting login* e *Protezione CSRF*) e collegato `mask_ip()` nei log di avviso CSRF per mascherare l'ultimo ottetto IPv4.
  - **Test e verifica live (`tests/test_auth_and_session_security.py`):** aggiunti test sui flag dei cookie di sessione, sul rate limiter/mascheramento IP e sul rifiuto (`400`) delle `POST` senza token CSRF; verificate dal vivo sia la risposta `400` su `POST /auth/logout` senza token sia il conteggio dei tentativi falliti su `/auth/login`.
- **Esito verifiche:**
  - Suite `pytest` completata con **11 passed (100%)** e `run.app` verificato come `<class 'flask.app.Flask'>`.
- **Conclusioni:**
  - L'Area risulta solida, verificata automaticamente e documentata in modo coerente con la cronologia dei commit su `dev`.

### — Prenotazioni (`Booking`), `service_type` e usabilità

- **Logica della scelta (perché):**
  - Mantenere coerenza tra modello dati, validazione lato server, permessi basati sul ruolo attivo in sessione e template HTML, migliorando la visibilità del tipo di servizio (`service_type`) e l'affidabilità del flusso di prenotazione.

- **Interventi effettuati:**
  - **`app/routes/bookings.py`:** allineata la verifica amministrativa `_is_admin()` al ruolo attivo (`get_active_role(user) == "admin"`) con controllo sicuro su `has_role("admin")`, preservando la validazione lato server (`ALLOWED_SERVICE_TYPES`, `ALLOWED_STATUSES`, data, titolo, note), i controlli di ownership (`403`) e il passaggio di `active_role` alla vista indice.
  - **`app/templates/bookings/form.html` e `app/templates/index.html`:** completato il form con il campo `title` e il selettore `service_type`, esposto `service_type` nella vista indice e allineata la visibilità della colonna utente al ruolo attivo.
  - **`tests/test_bookings_sector.py`:** aggiunti test sulla validazione/visualizzazione di `service_type` e sul rifiuto `403` per accesso a prenotazione di altro utente, riutilizzando l'eventuale ruolo `user` già presente a DB per evitare conflitti di unicità.

- **Esito verifiche:**
  - Suite `pytest` completata con **13 passed (100%)**.

- **Conclusioni:**
  - L'Area risulta coerente, verificata tramite test automatici e tracciata in modo incrementale su `dev`.

### - Navigazione, template e usabilità UI
- **Interventi e verifiche effettuati:**
  - **Template (`base.html`, `partials/navbar.html`, `partials/flash_messages.html`, `admin/dashboard.html`):** verificata la coerenza della barra di navigazione, del cambio ruolo attivo (`active_role`) e dei messaggi `flash`, aggiungendo la colonna `Servizio` (`b.service_type`) nella tabella prenotazioni della dashboard admin.
- **Esito verifiche:**
  - Suite `pytest` verificata con successo.

  ### Campo `title`, tipo servizio (`service_type`) e coerenza dei template

- **Campo `title`:** aggiunto l'input `title` in `app/templates/bookings/form.html` (massimo 100 caratteri) con mantenimento dei valori inseriti in caso di errore (`400`), allineato alla validazione lato server e alla visualizzazione in lista e dettaglio.
- **Tipo servizio (`service_type`):** validato lato server tramite `ALLOWED_SERVICE_TYPES` (`standard`, `consulenza`, `assistenza`, `vip`) e mostrato nella lista prenotazioni, nel form e nella tabella prenotazioni della dashboard admin (`app/templates/admin/dashboard.html`).
- **Ruolo attivo (`active_role`):** il cambio ruolo (`POST /auth/switch-role`) aggiorna il ruolo attivo in sessione senza logout e guida i permessi (`role_required`, `403` sull'altrui prenotazione) e ciò che compare nell'interfaccia.

## Verifica automatica con `pytest` e chiusura Area 3 su `dev`

- **Test automatici (`pytest`):** `python -m pytest -v` completato con **13 passed (100%)**, coprendo sicurezza sessione, rate limit, CSRF, recupero password, cambio ruolo, `service_type` e accesso `403` alle prenotazioni di altri utenti.
- **Controllo finale su `dev`:** verificati avvio app, ruoli, navigazione, messaggi `flash`, dashboard admin e struttura cartelle, con commit separati su `dev`.