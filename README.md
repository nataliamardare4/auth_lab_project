# Auth Lab Project

Applicazione web modulare in **Flask** e **SQLAlchemy** sviluppata in laboratorio per approfondire autenticazione, sicurezza di sessione, difese contro enumerazione e abuso sui form, gestione multi-ruolo e CRUD delle prenotazioni con controllo di proprietà (`ownership`).

## Funzionalità principali

- **Architettura e configurazione:** Application Factory (`create_app`), estensioni isolate (`db`), variabili d'ambiente gestite tramite `.env` / `parse_bool` e cookie di sessione configurati con `HttpOnly`, `SameSite` e `Secure`.
- **Autenticazione e sessione:** registrazione, login e logout con hashing password tramite `Werkzeug`, protezione anti-*open redirect* (`next`), caricamento dell'utente in `g.current_user` e decoratori `@login_required` / `@role_required`.
- **Difese su `/auth/login`:** messaggio uniforme (`"Credenziali non valide."`), allineamento dei tempi tramite verifica su `DUMMY_PASSWORD_HASH` (senza blocchi artificiali con `time.sleep`), protezione CSRF sui form `POST`, rate limiting a finestra scorrevole con mascheramento IP e logging applicativo.
- **Cambio ruolo attivo (`active_role`):** commutazione del ruolo attivo in sessione (`POST /auth/switch-role`) senza effettuare il logout, con coerenza tra permessi, rotte (`403` su accessi non autorizzati) e interfaccia.
- **Gestione prenotazioni (`Booking`) e dashboard admin:** operazioni CRUD su prenotazioni con validazione lato server (`title`, `service_type`, data e stato), verifica della proprietà (`403` sull'altrui prenotazione) e vista amministrativa riepilogativa.

## Avvio rapido e test

1. **Attiva l'ambiente virtuale e installa le dipendenze:**
   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   pip install -r requirements.txt

## Ringraziamenti

Un ringraziamento speciale al **prof. Mattia Loffredi** [https://github.com/Matty-Coding] per la guida, le spiegazioni, le revisioni e il confronto costante durante il percorso di laboratorio fino all'ultimo giorno di corso.

## Licenza

Distribuito sotto licenza MIT. Vedi il file [LICENSE](LICENSE) per i dettagli completi.