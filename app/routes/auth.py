from urllib.parse import urlparse
from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from sqlalchemy import func
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db
from app.models import Role, User


auth_bp = Blueprint("auth", __name__, url_prefix="/auth")

# Hash finto pre-calcolato per uniformare il costo computazionale quando l'utente non esiste
DUMMY_PASSWORD_HASH = generate_password_hash("non-existent-user-fallback-password")

def _is_safe_next_url(next_url: str | None) -> bool:
    """Consente solo redirect relativi interni all'applicazione (evita open redirect)."""
    if not next_url:
        return False
    parsed = urlparse(next_url)
    return parsed.scheme == "" and parsed.netloc == "" and next_url.startswith("/")


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""

        if not username or not email or not password:
            flash("Compila tutti i campi obbligatori.", "danger")
            return render_template("auth/register.html"), 400

        if len(password) < 8:
            flash("La password deve contenere almeno 8 caratteri.", "danger")
            return render_template("auth/register.html"), 400

        existing_user = db.session.scalar(
            db.select(User).where(
                (func.lower(User.email) == email) | (func.lower(User.username) == username.lower())
            )
        )
        if existing_user is not None:
            flash("Username o email già in uso. Prova con altri dati.", "warning")
            return render_template("auth/register.html"), 409

        default_role = db.session.scalar(db.select(Role).where(Role.name == "user"))
        if default_role is None:
            flash("Ruolo predefinito non disponibile.", "danger")
            return render_template("auth/register.html"), 500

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
    if request.method == "POST":
        identifier = (request.form.get("identifier") or "").strip()
        password = request.form.get("password") or ""

        if not identifier or not password:
            flash("Credenziali non valide.", "danger")
            return render_template("auth/login.html"), 400

        normalized = identifier.lower()
        user = db.session.scalar(
            db.select(User).where(
                (func.lower(User.email) == normalized) | (func.lower(User.username) == normalized)
            )
        )

        
        if user is None:
            # Verifica fittizia per simulare il costo della verifica password senza usare time.sleep
            check_password_hash(DUMMY_PASSWORD_HASH, password)
            flash("Credenziali non valide.", "danger")
            return render_template("auth/login.html"), 401
    
        if not check_password_hash(user.password_hash, password):
            flash("Credenziali non valide.", "danger")
            return render_template("auth/login.html"), 401

        session.clear()
        # Al login salviamo in session solo i dati minimi necessari:
        session["user_id"] = user.id
        session["role"] = user.role.name if user.role else "user"
        # chiamiamo session.clear() al logout, riga 103
        
        flash(f"Accesso effettuato. Benvenuto, {user.username}.", "success")
        next_url = request.args.get("next") or request.form.get("next")
        if _is_safe_next_url(next_url):
            return redirect(next_url)
        return redirect(url_for("main.index"))

    return render_template("auth/login.html")


@auth_bp.post("/logout")
def logout():
    session.clear()
    flash("Disconnessione completata.", "info")
    return redirect(url_for("auth.login"))