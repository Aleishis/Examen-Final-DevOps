import pytest
from werkzeug.exceptions import Forbidden
from werkzeug.security import check_password_hash, generate_password_hash

from auth import (
    admin_required,
    autenticar_usuario,
    cerrar_sesion_usuario,
    es_admin,
    es_url_segura,
    iniciar_sesion_usuario,
    login_required,
    obtener_usuario_actual,
    registrar_usuario,
    validar_datos_registro,
)
from extensions import db
from models import Usuario


def _crear_usuario_en_bd(username, email, password, rol="jugador"):
    usuario = Usuario(
        username=username,
        email=email,
        password_hash=generate_password_hash(password),
        rol=rol,
    )
    db.session.add(usuario)
    db.session.commit()
    return usuario


def test_validar_datos_registro_valido():
    datos, error = validar_datos_registro(
        "  omar123 ", " Omar@Example.COM ", "secreto1", "secreto1"
    )
    assert error is None
    assert datos == {
        "username": "omar123",
        "email": "omar@example.com",
        "password": "secreto1",
    }


def test_validar_datos_registro_campos_vacios():
    datos, error = validar_datos_registro("", "a@b.com", "123456", "123456")
    assert datos is None
    assert error is not None


def test_validar_datos_registro_username_longitud():
    _, error_corto = validar_datos_registro("ab", "a@b.com", "123456", "123456")
    _, error_largo = validar_datos_registro("a" * 21, "a@b.com", "123456", "123456")
    assert error_corto is not None
    assert error_largo is not None


def test_validar_datos_registro_email_invalido():
    _, error = validar_datos_registro("jugador1", "correo-invalido", "123456", "123456")
    assert error is not None


def test_validar_datos_registro_password_corta_o_distinta():
    _, error_corta = validar_datos_registro("jugador1", "a@b.com", "123", "123")
    _, error_distinta = validar_datos_registro("jugador1", "a@b.com", "123456", "654321")
    assert error_corta is not None
    assert error_distinta is not None


def test_registrar_usuario_cifra_password_y_asigna_rol_jugador(app):
    usuario, error = registrar_usuario("nuevo_user", "Nuevo@Test.com", "clave123")
    assert error is None
    assert usuario is not None
    assert usuario.rol == "jugador"
    assert usuario.email == "nuevo@test.com"
    assert usuario.password_hash != "clave123"
    assert check_password_hash(usuario.password_hash, "clave123")


def test_registrar_usuario_rechaza_duplicados(app):
    registrar_usuario("repetido", "rep@test.com", "clave123")

    _, error_user = registrar_usuario("repetido", "otro@test.com", "clave123")
    _, error_email = registrar_usuario("otro_user", "REP@test.com", "clave123")

    assert error_user is not None
    assert error_email is not None


def test_autenticar_usuario_por_username_y_email(app):
    _crear_usuario_en_bd("jugador1", "jug1@test.com", "mi_clave", rol="jugador")
    _crear_usuario_en_bd("jefe", "admin@test.com", "admin_clave", rol="admin")

    u1 = autenticar_usuario("jugador1", "mi_clave")
    u2 = autenticar_usuario("JUG1@test.com", "mi_clave")
    admin = autenticar_usuario("jefe", "admin_clave")

    assert u1 is not None and u1.rol == "jugador"
    assert u2 is not None and u2.id == u1.id
    assert admin is not None and admin.rol == "admin"
    assert autenticar_usuario("jugador1", "incorrecta") is None
    assert autenticar_usuario("no_existe", "mi_clave") is None


def test_helpers_sesion_y_es_url_segura(app):
    usuario = _crear_usuario_en_bd("ana", "ana@test.com", "clave123", rol="admin")

    with app.test_request_context():
        assert obtener_usuario_actual() is None
        assert es_admin() is False

        iniciar_sesion_usuario(usuario)
        actual = obtener_usuario_actual()
        assert actual is not None and actual.id == usuario.id
        assert es_admin() is True
        assert es_admin(usuario) is True

        cerrar_sesion_usuario()
        assert obtener_usuario_actual() is None
        assert es_admin() is False

    assert es_url_segura("/salas") is True
    assert es_url_segura("//evil.com") is False
    assert es_url_segura("https://evil.com") is False
    assert es_url_segura("") is False


