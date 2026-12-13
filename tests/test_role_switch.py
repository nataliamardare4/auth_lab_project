from werkzeug.security import generate_password_hash

from app import create_app
from app.extensions import db
from app.models import Role, User


def _make_role_app(tmp_path):
    db_path = tmp_path / "test_roles.sqlite"
    app = create_app()
    app.config.update(
        TESTING=True,
        WTF_CSRF_ENABLED=False,
        SQLALCHEMY_DATABASE_URI=f"sqlite:///{db_path}",
    )

    with app.app_context():
        db.drop_all()
        db.create_all()

        user_role = db.session.scalar(db.select(Role).where(Role.name == "user"))
        admin_role = db.session.scalar(db.select(Role).where(Role.name == "admin"))
        if user_role is None:
            user_role = Role(name="user", description="Standard user")
            db.session.add(user_role)
        if admin_role is None:
            admin_role = Role(name="admin", description="Administrator")
            db.session.add(admin_role)
        db.session.flush()

        luigi = User(
            username="luigi",
            email="luigi@example.com",
            password_hash=generate_password_hash("PasswordSicura1"),
            role_id=user_role.id,
            roles=[user_role],
        )

        mario = User(
            username="mario",
            email="mario@example.com",
            password_hash=generate_password_hash("PasswordSicura1"),
            role_id=user_role.id,
            roles=[user_role, admin_role],
        )

        db.session.add_all([mario, luigi])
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


def _login(client, identifier: str, password: str):
    payload = {"identifier": identifier, "password": password}
    csrf = _extract_csrf_token(client, "/auth/login")
    if csrf:
        payload["csrf_token"] = csrf
    return client.post(
        "/auth/login",
        data=payload,
        follow_redirects=False,
    )


def test_switch_role_without_logout_for_multi_role_user(tmp_path):
    app = _make_role_app(tmp_path)
    client = app.test_client()

    res_login = _login(client, "mario@example.com", "PasswordSicura1")
    assert res_login.status_code == 302

    # All'inizio il ruolo attivo predefinito e` `user` -> /admin/dashboard restituisce 403
    res_admin_before = client.get("/admin/dashboard")
    assert res_admin_before.status_code == 403

    # Cambio ruolo attivo in `admin` senza fare logout
    payload_admin = {"role": "admin"}
    csrf_admin = _extract_csrf_token(client, "/")
    if csrf_admin:
        payload_admin["csrf_token"] = csrf_admin

    res_switch_admin = client.post(
        "/auth/switch-role",
        data=payload_admin,
        follow_redirects=False,
    )
    assert res_switch_admin.status_code == 302

    with client.session_transaction() as sess:
        assert sess.get("user_id") is not None
        assert sess.get("active_role") == "admin"

    # /admin/dashboard e` accessibile (200)
    res_admin_after = client.get("/admin/dashboard")
    assert res_admin_after.status_code == 200

    # Torna al ruolo `user` sempre senza logout -> /admin/dashboard torna a 403
    payload_user = {"role": "user"}
    csrf_user = _extract_csrf_token(client, "/admin/dashboard")
    if csrf_user:
        payload_user["csrf_token"] = csrf_user

    res_switch_user = client.post(
        "/auth/switch-role",
        data=payload_user,
        follow_redirects=False,
    )
    assert res_switch_user.status_code == 302

    with client.session_transaction() as sess:
        assert sess.get("active_role") == "user"

    res_admin_reverted = client.get("/admin/dashboard")
    assert res_admin_reverted.status_code == 403


def test_switch_role_rejects_unassigned_role(tmp_path):
    app = _make_role_app(tmp_path)
    client = app.test_client()

    res_login = _login(client, "luigi@example.com", "PasswordSicura1")
    assert res_login.status_code == 302

    # `luigi` possiede solo il ruolo `user`: il tentativo di passare ad `admin` deve fallire (403)
    payload_forbidden = {"role": "admin"}
    csrf_forbidden = _extract_csrf_token(client, "/")
    if csrf_forbidden:
        payload_forbidden["csrf_token"] = csrf_forbidden

    res_forbidden = client.post(
        "/auth/switch-role",
        data=payload_forbidden,
        follow_redirects=False,
    )
    assert res_forbidden.status_code == 403

    with client.session_transaction() as sess:
        assert sess.get("active_role") == "user"

    assert client.get("/admin/dashboard").status_code == 403