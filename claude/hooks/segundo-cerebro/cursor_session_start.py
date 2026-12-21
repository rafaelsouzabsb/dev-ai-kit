# -*- coding: utf-8 -*-
"""sessionStart do Cursor: regras globais, protocolo e indices.

O Cursor nao tem arquivo de regras globais (so aceita pela tela), entao as regras do
_SISTEMA/AGENTS-CODEX.md do cofre entram aqui, junto com o que o Claude recebe.

O Cursor roda o hook mas nao entrega o additional_context ao agente (testado em
2026-11-15, nem o do Superpowers chega). Por isso o texto tambem vai para
state/cursor-contexto.md, que a skill segundo-cerebro manda ler. Com --pasta, gera o
contexto de outra pasta sem stdin e o imprime.
"""
import io
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import codex_stop  # noqa: E402
import session_start  # noqa: E402
from sc_common import load_config, read_stdin_json, emit, STATE_DIR  # noqa: E402

ARQUIVO_CONTEXTO = os.path.join(STATE_DIR, "cursor-contexto.md")


def pasta_do_cursor(data):
    """A entrada do Cursor nao tem cwd: a pasta vem de workspace_roots."""
    raizes = data.get("workspace_roots") or []
    if not raizes:
        return ""
    p = re.sub(r"^file://", "", raizes[0])
    if re.match(r"^/[A-Za-z]:", p):  # /c:/Users/... no Windows
        p = p[1:]
    return p


def sessao_do_cursor(data):
    return data.get("conversation_id") or data.get("session_id")


def regras():
    try:
        cofre = load_config().get("vault", "")
        with io.open(os.path.join(cofre, "_SISTEMA", "AGENTS-CODEX.md"), encoding="utf-8") as f:
            texto = f.read()
    except Exception:
        return u""
    return re.sub(r"<!--.*?-->\n?", u"", texto, flags=re.S).strip() + u"\n\n"


def texto_da_pasta(cwd):
    texto = session_start.contexto({"cwd": cwd}) or u""
    session_start.marcar_curadoria_vista(texto)
    return regras() + texto


def gravar_contexto(cwd, texto):
    cabecalho = (u"Pasta desta sessao: %s\nGerado em: %s\n\n"
                 % (cwd or u"?", time.strftime("%Y-%m-%d %H:%M:%S")))
    if not os.path.isdir(STATE_DIR):
        os.makedirs(STATE_DIR)
    with io.open(ARQUIVO_CONTEXTO, "w", encoding="utf-8") as f:
        f.write(cabecalho + texto)
    return cabecalho + texto


def main():
    if "--pasta" in sys.argv[1:]:
        cwd = sys.argv[sys.argv.index("--pasta") + 1]
        saida = gravar_contexto(cwd, texto_da_pasta(cwd))
        sys.stdout.buffer.write(saida.encode("utf-8"))
        return
    try:
        data = read_stdin_json()
    except Exception:
        data = {}
    cwd = pasta_do_cursor(data)
    session_start.puxar_cofre()
    try:
        codex_stop.base(sessao_do_cursor(data), cwd, "cursor")
    except Exception:
        pass
    texto = texto_da_pasta(cwd)
    if texto.strip():
        try:
            gravar_contexto(cwd, texto)
        except Exception:
            pass
    emit({"additional_context": texto} if texto.strip() else {})


if __name__ == "__main__":
    try:
        main()
    except Exception:
        from sc_common import registrar_erro
        registrar_erro('cursor_session_start.py')
        emit({})
