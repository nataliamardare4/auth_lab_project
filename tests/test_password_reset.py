import time
from werkzeug.security import check_password_hash, generate_password_hash

from app import create_app
from app.extensions import db
from app.models import Role, User
from app.password_reset import generate_password_reset_token, send_password_reset_email

# test pytest per il flusso di reset password
def _make_app(tmp_path):
    # database SQLite temporaneo isolato per ogni test
    db_path = tmp_path / "test_reset.sqlite"
    app = create_app()
    app.config.update(
        TESTING=True,
        WTF_CSRF_ENABLED=False,
        SQLALCHEMY_DATABASE_URI=f"sqlite:///{db_path}",
    )
    with app.app_context():
        db.drop_all()
        db.create_all()
        user_role = Role(name="user")
        admin_role = Role(name="admin")
        db.session.add_all([user_role, admin_role])
        db.session.flush()

        user = User(
            username="mario",
            email="mario@example.com",
            password_hash=generate_password_hash("VecchiaPass1"),
            role_id=user_role.id,
        )
        db.session.add(user)
        db.session.commit()
    return app


def _extract_csrf_token(client, url):
    resp = client.get(url)
    html = resp.get_data(as_text=True)
    marker = 'name="csrf_token" value="'
    if marker not in html:
        return None
    start = html.index(marker) + len(marker)
    end = html.index('"', start)
    return html[start:end]


def test_forgot_password_uniform_response_and_email_simulation(tmp_path, monkeypatch, caplog):
    app = _make_app(tmp_path)
    sent_emails = []

    def fake_send_email(recipient_email, reset_url):
        sent_emails.append((recipient_email, reset_url))

    monkeypatch.setattr("app.routes.auth.send_password_reset_email", fake_send_email)

    client = app.test_client() 
    assert client.get("/auth/forgot-password").status_code == 200
   
    # Email esistente -> genera link e invia email simulata
    csrf = _extract_csrf_token(client, "/auth/forgot-password")
    data_existing = {"email": "mario@example.com"}
    if csrf:
        data_existing["csrf_token"] = csrf

    res_existing = client.post("/auth/forgot-password", data=data_existing, follow_redirects=True)
    assert res_existing.status_code == 200
    assert len(sent_emails) == 1
    assert sent_emails[0][0] == "mario@example.com"
    assert "/auth/reset-password/" in sent_emails[0][1]

    # Email inesistente -> risposta uniforme senza invio email
    csrf2 = _extract_csrf_token(client, "/auth/forgot-password")
    data_missing = {"email": "inesistente@example.com"}
    if csrf2:
        data_missing["csrf_token"] = csrf2

    res_missing = client.post("/auth/forgot-password", data=data_missing, follow_redirects=True)
    assert res_missing.status_code == 200
    assert len(sent_emails) == 1
    assert "riceverai le istruzioni" in res_missing.get_data(as_text=True)
    
    # Verifica contenuto del testo dell'email simulata tramite logger reale
    caplog.set_level("INFO")
    with app.app_context():
        send_password_reset_email(
            "mario@example.com",
            "http://127.0.0.1:5000/auth/reset-password/test-token",
            username="mario",
        )
    assert "[SIMULATED EMAIL]" in caplog.text
    assert "mario@example.com" in caplog.text
    assert "/auth/reset-password/test-token" in caplog.text


def test_reset_password_invalid_and_expired_token(tmp_path, monkeypatch):
    app = _make_app(tmp_path)
    client = app.test_client()
    # con token non valido/alterato
    # verifica già anche il token non valido con status 400
    res_bad = client.get("/auth/reset-password/token-non-valido")
    assert res_bad.status_code == 400

    with app.app_context():
        user = db.session.scalar(db.select(User).where(User.email == "mario@example.com"))
        token = generate_password_reset_token(user)
    # Simula avanzamento temporale (+10s) con max_age=5s -> token scaduto
    real_time = time.time
    monkeypatch.setattr("time.time", lambda: real_time() + 10)
    with app.app_context():
        from app import password_reset

        # Verifica con max_age ridotto a 1 secondo per simulare scadenza rapida
        assert password_reset.verify_password_reset_token(token, max_age=5) is None

