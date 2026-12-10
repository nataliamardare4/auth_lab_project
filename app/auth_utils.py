from functools import wraps
from flask import flash, g, redirect, request, session, url_for
from app.extensions import db
from app.models import User


def get_current_user() -> User | None:
    """Restituisce l'utente autenticato dalla sessione, oppure None."""
    if hasattr(g, "current_user"):
        return g.current_user

    # legge l'utente corrente dal DB
    user_id = session.get("user_id")
    if user_id is None:
        g.current_user = None
        return None

    user = db.session.get(User, user_id)
    if user is None:
        # Se l'utente non esiste più nel DB, ripulisce la sessione
        session.clear()
        g.current_user = None
        return None

    g.current_user = user
    return user


def login_required(view_func):
    """Richiede che l'utente sia autenticato prima di accedere alla rotta."""
    @wraps(view_func)
    def wrapped_view(*args, **kwargs):
        if get_current_user() is None:
            flash("Devi effettuare l'accesso per visualizzare questa pagina.", "warning")
            return redirect(url_for("auth.login", next=request.path))
        return view_func(*args, **kwargs)

    return wrapped_view


def role_required(*allowed_roles: str):
    """Richiede che l'utente autenticato possieda uno dei ruoli indicati."""
    def decorator(view_func):
        @wraps(view_func)
        def wrapped_view(*args, **kwargs):
            user = get_current_user()
            if user is None:
                flash("Devi effettuare l'accesso per continuare.", "warning")
                return redirect(url_for("auth.login", next=request.path))

            current_role = user.role.name if user.role else None
            if current_role not in allowed_roles:
                flash("Non hai i permessi necessari per accedere a questa sezione.", "danger")
                return redirect(url_for("main.index")), 403

            return view_func(*args, **kwargs)

        return wrapped_view

    return decorator