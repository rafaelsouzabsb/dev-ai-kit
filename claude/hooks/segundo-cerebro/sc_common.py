# -*- coding: utf-8 -*-
"""Utilidades compartilhadas pelos hooks do SEGUNDO CÉREBRO."""
import io
import json
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE, "config.json")
STATE_DIR = os.path.join(BASE, "state")
# ~/.claude/dev-ai-setup-pecas.json, gravado por instalar.py --ligar/--desligar. Fica fora
# do config.json porque vale tambem para pecas que nao dependem do cofre.
PECAS_PATH = os.path.join(os.path.dirname(os.path.dirname(BASE)), "dev-ai-setup-pecas.json")


def load_config():
    with io.open(CONFIG_PATH, encoding="utf-8") as f:
        return json.load(f)


def desligada(peca):
    try:
        with io.open(PECAS_PATH, encoding="utf-8") as f:
            return peca in (json.load(f).get("desligadas") or [])
    except Exception:
        return False


def read_stdin_text():
    """Lê o stdin como UTF-8.

    No Windows, o stdin em pipe usa a codificação local (cp1252), e caminho com acento
    chega corrompido: "Área" vira "Ã\x81rea" e o cliente deixa de ser reconhecido.
    O utf-8-sig tira o BOM que o pipe do PowerShell 5.1 poe na frente: com ele, o
    json.loads falha e a entrada vira vazia.
    """
    buf = getattr(sys.stdin, "buffer", None)
    if buf is None:
        return sys.stdin.read()
    return buf.read().decode("utf-8-sig", "replace")


def read_stdin_json():
    raw = read_stdin_text()
    if not raw.strip():
        return {}
    return json.loads(raw)


def emit(payload):
    """Escreve JSON puro ASCII em stdout (evita problemas de encoding no Windows)."""
    sys.stdout.write(json.dumps(payload, ensure_ascii=True))
    sys.stdout.flush()


def nothing():
    sys.exit(0)


def registrar_erro(script, detalhe=None):
    """Anota a excecao (ou o `detalhe`, quando nao ha excecao) em state/erro.log. O hook
    continua saindo com 0 (falha de hook nao pode travar a sessao), mas a falha deixa de
    ser invisivel: --status do instalador mostra."""
    try:
        import time
        import traceback
        if not os.path.isdir(STATE_DIR):
            os.makedirs(STATE_DIR)
        log = os.path.join(STATE_DIR, "erro.log")
        if os.path.isfile(log) and os.path.getsize(log) > 200000:
            os.remove(log)
        with io.open(log, "a", encoding="utf-8") as f:
            f.write(u"=== %s %s\n%s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), script,
                                          detalhe or traceback.format_exc()))
    except Exception:
        pass
