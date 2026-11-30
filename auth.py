from functools import wraps

from flask import (
    Blueprint,
    abort,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from extensions import db
from models import Usuario

USERNAME_MIN_LENGTH = 3
USERNAME_MAX_LENGTH = 20
PASSWORD_MIN_LENGTH = 6

auth_bp = Blueprint("auth", __name__)


def validar_datos_registro(username, email, password, confirm_password):
    """Valida los datos del formulario de registro y devuelve (datos, error)."""
    username_limpio = (username or "").strip()
    email_limpio = (email or "").strip().lower()
    password = password or ""
    confirm_password = confirm_password or ""

    if not username_limpio or not email_limpio or not password or not confirm_password:
        return None, "Todos los campos son obligatorios."

    if not (USERNAME_MIN_LENGTH <= len(username_limpio) <= USERNAME_MAX_LENGTH):
        return None, (
            f"El nombre de usuario debe tener entre {USERNAME_MIN_LENGTH} "
            f"y {USERNAME_MAX_LENGTH} caracteres."
        )

    parte_local, separador, dominio = email_limpio.partition("@")
    email_valido = (
        separador == "@"
        and bool(parte_local)
        and "." in dominio
        and not dominio.startswith(".")
        and not dominio.endswith(".")
        and " " not in email_limpio
    )
    if not email_valido:
        return None, "Ingresa un correo electrónico válido."

    if len(password) < PASSWORD_MIN_LENGTH:
        return None, (
            f"La contraseña debe tener al menos {PASSWORD_MIN_LENGTH} caracteres."
        )

    if password != confirm_password:
        return None, "Las contraseñas no coinciden."

    return {
        "username": username_limpio,
        "email": email_limpio,
        "password": password,
    }, None


def registrar_usuario(username, email, password):
    """Crea un nuevo usuario con rol jugador y contraseña cifrada."""
    username_limpio = username.strip()
    email_limpio = email.strip().lower()

    if Usuario.query.filter_by(username=username_limpio).first() is not None:
        return None, "Ese nombre de usuario ya está en uso."

    if Usuario.query.filter_by(email=email_limpio).first() is not None:
        return None, "Ese correo electrónico ya está registrado."

    usuario = Usuario(
        username=username_limpio,
        email=email_limpio,
        password_hash=generate_password_hash(password),
        rol="jugador",
    )
    db.session.add(usuario)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return None, "El usuario o correo electrónico ya está registrado."

    return usuario, None


def autenticar_usuario(identificador, password):
    """Autentica por username o email verificando el hash de contraseña."""
    identificador_limpio = (identificador or "").strip()
    if not identificador_limpio or not password:
        return None

    usuario = Usuario.query.filter(
        or_(
            Usuario.username == identificador_limpio,
            Usuario.email == identificador_limpio.lower(),
        )
    ).first()

    if usuario is None or not check_password_hash(usuario.password_hash, password):
        return None

    return usuario


def iniciar_sesion_usuario(usuario):
    """Guarda los datos del usuario autenticado en la sesión."""
    session.clear()
    session["usuario_id"] = usuario.id
    session["username"] = usuario.username
    session["rol"] = usuario.rol


def cerrar_sesion_usuario():
    """Limpia la sesión activa."""
    session.clear()


def obtener_usuario_actual():
    """Obtiene el usuario logueado desde la base de datos o None."""
    usuario_id = session.get("usuario_id")
    if usuario_id is None:
        return None
    return db.session.get(Usuario, usuario_id)


def es_admin(usuario=None):
    """Indica si el usuario dado o el usuario en sesión tiene rol admin."""
    if usuario is not None:
        return usuario.rol == "admin"
    return session.get("rol") == "admin"


def es_url_segura(destino):
    """Permite únicamente redirecciones relativas internas."""
    return bool(destino) and destino.startswith("/") and not destino.startswith("//")


def login_required(vista):
    """Requiere una sesión iniciada para acceder a la vista."""
    @wraps(vista)
    def wrapper(*args, **kwargs):
        if "usuario_id" not in session:
            flash("Debes iniciar sesión para continuar.")
            return redirect(url_for("auth.login", next=request.path))
        return vista(*args, **kwargs)

    return wrapper


def admin_required(vista):
    """Requiere una sesión iniciada con rol admin para acceder a la vista."""
    @wraps(vista)
    def wrapper(*args, **kwargs):
        if "usuario_id" not in session:
            flash("Debes iniciar sesión para continuar.")
            return redirect(url_for("auth.login", next=request.path))
        if session.get("rol") != "admin":
            abort(403)
        return vista(*args, **kwargs)

    return wrapper


@auth_bp.route("/registro", methods=["GET", "POST"])
def registro():
    if "usuario_id" in session:
        return redirect(url_for("index"))

    if request.method == "POST":
        username = request.form.get("username", "")
        email = request.form.get("email", "")
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        datos, error = validar_datos_registro(
            username, email, password, confirm_password
        )
        if error:
            return render_template(
                "registro.html",
                error=error,
                username=username.strip(),
                email=email.strip(),
            ), 400

        _, error = registrar_usuario(
            datos["username"], datos["email"], datos["password"]
        )
        if error:
            return render_template(
                "registro.html",
                error=error,
                username=datos["username"],
                email=datos["email"],
            ), 400

        flash("Cuenta creada correctamente. Ya puedes iniciar sesión.")
        return redirect(url_for("auth.login"))

    return render_template("registro.html")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if "usuario_id" in session:
        return redirect(url_for("index"))

    if request.method == "POST":
        identificador = request.form.get("identificador", "")
        password = request.form.get("password", "")

        usuario = autenticar_usuario(identificador, password)
        if usuario is None:
            return render_template(
                "login.html",
                error="Usuario/correo o contraseña incorrectos.",
                identificador=identificador.strip(),
            ), 401

        iniciar_sesion_usuario(usuario)
        flash(f"Bienvenido, {usuario.username}.")

        next_url = request.args.get("next") or request.form.get("next")
        if es_url_segura(next_url):
            return redirect(next_url)
        return redirect(url_for("index"))

    return render_template("login.html")


@auth_bp.route("/logout", methods=["GET", "POST"])
def logout():
    cerrar_sesion_usuario()
    flash("Sesión cerrada correctamente.")
    return redirect(url_for("auth.login"))


@auth_bp.route("/sesion", methods=["GET"])
def estado_sesion():
    if "usuario_id" not in session:
        return jsonify(autenticado=False)

    return jsonify(
        autenticado=True,
        usuario_id=session["usuario_id"],
        username=session.get("username"),
        rol=session.get("rol"),
        es_admin=es_admin(),
    )
