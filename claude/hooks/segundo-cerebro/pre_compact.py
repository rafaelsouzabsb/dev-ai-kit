# -*- coding: utf-8 -*-
"""PreCompact — guarda, antes do resumo, o que a compactacao costuma perder.

Le o transcript sem modelo e sem rede e grava em state/compact-<sessao>.json:
  - os pedidos do usuario, palavra por palavra (o primeiro e os ultimos);
  - os arquivos criados ou editados (Write, Edit, MultiEdit, NotebookEdit);
  - os ultimos erros de comando (Bash, PowerShell), com o texto literal.
O session_start.py reinjeta esse estado quando a sessao volta com `source: compact`.

O formato do transcript nao e interface estavel. Se nada for reconhecido, o estado sai
com `situacao` diferente de "ok" (e o session_start nao injeta nada) e o erro.log ganha
uma linha, que o --status do instalador mostra.
"""
import io
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sc_common import read_stdin_json, STATE_DIR, registrar_erro, desligada  # noqa: E402

FERRAMENTAS_ARQUIVO = {"Write": u"criado", "Edit": u"editado", "MultiEdit": u"editado",
                       "NotebookEdit": u"editado"}
FERRAMENTAS_COMANDO = {"Bash", "PowerShell"}

MAX_ARQUIVOS = 40
MAX_ERROS = 5
MAX_CHARS_ERRO = 800
MAX_PEDIDOS = 12
MAX_CHARS_PEDIDO = 1500

LEMBRETE_SISTEMA = re.compile(r"<system-reminder>.*?</system-reminder>", re.S)
COMANDO = re.compile(r"<command-name>(.*?)</command-name>", re.S)
ARGUMENTOS = re.compile(r"<command-args>(.*?)</command-args>", re.S)


def estado_path(session_id):
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", session_id or "sem-sessao")[:120]
    return os.path.join(STATE_DIR, "compact-" + safe + ".json")


