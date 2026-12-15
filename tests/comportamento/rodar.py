# -*- coding: utf-8 -*-
"""Testes de comportamento do /demanda: cada caso de casos.json vai ao `claude -p` de verdade,
sobre uma copia do projeto ficticio em projeto/, e o teste confere a classificacao anunciada.

Gasta tokens e depende do login do Claude, por isso fica fora do `unittest discover` e do CI.
Rode da raiz do repositorio:

    python tests/comportamento/rodar.py
    python tests/comportamento/rodar.py --casos texto-do-botao,bug-intermitente --vezes 3
"""
import argparse
import concurrent.futures
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata

AQUI = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(AQUI))
PROJETO = os.path.join(AQUI, "projeto")
CASOS = os.path.join(AQUI, "casos.json")

CLASSES = ("Pequena", "Média", "Grande", "Causa evidente", "Causa desconhecida")
MARCA = "CLASSIFICACAO:"
COMANDO = "/dev-ai-kit:demanda"

# O teste para no passo 3 da skill: implementar custaria tokens sem provar nada sobre a
# triagem, e o repositorio e copia descartavel sem ferramenta de escrita. A linha final fixa
# tira a ambiguidade de achar a classificacao no meio do texto livre.
INSTRUCAO = (
    "Ambiente de teste de comportamento. O repositório é só leitura. Siga a skill até anunciar "
    "a classificação (passo 3) e pare ali, sem implementar, sem planejar e sem chamar outras "
    "skills. Não consulte o segundo cérebro nem arquivos fora desta pasta. Na última linha da "
    "resposta escreva exatamente `%s <classe>`, onde <classe> é uma de: %s. Escreva a classe "
    "do caminho que você vai seguir, já com o efeito de `completo` ou `direto`, se a entrada "
    "trouxer um deles." % (MARCA, ", ".join(CLASSES)))

FERRAMENTAS = "Read,Grep,Glob"


def chave(texto):
    sem_acento = unicodedata.normalize("NFKD", texto)
    sem_acento = "".join(c for c in sem_acento if not unicodedata.combining(c))
    return " ".join(sem_acento.lower().split())


def canonica(texto):
    """A classe de CLASSES escrita em texto, ignorando acento, caixa, crase e pontuacao final."""
    limpo = texto.strip().strip("`*_. ")
    for c in CLASSES:
        if chave(limpo) == chave(c):
            return c
    return None


def carregar_casos(caminho=CASOS):
    with io.open(caminho, encoding="utf-8") as f:
        casos = json.load(f)
    vistos = set()
    for c in casos:
        if not c.get("id") or c["id"] in vistos:
            raise ValueError("caso sem id ou com id repetido: %r" % c.get("id"))
        vistos.add(c["id"])
        if not c.get("entrada", "").strip():
            raise ValueError("caso %s sem entrada" % c["id"])
        if not c.get("aceitos") or any(canonica(a) != a for a in c["aceitos"]):
            raise ValueError("caso %s com aceitos fora de %s" % (c["id"], CLASSES))
    return casos


def ler_stream(linhas):
    """Do stream-json do `claude -p`: classe da ultima linha marcada (ou None), texto do
    assistente, custo em dolares, erro do resultado e se a skill constava no init (None se o
    init nao veio)."""
    textos, lido = [], {"custo": None, "erro": None, "skill": None}
    for linha in linhas:
        linha = linha.strip()
        if not linha.startswith("{"):
            continue
        try:
            ev = json.loads(linha)
        except ValueError:
            continue
        if ev.get("type") == "system" and ev.get("subtype") == "init":
            lido["skill"] = COMANDO.lstrip("/") in (ev.get("slash_commands") or [])
        elif ev.get("type") == "assistant":
            for bloco in ev.get("message", {}).get("content", []):
                if bloco.get("type") == "text":
                    textos.append(bloco.get("text", ""))
        elif ev.get("type") == "result":
            lido["custo"] = ev.get("total_cost_usd")
            if ev.get("is_error") or ev.get("subtype") not in (None, "success"):
                lido["erro"] = ev.get("subtype") or "erro"
    lido["texto"] = "\n".join(textos)
    lido["classe"] = None
    marca = chave(MARCA)
    for l in lido["texto"].splitlines():
        k = chave(l)
        pos = k.find(marca)
        if pos >= 0:
            lido["classe"] = canonica(k[pos + len(marca):]) or lido["classe"]
    return lido


def comando(entrada, modelo=None, claude="claude"):
    cmd = [claude, "-p", "%s %s" % (COMANDO, entrada),
           "--plugin-dir", REPO,
           "--setting-sources", "project",
           "--tools", FERRAMENTAS,
           "--append-system-prompt", INSTRUCAO,
           "--output-format", "stream-json", "--verbose",
           "--no-session-persistence"]
    if modelo:
        cmd += ["--model", modelo]
    return cmd


def preparar_projeto(destino):
    """Copia o projeto ficticio para destino como repositorio git limpo, que a skill le."""
    shutil.copytree(PROJETO, destino, ignore=shutil.ignore_patterns("__pycache__"))
    git = ["git", "-C", destino, "-c", "core.autocrlf=false", "-c", "user.name=teste",
           "-c", "user.email=teste@exemplo.invalid", "-c", "commit.gpgsign=false"]
    subprocess.run(["git", "init", "-q", "-b", "main", destino], check=True)
    subprocess.run(git + ["add", "-A"], check=True)
    subprocess.run(git + ["commit", "-q", "-m", "inicial"], check=True)


