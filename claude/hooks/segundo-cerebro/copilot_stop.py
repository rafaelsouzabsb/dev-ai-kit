# -*- coding: utf-8 -*-
"""agentStop do Copilot: a mesma decisao pelo git do Codex, com decision: block."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import codex_stop  # noqa: E402
from copilot_session_start import sessao  # noqa: E402
from sc_common import read_stdin_json, emit  # noqa: E402


def main():
    try:
        data = read_stdin_json()
    except Exception:
        data = {}
    motivo = codex_stop.avaliar(sessao(data), data.get("cwd"), data.get("stop_hook_active"),
                                "copilot")
    emit({"decision": "block", "reason": motivo} if motivo else {})


if __name__ == "__main__":
    try:
        main()
    except Exception:
        from sc_common import registrar_erro
        registrar_erro('copilot_stop.py')
        emit({})
