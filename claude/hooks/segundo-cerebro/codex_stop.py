# -*- coding: utf-8 -*-
"""Stop do Codex (e a logica do Cursor e do Copilot): versiona o cofre e cobra o registro uma vez por trabalho novo.

Diferente do stop.py do Claude, nao le o transcript: o Codex avisa que o formato
dele nao e interface estavel. A decisao sai do git:
  - trabalho  = o estado do repositorio da sessao (HEAD + arquivos alterados) mudou
                desde a ultima referencia;
  - registro  = o cofre mudou desde a ultima referencia.
Trabalho novo sem registro: bloqueia uma vez e pede o registro. O mesmo estado de
trabalho nao e cobrado de novo. Sessao fora de repositorio git nao e cobrada.
"""
import hashlib
import io
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sc_common import load_config, read_stdin_json, emit, STATE_DIR, desligada  # noqa: E402
from stop import lembrete, commit_cofre, sincronizar_agents, disparar_envio  # noqa: E402


def git(pasta, *args):
    try:
        return subprocess.check_output(["git", "-C", pasta] + list(args),
                                       stderr=subprocess.DEVNULL, timeout=15).decode(
                                           "utf-8", "replace")
    except Exception:
        return None


def assinatura(pasta):
    """HEAD + lista e conteudo das alteracoes. None quando nao e repositorio git.

    O conteudo do diff entra porque editar de novo um arquivo ja alterado nao muda a
    linha do `status --porcelain`, e esse trabalho passaria despercebido.
    """
    if not pasta or not os.path.isdir(pasta):
        return None
    head = git(pasta, "rev-parse", "HEAD")
    if head is None:
        return None
    status = git(pasta, "status", "--porcelain") or ""
    diff = git(pasta, "diff", "HEAD", "--no-color", "--no-ext-diff") or ""
    return hashlib.sha1((head + status + diff).encode("utf-8")).hexdigest()


def assinatura_cofre(vault):
    """Estado das notas do cofre: caminho, tamanho e data de cada .md.

    Nao usa o git: um commit (inclusive o automatico do Claude) muda o HEAD sem nota
    nova, e o .obsidian muda so de abrir o app. Nenhum dos dois e registro.
    """
    if not vault or not os.path.isdir(vault):
        return None
    itens = []
    for raiz, pastas, arquivos in os.walk(vault):
        pastas[:] = [p for p in pastas if not p.startswith(".")]
        for a in arquivos:
            if a.lower().endswith(".md"):
                p = os.path.join(raiz, a)
                try:
                    st = os.stat(p)
                except OSError:
                    continue
                itens.append("%s|%d|%d" % (os.path.relpath(p, vault), st.st_size, st.st_mtime_ns))
    itens.sort()
    return hashlib.sha1("\n".join(itens).encode("utf-8")).hexdigest()


def descontar_sincronizacao(anterior, atual=None):
    """A assinatura que o cofre teria se as notas trazidas da outra estacao ja estivessem
    nele: nota que chega pelo merge nao e registro desta sessao."""
    try:
        from sincronizar import ler_estado
        trocas = ler_estado().get("trocas") or []
    except Exception:
        return anterior
    for _ in range(len(trocas)):
        if anterior == atual:
            break
        seguinte = next((d for a, d in trocas if a == anterior), None)
        if seguinte is None or seguinte == anterior:
            break
        anterior = seguinte
    return anterior


def dentro(caminho, pasta):
    a = os.path.normcase(os.path.abspath(caminho))
    b = os.path.normcase(os.path.abspath(pasta))
    return a == b or a.startswith(b + os.sep)


def estado_path(session_id, ferramenta="codex"):
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", session_id or "sem-sessao")[:120]
    return os.path.join(STATE_DIR, ferramenta + "-" + safe + ".json")


def ler_estado(session_id, ferramenta="codex"):
    try:
        with io.open(estado_path(session_id, ferramenta), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def gravar_estado(session_id, estado, ferramenta="codex"):
    try:
        if not os.path.isdir(STATE_DIR):
            os.makedirs(STATE_DIR)
        with io.open(estado_path(session_id, ferramenta), "w", encoding="utf-8") as f:
            f.write(json.dumps(estado))
    except Exception:
        pass


def base(sid, cwd, ferramenta="codex"):
    """Referencia inicial de trabalho e cofre, gravada no SessionStart da ferramenta."""
    if ler_estado(sid, ferramenta) is not None:
        return  # resume, compact ou fork: mantem a referencia da sessao
    cfg = load_config()
    gravar_estado(sid, {"trabalho": assinatura(cwd),
                        "cofre": assinatura_cofre(cfg.get("vault", ""))}, ferramenta)


def gravar_base(raw):
    """Chamado pelo SessionStart do Codex."""
    data = json.loads(raw) if raw.strip() else {}
    base(data.get("session_id"), data.get("cwd"))


def avaliar(sid, cwd, continuacao, ferramenta="codex"):
    """Versiona o cofre e devolve o texto da cobranca, ou None quando nao ha o que cobrar."""
    if desligada("segundo-cerebro"):
        return None
    try:
        cfg = load_config()
    except Exception:
        return None
    motivo = _avaliar(cfg, sid, cwd, continuacao, ferramenta)
    # So depois da decisao: o merge do envio muda as notas e, antes dela, contaria como
    # registro desta sessao.
    disparar_envio(cfg.get("vault", ""), cfg)
    return motivo


def _avaliar(cfg, sid, cwd, continuacao, ferramenta):
    vault = cfg.get("vault", "")
    cwd = cwd or ""
    sincronizar_agents(vault, cfg)
    commit_cofre(vault, cfg, sid)
    cofre = assinatura_cofre(vault)

    estado = ler_estado(sid, ferramenta)
    trabalho = assinatura(cwd)
    if estado is None:
        # sem linha de base (hook instalado no meio da sessao): comeca a contar daqui
        gravar_estado(sid, {"trabalho": trabalho, "cofre": cofre}, ferramenta)
        return None

    cofre_mudou = cofre != descontar_sincronizacao(estado.get("cofre"), cofre)
    trabalho_novo = (trabalho is not None and trabalho != estado.get("trabalho")
                     and not (vault and dentro(cwd, vault)))
    cobrar = (trabalho_novo and not cofre_mudou and not continuacao
              and cfg.get("registro_automatico", True))

    # a referencia avanca nos dois casos: registrado agora, ou cobrado uma vez
    if trabalho_novo:
        estado["trabalho"] = trabalho
    estado["cofre"] = cofre
    gravar_estado(sid, estado, ferramenta)
    return lembrete(cfg) if cobrar else None


def main():
    try:
        data = read_stdin_json()
    except Exception:
        data = {}
    motivo = avaliar(data.get("session_id"), data.get("cwd"), data.get("stop_hook_active"))
    emit({"decision": "block", "reason": motivo} if motivo else {})


if __name__ == "__main__":
    try:
        main()
    except Exception:
        from sc_common import registrar_erro
        registrar_erro('codex_stop.py')
        emit({})
