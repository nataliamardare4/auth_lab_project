from flask import Blueprint, render_template
from app.extensions import db
from app.models import Role

main_bp = Blueprint("main", __name__)

# aggiornamento per controllo ruoli
@main_bp.get("/")
def index():
    roles = db.session.scalars(db.select(Role).order_by(Role.name)).all()
    role_rows = [[role.name, role.description or "-"] for role in roles]
    return render_template("index.html", role_rows=role_rows)


@main_bp.get("/health")
def health():
    return {"status": "ok"}