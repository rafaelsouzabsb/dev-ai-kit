# -*- coding: utf-8 -*-
"""--doctor: prova, item a item, que a maquina funciona. So leitura.

Cada funcao de grupo recebe o modulo do instalador (k) e a maquina (m) e devolve uma lista
de Item. Para um grupo novo, escreva a funcao e acrescente uma linha em GRUPOS: rodar() e
imprimir() nao mudam. Nenhum OK sai sem o comando real ter rodado (ou o arquivo ter sido
lido), e nada e gravado fora de pasta temporaria.
"""
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections import namedtuple

Item = namedtuple("Item", "grupo nome nivel detalhe correcao")

LIMITE = 15
NODE_MINIMO = 18
# antes dela, os apelidos opus e sonnet apontam para a geracao 5.5 ou anterior
CLAUDE_MINIMO = (2, 1, 354)
PYTHON_MINIMO = (3, 9)

Resultado = namedtuple("Resultado", "rc saida estouro erro")


def _windows():
    return os.name == "nt"


def _ok(grupo, nome, detalhe=None):
    return Item(grupo, nome, "OK", detalhe, None)


def _aviso(grupo, nome, detalhe, correcao):
    return Item(grupo, nome, "AVISO", detalhe, correcao)


def _falha(grupo, nome, detalhe, correcao):
    return Item(grupo, nome, "FALHA", detalhe, correcao)


