from functools import wraps

from flask import abort, session

from extensions import db
from models import Usuario


def admin_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        usuario_id = session.get("usuario_id")

        if usuario_id is None:
            abort(401)

        try:
            usuario_id = int(usuario_id)
        except (TypeError, ValueError):
            abort(401)

        usuario = db.session.get(Usuario, usuario_id)

        if usuario is None:
            session.clear()
            abort(401)

        if usuario.rol != "admin":
            abort(403)

        return view(*args, **kwargs)

    return wrapped_view
