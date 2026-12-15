from datetime import date, timedelta
from app import create_app
from app.extensions import db
from app.models import Booking, Role, User


def _build_test_app(tmp_path):
    db_path = tmp_path / "bookings_area2.sqlite"
    app = create_app()
    app.config.update(
        TESTING=True,
        SQLALCHEMY_DATABASE_URI=f"sqlite:///{db_path}",
    )
    return app


def test_booking_service_type_validation_and_index_rendering(tmp_path):
    app = _build_test_app(tmp_path)
    with app.app_context():
        db.create_all()
        role_user = db.session.scalar(db.select(Role).where(Role.name == "user"))
        if role_user is None:
            role_user = Role(name="user", description="Standard")
            db.session.add(role_user)
            db.session.flush()

        user = User(
            username="alice",
            email="alice@example.com",
            password_hash="hash",
            role_id=role_user.id,
            roles=[role_user],
        )
        db.session.add(user)
        db.session.commit()

        future_date = (date.today() + timedelta(days=3)).isoformat()
        client = app.test_client()
        with client.session_transaction() as sess:
            sess["user_id"] = user.id
            sess["role"] = "user"
            sess["active_role"] = "user"
            sess["_csrf_token"] = "test-csrf-token"

        bad_resp = client.post(
            "/bookings/new",
            data={
                "title": "Appuntamento test",
                "service_type": "inesistente",
                "booking_date": future_date,
                "status": "pending",
                "csrf_token": "test-csrf-token",
            },
        )
        assert bad_resp.status_code == 400

        ok_resp = client.post(
            "/bookings/new",
            data={
                "title": "Sessione consulenza",
                "service_type": "consulenza",
                "booking_date": future_date,
                "status": "confirmed",
                "notes": "Nota di prova",
                "csrf_token": "test-csrf-token",
            },
            follow_redirects=True,
        )
        assert ok_resp.status_code == 200
        assert b"Sessione consulenza" in ok_resp.data
        assert b"consulenza" in ok_resp.data


def test_other_user_booking_detail_returns_403(tmp_path):
    app = _build_test_app(tmp_path)
    with app.app_context():
        db.create_all()
        role_user = db.session.scalar(db.select(Role).where(Role.name == "user"))
        if role_user is None:
            role_user = Role(name="user", description="Standard")
            db.session.add(role_user)
            db.session.flush()

        owner = User(
            username="owner",
            email="owner@example.com",
            password_hash="hash",
            role_id=role_user.id,
            roles=[role_user],
        )
        intruder = User(
            username="intruder",
            email="intruder@example.com",
            password_hash="hash",
            role_id=role_user.id,
            roles=[role_user],
        )
        db.session.add_all([owner, intruder])
        db.session.flush()

        booking = Booking(
            title="Prenotazione privata",
            service_type="standard",
            booking_date=(date.today() + timedelta(days=2)).isoformat(),
            status="pending",
            user_id=owner.id,
        )
        db.session.add(booking)
        db.session.commit()
        booking_id = booking.id
        intruder_id = intruder.id

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["user_id"] = intruder_id
        sess["role"] = "user"
        sess["active_role"] = "user"

    resp = client.get(f"/bookings/{booking_id}")
    assert resp.status_code == 403