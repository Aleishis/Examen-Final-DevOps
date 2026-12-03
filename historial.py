from flask import Blueprint, jsonify, render_template, request, session
from sqlalchemy import or_
from sqlalchemy.orm import aliased

from auth import login_required
from extensions import db
from models import Categoria, Partida, Sala, Usuario

historial_bp = Blueprint("historial", __name__)


def obtener_historial_partidas(usuario_id=None, limite=50):
    """Obtiene el historial de partidas ordenadas de la más reciente a la más antigua."""
    jugador1 = aliased(Usuario)
    jugador2 = aliased(Usuario)
    ganador = aliased(Usuario)

    consulta = (
        db.session.query(
            Partida,
            Sala.nombre,
            Categoria.nombre,
            jugador1.username,
            jugador2.username,
            ganador.username,
        )
        .join(Sala, Sala.id == Partida.sala_id)
        .join(Categoria, Categoria.id == Partida.categoria_id)
        .join(jugador1, jugador1.id == Partida.jugador1_id)
        .join(jugador2, jugador2.id == Partida.jugador2_id)
        .outerjoin(ganador, ganador.id == Partida.ganador_id)
    )

    if usuario_id is not None:
        consulta = consulta.filter(
            or_(
                Partida.jugador1_id == usuario_id,
                Partida.jugador2_id == usuario_id,
            )
        )

    consulta = consulta.order_by(Partida.fecha_fin.desc(), Partida.id.desc())
    if limite:
        consulta = consulta.limit(limite)

    historial = []
    for (
        partida,
        sala_nombre,
        categoria_nombre,
        j1_username,
        j2_username,
        ganador_username,
    ) in consulta.all():
        empate = partida.ganador_id is None
        resultado_usuario = None
        if usuario_id is not None:
            if empate:
                resultado_usuario = "Empate"
            elif partida.ganador_id == usuario_id:
                resultado_usuario = "Victoria"
            else:
                resultado_usuario = "Derrota"

        historial.append({
            "id": partida.id,
            "sala_nombre": sala_nombre,
            "categoria_nombre": categoria_nombre,
            "dificultad": partida.dificultad,
            "jugador1_id": partida.jugador1_id,
            "jugador1_username": j1_username,
            "puntuacion_jugador1": partida.puntuacion_jugador1,
            "jugador2_id": partida.jugador2_id,
            "jugador2_username": j2_username,
            "puntuacion_jugador2": partida.puntuacion_jugador2,
            "ganador_id": partida.ganador_id,
            "ganador_username": ganador_username,
            "empate": empate,
            "fecha_inicio": partida.fecha_inicio,
            "fecha_fin": partida.fecha_fin,
            "resultado_usuario": resultado_usuario,
        })

    return historial


def obtener_ranking_usuarios(solo_con_partidas=False):
    """Calcula el tablero de puntuaciones ordenado por victorias y puntos totales."""
    usuarios = Usuario.query.all()
    partidas = Partida.query.all()

    estadisticas = {
        usuario.id: {
            "usuario_id": usuario.id,
            "username": usuario.username,
            "rol": usuario.rol,
            "partidas_jugadas": 0,
            "victorias": 0,
            "empates": 0,
            "derrotas": 0,
            "puntos_totales": 0,
        }
        for usuario in usuarios
    }

    for partida in partidas:
        participantes = (
            (partida.jugador1_id, partida.puntuacion_jugador1),
            (partida.jugador2_id, partida.puntuacion_jugador2),
        )
        for uid, puntos in participantes:
            est = estadisticas.get(uid)
            if est is None:
                continue
            est["partidas_jugadas"] += 1
            est["puntos_totales"] += puntos
            if partida.ganador_id is None:
                est["empates"] += 1
            elif partida.ganador_id == uid:
                est["victorias"] += 1
            else:
                est["derrotas"] += 1

    ranking = []
    for est in estadisticas.values():
        jugadas = est["partidas_jugadas"]
        if solo_con_partidas and jugadas == 0:
            continue
        est["porcentaje_victorias"] = (
            round((est["victorias"] / jugadas) * 100, 1) if jugadas else 0.0
        )
        ranking.append(est)

    ranking.sort(
        key=lambda item: (
            -item["victorias"],
            -item["puntos_totales"],
            -item["empates"],
            -item["partidas_jugadas"],
            item["username"].lower(),
        )
    )

    for indice, item in enumerate(ranking, start=1):
        item["posicion"] = indice

    return ranking


def obtener_resumen_usuario(usuario_id):
    """Devuelve las estadísticas y posición de ranking del usuario indicado."""
    if usuario_id is None:
        return None
    for item in obtener_ranking_usuarios(solo_con_partidas=False):
        if item["usuario_id"] == usuario_id:
            return item
    return None


def _serializar_historial_item(item):
    copia = dict(item)
    copia["fecha_inicio"] = item["fecha_inicio"].isoformat()
    copia["fecha_fin"] = item["fecha_fin"].isoformat()
    return copia


@historial_bp.route("/ranking", methods=["GET"])
@login_required
def ver_ranking():
    solo_activos = request.args.get("solo_activos") == "1"
    ranking = obtener_ranking_usuarios(solo_con_partidas=solo_activos)
    usuario_id = session.get("usuario_id")
    resumen_usuario = obtener_resumen_usuario(usuario_id)

    return render_template(
        "ranking.html",
        ranking=ranking,
        resumen_usuario=resumen_usuario,
        solo_activos=solo_activos,
    )


@historial_bp.route("/historial", methods=["GET"])
@login_required
def ver_historial():
    usuario_id = session.get("usuario_id")
    filtro = request.args.get("filtro")
    if filtro not in ("mias", "todas"):
        filtro = "mias" if usuario_id is not None else "todas"
    if filtro == "mias" and usuario_id is None:
        filtro = "todas"

    partidas = obtener_historial_partidas(
        usuario_id=usuario_id if filtro == "mias" else None
    )
    resumen_usuario = obtener_resumen_usuario(usuario_id)

    return render_template(
        "historial.html",
        partidas=partidas,
        filtro=filtro,
        resumen_usuario=resumen_usuario,
    )


@historial_bp.route("/api/ranking", methods=["GET"])
@login_required
def api_ranking():
    solo_activos = request.args.get("solo_activos") == "1"
    ranking = obtener_ranking_usuarios(solo_con_partidas=solo_activos)
    return jsonify(ranking=ranking)


@historial_bp.route("/api/historial", methods=["GET"])
@login_required
def api_historial():
    solo_mias = request.args.get("mias") == "1"
    usuario_id = session.get("usuario_id") if solo_mias else None
    partidas = obtener_historial_partidas(usuario_id=usuario_id)
    return jsonify(
        partidas=[_serializar_historial_item(item) for item in partidas]
    )
