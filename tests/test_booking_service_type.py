from datetime import date, timedelta
from werkzeug.security import generate_password_hash

from app import create_app
from app.extensions import db
from app.models import Booking, Role, User


def _make_booking_app(tmp_path):
    db_path = tmp_path / "test_bookings.sqlite"
    app = create_app()
    app.config.update(
        TESTING=True,
        SQLALCHEMY_DATABASE_URI=f"sqlite:///{db_path}",
    )

    with app.app_context():
        db.drop_all()
        db.create_all()

        user_role = db.session.scalar(db.select(Role).where(Role.name == "user"))
        if user_role is None:
            user_role = Role(name="user", description="Standard user")
            db.session.add(user_role)
            db.session.flush()

        user = User(
            username="mario",
            email="mario@example.com",
            password_hash=generate_password_hash("PasswordSicura1"),
            role_id=user_role.id,
            roles=[user_role],
        )
        db.session.add(user)
        db.session.commit()

    return app


def _extract_csrf_token(client, url: str) -> str | None:
    resp = client.get(url)
    html = resp.get_data(as_text=True)
    marker = 'name="csrf_token" value="'
    if marker not in html:
        return None
    start = html.index(marker) + len(marker)
    end = html.index('"', start)
    return html[start:end]


def _login_user(client):
    payload = {"identifier": "mario@example.com", "password": "PasswordSicura1"}
    csrf = _extract_csrf_token(client, "/auth/login")
    if csrf:
        payload["csrf_token"] = csrf
    res = client.post("/auth/login", data=payload, follow_redirects=False)
    assert res.status_code == 302


def test_booking_create_detail_and_edit_service_type(tmp_path):
    app = _make_booking_app(tmp_path)
    client = app.test_client()
    _login_user(client)

    future_date = (date.today() + timedelta(days=3)).isoformat()
    payload = {
        "title": "Prenotazione test",
        "service_type": "consulenza",
        "booking_date": future_date,
        "status": "pending",
        "notes": "Dettaglio iniziale",
    }
    csrf = _extract_csrf_token(client, "/bookings/new")
    if csrf:
        payload["csrf_token"] = csrf

    res_create = client.post("/bookings/new", data=payload, follow_redirects=False)
    assert res_create.status_code == 302

    with app.app_context():
        booking = db.session.scalar(db.select(Booking))
        assert booking is not None
        assert booking.service_type == "consulenza"
        booking_id = booking.id

    res_detail = client.get(f"/bookings/{booking_id}")
    assert res_detail.status_code == 200
    assert "consulenza" in res_detail.get_data(as_text=True)

    edit_payload = {
        "title": "Prenotazione test aggiornata",
        "service_type": "vip",
        "booking_date": future_date,
        "status": "confirmed",
        "notes": "Aggiornata",
    }
    csrf_edit = _extract_csrf_token(client, f"/bookings/{booking_id}/edit")
    if csrf_edit:
        edit_payload["csrf_token"] = csrf_edit

    res_edit = client.post(
        f"/bookings/{booking_id}/edit",
        data=edit_payload,
        follow_redirects=False,
    )
    assert res_edit.status_code == 302

    with app.app_context():
        updated = db.session.get(Booking, booking_id)
        assert updated.service_type == "vip"


def test_booking_rejects_invalid_service_type(tmp_path):
    app = _make_booking_app(tmp_path)
    client = app.test_client()
    _login_user(client)

    future_date = (date.today() + timedelta(days=2)).isoformat()
    payload = {
        "title": "Servizio non ammesso",
        "service_type": "inesistente",
        "booking_date": future_date,
        "status": "pending",
    }
    csrf = _extract_csrf_token(client, "/bookings/new")
    if csrf:
        payload["csrf_token"] = csrf

    res = client.post("/bookings/new", data=payload, follow_redirects=False)
    assert res.status_code == 400