def test_ruta_registro_get_y_post_valido(client):
    resp_get = client.get("/registro")
    assert resp_get.status_code == 200

    resp_post = client.post(
        "/registro",
        data={
            "username": "omar_dev",
            "email": "omar@test.com",
            "password": "password123",
            "confirm_password": "password123",
        },
    )
    assert resp_post.status_code == 302
    assert "/login" in resp_post.headers["Location"]

    creado = Usuario.query.filter_by(username="omar_dev").first()
    assert creado is not None
    assert creado.rol == "jugador"
    assert creado.password_hash != "password123"


def test_ruta_registro_invalido_devuelve_400(client):
    _crear_usuario_en_bd("ocupado", "ocupado@test.com", "clave123")

    resp = client.post(
        "/registro",
        data={
            "username": "ocupado",
            "email": "otro@test.com",
            "password": "password123",
            "confirm_password": "password123",
        },
    )
    assert resp.status_code == 400


def test_ruta_login_jugador_y_admin_y_credenciales_invalidas(client):
    jugador = _crear_usuario_en_bd("jug_web", "jw@test.com", "clave123", rol="jugador")
    admin = _crear_usuario_en_bd("admin_web", "aw@test.com", "admin123", rol="admin")

    assert client.get("/login").status_code == 200

    resp_mal = client.post(
        "/login",
        data={"identificador": "jug_web", "password": "mal"},
    )
    assert resp_mal.status_code == 401
    assert client.get("/sesion").get_json() == {"autenticado": False}

    resp_jug = client.post(
        "/login",
        data={"identificador": "jug_web", "password": "clave123"},
    )
    assert resp_jug.status_code == 302
    assert client.get("/sesion").get_json() == {
        "autenticado": True,
        "usuario_id": jugador.id,
        "username": "jug_web",
        "rol": "jugador",
        "es_admin": False,
    }

    client.post("/logout")
    assert client.get("/sesion").get_json() == {"autenticado": False}

    resp_admin = client.post(
        "/login",
        data={"identificador": "aw@test.com", "password": "admin123"},
    )
    assert resp_admin.status_code == 302
    assert client.get("/sesion").get_json() == {
        "autenticado": True,
        "usuario_id": admin.id,
        "username": "admin_web",
        "rol": "admin",
        "es_admin": True,
    }


def test_ruta_logout_get_y_redirige_a_login(client):
    _crear_usuario_en_bd("salir", "salir@test.com", "clave123")
    client.post("/login", data={"identificador": "salir", "password": "clave123"})

    resp = client.get("/logout")
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]
    assert client.get("/sesion").get_json() == {"autenticado": False}


def test_decoradores_login_required_y_admin_required(app):
    jugador = _crear_usuario_en_bd("normal", "normal@test.com", "clave123", rol="jugador")
    admin = _crear_usuario_en_bd("super", "super@test.com", "admin123", rol="admin")

    @login_required
    def vista_privada():
        return "ok-privada"

    @admin_required
    def vista_admin():
        return "ok-admin"

    # Sin sesión: ambos redirigen a /login
    with app.test_request_context("/privada"):
        resp_priv = vista_privada()
        resp_adm = vista_admin()
        assert resp_priv.status_code == 302
        assert "/login" in resp_priv.headers["Location"]
        assert resp_adm.status_code == 302
        assert "/login" in resp_adm.headers["Location"]

    # Como jugador: pasa login_required, recibe 403 (Forbidden) en admin_required
    with app.test_request_context("/privada"):
        iniciar_sesion_usuario(jugador)
        assert vista_privada() == "ok-privada"
        with pytest.raises(Forbidden):
            vista_admin()

    # Como admin: pasa ambos
    with app.test_request_context("/privada"):
        iniciar_sesion_usuario(admin)
        assert vista_privada() == "ok-privada"
        assert vista_admin() == "ok-admin"
