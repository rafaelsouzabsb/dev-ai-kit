# -*- coding: utf-8 -*-
"""sessionStart do Copilot (CLI e VS Code): protocolo e indices em additionalContext.
As regras ja chegam pelo ~/.copilot/copilot-instructions.md."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import codex_stop  # noqa: E402
import session_start  # noqa: E402
from sc_common import read_stdin_json, emit  # noqa: E402


def sessao(data):
    return data.get("sessionId") or data.get("session_id")


def main():
    try:
        data = read_stdin_json()
    except Exception:
        data = {}
    session_start.puxar_cofre()
    try:
        codex_stop.base(sessao(data), data.get("cwd"), "copilot")
    except Exception:
        pass
    texto = session_start.contexto({"cwd": data.get("cwd")})
    session_start.marcar_curadoria_vista(texto)
    emit({"additionalContext": texto} if texto else {})


if __name__ == "__main__":
    try:
        main()
    except Exception:
        from sc_common import registrar_erro
        registrar_erro('copilot_session_start.py')
        emit({})
