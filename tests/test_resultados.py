from datetime import datetime, timedelta

from werkzeug.security import generate_password_hash

from extensions import db
from models import Categoria, Partida, Sala, Usuario
from resultados import (
    determinar_ganador,
    guardar_resultado_desde_juego,
    guardar_resultado_partida,
)


def _preparar_entorno_partida():
    categoria = Categoria(nombre="Frutas Test")
    db.session.add(categoria)
    db.session.flush()

    j1 = Usuario(
        username="jugador_uno",
        email="j1@test.com",
        password_hash=generate_password_hash("clave123"),
        rol="jugador",
    )
    j2 = Usuario(
        username="jugador_dos",
        email="j2@test.com",
        password_hash=generate_password_hash("clave123"),
        rol="jugador",
    )
    tercero = Usuario(
        username="jugador_tres",
        email="j3@test.com",
        password_hash=generate_password_hash("clave123"),
        rol="jugador",
    )
    admin = Usuario(
        username="admin_res",
        email="admin_res@test.com",
        password_hash=generate_password_hash("admin123"),
        rol="admin",
    )
    db.session.add_all([j1, j2, tercero, admin])
    db.session.flush()

    sala = Sala(
        nombre="Sala Resultados",
        anfitrion_id=j1.id,
        categoria_id=categoria.id,
        dificultad="facil",
        estado="en_curso",
    )
    db.session.add(sala)
    db.session.commit()
    return categoria, sala, j1, j2, tercero, admin


def test_determinar_ganador_victorias_y_empate():
    assert determinar_ganador(1, 2, 5, 3) == 1
    assert determinar_ganador(1, 2, 2, 6) == 2
    assert determinar_ganador(1, 2, 4, 4) is None


def test_guardar_resultado_victoria_jugador1(app):
    categoria, sala, j1, j2, _, _ = _preparar_entorno_partida()
    inicio = datetime(2026, 12, 1, 18, 0, 0)
    fin = inicio + timedelta(minutes=3)

    partida, error = guardar_resultado_partida(
        sala_id=sala.id,
        categoria_id=categoria.id,
        dificultad="facil",
        jugador1_id=j1.id,
        jugador2_id=j2.id,
        puntuacion_jugador1=6,
        puntuacion_jugador2=3,
        fecha_inicio=inicio,
        fecha_fin=fin,
    )

    assert error is None
    assert partida is not None
    assert partida.id is not None
    assert partida.ganador_id == j1.id
    assert Partida.query.count() == 1


def test_guardar_resultado_victoria_jugador2_y_empate(app):
    categoria, sala, j1, j2, _, _ = _preparar_entorno_partida()
    inicio = datetime(2026, 12, 1, 18, 0, 0)
    fin = inicio + timedelta(minutes=2)

    p_j2, err_j2 = guardar_resultado_partida(
        sala_id=sala.id,
        categoria_id=categoria.id,
        dificultad="media",
        jugador1_id=j1.id,
        jugador2_id=j2.id,
        puntuacion_jugador1=4,
        puntuacion_jugador2=11,
        fecha_inicio=inicio,
        fecha_fin=fin,
    )
    p_empate, err_empate = guardar_resultado_partida(
        sala_id=sala.id,
        categoria_id=categoria.id,
        dificultad="dificil",
        jugador1_id=j1.id,
        jugador2_id=j2.id,
        puntuacion_jugador1=12,
        puntuacion_jugador2=12,
        fecha_inicio=inicio,
        fecha_fin=fin,
    )

    assert err_j2 is None and p_j2.ganador_id == j2.id
    assert err_empate is None and p_empate.ganador_id is None
    assert Partida.query.count() == 2


def test_guardar_resultado_rechaza_datos_invalidos(app):
    categoria, sala, j1, j2, _, _ = _preparar_entorno_partida()
    inicio = datetime(2026, 12, 1, 18, 10, 0)
    fin_valida = inicio + timedelta(minutes=1)
    fin_invalida = inicio - timedelta(seconds=10)

    casos_invalidos = [
        (sala.id, categoria.id, "facil", j1.id, j2.id, -1, 3, inicio, fin_valida),
        (sala.id, categoria.id, "facil", j1.id, j2.id, True, 3, inicio, fin_valida),
        (sala.id, categoria.id, "extrema", j1.id, j2.id, 4, 3, inicio, fin_valida),
        (sala.id, categoria.id, "facil", j1.id, j1.id, 4, 3, inicio, fin_valida),
        (sala.id, categoria.id, "facil", j1.id, j2.id, 4, 3, inicio, fin_invalida),
        (9999, categoria.id, "facil", j1.id, j2.id, 4, 3, inicio, fin_valida),
        (sala.id, 9999, "facil", j1.id, j2.id, 4, 3, inicio, fin_valida),
        (sala.id, categoria.id, "facil", 9999, j2.id, 4, 3, inicio, fin_valida),
    ]

    for args in casos_invalidos:
        partida, error = guardar_resultado_partida(*args)
        assert partida is None
        assert error is not None

    assert Partida.query.count() == 0


def test_guardar_resultado_desde_juego(app):
    categoria, sala, j1, j2, _, _ = _preparar_entorno_partida()
    inicio = datetime(2026, 12, 1, 18, 0, 0)
    estado_juego = {
        "sala_id": sala.id,
        "categoria_id": categoria.id,
        "dificultad": "facil",
        "jugador1_id": j1.id,
        "jugador2_id": j2.id,
        "puntuaciones": {j1.id: 5, j2.id: 4},
        "fecha_inicio": inicio,
    }

    partida, error = guardar_resultado_desde_juego(
        estado_juego, fecha_fin=inicio + timedelta(minutes=4)
    )

    assert error is None
    assert partida is not None
    assert partida.ganador_id == j1.id
    assert partida.puntuacion_jugador1 == 5
    assert partida.puntuacion_jugador2 == 4


def test_api_resultados_requiere_sesion(client):
    resp = client.post("/api/resultados", json={})
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]


def test_api_resultados_guarda_para_participante_y_admin_y_rechaza_tercero(client):
    categoria, sala, j1, j2, tercero, _ = _preparar_entorno_partida()
    inicio = datetime(2026, 12, 1, 18, 0, 0)
    fin = inicio + timedelta(minutes=2)
    payload = {
        "sala_id": sala.id,
        "categoria_id": categoria.id,
        "dificultad": "facil",
        "jugador1_id": j1.id,
        "jugador2_id": j2.id,
        "puntuacion_jugador1": 3,
        "puntuacion_jugador2": 6,
        "fecha_inicio": inicio.isoformat(),
        "fecha_fin": fin.isoformat(),
    }

    # Un tercero que no participó recibe 403
    client.post("/login", data={"identificador": tercero.username, "password": "clave123"})
    resp_tercero = client.post("/api/resultados", json=payload)
    assert resp_tercero.status_code == 403

    # Participante puede guardar resultado (201)
    client.post("/logout")
    client.post("/login", data={"identificador": j1.username, "password": "clave123"})
    resp_ok = client.post("/api/resultados", json=payload)
    assert resp_ok.status_code == 201
    data = resp_ok.get_json()["partida"]
    assert data["ganador_id"] == j2.id
    assert data["empate"] is False

    # Admin también puede guardar y recibe 400 si el payload es inválido
    client.post("/logout")
    client.post("/login", data={"identificador": "admin_res", "password": "admin123"})
    assert client.post("/api/resultados", json=payload).status_code == 201
    assert client.post("/api/resultados", json={"dificultad": "x"}).status_code == 400
    assert Partida.query.count() == 2