def _exec(k, cmd, timeout=LIMITE):
    """Roda o comando de verdade. Nunca levanta: o motivo vai no Resultado."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout, env=k.AMBIENTE_SUB,
                           stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return Resultado(None, "", True, None)
    except Exception as e:
        return Resultado(None, "", False, str(e) or e.__class__.__name__)
    # algumas CLIs imprimem a versao no stderr
    texto = (r.stdout or "").strip() or (r.stderr or "").strip()
    return Resultado(r.returncode, texto, False, None)


def _calado(k, f, *args):
    """Roda f sem imprimir e sem deixar falha()/aviso() do instalador entrarem no quadro de
    pendencias. Devolve (resultado, texto impresso)."""
    antes = list(k.PENDENCIAS)
    saida = io.StringIO()
    try:
        with contextlib.redirect_stdout(saida):
            return f(*args), saida.getvalue()
    finally:
        k.PENDENCIAS[:] = antes


def _markitdown(k):
    """Versao do markitdown-mcp com o limite do doctor; stubs sem o parametro seguem valendo."""
    try:
        try:
            return k.markitdown_versao(timeout=LIMITE)
        except TypeError:
            return k.markitdown_versao()
    except Exception:
        return None


def _problema(r):
    if r.estouro:
        return "nao respondeu em %ds" % LIMITE
    if r.erro:
        return "nao rodou: %s" % r.erro
    return "saiu com codigo %s%s" % (r.rc, ": " + r.saida.splitlines()[0][:120] if r.saida else "")


def _topo_diferente(k, caminho):
    """Raiz do repositorio que contem o caminho, se nao for o proprio caminho; senao ''."""
    r = _exec(k, ["git", "-C", caminho, "rev-parse", "--show-toplevel"])
    if r.rc != 0 or not r.saida:
        return ""
    topo = r.saida.splitlines()[0]
    norma = lambda p: os.path.normcase(os.path.realpath(p))
    return "" if norma(topo) == norma(caminho) else topo


def _versao(k, grupo, nome, cmd, correcao, extra=None):
    """Item de presenca: roda `cmd --version`. Devolve (Item, primeira linha da saida)."""
    r = _exec(k, list(cmd) + ["--version"])
    if r.estouro or r.erro or r.rc != 0:
        return _falha(grupo, nome, _problema(r), correcao), None
    linha = (r.saida.splitlines() or ["?"])[0][:80]
    return _ok(grupo, nome, "%s, em %s" % (linha, extra or cmd[0])), linha


def _remover(k, ferramenta, servidor):
    """Como tirar o servidor da ferramenta para o --aplicar registrar de novo."""
    if ferramenta == "claude":
        return "rode: claude mcp remove %s --scope user" % servidor
    if ferramenta == "codex":
        return "apague a secao [mcp_servers.%s] de ~/.codex/config.toml" % servidor
    arquivo = {"cursor": "~/.cursor/mcp.json", "copilot": "~/.copilot/mcp-config.json"}[ferramenta]
    return "apague a entrada %s de %s" % (servidor, arquivo)


def _aplicar_cmd(k):
    return "%s instalar.py --aplicar" % k.PYTHON_CMD


# ------------------------------------------------------------------ MCP registrados

def _registrados(k, m):
    """{ferramenta: {nome: spec} | mensagem de erro (str)} do que cada ferramenta tem."""
    saida = {}
    for ferr, caminho in (("claude", k.CLAUDE_JSON),
                          ("cursor", os.path.join(k.CURSOR, "mcp.json")),
                          ("copilot", os.path.join(k.COPILOT, "mcp-config.json"))):
        if not k.tem(m, ferr):
            continue
        try:
            saida[ferr] = k.ler_json(caminho, {}).get("mcpServers", {})
        except ValueError as e:
            saida[ferr] = str(e)
    if k.tem(m, "codex"):
        cfg = os.path.join(k.CODEX, "config.toml")
        texto = ""
        try:
            texto = k.ler(cfg) if os.path.isfile(cfg) else ""
            nomes = k.codex_mcp_existentes(texto) if texto else set()
        except OSError as e:
            nomes = None
            saida["codex"] = str(e)
        if nomes is None:
            saida.setdefault("codex", "%s nao e TOML valido" % cfg)
        else:
            specs = _specs_do_toml(texto)
            saida["codex"] = {n: specs.get(n, {}) for n in nomes}
    return saida


def _specs_do_toml(texto):
    """Secoes [mcp_servers.*] do config.toml; sem tomllib (Python < 3.11), vazio."""
    try:
        import tomllib
        specs = tomllib.loads(texto.lstrip("﻿")).get("mcp_servers", {})
    except Exception:
        return {}
    return specs if isinstance(specs, dict) else {}


def _mesmo_caminho(a, b):
    return os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(b))


def _versao_do_playwright(spec):
    for a in spec.get("args", []):
        if isinstance(a, str) and a.startswith("@playwright/mcp@"):
            return a.split("@")[-1]
    return None


# ------------------------------------------------------------------ grupos

def _py_dos_comandos(k):
    """O PY="..." que o instalador grava nos hooks do settings.json (formato do cmd_python)."""
    try:
        dados = k.ler_json(k.SETTINGS, {})
    except ValueError:
        return None
    achados = []

    def varrer(no):
        if isinstance(no, str):
            achou = re.search(r'PY="([^"]+)"', no)
            if achou:
                achados.append(achou.group(1))
        elif isinstance(no, dict):
            for v in no.values():
                varrer(v)
        elif isinstance(no, list):
            for v in no:
                varrer(v)
    varrer(dados.get("hooks", {}))
    return achados[0] if achados else None


def _python_dos_hooks(k, m):
    """Confere o Python que os hooks realmente usam, nao o que roda o doctor."""
    if os.path.isfile(k.LANCADOR):
        nome = "python do lancador"
        achou = re.search(r'PY="?([^"\r\n]+)"', k.ler(k.LANCADOR))
        alvo, onde = (achou.group(1) if achou else None), "o lancador"
    elif _windows() and k.tem(m, "claude"):
        nome, alvo, onde = "python dos hooks", _py_dos_comandos(k), "o settings.json"
    else:
        return []
    corrigir = "rode " + _aplicar_cmd(k)
    if not alvo:
        return [_aviso("base", nome, "nao achei o Python gravado em %s" % onde, corrigir)]
    if not os.path.isfile(alvo):
        return [_aviso("base", nome, "%s nao existe; o hook cai no python do PATH" % alvo, corrigir)]
    item, linha = _versao(k, "base", nome, [alvo], corrigir)
    achou = re.search(r"(\d+)\.(\d+)", linha or "")
    if achou and (int(achou.group(1)), int(achou.group(2))) < PYTHON_MINIMO:
        item = _falha("base", nome, "%s (minimo %d.%d)" % ((linha,) + PYTHON_MINIMO),
                      "instale Python %d.%d ou mais novo e rode %s" % (PYTHON_MINIMO + (_aplicar_cmd(k),)))
    return [item]


def base(k, m):
    itens = []
    itens.extend(_python_dos_hooks(k, m))
    git = shutil.which("git")
    if not git:
        nivel = _falha if m.get("sc") else _aviso
        itens.append(nivel("base", "git", "nao achado no PATH", "instale o Git"))
    else:
        itens.append(_versao(k, "base", "git", [git], "reinstale o Git")[0])
    if _windows() and k.tem(m, "claude"):
        bash = _bash()
        do_path = shutil.which("bash")
        if bash:
            itens.append(_versao(k, "base", "bash", [bash], "reinstale o Git for Windows")[0])
        elif do_path:
            itens.append(_aviso("base", "bash", "%s e o bash do WSL, e o Git Bash nao foi achado"
                                % do_path, "instale o Git for Windows ou defina "
                                "CLAUDE_CODE_GIT_BASH_PATH"))
        else:
            itens.append(_falha("base", "bash", "Git Bash nao achado; os hooks do Claude rodam por ele",
                                "instale o Git for Windows"))
    servidores = _registrados(k, m)
    com_playwright = any(isinstance(s, dict) and "playwright" in s for s in servidores.values())
    if com_playwright:
        node = shutil.which("node")
        if not node:
            itens.append(_falha("base", "node", "nao achado; o Playwright MCP roda por npx",
                                "instale Node %d ou mais novo" % NODE_MINIMO))
        else:
            item, linha = _versao(k, "base", "node", [node], "reinstale o Node")
            achou = re.match(r"v?(\d+)", linha or "")
            if achou and int(achou.group(1)) < NODE_MINIMO:
                item = _falha("base", "node", "%s (minimo %d)" % (linha, NODE_MINIMO),
                              "instale Node %d ou mais novo (o Playwright MCP precisa)" % NODE_MINIMO)
            itens.append(item)
    return itens


def _config_do_cofre(k, m):
    if not os.path.isfile(k.CONFIG):
        if m.get("sc"):
            return _falha("instalacao", "config.json", "nao existe em " + k.CONFIG,
                          "rode " + _aplicar_cmd(k))
        return None
    try:
        k.ler_json(k.CONFIG)
    except ValueError as e:
        return _falha("instalacao", "config.json", "JSON invalido: %s" % e,
                      "corrija o arquivo ou rode " + _aplicar_cmd(k) + " --forcar")
    return _ok("instalacao", "config.json", "JSON valido")


def _comparar(k, m):
    original, sonda = k.markitdown_versao, _markitdown(k)
    k.markitdown_versao = lambda *a, **kw: sonda
    try:
        return _calado(k, k.comparar, m, False, True)[0]
    finally:
        k.markitdown_versao = original


def instalacao(k, m):
    itens = []
    selo, head = k.ler_estado().get("commit"), k.commit_repo()
    if not selo:
        itens.append(_aviso("instalacao", "selo do kit", "sem selo: o kit nao foi aplicado aqui",
                            "rode " + _aplicar_cmd(k)))
    elif selo != head:
        itens.append(_aviso("instalacao", "selo do kit", "selo %s, repositorio em %s" % (selo, head),
                            "rode " + _aplicar_cmd(k)))
    else:
        itens.append(_ok("instalacao", "selo do kit", selo))
    # o comparar chama markitdown_versao (60 s) por dentro; uma sonda de 15 s responde por ele
    try:
        (mudancas, settings_novo, conflitos, em_dia) = _comparar(k, m)
    except Exception as e:
        itens.append(_falha("instalacao", "arquivos", "nao deu para comparar: %s" % e,
                            "corrija o arquivo citado e rode de novo"))
    else:
        if conflitos:
            itens.append(_aviso("instalacao", "editado na maquina", ", ".join(conflitos),
                                "traga para o repo com --coletar, ou descarte com --aplicar --forcar"))
        pendentes = len(mudancas) + (1 if settings_novo else 0)
        if pendentes:
            itens.append(_aviso("instalacao", "arquivos fora de dia", "%d a atualizar" % pendentes,
                                "rode " + _aplicar_cmd(k)))
        elif not conflitos:
            itens.append(_ok("instalacao", "arquivos", "%d em dia" % len(em_dia)))
    config = _config_do_cofre(k, m)
    if config:
        itens.append(config)
    return itens


def _caminho_dos_claude():
    """Um `claude` por pasta do PATH (o .exe ou .cmd antes do shim sem extensao)."""
    vistos, achados = set(), []
    for pasta in os.environ.get("PATH", "").split(os.pathsep):
        if not pasta:
            continue
        # o nvm aponta a pasta do Node ativo por link: mesma instalacao, caminho diferente
        chave = os.path.normcase(os.path.realpath(pasta))
        if chave in vistos:
            continue
        vistos.add(chave)
        for nome in ("claude.exe", "claude.cmd", "claude"):
            cand = os.path.join(pasta, nome)
            if os.path.isfile(cand):
                real = os.path.normcase(os.path.realpath(cand))
                if real not in vistos:
                    vistos.add(real)
                    achados.append(cand)
                break
    return achados


def _login(k, nome, cmd, corrigir, ler_json=False):
    r = _exec(k, cmd)
    if r.estouro or r.erro:
        return _falha("clis", nome, _problema(r), corrigir)
    if r.rc != 0:
        return _aviso("clis", nome, "nao autenticado", corrigir)
    if ler_json:
        try:
            if json.loads(r.saida).get("loggedIn") is False:
                return _aviso("clis", nome, "nao autenticado", corrigir)
        except ValueError:
            pass
    return _ok("clis", nome, "autenticado")


def _claude_antigo(linha):
    """Item de aviso se a versao impressa pela CLI for menor que CLAUDE_MINIMO; senao None."""
    achou = re.search(r"(\d+)\.(\d+)\.(\d+)", linha or "")
    if not achou or tuple(map(int, achou.groups())) >= CLAUDE_MINIMO:
        return None
    return _aviso("clis", "claude antigo",
                  "%s; Opus 5.6 e Sonnet 5.6 pedem %s, e abaixo disso opus e sonnet apontam "
                  "para modelos anteriores" % (achou.group(0), ".".join(map(str, CLAUDE_MINIMO))),
                  "rode: claude update")


def clis(k, m):
    itens = []
    if k.tem(m, "claude"):
        exe = shutil.which("claude")
        if not exe:
            itens.append(_aviso("clis", "claude", "CLI fora do PATH", "instale o Claude Code"))
        else:
            item, linha = _versao(k, "clis", "claude", [exe], "reinstale o Claude Code")
            itens.append(item)
            antigo = _claude_antigo(linha)
            if antigo:
                itens.append(antigo)
            itens.append(_login(k, "claude login", [exe, "auth", "status"],
                                "rode: claude auth login", ler_json=True))
        copias = _caminho_dos_claude()
        if len(copias) > 1:
            partes = []
            for c in copias:
                r = _exec(k, [c, "--version"])
                partes.append("%s (%s)" % (c, (r.saida.splitlines() or ["?"])[0][:30]
                                           if r.rc == 0 else "nao rodou"))
            itens.append(_aviso("clis", "mais de um claude no PATH", "; ".join(partes),
                                "deixe uma instalacao so e tire as outras do PATH"))
    if k.tem(m, "codex"):
        exe = k.codex_exe()
        if not exe:
            itens.append(_aviso("clis", "codex", "CLI nao encontrada (so o app?)",
                                "instale a CLI do Codex ou confirme o CODEX_CLI_PATH no config.toml"))
        else:
            itens.append(_versao(k, "clis", "codex", [exe], "reinstale o Codex")[0])
            itens.append(_login(k, "codex login", [exe, "login", "status"], "rode: codex login"))
    # copilot: o --help so tem `login`, que abre o navegador; sem comando de status, sem item
    if k.tem(m, "copilot"):
        exe = k.copilot_exe()
        if not exe:
            itens.append(_aviso("clis", "copilot", "CLI nao encontrada (o atalho do VS Code nao serve)",
                                "instale a CLI do Copilot"))
        else:
            itens.append(_versao(k, "clis", "copilot", [exe], "reinstale a CLI do Copilot")[0])
    gh = shutil.which("gh")
    if not gh:
        itens.append(_aviso("clis", "gh", "nao achado no PATH", "instale a GitHub CLI (cli.github.com)"))
    else:
        itens.append(_versao(k, "clis", "gh", [gh], "reinstale a GitHub CLI")[0])
        itens.append(_login(k, "gh login", [gh, "auth", "status"], "rode: gh auth login"))
    return itens


# o Cursor so importa plugins do Claude todos juntos; desligada, o kit clona os proprios
DESLIGAR_IMPORTACAO = ("no Cursor, desligue Settings > Agents > Third-Party Imports (em portugues,"
                       " Importacoes > Plugins, habilidades e configuracoes de terceiros) e rode"
                       " o --aplicar, para usar os clones do kit")


def superpowers(k, m):
    itens = []
    alvo = k.SUPERPOWERS_REF.lstrip("v")
    corrigir = "rode " + _aplicar_cmd(k)

    def conferir(nome, versao, quando_falta="nao instalado"):
        if versao == alvo:
            return _ok("superpowers", nome, versao)
        return _falha("superpowers", nome, "%s, esperado %s" % (versao or quando_falta, alvo), corrigir)

    do_claude = k.superpowers_versao() if k.tem(m, "claude") else None
    if k.tem(m, "claude"):
        itens.append(conferir("claude", do_claude))
    if k.tem(m, "codex"):
        ref, ligado = k.superpowers_codex_estado()
        desligado_de_proposito = (m.get("desligadas") and "superpowers" in m["desligadas"])
        if ref == k.SUPERPOWERS_REF and (ligado or desligado_de_proposito):
            itens.append(_ok("superpowers", "codex", ref))
        else:
            itens.append(_falha("superpowers", "codex", "%s, esperado %s%s" % (
                ref or "sem versao fixa", k.SUPERPOWERS_REF, "" if ligado else " (plugin ausente)"),
                corrigir))
    if k.tem(m, "cursor"):
        if k.tem(m, "claude") and k.superpowers_cursor_importa():
            itens.append(_aviso("superpowers", "cursor", "importa o do Claude (%s)" % alvo,
                                DESLIGAR_IMPORTACAO))
        else:
            itens.append(conferir("cursor", k.versao_plugin(k.superpowers_cursor_pasta())))
    if k.tem(m, "copilot"):
        itens.append(conferir("copilot", k.versao_plugin(k.superpowers_copilot_pasta())))
    if itens:
        itens.append(_versao_nova_do_superpowers(k))
    return itens


def _versao_nova_do_superpowers(k):
    nova = k.superpowers_estavel_mais_nova(timeout=10)
    if nova is None:
        return _ok("superpowers", "versao nova",
                   "nao consultada: GitHub sem resposta ou sem versao estavel")
    if k._semver(nova) > (k._semver(k.SUPERPOWERS_REF) or ()):
        return _aviso("superpowers", "versao nova", "%s publicada, o kit fixa %s"
                      % (nova, k.SUPERPOWERS_REF),
                      "leia as notas da versao, troque SUPERPOWERS_REF no instalar.py, rode os"
                      " testes e o --aplicar")
    return _ok("superpowers", "versao nova", "nenhuma estavel acima de %s (a mais nova e %s)"
               % (k.SUPERPOWERS_REF, nova))


def plugin(k, m):
    """Plugin dev-ai-kit na origem pedida em cada ferramenta, e copia solta editada que ficou
    ao lado dele (duas /demanda)."""
    pk = k.plugin_kit
    o = m.get("plugin_origem")
    if not o:
        return [_ok("plugin", "dev-ai-kit", "sem remoto no GitHub: valem as copias soltas")]
    if k.desligada(m, pk.PECA):
        return [_ok("plugin", "dev-ai-kit", "desligado (--ligar=plugin religa)")]
    itens = []
    corrigir = "rode " + _aplicar_cmd(k) + (" --plugin-local" if o["tipo"] == "local" else "")
    for f in ("claude", "codex", "copilot"):
        if not k.tem(m, f) or (f == "codex" and not os.path.isdir(k.CODEX)):
            continue
        versao = pk.confirmado(k, f)
        # do clone local a versao nao muda entre testes: basta estar instalado
        if versao if o["tipo"] == "local" else pk.em_dia(o, k, f):
            itens.append(_ok("plugin", f, "%s (%s)" % (versao, pk.descrever(o))))
        else:
            itens.append(_falha("plugin", f, "%s, esperado %s" % (versao or "nao instalado",
                                                                  pk.descrever(o)), corrigir))
    if k.tem(m, "cursor"):
        if pk.importacao_cursor_divergente(k):
            itens.append(_aviso("plugin", "cursor importacao", "desligada na janela de agentes,"
                                " ligada no banco da janela do editor: la os plugins podem"
                                " aparecer em dobro", "desligue a mesma chave tambem nas"
                                " configuracoes de uma janela do editor do Cursor"))
        if pk.cursor_importa_do_claude(k, m):
            if pk.estado_cursor(k)[0]:
                itens.append(_aviso("plugin", "cursor", "importa o do Claude e ainda tem o clone"
                                    " nativo: skills e qa do dev-ai-kit em dobro", corrigir))
            else:
                itens.append(_aviso("plugin", "cursor", "importa o do Claude",
                                    DESLIGAR_IMPORTACAO))
        else:
            versao = pk.confirmado(k, "cursor")
            if versao if o["tipo"] == "local" else pk.em_dia(o, k, "cursor"):
                itens.append(_ok("plugin", "cursor", "%s nativo (%s)" % (versao, pk.descrever(o))))
            else:
                itens.append(_falha("plugin", "cursor", "%s, esperado %s" % (
                    versao or "nao instalado", pk.descrever(o)), corrigir))
    substituidos = k.substituidos_pelo_plugin(m)
    instalados = k.ler_estado().get("instalados", {})
    editadas, pendentes = [], []
    for r in sorted(instalados):
        destino = k.destino_do_rotulo(r, m) if r.startswith(substituidos) else None
        if destino and os.path.isfile(destino):
            mexida = k.assinatura(k.ler(destino)) != instalados[r]
            (editadas if mexida else pendentes).append(r)
    if editadas:
        itens.append(_aviso("plugin", "copia solta", "editada na maquina, convive com o plugin: %s"
                            % ", ".join(editadas),
                            "leve a mudanca para fontes/ e apague a copia solta"))
    if pendentes:
        itens.append(_aviso("plugin", "copia solta", "ainda nao tirada: %s" % ", ".join(pendentes),
                            "rode " + _aplicar_cmd(k)))
    return itens


def mcp(k, m, rede=False):
    itens = []
    corrigir = "rode " + _aplicar_cmd(k)
    md = _markitdown(k)
    if md is None:
        itens.append(_aviso("mcp", "markitdown versao", "nao instalado",
                            "precisa de Python 3.10 ou mais novo; rode " + _aplicar_cmd(k)))
    elif md != k.MARKITDOWN_MCP_VERSAO:
        itens.append(_aviso("mcp", "markitdown versao", "%s, esperado %s" % (md, k.MARKITDOWN_MCP_VERSAO),
                            "rode " + k.PYTHON_CMD + " instalar.py --aplicar e aceite o pip"))
    else:
        itens.append(_ok("mcp", "markitdown versao", md))
    for ferr, servidores in _registrados(k, m).items():
        if isinstance(servidores, str):
            itens.append(_falha("mcp", ferr, "ilegivel: %s" % servidores,
                                "corrija o arquivo e rode " + _aplicar_cmd(k)))
            continue
        if ferr != "codex":
            spec = servidores.get("playwright")
            nome = "%s/playwright" % ferr
            if spec is None:
                itens.append(_aviso("mcp", nome, "nao registrado", corrigir))
            else:
                versao = _versao_do_playwright(spec)
                if versao == k.PLAYWRIGHT_VERSAO:
                    itens.append(_ok("mcp", nome, "versao " + versao))
                else:
                    itens.append(_aviso("mcp", nome, "%s, esperado %s" % (
                        versao or "sem versao fixa", k.PLAYWRIGHT_VERSAO),
                        "%s e depois %s" % (_remover(k, ferr, "playwright"), _aplicar_cmd(k))))
        for servidor in ("context7",) + (("markitdown",) if md else ()):
            nome = "%s/%s" % (ferr, servidor)
            spec = servidores.get(servidor)
            comando = spec.get("command") if isinstance(spec, dict) else None
            if servidor not in servidores:
                # o --aplicar pergunta antes de registrar: ausente pode ser recusa do usuario
                itens.append(_aviso("mcp", nome, "nao registrado", corrigir))
            elif (servidor == "markitdown" and isinstance(comando, str)
                  and not _mesmo_caminho(comando, k.python_do_mcp_markitdown())):
                itens.append(_aviso("mcp", nome, "registrado com %s; o kit instala em %s" % (
                    comando, k.python_do_mcp_markitdown()),
                    "%s e depois %s" % (_remover(k, ferr, "markitdown"), _aplicar_cmd(k))))
            else:
                itens.append(_ok("mcp", nome, "registrado"))
    if rede:
        # excecao ao limite de 15 s: o testar_mcp (30/120 s) so roda com --rede, a pedido
        # o teste ja imprime ok/!! por servidor: cada linha vira um item
        _, texto = _calado(k, k.testar_mcp)
        for linha in texto.splitlines():
            if linha.startswith("  ok "):
                nome, _, detalhe = linha[6:].strip().partition(": ")
                itens.append(_ok("mcp", nome, detalhe or None))
            elif linha.startswith("  !!"):
                nome, _, detalhe = linha[4:].strip().partition(": ")
                itens.append(_falha("mcp", nome if detalhe else "teste de ponta a ponta",
                                    detalhe or nome, "veja a mensagem; %s --testar-mcp repete" % (
                                        k.PYTHON_CMD + " instalar.py")))
    return itens


# ------------------------------------------------------------------ hooks pelo comando gravado

LIMITE_HOOK = 10
LOCK_VELHO = 10 * 60
CABECALHO_PARTE = re.compile(r"^\[segundo-cerebro: parte \d+ de \d+\]\n")
PARTE = re.compile(r"\s+--parte\s+(\d+)\s*$")
SCRIPT = re.compile(r"([\w-]+\.py)\b")
GUARDA_CASOS = (("dotnet ef database update", True), ("git status", False))
# vazio, o PreCompact registra "nada extraido" como erro
TRANSCRIPT = ({"type": "user", "message": {"role": "user", "content": "pedido sintetico do doctor"}},
              {"type": "assistant", "message": {"role": "assistant",
                                                "content": [{"type": "text", "text": "ok"}]}})


def _do_kit(k, comando):
    texto = comando.replace("\\", "/")
    return "segundo-cerebro/" in texto or k.GUARDA_MARCA in texto


def _payload(ferramenta, evento, matcher, cwd, transcript):
    sid = "doctor-%s-%s" % (ferramenta, evento.lower())
    if ferramenta == "cursor":
        base_ = {"conversation_id": sid, "workspace_roots": [cwd], "cursor_version": "doctor",
                 "hook_event_name": evento}
        if evento == "stop":
            base_.update(status="completed", loop_count=0)
        elif evento == "beforeShellExecution":
            base_.update(command="git status", cwd=cwd)
        elif evento == "beforeReadFile":
            base_.update(file_path=os.path.join(cwd or ".", "README.md"), content="")
        return base_
    if ferramenta == "copilot":
        if evento == "preToolUse":
            return {"sessionId": sid, "cwd": cwd, "toolName": "bash",
                    "toolArgs": json.dumps({"command": "git status"})}
        return dict({"sessionId": sid, "cwd": cwd},
                    **({"stop_hook_active": False} if evento == "agentStop" else {"source": "new"}))
    dados = {"session_id": sid, "cwd": cwd, "hook_event_name": evento,
             "transcript_path": transcript}
    if evento == "SessionStart":
        dados["source"] = "compact" if matcher == "compact" else "startup"
    elif evento == "Stop":
        dados["stop_hook_active"] = False
    elif evento in ("PreCompact", "PostCompact"):
        dados["trigger"] = "manual"
        if evento == "PostCompact":
            dados["compact_summary"] = "resumo sintetico do doctor"
    elif evento == "PreToolUse":
        dados.update(tool_name="Bash", tool_input={"command": "git status"})
    return dados


def _arquivos_de_hooks(k, m):
    """(ferramenta, caminho, chave do comando) de cada arquivo de hooks das ferramentas detectadas."""
    win = _windows()
    for ferr, caminho, chave in (
            ("claude", k.SETTINGS, "command"),
            ("codex", k.CODEX_HOOKS, "commandWindows" if win else "command"),
            ("cursor", os.path.join(k.CURSOR, "hooks.json"), "command"),
            ("copilot", os.path.join(k.COPILOT, "hooks", "segundo-cerebro.json"),
             "powershell" if win else "bash"),
            ("copilot", os.path.join(k.COPILOT, "hooks", "guarda.json"),
             "powershell" if win else "bash")):
        if k.tem(m, ferr) and os.path.isfile(caminho):
            yield ferr, caminho, chave


def _gravados(k, m, cwd="", transcript=""):
    """(hooks do kit, erros de leitura). Cursor e Copilot guardam a lista de handlers direto
    no evento; Claude e Codex, em grupos com matcher."""
    achados, erros = [], []
    for ferr, caminho, chave in _arquivos_de_hooks(k, m):
        try:
            eventos = k.ler_json(caminho).get("hooks") or {}
        except ValueError as e:
            erros.append((ferr, str(e)))
            continue
        for evento, grupos in eventos.items():
            for g in grupos if isinstance(grupos, list) else []:
                if not isinstance(g, dict):
                    continue
                handlers = g.get("hooks") if isinstance(g.get("hooks"), list) else [g]
                for h in handlers:
                    comando = h.get(chave) or h.get("command") if isinstance(h, dict) else None
                    if isinstance(comando, str) and _do_kit(k, comando):
                        achados.append((ferr, evento, comando,
                                        _payload(ferr, evento, g.get("matcher"), cwd, transcript)))
    return achados, erros


def hooks_gravados(k, m, cwd="", transcript=""):
    return _gravados(k, m, cwd, transcript)[0]


def _bash():
    """O bash que o Claude Code usa no Windows: o do Git, nao o do WSL em System32."""
    # O Claude Code nao procura o bash pelo PATH: usa CLAUDE_CODE_GIT_BASH_PATH ou acha o Git
    # Bash a partir do git instalado. O PATH do PowerShell costuma trazer o do WSL primeiro.
    indicado = os.environ.get("CLAUDE_CODE_GIT_BASH_PATH")
    if indicado and os.path.isfile(indicado):
        return indicado
    bash = shutil.which("bash")
    if bash and not re.search(r"[\\/]system32[\\/]", bash, re.I):
        return bash
    git = shutil.which("git")
    if git:
        # git.exe fica em Git\cmd, Git\bin ou Git\mingw64\bin: sobe ate achar bin\bash.exe
        pasta = os.path.dirname(git)
        for _ in range(3):
            pasta = os.path.dirname(pasta)
            for cand in (os.path.join(pasta, "bin", "bash.exe"),
                         os.path.join(pasta, "usr", "bin", "bash.exe")):
                if os.path.isfile(cand):
                    return cand
    return None


def _shell(ferramenta):
    if not _windows():
        return [(shutil.which("bash") if ferramenta == "claude" else None) or "sh", "-c"]
    if ferramenta == "claude":
        bash = _bash()
        return [bash, "-c"] if bash else None
    if ferramenta == "codex":
        return ["cmd", "/d", "/s", "/c"]
    # o instalador grava para Cursor e Copilot a forma `& '<lancador>' script`, do PowerShell
    return ["powershell", "-NoProfile", "-NonInteractive", "-Command"]


def _matar(p):
    """Mata o processo e os filhos: o shell morto sozinho deixa o python preso aos pipes."""
    try:
        if _windows():
            subprocess.call(["taskkill", "/F", "/T", "/PID", str(p.pid)],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
        else:
            import signal
            os.killpg(p.pid, signal.SIGKILL)
    except Exception:
        pass
    try:
        p.kill()
    except Exception:
        pass


def rodar_hook(comando, payload, cwd, env, shell=None, timeout=None):
    """(codigo, saida, segundos). Codigo None: nao rodou (saida diz o motivo) ou estourou o
    limite (saida vazia e segundos no limite)."""
    limite = LIMITE_HOOK if timeout is None else timeout
    shell = shell or (["cmd", "/d", "/s", "/c"] if _windows() else ["sh", "-c"])
    if os.path.basename(shell[0]).lower() in ("cmd", "cmd.exe"):
        # /s tira so as aspas de fora; em lista, o Python escaparia as aspas de dentro
        alvo = '%s "%s"' % (subprocess.list2cmdline(shell), comando)
    else:
        alvo = list(shell) + [comando]
    extra = {} if _windows() else {"start_new_session": True}
    inicio = time.time()
    try:
        p = subprocess.Popen(alvo, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, cwd=cwd, env=env, **extra)
    except Exception as e:
        return None, "nao rodou: %s" % (e or e.__class__.__name__), 0.0
    try:
        out, err = p.communicate(json.dumps(payload).encode("utf-8"), timeout=limite)
    except subprocess.TimeoutExpired:
        _matar(p)
        try:
            p.communicate(timeout=5)
        except Exception:
            pass
        return None, "", time.time() - inicio
    out = out.decode("utf-8", "replace")
    if p.returncode != 0:
        out = err.decode("utf-8", "replace").strip() or out
    return p.returncode, out, time.time() - inicio


def _liberar(funcao, caminho, _info):
    """onerror do rmtree: o git grava objetos somente leitura, que o Windows nao apaga."""
    try:
        os.chmod(caminho, 0o700)
        funcao(caminho)
    except Exception:
        pass


@contextlib.contextmanager
def _casa_temporaria(k, m, com_cofre=True):
    """HOME falso com copia das pastas de hooks, config.json apontando para um cofre vazio e
    as pecas desligadas. Os scripts acham config.json e state/ pela propria pasta, entao
    rodar os instalados gravaria no ~ real: roda-se a copia, com o comando gravado so com o
    caminho trocado."""
    casa = tempfile.mkdtemp(prefix="dev-ai-doctor-")
    try:
        hooks = os.path.join(casa, ".claude", "hooks")
        sem_estado = shutil.ignore_patterns("state", "__pycache__", "*.pyc", "config.json")
        for real in (k.HOOKDIR, k.GUARDADIR):
            if os.path.isdir(real):
                shutil.copytree(real, os.path.join(hooks, os.path.basename(real)), ignore=sem_estado)
        if os.path.isfile(k.PECAS_ARQ):
            shutil.copy(k.PECAS_ARQ, os.path.join(casa, ".claude", os.path.basename(k.PECAS_ARQ)))
        if com_cofre and os.path.isdir(k.HOOKDIR):
            cofre = os.path.join(casa, "cofre")
            _calado(k, k.esqueleto_cofre, cofre, True)
            for chave, valor in (("user.name", "doctor"), ("user.email", "doctor@exemplo.invalid")):
                _exec(k, ["git", "-C", cofre, "config", chave, valor])
            try:
                cfg = k.ler_json(k.CONFIG, dict(k.CONFIG_PADRAO))
            except ValueError:
                cfg = dict(k.CONFIG_PADRAO)
            cfg["vault"] = cofre
            # A copia roda sem rede e sem o repositorio de verdade ao alcance.
            cfg.pop("remoto_cofre", None)
            cfg.pop("espelho_cofre", None)
            k.gravar(os.path.join(hooks, os.path.basename(k.HOOKDIR), "config.json"),
                     json.dumps(cfg, ensure_ascii=False))
        cwd = os.path.join(casa, "projeto")
        os.makedirs(cwd)
        transcript = os.path.join(casa, "transcript.jsonl")
        k.gravar(transcript, "".join(json.dumps(linha) + "\n" for linha in TRANSCRIPT))
        env = dict(k.AMBIENTE_SUB, HOME=casa, USERPROFILE=casa)
        yield casa, hooks, cwd, transcript, env
    finally:
        shutil.rmtree(casa, onerror=_liberar)


def _reescrever(k, comando, hooks_falsos):
    """Troca a pasta real de hooks pela copia, nas duas formas de barra. None: o comando nao
    aponta para a pasta real e rodaria fora da copia."""
    real = os.path.dirname(k.HOOKDIR)
    partes = [re.escape(p) for p in re.split(r"[\\/]", real)]
    padrao = re.compile(r"[\\/]".join(partes) + r"(?=[\\/])", re.I if _windows() else 0)

    def troca(achado):
        return hooks_falsos if "\\" in achado.group(0) else hooks_falsos.replace("\\", "/")
    novo, n = padrao.subn(troca, comando)
    return novo if n else None


def _erros_registrados(hooks_falsos):
    total = {}
    for pasta in os.listdir(hooks_falsos) if os.path.isdir(hooks_falsos) else []:
        log = os.path.join(hooks_falsos, pasta, "state", "erro.log")
        total[log] = os.path.getsize(log) if os.path.isfile(log) else 0
    return total


def _rotulo(ferramenta, evento, comando):
    scripts = SCRIPT.findall(comando)
    parte = PARTE.search(comando)
    return "%s %s %s%s" % (ferramenta, evento, scripts[-1] if scripts else "?",
                           " --parte %s" % parte.group(1) if parte else "")


def _executar(k, hooks_falsos, ferramenta, evento, comando, payload, cwd, env):
    """Roda um hook gravado na copia. Devolve (Item, saida)."""
    nome = _rotulo(ferramenta, evento, comando)
    novo = _reescrever(k, comando, hooks_falsos)
    if novo is None:
        return _aviso("hooks", nome, "comando fora de %s, nao rodado: %s" % (
            os.path.dirname(k.HOOKDIR), comando), "rode " + _aplicar_cmd(k)), None
    shell = _shell(ferramenta)
    if shell is None:
        return _falha("hooks", nome, "sem Git Bash para rodar o hook",
                      "instale o Git for Windows"), None
    antes = _erros_registrados(hooks_falsos)
    rc, saida, segundos = rodar_hook(novo, payload, cwd, env, shell=shell)
    corrigir = "rode o comando a mao com o payload do evento; o hook falho e ignorado pela ferramenta"
    if rc is None and not saida:
        return _falha("hooks", nome, "passou de %d s; comando: %s" % (LIMITE_HOOK, comando),
                      "veja o que deixa o script lento (cofre grande, git lento, rede)"), None
    if rc is None:
        return _falha("hooks", nome, "%s; comando: %s" % (saida, comando), corrigir), None
    if rc != 0:
        linha = (saida.strip().splitlines() or [""])[-1][:160]
        return _falha("hooks", nome, "saiu com codigo %d%s; comando: %s" % (
            rc, ": " + linha if linha else "", comando), corrigir), None
    for log, tamanho in _erros_registrados(hooks_falsos).items():
        if tamanho > antes.get(log, 0):
            with io.open(log, encoding="utf-8", errors="replace") as f:
                ultima = ([l for l in f.read().splitlines() if l.strip()] or [""])[-1][:160]
            return _falha("hooks", nome, "registrou erro em state/erro.log (%s); comando: %s" % (
                ultima, comando), "rode o comando a mao e corrija o erro do script"), None
    if saida.strip():
        try:
            json.loads(saida)
        except ValueError:
            return _falha("hooks", nome, "saida nao e JSON valido: %s; comando: %s" % (
                saida.strip()[:80], comando), corrigir), None
    return _ok("hooks", nome, "%.1f s" % segundos), saida


def _especifico(saida):
    """hookSpecificOutput da saida (ja validada como JSON), ou {}."""
    dados = json.loads(saida) if saida and saida.strip() else {}
    dados = dados.get("hookSpecificOutput") if isinstance(dados, dict) else None
    return dados if isinstance(dados, dict) else {}


def _contexto(saida):
    return _especifico(saida).get("additionalContext") or ""


def _conferir_partes(k, hooks_falsos, partes, cwd, env):
    """O Claude junta as partes do SessionStart; somadas tem de dar o texto inteiro."""
    if not partes or any(saida is None for _, _, saida in partes):
        return []
    comando, payload, _ = partes[0]
    inteiro_cmd = PARTE.sub("", comando)
    # sessao propria: as partes gravam um cache de 60 s por sessao, e o texto inteiro tem de
    # ser calculado de novo para a comparacao valer
    payload = dict(payload, session_id=payload["session_id"] + "-inteiro")
    item, inteiro = _executar(k, hooks_falsos, "claude", "SessionStart", inteiro_cmd, payload, cwd, env)
    if inteiro is None:
        return [item._replace(nome="claude SessionStart partes")]
    somadas = "".join(CABECALHO_PARTE.sub("", _contexto(saida), count=1)
                      for _, _, saida in sorted(partes, key=lambda p: int(PARTE.search(p[0]).group(1))))
    texto = _contexto(inteiro)
    if somadas == texto:
        return [_ok("hooks", "claude SessionStart partes",
                    "%d partes = texto inteiro (%d caracteres)" % (len(partes), len(texto)))]
    return [_falha("hooks", "claude SessionStart partes",
                   "as %d partes somam %d caracteres e o texto inteiro tem %d" % (
                       len(partes), len(somadas), len(texto)),
                   "o contexto passou do que cabe nas partes; veja state/erro.log")]


def hooks(k, m):
    if not m.get("sc"):
        return []
    itens = []
    with _casa_temporaria(k, m) as (_, hooks_falsos, cwd, transcript, env):
        gravados, erros = _gravados(k, m, cwd, transcript)
        for ferr, erro in erros:
            itens.append(_falha("hooks", ferr, "arquivo de hooks ilegivel: %s" % erro,
                                "corrija o JSON e rode " + _aplicar_cmd(k)))
        partes = []
        for ferr, evento, comando, payload in gravados:
            if evento == "PreToolUse":
                continue
            item, saida = _executar(k, hooks_falsos, ferr, evento, comando, payload, cwd, env)
            itens.append(item)
            if ferr == "claude" and evento == "SessionStart" and PARTE.search(comando):
                partes.append((comando, payload, saida))
        itens.extend(_conferir_partes(k, hooks_falsos, partes, cwd, env))
    return itens


def guarda(k, m):
    if not k.tem(m, "claude") or "guarda" in (m.get("desligadas") or ()):
        return []
    itens = []
    with _casa_temporaria(k, m, com_cofre=False) as (_, hooks_falsos, cwd, transcript, env):
        gravados = [g for g in _gravados(k, m, cwd, transcript)[0]
                    if g[0] == "claude" and k.GUARDA_MARCA in g[2].replace("\\", "/")]
        if not gravados:
            return [_aviso("guarda", "registro", "a guarda nao esta no settings.json",
                           "rode " + _aplicar_cmd(k))]
        ferr, evento, comando, payload = gravados[0]
        for texto, pergunta in GUARDA_CASOS:
            nome = "%s %s" % ("pergunta em" if pergunta else "calada em", texto)
            entrada = dict(payload, tool_input={"command": texto})
            item, saida = _executar(k, hooks_falsos, ferr, evento, comando, entrada, cwd, env)
            if saida is None:
                itens.append(item._replace(grupo="guarda", nome=nome))
                continue
            decisao = _especifico(saida).get("permissionDecision")
            if pergunta and decisao != "ask":
                itens.append(_falha("guarda", nome, "nao pediu confirmacao (saida: %s)" % (
                    saida.strip()[:80] or "vazia"), "rode " + _aplicar_cmd(k) + " --forcar"))
            elif not pergunta and saida.strip():
                itens.append(_falha("guarda", nome, "deveria passar calada e disse: %s" % (
                    saida.strip()[:80]), "rode " + _aplicar_cmd(k) + " --forcar"))
            else:
                itens.append(_ok("guarda", nome, item.detalhe))
    return itens


LOGIN_NA_URL = re.compile(r"https?://[^/\s@\"']+@")
GIT_LIBERADO = re.compile(r"^(?:Bash|PowerShell)\(git(?:\s+(?:add|commit)\b.*\*|\s*:?\*)")
REGRA_DE_ARQUIVO = re.compile(r"^(?:Read|Edit|Write)\((.+)\)$")
# caminho com letra de unidade, entre aspas (aceita espaco) ou solto
CAMINHO_WINDOWS = re.compile(r"""(?<=["'])[A-Za-z]:[\\/][^"'\n]*|(?<![\w"'])[A-Za-z]:[\\/][^\s"'()|;]*""")


