from urllib.parse import urlparse
from flask import Blueprint, abort, g, flash, redirect, render_template, request, session, url_for, current_app
from sqlalchemy import func
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db
from app.models import Role, User

# per gestire rate limit e logging tentativi falliti
from app.security_utils import (
    build_login_rate_key,
    get_client_ip,
    login_rate_limiter,
)

from app.password_reset import (
    generate_password_reset_token,    
    send_password_reset_email,
    verify_password_reset_token,
    verify_activation_token,
)

# aggiornamento User-Role
from app.auth_utils import get_active_role, login_required

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")

# Hash finto pre-calcolato per uniformare il costo computazionale quando l'utente non esiste
DUMMY_PASSWORD_HASH = generate_password_hash("non-existent-user-fallback-password")

def _is_safe_next_url(next_url: str | None) -> bool:
    """Consente solo redirect relativi interni all'applicazione (evita open redirect)."""
    if not next_url:
        return False
    parsed = urlparse(next_url)
    return parsed.scheme == "" and parsed.netloc == "" and next_url.startswith("/")

def _validate_password_strength(password: str) -> list[str]:
    """Verifica i requisiti minimi della password in registrazione."""
    errors: list[str] = []
    if len(password) < 8:
        errors.append("La password deve contenere almeno 8 caratteri.")
    if not any(ch.isalpha() for ch in password):
        errors.append("La password deve contenere almeno una lettera.")
    if not any(ch.isdigit() for ch in password):
        errors.append("La password deve contenere almeno un numero.")
    return errors

@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        # verifica che sia presente e coincida con password prima di creare
        confirm_password = request.form.get("confirm_password") or ""

        # prima verifica campi obbligatori (400)
        if not username or not email or not password or not confirm_password:
            flash("Compila tutti i campi obbligatori.", "danger")
            return render_template("auth/register.html"), 400
        
        # poi chiama _validate_password_strength(password) (400
        password_errors = _validate_password_strength(password)
        if password_errors:
            for err in password_errors:
                flash(err, "danger")
            return render_template("auth/register.html"), 400
        
        # verifica che la password ripetuta coincida (400)
        if password != confirm_password:
            flash("Le due password non coincidono.", "danger")
            return render_template("auth/register.html"), 400
        
        existing_user = db.session.scalar(
            db.select(User).where(
                (func.lower(User.email) == email) | (func.lower(User.username) == username.lower())
            )
        )
        # controlla duplicati di email/username
        if existing_user is not None:
            flash("Username o email già in uso. Prova con altri dati.", "warning")
            return render_template("auth/register.html"), 409

        # recupera il ruolo user
        default_role = db.session.scalar(db.select(Role).where(Role.name == "user"))
        if default_role is None:
            flash("Ruolo predefinito non disponibile.", "danger")
            return render_template("auth/register.html"), 500

        # salva il nuovo User
        new_user = User(
            username=username,
            email=email,
            password_hash=generate_password_hash(password),
            role_id=default_role.id,
        )
        db.session.add(new_user)
        db.session.commit()

        flash("Registrazione completata. Ora puoi effettuare il login.", "success")
        return redirect(url_for("auth.login"))

    return render_template("auth/register.html")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    #e un client ha già superato il limite di tentativi, 
    # blocchiamo la richiesta (429) prima di interrogare 
    # il database o calcolare hash, risparmiando risorse
    if request.method == "POST":
        # Leggi i campi e costruisci la chiave per il rate limiter
        identifier = (request.form.get("identifier") or "").strip()
        password = request.form.get("password") or ""
        rate_key = build_login_rate_key(identifier)
        
        # Controlla se la chiave ha superato la soglia (X tentativi in Xs)
        if login_rate_limiter.is_limited(rate_key):
            current_app.logger.warning(
                "Rate limit superato su /auth/login da IP %s",
                get_client_ip(),
            )
            flash("Troppi tentativi di accesso. Riprova tra un minuto.", "danger")
            return render_template("auth/login.html"), 429

        # Controllo campi vuoti
        if not identifier or not password:
            attempts = login_rate_limiter.record_failure(rate_key)
            current_app.logger.warning(
                "Login fallito (campi mancanti, tentativo %s) da IP %s",
                attempts,
                get_client_ip(),
            )
            flash("Credenziali non valide.", "danger")
            return render_template("auth/login.html"), 400

        normalized = identifier.lower()
        user = db.session.scalar(
            db.select(User).where(
                (func.lower(User.email) == normalized) | (func.lower(User.username) == normalized)
            )
        )

        # Utente non trovato: verifica fittizia + registrazione fallimento + log
        if user is None:
            # Verifica fittizia per simulare il costo della verifica password senza usare time.sleep
            check_password_hash(DUMMY_PASSWORD_HASH, password)
            attempts = login_rate_limiter.record_failure(rate_key)
            current_app.logger.warning(
                "Login fallito (credenziali non valide, tentativo %s) da IP %s",
                attempts,
                get_client_ip(),
            )
            flash("Credenziali non valide.", "danger")
            return render_template("auth/login.html"), 401
        
        # Password errata: registrazione fallimento + log
        if not check_password_hash(user.password_hash, password):
            attempts = login_rate_limiter.record_failure(rate_key)
            current_app.logger.warning(
                "Login fallito (credenziali non valide, tentativo %s) da IP %s",
                attempts,
                get_client_ip(),
            )
            flash("Credenziali non valide.", "danger")
            return render_template("auth/login.html"), 401

        # Login riuscito: reset contatore rate limit e avvio sessione
        login_rate_limiter.reset(rate_key)
        
        session.clear()
        
        # aggiornamneto Rule-User
        assigned_roles = user.role_names()
        default_active = "user" if "user" in assigned_roles else (assigned_roles[0])
        # Al login salviamo in session solo i dati minimi necessari:
        session["user_id"] = user.id
        # update User-Role
        session["role"] = default_active
        session["active_role"] = default_active
        # chiamiamo session.clear() al logout, riga 103
        
        flash(f"Accesso effettuato. Benvenuto, {user.username}.", "success")
        
        next_url = request.args.get("next") or request.form.get("next")
        
        if _is_safe_next_url(next_url):
            # open-redirect check su next
            return redirect(next_url)
        return redirect(url_for("main.index"))

    return render_template("auth/login.html")


