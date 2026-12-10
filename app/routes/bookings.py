from flask import Blueprint
# per applicare il decoratore
from app.auth_utils import login_required

bookings_bp = Blueprint("bookings", __name__, url_prefix="/bookings")

# agiornamento per crud
@bookings_bp.get("/")
# applicato il decoratore per proteggere le rotte riservate 
# (401 o redirect al login se non autenticato; 403 o accesso negato se il ruolo non è autorizzato)
@login_required
def index():
    return "Area prenotazioni (autenticazione verificata)", 200
