# -*- coding: utf-8 -*-
"""SessionStart do Codex: mesma injecao de indices do Claude, mais a linha de base.

O Stop do Codex nao le o transcript (o formato nao e interface estavel). Ele decide
se houve trabalho comparando o estado do git do projeto e do cofre com a linha de
base gravada aqui, no inicio da sessao.
"""
import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import codex_stop  # noqa: E402
from sc_common import read_stdin_text  # noqa: E402
import session_start  # noqa: E402


def main():
    raw = read_stdin_text()
    session_start.puxar_cofre()
    try:
        codex_stop.gravar_base(raw)
    except Exception:
        pass
    sys.stdin = io.StringIO(raw)
    session_start.main()


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception:
        from sc_common import registrar_erro
        registrar_erro('codex_session_start.py')
        sys.exit(0)