def _caminhos_da_regra(regra):
    """Caminhos absolutos citados na regra. Fora do Windows, so os de Read/Edit/Write: num
    comando, /algo tambem pode ser opcao."""
    arquivo = REGRA_DE_ARQUIVO.match(regra)
    if arquivo:
        alvo = arquivo.group(1)
        if not _windows():
            return [alvo[1:]] if alvo.startswith("//") else []
        alvo = re.sub(r"^//([A-Za-z])/", r"\1:/", alvo)
        return [alvo] if re.match(r"[A-Za-z]:[\\/]", alvo) else []
    return CAMINHO_WINDOWS.findall(regra) if _windows() else []


def _caminho_morto(caminho):
    """A pasta que deveria existir sumiu. Sem curinga, vale a pasta de cima: o comando pode
    ser o que cria o arquivo. Unidade desconectada nao prova nada."""
    caminho = re.sub(r"[\\/]+", "/", caminho).rstrip("/")
    pasta = os.path.dirname(re.split(r"[*?\[{]", caminho, maxsplit=1)[0])
    unidade = os.path.splitdrive(pasta)[0]
    if unidade and not os.path.isdir(unidade + "/"):
        return False
    return bool(pasta) and not os.path.isdir(pasta)


def permissoes(k, m):
    if not k.tem(m, "claude") or not os.path.isfile(k.SETTINGS):
        return []
    try:
        regras = (k.ler_json(k.SETTINGS).get("permissions") or {}).get("allow") or []
    except ValueError:
        return []  # o grupo instalacao ja acusa o JSON invalido
    regras = [(n, r) for n, r in enumerate(regras, 1) if isinstance(r, str)]
    # so o numero da regra: o texto pode trazer o login
    casos = (
        ("login na URL", lambda r: LOGIN_NA_URL.search(r),
         "tire a regra do settings.json; se for senha ou token, troque tambem"),
        ("caminho que nao existe", lambda r: any(map(_caminho_morto, _caminhos_da_regra(r))),
         "tire a regra do settings.json, ou acerte o caminho"),
        ("git add/commit liberado", lambda r: GIT_LIBERADO.search(r),
         "tire a regra: ela passa antes do classificador do modo auto, e a guarda nao cobre commit"),
    )
    itens = []
    for nome, caso, correcao in casos:
        numeros = [str(n) for n, r in regras if caso(r)]
        if numeros:
            itens.append(_aviso("permissoes", nome, "%d regra(s) allow: %s" % (
                len(numeros), ", ".join(numeros)), correcao))
    return itens or [_ok("permissoes", "regras allow", "%d conferidas" % len(regras))]