@auth_bp.post("/logout")
def logout():
    session.clear()
    flash("Disconnessione completata.", "info")
    return redirect(url_for("auth.login"))


@auth_bp.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if request.method == "POST":
        # legge e normalizza
        email = (request.form.get("email") or "").strip().lower()
        # Se vuota restituisce status 400
        if not email:
            flash("Inserisci un indirizzo email valido.", "danger")
            return render_template("auth/forgot_password.html"), 400

        # Cerca l'utente tramite User.email
        user = db.session.scalar(
            db.select(User).where(func.lower(User.email) == email)
        )
        # se esiste
        if user is not None:
            # genera il token
            token = generate_password_reset_token(user)
            # costruisce reset_url
            reset_url = url_for("auth.reset_password", token=token, _external=True)
            # chiama send_password_reset_email
            send_password_reset_email(user.email, reset_url)

        # email trovata o non trovata-> mostra lo stesso messaggio
        flash(
            "Se l'indirizzo email è associato a un account, riceverai le istruzioni per reimpostare la password.",
            "info",
        )
        # reindirizza a auth.login
        return redirect(url_for("auth.login"))

    return render_template("auth/forgot_password.html")


@auth_bp.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token: str):
    # Verifica il token
    user = verify_password_reset_token(token)
    # se e non valido, manomesso, scaduto o già usato dopo un cambio password
    if user is None:
        # mostra messaggio
        flash("Il link di recupero password non è valido o è scaduto.", "danger")
        # status 400 in caso di token non valido
        return render_template("auth/reset_password.html", token=token, invalid_token=True), 400

    if request.method == "POST":
        new_password = request.form.get("password") or ""
        confirm_password = request.form.get("confirm_password") or ""

        if not new_password or not confirm_password:
            flash("Compila entrambi i campi password.", "danger")
            return render_template("auth/reset_password.html", token=token, invalid_token=False), 400
        # valida la nuova password
        password_errors = _validate_password_strength(new_password)
        if password_errors:
            # in caso di errore mostra flash
            for err in password_errors:
                flash(err, "danger")
            return render_template("auth/reset_password.html", token=token, invalid_token=False), 400
        # controlla la nuova password
        if new_password != confirm_password:
            # mostra flash
            flash("Le due password non coincidono.", "danger")
            # in caso di errore mostra restituisce status 400
            return render_template("auth/reset_password.html", token=token, invalid_token=False), 400

        # Se valida: aggiorna
        user.password_hash = generate_password_hash(new_password)
        # esegue
        db.session.commit()
        # pulisce l'eventuale sessione
        session.clear()
        # mostra messaggio di successo
        flash("Password aggiornata con successo. Ora puoi accedere con la nuova password.", "success")
        # reindirizza a auth.login
        return redirect(url_for("auth.login"))

    return render_template("auth/reset_password.html", token=token, invalid_token=False)

@auth_bp.get("/verify-token/<string:activation_token>")
def verify_token(activation_token: str):
    """Verifica un token firmato passato nell'URL prima di proseguire nel flusso."""
    user = verify_activation_token(activation_token)
    if user is None:
        flash("Il token di verifica non è valido o è scaduto.", "danger")
        return render_template("auth/forgot_password.html"), 400

    flash(f"Token verificato correttamente per l'account {user.username}.", "success")
    return redirect(url_for("auth.login"))

@auth_bp.post("/switch-role")
@login_required
def switch_role():
    """Cambia il ruolo attivo in sessione senza effettuare logout."""
    user = g.current_user
    target_role = (request.form.get("role") or "").strip().lower()
    assigned_roles = user.role_names()

    if not target_role or target_role not in assigned_roles:
        current_app.logger.warning(
            "Tentativo cambio ruolo non autorizzato verso '%s' per utente %s",
            target_role,
            user.username,
        )
        flash("Ruolo non disponibile per il tuo account.", "danger")
        abort(403)

    session["active_role"] = target_role
    session["role"] = target_role

    current_app.logger.info(
        "Utente %s ha cambiato ruolo attivo in '%s' senza logout",
        user.username,
        target_role,
    )
    flash(f"Ruolo attivo impostato su: {target_role}.", "success")

    next_url = request.form.get("next") or request.args.get("next")
    if _is_safe_next_url(next_url):
        return redirect(next_url)
    if target_role == "admin":
        return redirect(url_for("admin.dashboard"))
    return redirect(url_for("main.index"))