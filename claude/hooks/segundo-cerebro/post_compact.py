# -*- coding: utf-8 -*-
"""PostCompact — guarda em arquivo o resumo que a compactacao acabou de gerar.

O resumo some da tela e so existe dentro do contexto. Aqui ele vira
state/resumos/<data>-<sessao>.md, para ler, comparar ou guardar. Sem stdout: o
PostCompact nao injeta nada no contexto.
"""
import io
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sc_common import read_stdin_json, STATE_DIR, registrar_erro, desligada  # noqa: E402

PASTA = os.path.join(STATE_DIR, "resumos")


def gravar_resumo(data):
    """Caminho do arquivo gravado, ou None quando a entrada nao traz o resumo."""
    resumo = data.get("compact_summary")
    if not isinstance(resumo, str) or not resumo.strip():
        return None
    sid = re.sub(r"[^A-Za-z0-9._-]", "_", data.get("session_id") or "sem-sessao")[:120]
    agora = time.strftime("%Y%m%d-%H%M%S")
    if not os.path.isdir(PASTA):
        os.makedirs(PASTA)
    caminho = os.path.join(PASTA, "%s-%s.md" % (agora, sid))
    with io.open(caminho, "w", encoding="utf-8") as f:
        f.write(u"# Resumo da compactacao\n\n- sessao: %s\n- gatilho: %s\n- pasta: %s\n- gerado: %s\n\n%s\n"
                % (data.get("session_id") or u"?", data.get("trigger") or u"?",
                   data.get("cwd") or u"?", time.strftime("%Y-%m-%d %H:%M:%S"), resumo.strip()))
    return caminho


def main():
    try:
        data = read_stdin_json()
    except Exception:
        data = {}
    if "cursor_version" in data or desligada("compactacao"):
        sys.exit(0)
    if gravar_resumo(data) is None:
        registrar_erro("post_compact.py", u"entrada sem compact_summary (chaves: %s)"
                       % (u", ".join(sorted(data)) or u"nenhuma"))
    sys.exit(0)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        registrar_erro("post_compact.py")
        sys.exit(0)