def esforco(k, m):
    """O nivel de cada modelo atual e o do modelSettings; o effortLevel do topo nao vale para eles."""
    if not k.tem(m, "claude") or not os.path.isfile(k.SETTINGS):
        return []
    try:
        settings = k.ler_json(k.SETTINGS)
    except ValueError:
        return []  # o grupo instalacao ja acusa o JSON invalido
    por_modelo = settings.get("modelSettings")
    por_modelo = por_modelo if isinstance(por_modelo, dict) else {}
    niveis = {}
    for modelo in k.ESFORCO_POR_MODELO:
        cfg = por_modelo.get(modelo)
        niveis[modelo] = cfg.get("effortLevel") if isinstance(cfg, dict) else None
    sem = sorted(modelo for modelo, nivel in niveis.items() if not nivel)
    topo = settings.get("effortLevel")
    if sem and topo:
        return [_aviso("esforco", "effortLevel ignorado",
                       "o %s do topo do settings.json nao vale para %s, que rodam no padrao do "
                       "modelo" % (topo, ", ".join(sem)),
                       "rode %s, ou escolha o nivel com /effort em cada modelo" % _aplicar_cmd(k))]
    return [_ok("esforco", "nivel por modelo", ", ".join(
        "%s %s" % (modelo, nivel or "padrao") for modelo, nivel in sorted(niveis.items())))]


