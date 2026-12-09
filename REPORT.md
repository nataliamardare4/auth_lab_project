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