from datetime import date
from flask import (
    Blueprint,
    abort,
    flash,
    g,
    redirect,
    render_template,
    request,
    url_for,
)
# per applicare il decoratore autentificazione
from app.auth_utils import (
    login_required,
    # updated_is_admin() x Role-User
    get_active_role,
)

# sviluppo CRUD
from app.extensions import db
from app.models import Booking

bookings_bp = Blueprint("bookings", __name__, url_prefix="/bookings")

# status: controllato con fallback o errore di validazione se non ammesso
ALLOWED_STATUSES = {"pending", "confirmed", "cancelled"}
# aggiunto service_type
ALLOWED_SERVICE_TYPES = {"standard", "consulenza", "assistenza", "vip"}

# updated _is_admnin() per allineamento permessi Role-User
def _is_admin() -> bool:
    user = getattr(g, "current_user", None)
    if user is None:
        return False
    active = get_active_role(user)
    if active != "admin":
        return False
    has_role_fn = getattr(user, "has_role", None)
    if callable(has_role_fn):
        return bool(has_role_fn("admin"))
    return True

# Lista / lettura (GET /bookings/)
def _can_manage_booking(booking: Booking) -> bool:
    """Verifica ownership o ruolo privilegiato."""
    user = getattr(g, "current_user", None)
    if user is None:
        return False
    # se è un utente standard, vede solo le proprie prenotazioni
    # Se l'utente ha ruolo admin, può vedere tutte le prenotazioni
    return booking.user_id == user.id or _is_admin()

# Creazione (GET e POST /bookings/new)
def _parse_and_validate_booking_form(form_data):
    """Valida i dati inviati dal form e restituisce (payload_dict, errors_list)."""
    errors = []
    # valida titolo/servizio non vuoto
    title = (form_data.get("title") or "").strip()
    # data valida
    booking_date_str = (form_data.get("booking_date") or "").strip()
    # aggiunta la validazione lato server e normalizzazione del service_type
    service_type = (form_data.get("service_type") or "standard").strip().lower()
    status = (form_data.get("status") or "pending").strip().lower()
    # note entro lunghezza massima
    notes = (form_data.get("notes") or "").strip()

    if not title:
        errors.append("Il titolo o servizio della prenotazione è obbligatorio.")
    elif len(title) > 100:
        errors.append("Il titolo non può superare i 100 caratteri.")

    normalized_date = None
    if not booking_date_str:
        errors.append("La data della prenotazione è obbligatoria.")
    else:
        try:
            parsed_date = date.fromisoformat(booking_date_str)
            if parsed_date < date.today():
                errors.append("La data della prenotazione non può essere nel passato.")
            else:
                normalized_date = parsed_date.isoformat()
        except ValueError:
            errors.append("Formato data non valido (atteso YYYY-MM-DD).")
    # aggiunto un errore  se no valido service_type
    if service_type not in ALLOWED_SERVICE_TYPES:
        errors.append("Tipo di servizio non valido.")
        
    if status not in ALLOWED_STATUSES:
        errors.append("Stato prenotazione non valido.")
        
    if len(notes) > 500:
        errors.append("Le note non possono superare i 500 caratteri.")

    payload = {
        "title": title,
        "booking_date": normalized_date,
        "status": status,
        "notes": notes or None,
        # aggiunto service_type
        "service_type": service_type
        
    }
    return payload, errors

# agiornamento per crud
@bookings_bp.get("/")
# applicato il decoratore per proteggere le rotte riservate 
# (401 o redirect al login se non autenticato; 403 o accesso negato se il ruolo non è autorizzato)
@login_required
def index():
    if _is_admin():
        stmt = db.select(Booking).order_by(Booking.id.desc())
    else:
        stmt = (
            db.select(Booking)
            .where(Booking.user_id == g.current_user.id)
            .order_by(Booking.id.desc())
        )
    bookings = db.session.scalars(stmt).all()
    # aggiunto active_role nel return
    return render_template(
        "bookings/index.html",
        bookings=bookings,
        active_role=get_active_role(g.current_user),
    )


@bookings_bp.route("/new", methods=["GET", "POST"])
@login_required
def create():
    if request.method == "POST":
        payload, errors = _parse_and_validate_booking_form(request.form)
        if errors:
            for err in errors:
                flash(err, "danger")
            return render_template("bookings/form.html", booking=None, form_data=request.form), 400

        booking = Booking(
            user_id=g.current_user.id, # imposta user dal lato server
            title=payload["title"],
            # aggiunto service_type
            service_type=payload["service_type"],
            booking_date=payload["booking_date"],
            status=payload["status"],
            notes=payload["notes"],
        )
        # Salva su db.session 
        db.session.add(booking)
        db.session.commit()
        # reindirizza a url_for("bookings.index") con messaggio flash di conferma
        flash("Prenotazione creata con successo.", "success")
        return redirect(url_for("bookings.index"))

    return render_template("bookings/form.html", booking=None, form_data={})

# Dettaglio (GET /bookings/<int:booking_id>)
@bookings_bp.get("/<int:booking_id>")
@login_required
def detail(booking_id: int):
    # Recupera la prenotazione
    booking = db.get_or_404(Booking, booking_id)
    # Verifica prima l'ownership (403 se non autorizzato)
    if not _can_manage_booking(booking):
        abort(403)
    return render_template("bookings/detail.html", booking=booking)

# Modifica (GET e POST /bookings/<int:booking_id>/edit):
@bookings_bp.route("/<int:booking_id>/edit", methods=["GET", "POST"])
@login_required
def edit(booking_id: int):
    booking = db.get_or_404(Booking, booking_id)
    # Verifica prima l'ownership (403 se non autorizzato)
    if not _can_manage_booking(booking):
        abort(403)
        
    # poi riesegue la stessa validazione degli input prima di aggiornare il record
    if request.method == "POST":
        payload, errors = _parse_and_validate_booking_form(request.form)
        if errors:
            for err in errors:
                flash(err, "danger")
            return render_template("bookings/form.html", booking=booking, form_data=request.form), 400

        booking.title = payload["title"]
        # aggiornato service_type
        booking.service_type = payload["service_type"]
        booking.booking_date = payload["booking_date"]
        booking.status = payload["status"]
        booking.notes = payload["notes"]
        db.session.commit()
        flash("Prenotazione aggiornata con successo.", "success")
        return redirect(url_for("bookings.detail", booking_id=booking.id))

    return render_template("bookings/form.html", booking=booking, form_data=None)

# Eliminazione (POST /bookings/<int:booking_id>/delete):
@bookings_bp.post("/<int:booking_id>/delete")
@login_required
# Solo POST (protetto automaticamente dal controllo CSRF sui form)
def delete(booking_id: int):
    booking = db.get_or_404(Booking, booking_id)
    # verifica l'ownership (403 se non autorizzato)
    if not _can_manage_booking(booking):
        abort(403)

    # elimina
    db.session.delete(booking)
    db.session.commit()
    flash("Prenotazione eliminata.", "success")
    return redirect(url_for("bookings.index"))