def _sincronizacao(k, caminho, remoto):
    """Pelo que esta gravado na maquina: nada aqui consulta o remoto."""
    itens = []
    sc_common, sincronizar = k.cofre_remoto._hooks(k)
    r = _exec(k, ["git", "--version"])
    v = re.search(r"(\d+)\.(\d+)", r.saida)
    if v and (int(v.group(1)), int(v.group(2))) >= k.cofre_remoto.GIT_MINIMO:
        itens.append(_ok("cofre", "versao do git", v.group(0)))
    else:
        itens.append(_falha("cofre", "versao do git", v.group(0) if v else _problema(r),
                            "a sincronizacao precisa do git %d.%d ou mais novo" % k.cofre_remoto.GIT_MINIMO))
    if sincronizar._mesmo_remoto(k.cofre_remoto._url(k, caminho, "origin"), remoto):
        itens.append(_ok("cofre", "origin", "igual ao remoto_cofre"))
    else:
        itens.append(_falha("cofre", "origin", "ausente ou diferente do remoto_cofre: nada sobe nem desce",
                            "rode " + _aplicar_cmd(k)))
    pendente = sc_common.operacao_pendente(caminho)
    ramo = _exec(k, ["git", "-C", caminho, "symbolic-ref", "-q", "--short", "HEAD"]).saida
    if pendente == "rebase":
        pass  # sem branch enquanto dura; trocar agora perderia o rebase, que sai como PARADA
    elif ramo == "main":
        itens.append(_ok("cofre", "branch", "main"))
    else:
        itens.append(_aviso("cofre", "branch", "em %s, e so a main sincroniza" % (ramo or "nenhuma branch"),
                            'confira por que saiu dela e rode: git -C "%s" switch main' % caminho))
    r = _exec(k, ["git", "-C", caminho, "rev-list", "--left-right", "--count",
                  "refs/remotes/origin/main...refs/heads/main"])
    if r.rc == 0:
        atras, a_frente = r.saida.split()
        itens.append(_ok("cofre", "envio", "%s a enviar, %s a receber, pela ultima consulta ao remoto"
                         % (a_frente, atras)))
    else:
        itens.append(_aviso("cofre", "envio", "nada foi enviado nem recebido ainda",
                            "o envio sai no fim da proxima resposta de uma sessao"))
    return itens + _estado_da_sincronizacao(k, caminho, sc_common, sincronizar, pendente)