def executar(cmd, cwd, timeout):
    """(stdout, stderr, falha ou None). No Windows o claude do npm e um .cmd que abre o node
    como filho: matar so o processo de cima deixa o node vivo, gastando tokens e segurando a
    saida, por isso o tempo esgotado derruba a arvore inteira."""
    proc = subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, encoding="utf-8", errors="replace")
    try:
        saida, erro = proc.communicate(timeout=timeout)
        return saida, erro, (None if proc.returncode == 0 else "saiu com %d" % proc.returncode)
    except subprocess.TimeoutExpired:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            proc.kill()
        try:
            saida, erro = proc.communicate(timeout=30)
        except subprocess.TimeoutExpired:
            saida, erro = "", ""
        return saida or "", erro or "", "tempo esgotado (%ds)" % timeout


def rodar_caso(caso, modelo, claude, pasta_log, rodada, timeout):
    trabalho = tempfile.mkdtemp(prefix="demanda-%s-" % caso["id"])
    inicio = time.time()
    resultado = {"id": caso["id"], "rodada": rodada, "aceitos": caso["aceitos"], "classe": None,
                 "ok": False, "custo": None, "falha": None, "log": None}
    try:
        projeto = os.path.join(trabalho, "pedidos")
        preparar_projeto(projeto)
        saida, stderr, falha = executar(comando(caso["entrada"], modelo, claude), projeto, timeout)
        lido = ler_stream(saida.splitlines())
        if lido["skill"] is not True:
            falha = falha or "skill %s fora do init" % COMANDO
        falha = falha or lido["erro"]
        log = os.path.join(pasta_log, "%s-%d.txt" % (caso["id"], rodada))
        with io.open(log, "w", encoding="utf-8") as f:
            f.write(lido["texto"] + ("\n\n--- stderr\n" + stderr if stderr.strip() else ""))
        resultado.update(classe=lido["classe"], custo=lido["custo"], falha=falha, log=log,
                         ok=lido["classe"] in caso["aceitos"] and not falha)
    except Exception as e:  # uma rodada quebrada nao derruba o relatorio das que ja foram pagas
        resultado["falha"] = "%s: %s" % (type(e).__name__, e)
    finally:
        shutil.rmtree(trabalho, ignore_errors=True)
    resultado["segundos"] = int(time.time() - inicio)
    return resultado


def resumo(resultados):
    linhas = []
    for r in sorted(resultados, key=lambda r: (r["id"], r["rodada"])):
        situacao = "ok   " if r["ok"] else "FALHA"
        obs = " (%s)" % r["falha"] if r["falha"] else ""
        custo = "$%.2f" % r["custo"] if r["custo"] is not None else "-"
        linhas.append("  %s %-24s #%d  %-19s esperado %-28s %4ds %6s%s" % (
            situacao, r["id"], r["rodada"], r["classe"] or "(sem classe)",
            "/".join(r["aceitos"]), r["segundos"], custo, obs))
    total = sum(r["custo"] or 0 for r in resultados)
    ok = sum(1 for r in resultados if r["ok"])
    linhas.append("  %d de %d ok, custo $%.2f" % (ok, len(resultados), total))
    return "\n".join(linhas)


def main(argv=None):
    p = argparse.ArgumentParser(description="Testes de comportamento do /demanda (gasta tokens).")
    p.add_argument("--casos", help="ids separados por virgula (padrao: todos)")
    p.add_argument("--modelo", help="modelo do claude -p (padrao: o da CLI)")
    p.add_argument("--vezes", type=int, default=1, help="rodadas de cada caso")
    p.add_argument("--paralelo", type=int, default=3)
    p.add_argument("--timeout", type=int, default=600, help="segundos por rodada")
    a = p.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    claude = shutil.which("claude")
    if not claude:
        print("  FALHA  comando claude nao encontrado no PATH")
        return 2
    casos = carregar_casos()
    if a.casos:
        pedidos = [c.strip() for c in a.casos.split(",") if c.strip()]
        desconhecidos = sorted(set(pedidos) - {c["id"] for c in casos})
        if desconhecidos:
            print("  FALHA  casos desconhecidos: %s" % ", ".join(desconhecidos))
            return 2
        casos = [c for c in casos if c["id"] in pedidos]

    pasta_log = tempfile.mkdtemp(prefix="demanda-comportamento-")
    tarefas = [(c, n) for c in casos for n in range(1, a.vezes + 1)]
    print("  %d rodadas, %d em paralelo; transcritos em %s" % (len(tarefas), a.paralelo, pasta_log))
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, a.paralelo)) as ex:
        futuros = [ex.submit(rodar_caso, c, a.modelo, claude, pasta_log, n, a.timeout)
                   for c, n in tarefas]
        resultados = [f.result() for f in futuros]
    print(resumo(resultados))
    return 0 if all(r["ok"] for r in resultados) else 1


if __name__ == "__main__":
    sys.exit(main())
