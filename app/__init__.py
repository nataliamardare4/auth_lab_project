from flask import Flask

from config import Config
from app.extensions import db
from app.models import Role, User, Booking
from app.routes.main import main_bp
from app.routes.auth import auth_bp
from app.routes.bookings import bookings_bp
from app.routes.admin import admin_bp


def seed_roles() -> None:
    """Crea i ruoli base ('user' e 'admin') se non sono già presenti."""
    default_roles = [
        ("user", "Utente standard con accesso al proprio profilo e alle proprie risorse"),
        ("admin", "Amministratore con accesso alla dashboard di gestione"),
    ]
    existing_names = set(db.session.scalars(db.select(Role.name)).all())

    added = False
    for name, description in default_roles:
        if name not in existing_names:
            db.session.add(Role(name=name, description=description))
            added = True

    if added:
        db.session.commit()


def create_app(config_class: type[Config] = Config) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config_class)

    db.init_app(app)

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(bookings_bp)
    app.register_blueprint(admin_bp)

    with app.app_context():
        db.create_all()
        seed_roles()

    return app