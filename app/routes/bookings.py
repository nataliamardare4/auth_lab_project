from flask import Blueprint

bookings_bp = Blueprint("bookings", __name__, url_prefix="/bookings")

# agiornamento per crud
@bookings_bp.get("/")
def index():
    return "Elenco prenotazioni ...", 200