from flask import Blueprint
# per applicare il decoratore
from app.auth_utils import role_required

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")

# aggiornamento controllo dash admin
@admin_bp.get("/dashboard")
# applicato il decoratore per proteggere le rotte riservate 
# (401 o redirect al login se non autenticato; 403 o accesso negato se il ruolo non è autorizzato)
@role_required("admin")
def dashboard():
    return "Dashboard amministratore", 200