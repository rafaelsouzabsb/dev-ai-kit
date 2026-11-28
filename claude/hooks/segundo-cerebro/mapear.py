# -*- coding: utf-8 -*-
"""Liga uma pasta a um cliente no config.json do segundo cerebro, ou a marca como sem
cliente, para o SessionStart parar de perguntar.

  python mapear.py --cliente cliente-a --pasta D:/Dev/ClienteA
  python mapear.py --cliente cliente-b --pasta D:/Dev/ClienteB --niveis 2
  python mapear.py --sem-cliente --pasta D:/Temp
  python mapear.py --cliente cliente-a --email voce@cliente-a.com.br
  python mapear.py --cliente cliente-a --email -        (nunca checar o e-mail)

--niveis 2: os projetos ficam dentro de uma pasta por cliente final
(contratante/cliente-final/projeto). Sem ele, o projeto e a pasta logo abaixo.

O agente roda isto quando o SessionStart pergunta de quem e uma pasta fora do mapa; o
instalar.py --cliente usa a mesma funcao. Vale a partir da proxima sessao.
"""
import io
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sc_common import CONFIG_PATH  # noqa: E402

NOME_VALIDO = re.compile(r"^[a-z0-9-]+$")


def normalizar(pasta):
    return os.path.abspath(os.path.expanduser(pasta.strip().strip('"'))).replace("\\", "/").rstrip("/")


def _igual(a, b):
    return a.lower() == b.lower()


def mapear(pasta, cliente=None, config=CONFIG_PATH, niveis=None):
    """Grava o mapeamento e devolve a frase do que mudou. Erro vira ValueError."""
    pasta = normalizar(pasta)
    with io.open(config, encoding="utf-8") as f:
        cfg = json.load(f)
    clientes = cfg.setdefault("clientes", {})
    sem = cfg.setdefault("pastas_sem_cliente", [])
    if cliente is None:
        if any(_igual(p, pasta) for p in sem):
            return "%s ja estava marcada como sem cliente" % pasta
        sem.append(pasta)
        msg = "%s marcada como sem cliente" % pasta
    else:
        cliente = cliente.strip().lower()
        if not NOME_VALIDO.match(cliente):
            raise ValueError("nome de cliente invalido: use letras minusculas sem acento, "
                             "numeros e hifen")
        pastas = clientes.setdefault(cliente, [])
        ja_era = any(_igual(p, pasta) for p in pastas)
        if ja_era and niveis is None:
            return "%s ja era do cliente %s" % (pasta, cliente)
        if ja_era:
            msg = "%s continua no cliente %s" % (pasta, cliente)
        else:
            novo = len(pastas) == 0
            pastas.append(pasta)
            msg = "%s ligada ao cliente %s%s" % (pasta, cliente, " (cliente novo)" if novo else "")
        cfg["pastas_sem_cliente"] = [p for p in sem if not _igual(p, pasta)]
    if cliente is not None and niveis is not None:
        tabela = cfg.setdefault("niveis", {})
        if int(niveis) > 1:
            tabela[cliente] = int(niveis)
            msg += ", projetos dentro de uma pasta por cliente final"
        else:
            tabela.pop(cliente, None)
        if not tabela:
            cfg.pop("niveis", None)
    if not cfg.get("pastas_sem_cliente"):
        cfg.pop("pastas_sem_cliente", None)
    with io.open(config, "w", encoding="utf-8") as f:
        f.write(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n")
    return msg


def gravar_email(cliente, email, config=CONFIG_PATH):
    """E-mail de commit esperado da contratante; '-' desliga a checagem."""
    cliente = cliente.strip().lower()
    email = email.strip()
    if email != "-" and not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        raise ValueError("e-mail invalido: %s" % email)
    with io.open(config, encoding="utf-8") as f:
        cfg = json.load(f)
    if cliente not in (cfg.get("clientes") or {}):
        raise ValueError("cliente %s nao esta no mapa" % cliente)
    cfg.setdefault("emails", {})[cliente] = email
    with io.open(config, "w", encoding="utf-8") as f:
        f.write(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n")
    if email == "-":
        return "e-mail de commit de %s nao sera checado" % cliente
    return "e-mail de commit de %s: %s" % (cliente, email)


def main(argv):
    if "--email" in argv and "--cliente" in argv:
        try:
            cliente = argv[argv.index("--cliente") + 1]
            print(gravar_email(cliente, argv[argv.index("--email") + 1]) + ".")
        except (ValueError, IndexError) as e:
            print("erro: %s" % e)
            return 1
        return 0
    if "--pasta" not in argv or argv.index("--pasta") + 1 >= len(argv):
        print(__doc__)
        return 2
    pasta = argv[argv.index("--pasta") + 1]
    if "--sem-cliente" in argv:
        cliente = None
    elif "--cliente" in argv and argv.index("--cliente") + 1 < len(argv):
        cliente = argv[argv.index("--cliente") + 1]
    else:
        print(__doc__)
        return 2
    niveis = None
    if "--niveis" in argv and argv.index("--niveis") + 1 < len(argv):
        niveis = argv[argv.index("--niveis") + 1]
        if not niveis.isdigit():
            print("erro: --niveis aceita 1 ou 2")
            return 1
    try:
        print(mapear(pasta, cliente, niveis=niveis) + ". Vale a partir da proxima sessao.")
    except ValueError as e:
        print("erro: %s" % e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
