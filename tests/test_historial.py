from datetime import datetime, timedelta

from werkzeug.security import generate_password_hash

from extensions import db
from historial import (
    obtener_historial_partidas,
    obtener_ranking_usuarios,
    obtener_resumen_usuario,
)
from models import Categoria, Partida, Sala, Usuario


def _crear_datos_historial():
    categoria = Categoria(nombre="Animales Hist")
    db.session.add(categoria)
    db.session.flush()

    ana = Usuario(
        username="ana_hist",
        email="ana_hist@test.com",
        password_hash=generate_password_hash("clave123"),
        rol="jugador",
    )
    beto = Usuario(
        username="beto_hist",
        email="beto_hist@test.com",
        password_hash=generate_password_hash("clave123"),
        rol="jugador",
    )
    carlos = Usuario(
        username="carlos_hist",
        email="carlos_hist@test.com",
        password_hash=generate_password_hash("clave123"),
        rol="jugador",
    )
    inactivo = Usuario(
        username="inactivo_hist",
        email="inactivo_hist@test.com",
        password_hash=generate_password_hash("clave123"),
        rol="jugador",
    )
    db.session.add_all([ana, beto, carlos, inactivo])
    db.session.flush()

    sala = Sala(
        nombre="Sala Ranking",
        anfitrion_id=ana.id,
        categoria_id=categoria.id,
        dificultad="facil",
        estado="disponible",
    )
    db.session.add(sala)
    db.session.flush()

    base = datetime(2026, 12, 2, 15, 0, 0)
    partidas = [
        # Partida 1: ana vence a beto (6 - 3)
        Partida(
            sala_id=sala.id,
            categoria_id=categoria.id,
            dificultad="facil",
            jugador1_id=ana.id,
            jugador2_id=beto.id,
            puntuacion_jugador1=6,
            puntuacion_jugador2=3,
            ganador_id=ana.id,
            fecha_inicio=base,
            fecha_fin=base + timedelta(minutes=3),
        ),
        # Partida 2: carlos vence a ana (8 - 5) -> ana 1V/11pts, carlos 1V/8pts
        Partida(
            sala_id=sala.id,
            categoria_id=categoria.id,
            dificultad="media",
            jugador1_id=carlos.id,
            jugador2_id=ana.id,
            puntuacion_jugador1=8,
            puntuacion_jugador2=5,
            ganador_id=carlos.id,
            fecha_inicio=base + timedelta(minutes=10),
            fecha_fin=base + timedelta(minutes=15),
        ),
        # Partida 3: empate entre beto y carlos (4 - 4) -> carlos pasa a 12 pts
        Partida(
            sala_id=sala.id,
            categoria_id=categoria.id,
            dificultad="facil",
            jugador1_id=beto.id,
            jugador2_id=carlos.id,
            puntuacion_jugador1=4,
            puntuacion_jugador2=4,
            ganador_id=None,
            fecha_inicio=base + timedelta(minutes=20),
            fecha_fin=base + timedelta(minutes=24),
        ),
    ]
    db.session.add_all(partidas)
    db.session.commit()
    return categoria, sala, ana, beto, carlos, inactivo


def test_ranking_vacio_sin_datos(app):
    assert obtener_ranking_usuarios() == []
    assert obtener_historial_partidas() == []


def test_ranking_ordena_por_victorias_y_desempata_por_puntos(app):
    _, _, ana, beto, carlos, inactivo = _crear_datos_historial()

    ranking = obtener_ranking_usuarios()
    assert [r["username"] for r in ranking] == [
        carlos.username,
        ana.username,
        beto.username,
        inactivo.username,
    ]
    assert [r["posicion"] for r in ranking] == [1, 2, 3, 4]

    # Carlos y Ana tienen 1 victoria, pero Carlos suma 12 puntos vs 11 de Ana
    assert ranking[0]["victorias"] == 1
    assert ranking[0]["empates"] == 1
    assert ranking[0]["derrotas"] == 0
    assert ranking[0]["puntos_totales"] == 12
    assert ranking[0]["porcentaje_victorias"] == 50.0

    assert ranking[1]["victorias"] == 1
    assert ranking[1]["derrotas"] == 1
    assert ranking[1]["puntos_totales"] == 11

    assert ranking[2]["victorias"] == 0
    assert ranking[2]["empates"] == 1
    assert ranking[2]["derrotas"] == 1
    assert ranking[2]["puntos_totales"] == 7

    assert ranking[3]["partidas_jugadas"] == 0

    solo_activos = obtener_ranking_usuarios(solo_con_partidas=True)
    assert len(solo_activos) == 3
    assert inactivo.username not in [r["username"] for r in solo_activos]


