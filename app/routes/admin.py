from flask import Blueprint, render_template
# per applicare il decoratore
from app.auth_utils import role_required
# per chiamare da db
from app.extensions import db
# per verificare gli utenti con il relativo ruolo e le prenotazioni
from app.models import Booking, Role, User

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")

# aggiornamento controllo dash admin
@admin_bp.get("/dashboard")
# applicato il decoratore per proteggere le rotte riservate 
# (401 o redirect al login se non autenticato; 403 o accesso negato se il ruolo non è autorizzato)
@role_required("admin")
def dashboard():
    users = db.session.scalars(
        db.select(User).order_by(User.id.asc())
    ).all()
    roles = db.session.scalars(
        db.select(Role).order_by(Role.name.asc())
    ).all()
    bookings = db.session.scalars(
        db.select(Booking).order_by(Booking.id.desc())
    ).all()
    return render_template(
        "admin/dashboard.html",
        users=users,
        roles=roles,
        bookings=bookings,
        total_users=len(users),
        total_bookings=len(bookings),
    )