from datetime import datetime, timezone
import random

from sqlalchemy import select

from extensions import db
from models import ParejaCarta, Partida, Sala, SalaJugador, Usuario


partidas_activas = {}

PARES_POR_DIFICULTAD = {
    "facil": 9,
    "media": 15,
    "dificil": 25,
}


def obtener_partida(sala_id):
    return partidas_activas.get(int(sala_id))


def iniciar_partida_en_memoria(sala_id):
    """Prepara el tablero, mezcla las parejas y arranca la partida."""
    sala_id = int(sala_id)
    sala = db.session.get(Sala, sala_id)
    if sala is None:
        return None

    participaciones = db.session.execute(
        select(SalaJugador)
        .where(SalaJugador.sala_id == sala_id)
        .order_by(SalaJugador.fecha_union.asc(), SalaJugador.id.asc())
    ).scalars().all()

    if len(participaciones) != 2:
        return None

    j1_id = participaciones[0].usuario_id
    j2_id = participaciones[1].usuario_id
    j1 = db.session.get(Usuario, j1_id)
    j2 = db.session.get(Usuario, j2_id)

    cantidad_pares = PARES_POR_DIFICULTAD.get(sala.dificultad, 9)
    parejas = db.session.execute(
        select(ParejaCarta).where(
            ParejaCarta.categoria_id == sala.categoria_id
        )
    ).scalars().all()

    if len(parejas) < cantidad_pares:
        return None

    seleccionadas = random.sample(parejas, cantidad_pares)
    cartas = []
    for pareja in seleccionadas:
        for _ in range(2):
            cartas.append({
                "pareja_id": pareja.id,
                "nombre": pareja.nombre,
                "imagen": pareja.imagen,
                "estado": "oculta",
            })

    random.shuffle(cartas)
    for idx, carta in enumerate(cartas):
        carta["index"] = idx

    sala.estado = "en_curso"
    db.session.commit()

    estado_juego = {
        "sala_id": sala_id,
        "categoria_id": sala.categoria_id,
        "dificultad": sala.dificultad or "facil",
        "jugador1_id": j1_id,
        "jugador2_id": j2_id,
        "usernames": {
            j1_id: j1.username if j1 else f"Jugador {j1_id}",
            j2_id: j2.username if j2 else f"Jugador {j2_id}",
        },
        "puntuaciones": {j1_id: 0, j2_id: 0},
        "turno_actual": j1_id,
        "cartas": cartas,
        "seleccionadas": [],
        "bloqueado": False,
        "terminada": False,
        "ganador_id": None,
        "empate": False,
        "fecha_inicio": datetime.now(timezone.utc).replace(tzinfo=None),
    }

    partidas_activas[sala_id] = estado_juego
    return estado_juego


def serializar_estado_juego(sala_id):
    """Devuelve solo la info segura para los navegadores (sin revelar ocultas)."""
    juego = partidas_activas.get(int(sala_id))
    if juego is None:
        return None

    cartas_publicas = []
    for carta in juego["cartas"]:
        if carta["estado"] == "oculta":
            cartas_publicas.append({
                "index": carta["index"],
                "estado": "oculta",
            })
        else:
            cartas_publicas.append({
                "index": carta["index"],
                "estado": carta["estado"],
                "nombre": carta["nombre"],
                "imagen": carta["imagen"],
            })

    j1_id = juego["jugador1_id"]
    j2_id = juego["jugador2_id"]

    return {
        "sala_id": juego["sala_id"],
        "jugador1": {
            "id": j1_id,
            "username": juego["usernames"][j1_id],
            "puntos": juego["puntuaciones"][j1_id],
        },
        "jugador2": {
            "id": j2_id,
            "username": juego["usernames"][j2_id],
            "puntos": juego["puntuaciones"][j2_id],
        },
        "turno_actual": juego["turno_actual"],
        "bloqueado": juego["bloqueado"],
        "terminada": juego["terminada"],
        "ganador_id": juego["ganador_id"],
        "empate": juego["empate"],
        "rendido_id": juego.get("rendido_id"),
        "cartas": cartas_publicas,
    }