def test_historial_filtra_por_usuario_y_ordena_mas_reciente_primero(app):
    _, _, ana, beto, carlos, inactivo = _crear_datos_historial()

    todas = obtener_historial_partidas()
    assert len(todas) == 3
    # La más reciente es el empate beto vs carlos
    assert todas[0]["empate"] is True
    assert todas[0]["jugador1_username"] == beto.username
    assert todas[0]["jugador2_username"] == carlos.username
    assert todas[0]["resultado_usuario"] is None

    de_ana = obtener_historial_partidas(usuario_id=ana.id)
    assert len(de_ana) == 2
    assert de_ana[0]["resultado_usuario"] == "Derrota"
    assert de_ana[1]["resultado_usuario"] == "Victoria"

    de_beto = obtener_historial_partidas(usuario_id=beto.id)
    assert len(de_beto) == 2
    assert de_beto[0]["resultado_usuario"] == "Empate"
    assert de_beto[1]["resultado_usuario"] == "Derrota"

    assert obtener_historial_partidas(usuario_id=inactivo.id) == []


def test_obtener_resumen_usuario(app):
    _, _, ana, _, _, _ = _crear_datos_historial()

    resumen = obtener_resumen_usuario(ana.id)
    assert resumen is not None
    assert resumen["username"] == ana.username
    assert resumen["posicion"] == 2
    assert resumen["victorias"] == 1
    assert obtener_resumen_usuario(99999) is None
    assert obtener_resumen_usuario(None) is None


def test_rutas_ranking_y_historial_requieren_sesion(client):
    for ruta in ("/ranking", "/historial", "/api/ranking", "/api/historial"):
        resp = client.get(ruta)
        assert resp.status_code == 302
        assert "/login" in resp.headers["Location"]


def test_rutas_ranking_y_historial_html(client):
    _, _, ana, _, carlos, inactivo = _crear_datos_historial()
    client.post("/login", data={"identificador": ana.username, "password": "clave123"})

    resp_rank = client.get("/ranking")
    html_rank = resp_rank.get_data(as_text=True)
    assert resp_rank.status_code == 200
    assert "Tablero de puntuaciones" in html_rank
    assert carlos.username in html_rank
    assert inactivo.username in html_rank

    resp_activos = client.get("/ranking?solo_activos=1")
    html_activos = resp_activos.get_data(as_text=True)
    assert resp_activos.status_code == 200
    assert inactivo.username not in html_activos

    # Con sesión de ana: /historial por defecto filtra sus 2 partidas
    resp_hist_ana = client.get("/historial")
    html_hist_ana = resp_hist_ana.get_data(as_text=True)
    assert resp_hist_ana.status_code == 200
    assert "Victoria" in html_hist_ana
    assert "Derrota" in html_hist_ana
    assert "4 - 4" not in html_hist_ana

    # Con filtro=todas sí aparece el empate 4 - 4 de beto vs carlos
    resp_hist_todas = client.get("/historial?filtro=todas")
    html_hist_todas = resp_hist_todas.get_data(as_text=True)
    assert resp_hist_todas.status_code == 200
    assert "Sala Ranking" in html_hist_todas
    assert "Empate" in html_hist_todas
    assert "4 - 4" in html_hist_todas


def test_api_ranking_y_historial_json(client):
    _, _, ana, _, carlos, _ = _crear_datos_historial()
    client.post("/login", data={"identificador": ana.username, "password": "clave123"})

    resp_rank = client.get("/api/ranking?solo_activos=1")
    assert resp_rank.status_code == 200
    ranking = resp_rank.get_json()["ranking"]
    assert len(ranking) == 3
    assert ranking[0]["username"] == carlos.username

    resp_hist_all = client.get("/api/historial")
    assert resp_hist_all.status_code == 200
    assert len(resp_hist_all.get_json()["partidas"]) == 3

    resp_hist_mias = client.get("/api/historial?mias=1")
    assert resp_hist_mias.status_code == 200
    partidas_ana = resp_hist_mias.get_json()["partidas"]
    assert len(partidas_ana) == 2
    assert all(
        ana.id in (p["jugador1_id"], p["jugador2_id"]) for p in partidas_ana
    )
