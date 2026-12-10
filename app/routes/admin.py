from flask import Blueprint

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")

# aggiornamento controllo dash admin
@admin_bp.get("/dashboard")
def dashboard():
    return "Dashboard admin ...", 200