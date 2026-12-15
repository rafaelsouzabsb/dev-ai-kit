from functools import wraps

from flask import abort, g


def exige_perfil(*perfis):
    def decorador(rota):
        @wraps(rota)
        def interna(*args, **kwargs):
            if g.get("perfil") not in perfis:
                abort(403)
            return rota(*args, **kwargs)
        return interna
    return decorador
