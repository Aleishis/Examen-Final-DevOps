from werkzeug.security import generate_password_hash

from extensions import db
from models import Usuario


def _crear_usuario(username, email, password, rol="jugador"):
    usuario = Usuario(
        username=username,
        email=email,
        password_hash=generate_password_hash(password),
        rol=rol,
    )
    db.session.add(usuario)
    db.session.commit()
    return usuario


def test_inicio_visitante_muestra_login_y_registro(client):
    resp = client.get("/")
    html = resp.get_data(as_text=True)

    assert resp.status_code == 200
    assert "MEMORAMAS PERRONES" in html
    assert 'href="/login"' in html
    assert 'href="/registro"' in html
    assert 'href="/salas"' not in html
    assert 'href="/ranking"' not in html
    assert 'href="/admin/categorias/"' not in html


def test_inicio_jugador_muestra_salas_y_ranking_sin_crud(client):
    _crear_usuario("jugador_home", "jh@test.com", "clave123", rol="jugador")
    client.post("/login", data={"identificador": "jugador_home", "password": "clave123"})

    resp = client.get("/")
    html = resp.get_data(as_text=True)

    assert resp.status_code == 200
    assert "jugador_home" in html
    assert 'href="/salas"' in html
    assert 'href="/ranking"' in html
    assert 'action="/logout"' in html
    assert 'href="/admin/categorias/"' not in html


def test_inicio_admin_muestra_salas_ranking_y_crud(client):
    _crear_usuario("admin_home", "ah@test.com", "admin123", rol="admin")
    client.post("/login", data={"identificador": "admin_home", "password": "admin123"})

    resp = client.get("/")
    html = resp.get_data(as_text=True)

    assert resp.status_code == 200
    assert "admin_home" in html
    assert "Admin" in html
    assert 'href="/salas"' in html
    assert 'href="/ranking"' in html
    assert 'href="/admin/categorias/"' in html


def test_inicio_tras_logout_oculta_accesos_privados(client):
    _crear_usuario("admin_salir", "as@test.com", "admin123", rol="admin")
    client.post("/login", data={"identificador": "admin_salir", "password": "admin123"})
    client.post("/logout")

    resp = client.get("/")
    html = resp.get_data(as_text=True)

    assert resp.status_code == 200
    assert 'href="/login"' in html
    assert 'href="/salas"' not in html
    assert 'href="/admin/categorias/"' not in html
