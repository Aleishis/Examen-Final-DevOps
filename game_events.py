from flask import Blueprint, current_app, redirect, render_template, session, url_for
from flask_socketio import emit, join_room

from extensions import db
from game import (
    obtener_partida,
    rendirse,
    resolver_par_fallido,
    seleccionar_carta,
    serializar_estado_juego,
)
from models import Sala
from room_events import nombre_canal_sala, obtener_usuario_socket

game_bp = Blueprint("game", __name__)


@game_bp.route("/salas/<int:sala_id>/juego", methods=["GET"])
def ver_juego(sala_id):
    usuario_id = session.get("usuario_id")
    if usuario_id is None:
        return redirect(url_for("rooms.listar_salas"))

    juego = obtener_partida(sala_id)
    if juego is None:
        return redirect(url_for("rooms.ver_sala", sala_id=sala_id))

    if usuario_id not in (juego["jugador1_id"], juego["jugador2_id"]):
        return redirect(url_for("rooms.listar_salas"))

    sala = db.session.get(Sala, sala_id)
    return render_template(
        "game.html",
        sala=sala,
        usuario_id=usuario_id,
        estado_inicial=serializar_estado_juego(sala_id),
    )


def emitir_estado_juego(sala_id):
    socketio = current_app.extensions.get("socketio")
    if socketio is None:
        return
    estado = serializar_estado_juego(sala_id)
    if estado is not None:
        socketio.emit(
            "estado_juego_actualizado",
            estado,
            to=nombre_canal_sala(sala_id),
        )


def registrar_eventos_juego(socketio):

    @socketio.on("unirse_juego")
    def manejar_unirse_juego(datos):
        usuario_id = obtener_usuario_socket()
        if usuario_id is None or not isinstance(datos, dict):
            emit("error_juego", {"mensaje": "Sesion o datos no validos."})
            return

        try:
            sala_id = int(datos.get("sala_id"))
        except (TypeError, ValueError):
            emit("error_juego", {"mensaje": "Sala no valida."})
            return

        juego = obtener_partida(sala_id)
        if juego is None:
            emit("error_juego", {"mensaje": "No hay partida activa."})
            return

        if usuario_id not in (juego["jugador1_id"], juego["jugador2_id"]):
            emit("error_juego", {"mensaje": "No participas en esta partida."})
            return

        join_room(nombre_canal_sala(sala_id))
        emit("estado_juego_actualizado", serializar_estado_juego(sala_id))

    @socketio.on("voltear_carta")
    def manejar_voltear_carta(datos):
        usuario_id = obtener_usuario_socket()
        if usuario_id is None or not isinstance(datos, dict):
            emit("error_juego", {"mensaje": "Debes iniciar sesion."})
            return

        try:
            sala_id = int(datos.get("sala_id"))
            indice = int(datos.get("indice"))
        except (TypeError, ValueError):
            emit("error_juego", {"mensaje": "Datos de carta no validos."})
            return

        ok, resultado = seleccionar_carta(sala_id, usuario_id, indice)
        if not ok:
            emit("error_juego", {"mensaje": resultado})
            return

        emitir_estado_juego(sala_id)

        # Si fallaron el par, esperar 1.2s para que ambos vean y volver a tapar
        if resultado.get("accion") == "par_fallido":
            socketio.sleep(1.2)
            if resolver_par_fallido(sala_id):
                emitir_estado_juego(sala_id)

    @socketio.on("rendirse")
    def manejar_rendirse(datos):
        usuario_id = obtener_usuario_socket()
        if usuario_id is None or not isinstance(datos, dict):
            emit("error_juego", {"mensaje": "Debes iniciar sesion."})
            return

        try:
            sala_id = int(datos.get("sala_id"))
        except (TypeError, ValueError):
            emit("error_juego", {"mensaje": "Sala no valida."})
            return

        ok, resultado = rendirse(sala_id, usuario_id)
        if not ok:
            emit("error_juego", {"mensaje": resultado})
            return

        emitir_estado_juego(sala_id)
