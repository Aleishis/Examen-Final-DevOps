from datetime import datetime, timezone

from flask import Blueprint, jsonify, request, session
from sqlalchemy.exc import SQLAlchemyError

from auth import login_required
from extensions import db
from models import Categoria, Partida, Sala, Usuario

DIFICULTADES_VALIDAS = ("facil", "media", "dificil")

resultados_bp = Blueprint("resultados", __name__)


def determinar_ganador(
    jugador1_id, jugador2_id, puntuacion_jugador1, puntuacion_jugador2
):
    """Devuelve el ID del jugador ganador o None en caso de empate."""
    if puntuacion_jugador1 > puntuacion_jugador2:
        return jugador1_id
    if puntuacion_jugador2 > puntuacion_jugador1:
        return jugador2_id
    return None


def _es_entero_valido(valor):
    return isinstance(valor, int) and not isinstance(valor, bool)


def _parsear_fecha(valor):
    if isinstance(valor, datetime):
        return valor.replace(tzinfo=None) if valor.tzinfo else valor

    if isinstance(valor, str):
        texto = valor.strip()
        if not texto:
            return None
        if texto.endswith("Z"):
            texto = texto[:-1] + "+00:00"
        try:
            dt = datetime.fromisoformat(texto)
        except ValueError:
            return None
        return dt.replace(tzinfo=None) if dt.tzinfo else dt

    return None


def validar_resultado_partida(
    sala_id,
    categoria_id,
    dificultad,
    jugador1_id,
    jugador2_id,
    puntuacion_jugador1,
    puntuacion_jugador2,
    fecha_inicio,
    fecha_fin,
):
    """Valida los datos antes de persistir una partida en base de datos."""
    if dificultad not in DIFICULTADES_VALIDAS:
        return None, "La dificultad no es válida."

    for nombre, valor in (
        ("sala_id", sala_id),
        ("categoria_id", categoria_id),
        ("jugador1_id", jugador1_id),
        ("jugador2_id", jugador2_id),
    ):
        if not _es_entero_valido(valor) or valor <= 0:
            return None, f"El campo {nombre} debe ser un entero positivo."

    if jugador1_id == jugador2_id:
        return None, "Los jugadores de la partida deben ser distintos."

    if (
        not _es_entero_valido(puntuacion_jugador1)
        or puntuacion_jugador1 < 0
        or not _es_entero_valido(puntuacion_jugador2)
        or puntuacion_jugador2 < 0
    ):
        return None, "Las puntuaciones deben ser enteros mayores o iguales a cero."

    dt_inicio = _parsear_fecha(fecha_inicio)
    dt_fin = _parsear_fecha(fecha_fin)
    if dt_inicio is None or dt_fin is None:
        return None, "Las fechas de inicio y fin deben ser válidas."

    if dt_fin < dt_inicio:
        return None, "La fecha de fin no puede ser menor a la fecha de inicio."

    if db.session.get(Sala, sala_id) is None:
        return None, "La sala especificada no existe."

    if db.session.get(Categoria, categoria_id) is None:
        return None, "La categoría especificada no existe."

    if db.session.get(Usuario, jugador1_id) is None:
        return None, "El jugador 1 no existe."

    if db.session.get(Usuario, jugador2_id) is None:
        return None, "El jugador 2 no existe."

    return {
        "sala_id": sala_id,
        "categoria_id": categoria_id,
        "dificultad": dificultad,
        "jugador1_id": jugador1_id,
        "jugador2_id": jugador2_id,
        "puntuacion_jugador1": puntuacion_jugador1,
        "puntuacion_jugador2": puntuacion_jugador2,
        "fecha_inicio": dt_inicio,
        "fecha_fin": dt_fin,
    }, None