def seleccionar_carta(sala_id, usuario_id, indice):
    """Procesa el clic en una carta. Devuelve (ok, resultado_o_error)."""
    juego = partidas_activas.get(int(sala_id))
    if juego is None:
        return False, "No hay una partida activa en esta sala."

    if juego["terminada"]:
        return False, "La partida ya ha finalizado."

    if juego["bloqueado"]:
        return False, "Espera a que se oculten las cartas."

    if juego["turno_actual"] != usuario_id:
        return False, "No es tu turno."

    if not isinstance(indice, int) or indice < 0 or indice >= len(juego["cartas"]):
        return False, "Carta no valida."

    carta = juego["cartas"][indice]
    if carta["estado"] != "oculta":
        return False, "Esa carta ya esta descubierta."

    carta["estado"] = "volteada"
    juego["seleccionadas"].append(indice)

    if len(juego["seleccionadas"]) == 1:
        return True, {"accion": "primera_carta"}

    # Si ya volteo 2 cartas, comprobar si son pareja, y si no, nimodo
    idx1, idx2 = juego["seleccionadas"]
    c1 = juego["cartas"][idx1]
    c2 = juego["cartas"][idx2]

    if c1["pareja_id"] == c2["pareja_id"]:
        c1["estado"] = "encontrada"
        c2["estado"] = "encontrada"
        juego["seleccionadas"] = []
        juego["puntuaciones"][usuario_id] += 1

        todas_encontradas = all(
            c["estado"] == "encontrada" for c in juego["cartas"]
        )
        if todas_encontradas:
            finalizar_y_guardar_partida(juego)
            return True, {"accion": "fin_partida"}

        return True, {"accion": "par_encontrado"}

    # No coincidieron: bloquear tablero brevemente para que ambos las vean
    juego["bloqueado"] = True
    return True, {"accion": "par_fallido", "indices": [idx1, idx2]}


def resolver_par_fallido(sala_id):
    """Vuelve a tapar las 2 cartas fallidas y cambia el turno."""
    juego = partidas_activas.get(int(sala_id))
    if juego is None or not juego["bloqueado"]:
        return False

    for idx in juego["seleccionadas"]:
        if juego["cartas"][idx]["estado"] == "volteada":
            juego["cartas"][idx]["estado"] = "oculta"

    juego["seleccionadas"] = []
    juego["bloqueado"] = False

    j1_id = juego["jugador1_id"]
    j2_id = juego["jugador2_id"]
    juego["turno_actual"] = (
        j2_id if juego["turno_actual"] == j1_id else j1_id
    )
    return True


def rendirse(sala_id, usuario_id):
    """El jugador que se rinde pierde y la victoria es para su rival."""
    juego = partidas_activas.get(int(sala_id))
    if juego is None:
        return False, "No hay una partida activa en esta sala."

    if juego["terminada"]:
        return False, "La partida ya ha finalizado."

    j1_id = juego["jugador1_id"]
    j2_id = juego["jugador2_id"]
    if usuario_id not in (j1_id, j2_id):
        return False, "No participas en esta partida."

    rival_id = j2_id if usuario_id == j1_id else j1_id

    juego["bloqueado"] = False
    juego["seleccionadas"] = []
    juego["rendido_id"] = usuario_id
    finalizar_y_guardar_partida(juego, ganador_forzado=rival_id)
    return True, {"accion": "rendicion"}


def finalizar_y_guardar_partida(juego, ganador_forzado=None):
    """Determina al ganador, guarda la partida en BD y libera la sala."""
    j1_id = juego["jugador1_id"]
    j2_id = juego["jugador2_id"]
    p1 = juego["puntuaciones"][j1_id]
    p2 = juego["puntuaciones"][j2_id]

    if ganador_forzado is not None:
        ganador_id = ganador_forzado
        empate = False
    elif p1 > p2:
        ganador_id = j1_id
        empate = False
    elif p2 > p1:
        ganador_id = j2_id
        empate = False
    else:
        ganador_id = None
        empate = True

    juego["terminada"] = True
    juego["ganador_id"] = ganador_id
    juego["empate"] = empate

    fecha_fin = datetime.now(timezone.utc).replace(tzinfo=None)
    if fecha_fin < juego["fecha_inicio"]:
        fecha_fin = juego["fecha_inicio"]

    sala = db.session.get(Sala, juego["sala_id"])
    dificultad_partida = (
        juego.get("dificultad")
        or (sala.dificultad if sala and sala.dificultad else None)
        or "facil"
    )

    nueva_partida = Partida(
        sala_id=juego["sala_id"],
        categoria_id=juego["categoria_id"],
        dificultad=dificultad_partida,
        jugador1_id=j1_id,
        jugador2_id=j2_id,
        puntuacion_jugador1=p1,
        puntuacion_jugador2=p2,
        ganador_id=ganador_id,
        fecha_inicio=juego["fecha_inicio"],
        fecha_fin=fecha_fin,
    )
    db.session.add(nueva_partida)

    # Limpiar participantes y dejar la sala disponible de nuevo
    if sala is not None:
        sala.estado = "disponible"
        sala.anfitrion_id = None

    participaciones = db.session.execute(
        select(SalaJugador).where(SalaJugador.sala_id == juego["sala_id"])
    ).scalars().all()
    for part in participaciones:
        db.session.delete(part)

    db.session.commit()