def _estado_da_sincronizacao(k, caminho, sc_common, sincronizar, pendente):
    antes, sc_common.STATE_DIR = sc_common.STATE_DIR, os.path.join(k.HOOKDIR, "state")
    try:
        estado = sincronizar.ler_estado()
    finally:
        sc_common.STATE_DIR = antes
    # Conferidos agora mesmo; o estado pode ser antigo.
    if pendente:
        estado["motivo"] = pendente + "-pendente"
    elif estado["motivo"] in ("fora-da-main", "origin-diferente", "merge-pendente", "rebase-pendente"):
        estado["motivo"] = None
    pendencias = sincronizar.pendencias(estado, caminho,
                                        script=os.path.join(k.HOOKDIR, "sincronizar.py"))
    if pendencias:
        return [_aviso("cofre", "sincronizacao", *p.split(": ", 1)) for p in pendencias]
    if not estado["ultimo_ok"]:
        return [_aviso("cofre", "sincronizacao", "ainda nao aconteceu nesta maquina",
                       "abra uma sessao nova; se repetir, veja o erro.log em " +
                       os.path.join(k.HOOKDIR, "state"))]
    try:
        disparo = k.ler_json(os.path.join(k.HOOKDIR, "state", "envio-disparo.json"), {})
    except ValueError:
        disparo = {}
    preso = ("; o envio pode parar ao fechar o app, e sai na sessao seguinte"
             if disparo.get("breakaway") is False else "")
    return [_ok("cofre", "sincronizacao", "ultima em %s%s" % (estado["ultimo_ok"], preso))]