def guardar_resultado_partida(
    sala_id,
    categoria_id,
    dificultad,
    jugador1_id,
    jugador2_id,
    puntuacion_jugador1,
    puntuacion_jugador2,
    fecha_inicio,
    fecha_fin=None,
):
    """Valida y guarda el resultado de una partida terminada en la tabla partidas."""
    if fecha_fin is None:
        fecha_fin = datetime.now(timezone.utc).replace(tzinfo=None)

    datos, error = validar_resultado_partida(
        sala_id=sala_id,
        categoria_id=categoria_id,
        dificultad=dificultad,
        jugador1_id=jugador1_id,
        jugador2_id=jugador2_id,
        puntuacion_jugador1=puntuacion_jugador1,
        puntuacion_jugador2=puntuacion_jugador2,
        fecha_inicio=fecha_inicio,
        fecha_fin=fecha_fin,
    )
    if error:
        return None, error

    ganador_id = determinar_ganador(
        datos["jugador1_id"],
        datos["jugador2_id"],
        datos["puntuacion_jugador1"],
        datos["puntuacion_jugador2"],
    )

    partida = Partida(
        sala_id=datos["sala_id"],
        categoria_id=datos["categoria_id"],
        dificultad=datos["dificultad"],
        jugador1_id=datos["jugador1_id"],
        jugador2_id=datos["jugador2_id"],
        puntuacion_jugador1=datos["puntuacion_jugador1"],
        puntuacion_jugador2=datos["puntuacion_jugador2"],
        ganador_id=ganador_id,
        fecha_inicio=datos["fecha_inicio"],
        fecha_fin=datos["fecha_fin"],
    )
    db.session.add(partida)
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        return None, "Error al guardar el resultado de la partida."

    return partida, None


def guardar_resultado_desde_juego(juego, fecha_fin=None):
    """Guarda una partida a partir del diccionario de estado de juego en memoria."""
    if not isinstance(juego, dict):
        return None, "Datos de juego inválidos."

    puntuaciones = juego.get("puntuaciones")
    if not isinstance(puntuaciones, dict):
        return None, "Puntuaciones inválidas."

    jugador1_id = juego.get("jugador1_id")
    jugador2_id = juego.get("jugador2_id")

    return guardar_resultado_partida(
        sala_id=juego.get("sala_id"),
        categoria_id=juego.get("categoria_id"),
        dificultad=juego.get("dificultad"),
        jugador1_id=jugador1_id,
        jugador2_id=jugador2_id,
        puntuacion_jugador1=puntuaciones.get(jugador1_id),
        puntuacion_jugador2=puntuaciones.get(jugador2_id),
        fecha_inicio=juego.get("fecha_inicio"),
        fecha_fin=fecha_fin,
    )


def serializar_partida(partida):
    """Convierte un registro Partida en un diccionario serializable a JSON."""
    return {
        "id": partida.id,
        "sala_id": partida.sala_id,
        "categoria_id": partida.categoria_id,
        "dificultad": partida.dificultad,
        "jugador1_id": partida.jugador1_id,
        "jugador2_id": partida.jugador2_id,
        "puntuacion_jugador1": partida.puntuacion_jugador1,
        "puntuacion_jugador2": partida.puntuacion_jugador2,
        "ganador_id": partida.ganador_id,
        "empate": partida.ganador_id is None,
        "fecha_inicio": partida.fecha_inicio.isoformat(),
        "fecha_fin": partida.fecha_fin.isoformat(),
    }


@resultados_bp.route("/api/resultados", methods=["POST"])
@login_required
def registrar_resultado():
    datos = request.get_json(silent=True)
    if not isinstance(datos, dict):
        return jsonify(error="Se requiere un cuerpo JSON válido."), 400

    usuario_id = session.get("usuario_id")
    es_administrador = session.get("rol") == "admin"
    jugador1_id = datos.get("jugador1_id")
    jugador2_id = datos.get("jugador2_id")

    if not es_administrador and usuario_id not in (jugador1_id, jugador2_id):
        return jsonify(error="No autorizado para guardar esta partida."), 403

    partida, error = guardar_resultado_partida(
        sala_id=datos.get("sala_id"),
        categoria_id=datos.get("categoria_id"),
        dificultad=datos.get("dificultad"),
        jugador1_id=jugador1_id,
        jugador2_id=jugador2_id,
        puntuacion_jugador1=datos.get("puntuacion_jugador1"),
        puntuacion_jugador2=datos.get("puntuacion_jugador2"),
        fecha_inicio=datos.get("fecha_inicio"),
        fecha_fin=datos.get("fecha_fin"),
    )
    if error:
        return jsonify(error=error), 400

    return jsonify(partida=serializar_partida(partida)), 201
