document.addEventListener("DOMContentLoaded", () => {
    const container = document.getElementById("game-container");
    if (!container || typeof io !== "function") {
        return;
    }

    const salaId = Number(container.dataset.salaId);
    const usuarioId = Number(container.dataset.usuarioId);
    const staticUrl = container.dataset.staticUrl || "/static/";
    const tableroEl = document.getElementById("tablero");
    const turnoEl = document.getElementById("turno-indicador");
    const msgEl = document.getElementById("game-message");
    const panelFinEl = document.getElementById("panel-fin");
    const textoGanadorEl = document.getElementById("texto-ganador");
    const rendirseBtn = document.getElementById("rendirse-btn");
    const j1PanelEl = document.getElementById("j1-panel");
    const j2PanelEl = document.getElementById("j2-panel");

    const socket = io();

    if (rendirseBtn) {
        rendirseBtn.addEventListener("click", () => {
            if (!confirm("¿Seguro que quieres rendirte? La victoria será para tu rival.")) {
                return;
            }
            rendirseBtn.disabled = true;
            socket.emit("rendirse", { sala_id: salaId });
        });
    }

    socket.on("connect", () => {
        socket.emit("unirse_juego", { sala_id: salaId });
    });

    socket.on("error_juego", datos => {
        if (msgEl) {
            msgEl.textContent = datos.mensaje || "Error en la partida.";
        }
        if (rendirseBtn) {
            rendirseBtn.disabled = false;
        }
    });

    socket.on("estado_juego_actualizado", estado => {
        if (Number(estado.sala_id) !== salaId) {
            return;
        }
        if (msgEl) {
            msgEl.textContent = "";
        }

        document.getElementById("j1-nombre").textContent = estado.jugador1.username;
        document.getElementById("j1-puntos").textContent = estado.jugador1.puntos;
        document.getElementById("j2-nombre").textContent = estado.jugador2.username;
        document.getElementById("j2-puntos").textContent = estado.jugador2.puntos;

        // Resaltar el panel del jugador que tiene el turno
        const turno = Number(estado.turno_actual);
        if (j1PanelEl) {
            j1PanelEl.classList.toggle(
                "en-turno", !estado.terminada && turno === Number(estado.jugador1.id)
            );
        }
        if (j2PanelEl) {
            j2PanelEl.classList.toggle(
                "en-turno", !estado.terminada && turno === Number(estado.jugador2.id)
            );
        }

        const esMiTurno = turno === usuarioId;
        if (estado.terminada) {
            turnoEl.textContent = "Partida finalizada";
        } else {
            turnoEl.textContent = esMiTurno
                ? "¡Es tu turno! Elige una carta."
                : "Turno del oponente...";
        }

        renderizarTablero(estado, esMiTurno);

        if (estado.terminada) {
            panelFinEl.style.display = "block";
            if (rendirseBtn) {
                rendirseBtn.style.display = "none";
            }
            if (estado.rendido_id) {
                textoGanadorEl.textContent = Number(estado.rendido_id) === usuarioId
                    ? "Te rendiste. ¡Suerte para la próxima!"
                    : "¡Tu rival se rindió! Ganaste la partida.";
            } else if (estado.empate) {
                textoGanadorEl.textContent = "¡Empate!";
            } else if (Number(estado.ganador_id) === usuarioId) {
                textoGanadorEl.textContent = "¡Ganaste la partida!";
            } else {
                textoGanadorEl.textContent = "Has perdido la partida.";
            }
        }
    });

    // Las rutas en la BD son relativas a /static (ej. "images/frutas/Banana.png")
    function rutaImagen(ruta) {
        if (ruta.startsWith("/") || /^https?:\/\//.test(ruta)) {
            return ruta;
        }
        return staticUrl + ruta.split("/").map(encodeURIComponent).join("/");
    }

    function renderizarTablero(estado, esMiTurno) {
        tableroEl.replaceChildren();

        estado.cartas.forEach(carta => {
            const btn = document.createElement("button");
            btn.type = "button";
            btn.className = `carta carta-${carta.estado}`;

            if (carta.estado === "oculta") {
                btn.textContent = "?";
                btn.setAttribute("aria-label", "Carta oculta");
                btn.disabled = !esMiTurno || estado.bloqueado || estado.terminada;
                btn.addEventListener("click", () => {
                    socket.emit("voltear_carta", {
                        sala_id: salaId,
                        indice: carta.index
                    });
                });
            } else {
                btn.disabled = true;
                if (carta.imagen) {
                    const img = document.createElement("img");
                    img.src = rutaImagen(carta.imagen);
                    img.alt = carta.nombre || "Carta";
                    btn.appendChild(img);
                } else {
                    btn.textContent = carta.nombre || "Par";
                }
            }

            tableroEl.appendChild(btn);
        });
    }
});