def _espelho(k, caminho, pasta_git, pasta):
    if not k.cofre_remoto.espelho_em_dia(k, caminho, pasta):
        return _falha("cofre", "espelho", "sem o remoto backup ou sem os hooks post-commit e post-merge que enviam",
                      "rode %s --espelho-cofre=\"%s\"" % (_aplicar_cmd(k), pasta))
    if not os.path.isdir(pasta):
        return _aviso("cofre", "espelho", "%s nao esta acessivel" % pasta,
                      "ligue o disco; o commit seguinte envia o que faltou")

    def branches(repo):
        rc, saida, erro = k._git_cofre(repo, "for-each-ref", "--format=%(objectname) %(refname)",
                                       "refs/heads")
        if rc:
            raise RuntimeError(erro.strip()[:200])
        return {nome[len("refs/heads/"):]: sha
                for sha, nome in (l.split(" ", 1) for l in saida.splitlines())}
    try:
        aqui, la = branches(caminho), branches(pasta)
    except RuntimeError as e:
        return _aviso("cofre", "espelho", "nao deu para ler as branches: %s" % e,
                      "confira a pasta %s" % pasta)
    atrasadas = sorted(n for n in aqui if la.get(n) != aqui[n])
    if not atrasadas:
        return _ok("cofre", "espelho", "em dia em " + pasta)
    divergentes = [n for n in atrasadas if n in la and k._git_cofre(
        caminho, "merge-base", "--is-ancestor", la[n], aqui[n])[0]]
    if divergentes:
        return _aviso("cofre", "espelho", "tem commits que o cofre nao tem em " + ", ".join(divergentes),
                      "o envio comum sera recusado; antes de forcar, decida com quem usa o cofre se "
                      "esses commits podem sair do espelho")
    detalhe = "sem a branch " + ", ".join(n for n in atrasadas if n not in la)
    if "main" in atrasadas and "main" in la:
        detalhe = "%s commit(s) atras" % k._git_cofre(
            caminho, "rev-list", "--count", la["main"] + ".." + aqui["main"])[1].strip()
    elif all(n in la for n in atrasadas):
        detalhe = "atrasado em " + ", ".join(atrasadas)
    try:
        with open(os.path.join(pasta_git, "backup-erro.log"), encoding="utf-8", errors="replace") as f:
            linhas = [l.strip() for l in f if l.strip()]
        detalhe += "; ultimo erro: " + linhas[-1][:200] if linhas else ""
    except OSError:
        pass
    return _aviso("cofre", "espelho", detalhe,
                  'rode: git -C "%s" push backup "refs/heads/*:refs/heads/*"' % caminho)


