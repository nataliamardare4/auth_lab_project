# Report del Progetto — `auth_lab_project`

## Setup dell'ambiente e configurazione iniziale

In questa fase iniziale ho preparato la base del progetto su un branch di sviluppo (`dev`) separato da `main`, così da lavorare in modo ordinato e tenere `main` riservato al codice completato e verificato.

### Struttura e dipendenze
- **Ambiente virtuale (`venv`) e `requirements.txt`:** ho isolato le dipendenze del progetto (`Flask`, `Flask-SQLAlchemy`, `python-dotenv` e relativi pacchetti) così da avere un ambiente riproducibile senza dipendere dall'installazione globale di Python.
- **`.gitignore`:** ho escluso dal controllo versione i file generati in locale o sensibili (`venv/`, `__pycache__/`, `.env`, database locali, `instance/`), evitando di caricare su Git ambienti pesanti o dati locali.

### Gestione delle variabili d'ambiente e cookie di sessione
- **`.env` vs `.env.example`:** i valori reali e i segreti restano in `.env` (ignorato da Git), mentre `.env.example` mostra le chiavi richieste a chi clona il repository senza esporre segreti.
- **`config.py` e `SECRET_KEY`:** `SECRET_KEY` viene letta dall'ambiente e, se assente, ripiega su `os.urandom(32).hex()` per evitare chiavi fisse cablate nel codice.
- **Flag di sicurezza sui cookie di sessione:**
  - `SESSION_COOKIE_HTTPONLY = True`: impedisce l'accesso al cookie tramite JavaScript (`document.cookie`), riducendo il rischio di furto della sessione in caso di XSS.
  - `SESSION_COOKIE_SAMESITE = "Lax"`: limita l'invio del cookie nelle richieste provenienti da altri siti, offrendo una prima difesa contro il CSRF.
  - `SESSION_COOKIE_SECURE`: controllato tramite `parse_bool` da variabile d'ambiente, così resta disattivato su HTTP locale (`127.0.0.1`) ma può essere attivato su HTTPS.