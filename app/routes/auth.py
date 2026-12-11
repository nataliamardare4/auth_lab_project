from urllib.parse import urlparse
from flask import Blueprint, flash, redirect, render_template, request, session, url_for, current_app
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
        
        # Al login salviamo in session solo i dati minimi necessari:
        session["user_id"] = user.id
        session["role"] = user.role.name if user.role else "user"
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