def cofre(k, m):
    caminho = m.get("cofre")
    if not m.get("sc") or not caminho:
        return []
    if not os.path.isdir(caminho):
        return [_falha("cofre", "pasta", "%s nao existe" % caminho,
                       "confira o vault do config.json ou rode " + _aplicar_cmd(k))]
    itens = []
    r = _exec(k, ["git", "-C", caminho, "rev-parse", "--git-dir"])
    if r.rc != 0:
        itens.append(_falha("cofre", "git", "o cofre nao e repositorio git (%s)" % _problema(r),
                            "rode " + _aplicar_cmd(k) + " (faz o git init do cofre)"))
    elif (topo := _topo_diferente(k, caminho)):
        itens.append(_falha("cofre", "git", "o cofre esta dentro de outro repositorio (%s)" % topo,
                            "o Stop commitaria no repositorio de fora; rode git init em %s" % caminho))
    else:
        pasta_git = (r.saida.splitlines() or [".git"])[0]
        itens.append(_ok("cofre", "git", "repositorio"))
        r = _exec(k, ["git", "-C", caminho, "config", "user.email"])
        if r.rc == 0 and r.saida:
            itens.append(_ok("cofre", "user.email", "definido"))
        else:
            itens.append(_falha("cofre", "user.email", "sem user.email: o Stop nao consegue commitar",
                                'rode: git -C "%s" config user.email voce@exemplo.com' % caminho))
        lock = os.path.join(caminho, pasta_git, "index.lock")
        if os.path.isfile(lock) and time.time() - os.path.getmtime(lock) > LOCK_VELHO:
            minutos = int((time.time() - os.path.getmtime(lock)) // 60)
            itens.append(_aviso("cofre", "index.lock", "de %d min atras: trava todo commit" % minutos,
                                "sem nenhum git rodando, apague %s" % lock))
        else:
            itens.append(_ok("cofre", "index.lock", "sem trava velha"))
        rc, versionados, _ = k._git_cofre(caminho, "ls-files", "--", "_SISTEMA")
        if rc == 0 and versionados.strip():
            itens.append(_aviso("cofre", "_SISTEMA", "ainda versionado no cofre: cada estacao tem o seu",
                                "rode " + _aplicar_cmd(k)))
        try:
            cfg = k.ler_json(k.CONFIG)
        except ValueError:  # o grupo instalacao ja acusa o JSON invalido
            cfg = {}
        if cfg.get("remoto_cofre"):
            itens += _sincronizacao(k, caminho, cfg["remoto_cofre"])
        if cfg.get("espelho_cofre"):
            itens.append(_espelho(k, caminho, os.path.join(caminho, pasta_git), cfg["espelho_cofre"]))
    canonicas = {nome for nome, _, _ in k.CATEGORIAS} | {"_SISTEMA"}
    fora = sorted(d for d in os.listdir(caminho) if os.path.isdir(os.path.join(caminho, d))
                  and d not in canonicas and not d.startswith("."))
    if fora:
        itens.append(_aviso("cofre", "categorias", "pastas fora das categorias: " + ", ".join(fora),
                            "mova as notas para uma das categorias canonicas"))
    else:
        itens.append(_ok("cofre", "categorias", "so as canonicas"))
    return itens


def extras(k, m):
    """Cada extra aceito e ligado precisa estar em cada destino, com a assinatura gravada e o
    commit do manifesto."""
    kx = k.kit_extras
    estado = k.ler_estado().get("extras", {})
    itens = []
    for extra in kx.ler_manifesto(k):
        entrada = estado.get(extra["id"], {})
        if (extra.get("tipo") not in kx.TIPOS or not entrada.get("aceito")
                or k.desligada(m, extra["id"])):
            continue
        if extra["tipo"] == "tarefa":
            if m.get("sc"):
                itens += _tarefa(k, extra)
            continue
        chave, valor = kx._marca(extra)
        if extra["tipo"] == "rea" and k.tem(m, "claude"):
            itens += _rea(k, extra, entrada)
        for destino in kx._destinos(k, m, extra):
            nome = "%s%s (%s)" % (extra["id"], " skill" if extra["tipo"] == "rea" else "", destino)
            if not os.path.isdir(destino):
                itens.append(_falha("extras", nome, "ausente", "rode " + _aplicar_cmd(k)))
                continue
            sig = entrada.get("assinaturas", {}).get(destino)
            if sig is None:
                itens.append(_aviso("extras", nome, "pasta fora do kit",
                                    "rode %s e responda a troca, ou --forcar" % _aplicar_cmd(k)))
            elif kx.assinatura_pasta(destino) != sig:
                itens.append(_aviso("extras", nome, "editado na maquina",
                                    "traga o que vale e rode %s --forcar" % _aplicar_cmd(k)))
            elif entrada.get(chave) != valor:
                itens.append(_aviso("extras", nome, "estado em %s, manifesto %s" % (
                    kx.rotulo_marca(extra, entrada.get(chave)), kx.rotulo_marca(extra, valor)),
                    "rode " + _aplicar_cmd(k)))
            else:
                itens.append(_ok("extras", nome, kx.rotulo_marca(extra, valor)))
    return itens


def _tarefa(k, extra):
    nome = "%s tarefa" % extra["id"]
    if not k.kit_extras.tarefa_agendada(k, extra):
        return [_falha("extras", nome, "ausente no agendador", "rode " + _aplicar_cmd(k))]
    if k.kit_extras.tarefa_usa_o_lancador(k, extra) is False:
        return [_aviso("extras", nome, "agendada, mas nao aponta para o lancador atual %s" %
                       k.LANCADOR, "rode %s instalar.py --desligar=%s e depois --ligar=%s" % (
                           k.PYTHON_CMD, extra["id"], extra["id"]))]
    return [_ok("extras", nome, "agendada (dia %d, %s)" % (extra["dia"], extra["hora"]))]


def _rea(k, extra, entrada):
    """Node que serve, pacote na versao do manifesto e MCP registrado."""
    kx = k.kit_extras
    node = kx.node_compativel(extra["node"])
    if not node:
        return [_falha("extras", "rea node", "nenhum Node satisfaz %s" % extra["node"],
                       "instale um (nvm install 24 ou nodejs.org) e rode " + _aplicar_cmd(k))]
    itens = [_ok("extras", "rea node", node)]
    raiz = kx.raiz_global(k, node)
    versao = kx.versao_pacote(os.path.join(raiz, extra["pacote"])) if raiz else None
    if versao is None:
        itens.append(_falha("extras", "rea pacote", "%s ausente" % extra["pacote"],
                            "rode " + _aplicar_cmd(k)))
    elif versao != extra["versao"]:
        itens.append(_aviso("extras", "rea pacote", "%s, manifesto %s" % (versao, extra["versao"]),
                            "rode " + _aplicar_cmd(k)))
    else:
        itens.append(_ok("extras", "rea pacote", versao))
    registrado = kx.mcp_registrado(k)
    if registrado is None:
        itens.append(_aviso("extras", "rea mcp", "~/.claude.json ilegivel", "corrija o JSON"))
    elif not registrado:
        itens.append(_falha("extras", "rea mcp", "nao registrado no Claude",
                            "rode " + _aplicar_cmd(k)))
    else:
        itens.append(_ok("extras", "rea mcp", "registrado"))
    return itens


# (nome, funcao, recebe rede?). Tarefas novas acrescentam aqui.
GRUPOS = [("base", base, False), ("instalacao", instalacao, False), ("clis", clis, False),
          ("superpowers", superpowers, False), ("plugin", plugin, False), ("mcp", mcp, True),
          ("hooks", hooks, False), ("guarda", guarda, False),
          ("permissoes", permissoes, False), ("esforco", esforco, False),
          ("cofre", cofre, False),
          ("extras", extras, False)]


def rodar(k, m, rede=False):
    pendencias = list(k.PENDENCIAS)
    itens = []
    try:
        for nome, funcao, usa_rede in GRUPOS:
            try:
                itens += funcao(k, m, rede) if usa_rede else funcao(k, m)
            except Exception as e:
                itens.append(_falha(nome, "erro interno", "%s: %s" % (e.__class__.__name__, e),
                                    "reporte o erro; o resto do doctor seguiu"))
    finally:
        k.PENDENCIAS[:] = pendencias
    return itens


def imprimir(itens):
    for i in itens:
        detalhe = " (%s)" % i.detalhe if i.detalhe else ""
        print("  %-6s %s: %s%s" % (i.nivel, i.grupo, i.nome, detalhe))
        if i.nivel != "OK" and i.correcao:
            print("         -> %s" % i.correcao)
    n = {nivel: sum(1 for i in itens if i.nivel == nivel) for nivel in ("OK", "AVISO", "FALHA")}
    print("doctor: %d ok, %d aviso(s), %d falha(s)" % (n["OK"], n["AVISO"], n["FALHA"]))
    return 1 if n["FALHA"] else 0


if __name__ == "__main__":
    sys.exit("rode: python instalar.py --doctor")