def ler_estado(session_id):
    try:
        with io.open(estado_path(session_id), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def gravar_estado(session_id, estado):
    if not os.path.isdir(STATE_DIR):
        os.makedirs(STATE_DIR)
    with io.open(estado_path(session_id), "w", encoding="utf-8") as f:
        f.write(json.dumps(estado, ensure_ascii=False))


def _corta(texto, limite):
    """Erro costuma ter a causa no fim (traceback) e o contexto no comeco: guarda os dois."""
    if len(texto) <= limite:
        return texto
    metade = max(1, (limite - len(u"\n[...]\n")) // 2)
    return texto[:metade].rstrip() + u"\n[...]\n" + texto[-metade:].lstrip()


def _texto_do_resultado(conteudo):
    if isinstance(conteudo, str):
        return conteudo
    if isinstance(conteudo, list):
        return u"\n".join(b.get("text", u"") for b in conteudo
                          if isinstance(b, dict) and b.get("type") == "text")
    return u""


def _pedido(conteudo):
    """Texto digitado pelo usuario, ou None quando a entrada e de outra origem."""
    if isinstance(conteudo, list):
        if any(isinstance(b, dict) and b.get("type") == "tool_result" for b in conteudo):
            return None
        conteudo = u"\n".join(b.get("text", u"") for b in conteudo
                              if isinstance(b, dict) and b.get("type") == "text")
    if not isinstance(conteudo, str):
        return None
    texto = LEMBRETE_SISTEMA.sub(u"", conteudo).strip()
    comando = COMANDO.search(texto)
    if comando:
        args = ARGUMENTOS.search(texto)
        texto = (comando.group(1).strip() + u" " + (args.group(1).strip() if args else u"")).strip()
    elif texto.startswith(u"<") or texto.startswith(u"[Request interrupted"):
        # saida de comando local, notificacao de tarefa e afins: o harness escreveu, nao o usuario
        return None
    return texto or None


def extrair(transcript_path):
    """Le o JSONL e devolve o estado. Nunca levanta: problema vira `situacao`."""
    estado = {"situacao": u"ok", "transcript": transcript_path or u"",
              "pedidos": [], "total_pedidos": 0, "arquivos": [], "erros": [],
              "linhas": 0, "linhas_invalidas": 0, "entradas_reconhecidas": 0}
    if not transcript_path or not os.path.isfile(transcript_path):
        estado["situacao"] = u"sem-transcript"
        return estado

    pedidos = []
    chamadas = {}
    arquivos = []
    erros = []
    try:
        with io.open(transcript_path, encoding="utf-8", errors="replace") as f:
            for linha in f:
                linha = linha.strip()
                if not linha:
                    continue
                estado["linhas"] += 1
                try:
                    entrada = json.loads(linha)
                except Exception:
                    estado["linhas_invalidas"] += 1
                    continue
                if not isinstance(entrada, dict) or entrada.get("type") not in ("user", "assistant"):
                    continue
                msg = entrada.get("message")
                if not isinstance(msg, dict) or "content" not in msg:
                    continue
                estado["entradas_reconhecidas"] += 1
                if entrada.get("isSidechain"):
                    continue
                conteudo = msg.get("content")

                if entrada["type"] == "assistant":
                    for bloco in conteudo if isinstance(conteudo, list) else []:
                        if isinstance(bloco, dict) and bloco.get("type") == "tool_use":
                            entrada_ferr = bloco.get("input")
                            chamadas[bloco.get("id")] = (bloco.get("name"),
                                                         entrada_ferr if isinstance(entrada_ferr, dict) else {})
                    continue

                if entrada.get("isMeta") or entrada.get("isCompactSummary"):
                    continue
                if isinstance(conteudo, list):
                    for bloco in conteudo:
                        if not (isinstance(bloco, dict) and bloco.get("type") == "tool_result"):
                            continue
                        nome, entrada_ferr = chamadas.get(bloco.get("tool_use_id"), (None, {}))
                        falhou = bool(bloco.get("is_error"))
                        if nome in FERRAMENTAS_ARQUIVO and not falhou:
                            caminho = entrada_ferr.get("file_path") or entrada_ferr.get("notebook_path")
                            if isinstance(caminho, str) and caminho:
                                arquivos.append((caminho, FERRAMENTAS_ARQUIVO[nome]))
                        elif nome in FERRAMENTAS_COMANDO and falhou:
                            erros.append({"ferramenta": nome,
                                          "comando": _corta(str(entrada_ferr.get("command", u"")), 400),
                                          "erro": _corta(_texto_do_resultado(bloco.get("content")),
                                                         MAX_CHARS_ERRO)})
                texto = _pedido(conteudo)
                if texto:
                    pedidos.append(_corta(texto, MAX_CHARS_PEDIDO))
    except Exception as e:
        estado["situacao"] = u"erro-de-leitura: %s" % e.__class__.__name__
        return estado

    if estado["entradas_reconhecidas"] == 0:
        estado["situacao"] = u"formato-desconhecido" if estado["linhas"] else u"transcript-vazio"
        return estado

    # o mesmo arquivo editado varias vezes aparece uma so, na posicao da ultima acao
    vistos = {}
    for caminho, acao in arquivos:
        anterior = vistos.pop(caminho, None)
        vistos[caminho] = u"criado" if u"criado" in (acao, anterior) else acao
    estado["arquivos"] = [{"caminho": c, "acao": a} for c, a in list(vistos.items())[-MAX_ARQUIVOS:]]
    estado["erros"] = erros[-MAX_ERROS:]
    estado["total_pedidos"] = len(pedidos)
    # o primeiro pedido costuma ser o enunciado da tarefa, e e o primeiro que o resumo perde
    if len(pedidos) > MAX_PEDIDOS:
        pedidos = pedidos[:1] + pedidos[-(MAX_PEDIDOS - 1):]
    estado["pedidos"] = pedidos
    return estado


def main():
    try:
        data = read_stdin_json()
    except Exception:
        data = {}
    if "cursor_version" in data or desligada("compactacao"):
        sys.exit(0)
    estado = extrair(data.get("transcript_path"))
    estado["session_id"] = data.get("session_id") or u""
    estado["trigger"] = data.get("trigger") or u""
    estado["gerado_em"] = time.strftime("%Y-%m-%d %H:%M:%S")
    gravar_estado(data.get("session_id"), estado)
    if estado["situacao"] != u"ok":
        registrar_erro("pre_compact.py", u"nada extraido (%s) de %s" % (
            estado["situacao"], estado["transcript"] or u"(sem transcript_path)"))
    # Sem stdout: no PreCompact ele vira instrucao para o resumo, e o estado ja volta
    # inteiro pelo SessionStart.
    sys.exit(0)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        registrar_erro("pre_compact.py")
        sys.exit(0)
