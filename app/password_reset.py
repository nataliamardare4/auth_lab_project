import hashlib
from typing import Any

from flask import current_app
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from app.extensions import db
from app.models import User

RESET_TOKEN_SALT = "auth-lab-password-reset-v1"
DEFAULT_RESET_MAX_AGE_SECONDS = 1800  # 30 minuti

# endpoint verifica/attivazione token sicura
ACTIVATION_TOKEN_SALT = "auth-lab-account-activation-v1"
DEFAULT_ACTIVATION_MAX_AGE_SECONDS = 86400  # 24 ore


def _get_serializer() -> URLSafeTimedSerializer:
    secret_key = current_app.config["SECRET_KEY"]
    return URLSafeTimedSerializer(secret_key=secret_key, salt=RESET_TOKEN_SALT)


def _password_fingerprint(password_hash: str) -> str:
    """Impronta legata all'hash corrente della password per invalidare il token al cambio."""
    return hashlib.sha256(password_hash.encode("utf-8")).hexdigest()[:16]


def generate_password_reset_token(user: User) -> str:
    """Genera un token firmato e temporaneo legato all'utente e alla sua password attuale."""
    payload: dict[str, Any] = {
        "uid": user.id,
        "pwd_fp": _password_fingerprint(user.password_hash),
    }
    return _get_serializer().dumps(payload)


def verify_password_reset_token(
    token: str, max_age: int = DEFAULT_RESET_MAX_AGE_SECONDS
) -> User | None:
    """Verifica firma, scadenza e validità del token; restituisce User oppure None."""
    if not token:
        return None

    try:
        data = _get_serializer().loads(token, max_age=max_age)
    except (BadSignature, SignatureExpired):
        return None

    if not isinstance(data, dict):
        return None

    user_id = data.get("uid")
    pwd_fp = data.get("pwd_fp")
    if not isinstance(user_id, int) or not isinstance(pwd_fp, str):
        return None

    user = db.session.get(User, user_id)
    if user is None:
        return None

    if _password_fingerprint(user.password_hash) != pwd_fp:
        return None

    return user

# permette di testare l'intero flusso reale end-to-end 
# (generazione link -> copia del token dal log -> apertura
# /auth/reset-password/<token> -> cambio password) 
# senza dipendere da un server SMTP esterno
    
def send_password_reset_email(
    recipient_email: str,
    reset_url: str,
    username: str | None = None,
    expires_minutes: int = 30,
) -> str:
    """Simula l'invio dell'email di recupero password tramite log applicativo."""
    greeting = f"Ciao {username}," if username else "Ciao,"
    subject = "Auth Lab Project — Reimpostazione della password"
    body = (
        f"To: {recipient_email}\n"
        f"Subject: {subject}\n\n"
        f"{greeting}\n\n"
        "Abbiamo ricevuto una richiesta di reimpostazione della password per il tuo account su Auth Lab Project.\n"
        "Per impostare una nuova password, apri il seguente link (valido per "
        f"{expires_minutes} minuti):\n"
        f"{reset_url}\n\n"
        "Se non hai richiesto tu questa operazione, puoi ignorare questa email: "
        "la tua password attuale resterà invariata.\n\n"
        "Cordiali saluti,\n"
        "Team Auth Lab Project"
    )
    # alimenta sia il logger Flask sia caplog in pytest
    current_app.logger.info("[SIMULATED EMAIL]\n%s", body)
    return body

def generate_activation_token(user: User) -> str:
    """Genera un token firmato e temporaneo dedicato alla verifica/attivazione account."""
    payload: dict[str, Any] = {
        "uid": user.id,
        "purpose": "verify-token",
    }
    serializer = URLSafeTimedSerializer(
        secret_key=current_app.config["SECRET_KEY"],
        salt=ACTIVATION_TOKEN_SALT,
    )
    return serializer.dumps(payload)


def verify_activation_token(
    token: str, max_age: int = DEFAULT_ACTIVATION_MAX_AGE_SECONDS
) -> User | None:
    """Verifica firma e scadenza del token di attivazione; restituisce User o None."""
    if not token:
        return None

    serializer = URLSafeTimedSerializer(
        secret_key=current_app.config["SECRET_KEY"],
        salt=ACTIVATION_TOKEN_SALT,
    )
    try:
        data = serializer.loads(token, max_age=max_age)
    except (BadSignature, SignatureExpired):
        return None

    if not isinstance(data, dict) or data.get("purpose") != "verify-token":
        return None

    user_id = data.get("uid")
    if not isinstance(user_id, int):
        return None

    return db.session.get(User, user_id)