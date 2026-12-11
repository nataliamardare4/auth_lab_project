import logging

from flask import Flask, render_template

from config import Config
from app.extensions import db
from app.models import Role, User, Booking
from app.routes.main import main_bp
from app.routes.auth import auth_bp
from app.routes.bookings import bookings_bp
from app.routes.admin import admin_bp
# collegamento con get_current_user dal partial/navbar.html
from app.auth_utils import get_current_user
# collegamento CSRF e rate limit
from app.security_utils import generate_csrf_token, validate_csrf_token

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
    app.logger.setLevel(logging.INFO)

    # inizializza db
    db.init_app(app)

    # registrazione blueprint
    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(bookings_bp)
    app.register_blueprint(admin_bp)

    with app.app_context():
        db.create_all()
        # esecuzione seed_roles
        seed_roles()
    
    # aggiunto il decoratore che popola g.current_user dal navbar.html
    @app.before_request
    def load_user_into_g():
        get_current_user()
        
    # aggiunto il decoratore per gestire la pagina 403
    @app.errorhandler(403)
    def forbidden_error(error):
        return render_template("errors/403.html"), 403
    
    # aggiunto il decoratore per gestire CSRF e rate limit
    # per attivare inject_csrf_helper
    @app.context_processor
    def inject_csrf_helper():
        return {"csrf_token": generate_csrf_token}

    # per validare
    @app.before_request
    def csrf_protect():
        validate_csrf_token()

    return app