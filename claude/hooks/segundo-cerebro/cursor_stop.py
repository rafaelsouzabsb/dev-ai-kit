# -*- coding: utf-8 -*-
"""stop do Cursor: a mesma decisao pelo git do Codex; a cobranca vai em followup_message,
que o Cursor envia como a proxima mensagem do usuario."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import codex_stop  # noqa: E402
from cursor_session_start import pasta_do_cursor, sessao_do_cursor  # noqa: E402
from sc_common import read_stdin_json, emit  # noqa: E402


def main():
    try:
        data = read_stdin_json()
    except Exception:
        data = {}
    if data.get("status") not in (None, "completed"):
        emit({})  # turno abortado ou com erro: nao e entrega
        return
    motivo = codex_stop.avaliar(sessao_do_cursor(data), pasta_do_cursor(data),
                                bool(data.get("loop_count")), "cursor")
    emit({"followup_message": motivo} if motivo else {})


if __name__ == "__main__":
    try:
        main()
    except Exception:
        from sc_common import registrar_erro
        registrar_erro('cursor_stop.py')
        emit({})