def test_reset_password_validation_and_token_invalidation_after_use(tmp_path):
    app = _make_app(tmp_path)
    client = app.test_client()

    with app.app_context():
        user = db.session.scalar(db.select(User).where(User.email == "mario@example.com"))
        old_hash = user.password_hash
        token = generate_password_reset_token(user)

    url = f"/auth/reset-password/{token}"
    assert client.get(url).status_code == 200

    # Password non coincidente -> 400 e hash invariato
    csrf = _extract_csrf_token(client, url)
    payload_mismatch = {
        "password": "NuovaPassword1",
        "confirm_password": "DiversaPassword1",
    }
    if csrf:
        payload_mismatch["csrf_token"] = csrf

    res_mismatch = client.post(url, data=payload_mismatch)
    assert res_mismatch.status_code == 400

    with app.app_context():
        user = db.session.scalar(db.select(User).where(User.email == "mario@example.com"))
        assert user.password_hash == old_hash

    # Password debole (manca numero) -> 400 e hash invariato
    csrf2 = _extract_csrf_token(client, url)
    payload_weak = {
        "password": "SoloLettereLunghe",
        "confirm_password": "SoloLettereLunghe",
    }
    if csrf2:
        payload_weak["csrf_token"] = csrf2

    res_weak = client.post(url, data=payload_weak)
    assert res_weak.status_code == 400

    # Reset valido -> 302 verso login e password aggiornata
    csrf3 = _extract_csrf_token(client, url)
    payload_ok = {
        "password": "NuovaPassword1",
        "confirm_password": "NuovaPassword1",
    }
    if csrf3:
        payload_ok["csrf_token"] = csrf3

    res_ok = client.post(url, data=payload_ok)
    assert res_ok.status_code == 302
    assert "/auth/login" in res_ok.headers.get("Location", "")

    with app.app_context():
        user = db.session.scalar(db.select(User).where(User.email == "mario@example.com"))
        assert check_password_hash(user.password_hash, "NuovaPassword1")
        assert not check_password_hash(user.password_hash, "VecchiaPass1")

    # Il vecchio token ora deve risultare non più valido (400)
    # Riutilizzo dello stesso token dopo che la password è stata cambiata
    res_reuse = client.get(url)
    # perché l'impronta della password non coincide più - > 400
    assert res_reuse.status_code == 400
    
def test_verify_activation_token_valid_invalid_and_expired(tmp_path, monkeypatch):
    from app import password_reset

    app = _make_app(tmp_path)
    client = app.test_client()

    # 1. Token non valido o alterato -> 400
    res_invalid = client.get("/auth/verify-token/token-non-valido")
    assert res_invalid.status_code == 400

    # 2. Token valido -> 302 verso login con messaggio di conferma
    with app.app_context():
        user = db.session.scalar(db.select(User).where(User.email == "mario@example.com"))
        valid_token = password_reset.generate_activation_token(user)

    res_valid = client.get(f"/auth/verify-token/{valid_token}")
    assert res_valid.status_code == 302
    assert "/auth/login" in res_valid.headers.get("Location", "")

    res_followed = client.get(f"/auth/verify-token/{valid_token}", follow_redirects=True)
    assert res_followed.status_code == 200
    assert "mario" in res_followed.get_data(as_text=True)

    # 3. Token scaduto -> verify_activation_token restituisce None
    with app.app_context():
        user = db.session.scalar(db.select(User).where(User.email == "mario@example.com"))
        expiring_token = password_reset.generate_activation_token(user)

    real_time = time.time
    monkeypatch.setattr("time.time", lambda: real_time() + 10)
    with app.app_context():
        assert password_reset.verify_activation_token(expiring_token, max_age=5) is None