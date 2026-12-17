# -*- coding: utf-8 -*-
"""Plugin dev-ai-kit: /demanda, /resumo-sessao e o agente qa instalados como plugin, na tag
v<KIT_PLUGIN_VERSAO> do repositorio publico, ou no proprio clone com --plugin-local.

A origem vem em m["plugin_origem"], que so o instalar.py preenche a partir dos argumentos:
m montado sem ela (como nos testes) nao instala plugin nenhum. Toda funcao recebe o modulo
do instalador como `k`, como o extras.py.
"""
import glob
import json
import os
import re
import shutil
import subprocess

MKT = "dev-ai-kit"
ID = "dev-ai-kit@dev-ai-kit"
PECA = "plugin"


def origem(k, args):
    """{"tipo": "local", "caminho"} com --plugin-local; {"tipo": "github", "repo", "ref"} pelo
    dono do remoto; None sem remoto (pacote zip): aí ficam as copias soltas."""
    if "--plugin-local" in args:
        return {"tipo": "local", "caminho": k.REPO.replace("\\", "/")}
    dono = k.dono_do_remoto()
    if not dono:
        return None
    return {"tipo": "github", "repo": "%s/%s" % (dono, k.NOME_PUBLICO), "ref": k.KIT_PLUGIN_REF}


def descrever(o):
    return o["caminho"] if o["tipo"] == "local" else "%s#%s" % (o["repo"], o["ref"])


def fonte_claude(o):
    """A origem como o Claude grava no extraKnownMarketplaces e no known_marketplaces."""
    if o["tipo"] == "local":
        return {"source": "directory", "path": o["caminho"]}
    return {"source": "github", "repo": o["repo"], "ref": o["ref"]}


def _json(k, caminho):
    try:
        return json.loads(k.ler(caminho))
    except Exception:
        return {}


# ------------------------------------------------------------------ estado

def estado_claude(k):
    """(versao instalada, origem registrada do marketplace) no Claude."""
    plugins = os.path.join(k.CLAUDE, "plugins")
    entradas = _json(k, os.path.join(plugins, "installed_plugins.json")).get("plugins", {}).get(ID)
    de_usuario = [e for e in entradas or [] if e.get("scope", "user") == "user"]
    versao = de_usuario[0].get("version") if de_usuario else None
    fonte = _json(k, os.path.join(plugins, "known_marketplaces.json")).get(MKT, {}).get("source")
    return versao, fonte


def estado_codex(k):
    """(campos da secao [marketplaces.dev-ai-kit] ou None, plugin registrado?) no config.toml."""
    cfg = os.path.join(k.CODEX, "config.toml")
    texto = k.ler(cfg) if os.path.isfile(cfg) else ""
    bloco = re.search(r"\[marketplaces\.%s\]([^\[]*)" % re.escape(MKT), texto)
    campos = None
    if bloco:
        campos = dict(re.findall(r"""^(\w+)\s*=\s*["']([^"']*)["']""", bloco.group(1), re.M))
    return campos, 'plugins."%s"' % ID in texto


def skill_no_cache_codex(k, versao="*"):
    """A demanda do plugin na copia que o Codex fez dele, ou None. O Codex copia o repositorio
    pelo git (sem o commit, o plugin entra registrado e vazio) para uma pasta com o nome da
    versao do manifesto ("local" quando falta), e apaga a copia ao remover o marketplace."""
    achados = glob.glob(os.path.join(k.CODEX, "plugins", "cache", MKT, "dev-ai-kit", versao,
                                     "plugin", "codex", "skills", "demanda", "SKILL.md"))
    return max(achados, key=os.path.getmtime) if achados else None


def mesmo_caminho(a, b):
    return (a or "").replace("\\", "/").rstrip("/").lower() == (b or "").replace("\\", "/").rstrip("/").lower()


def pasta_copilot(k):
    return os.path.join(k.COPILOT, "installed-plugins", MKT, "dev-ai-kit")


def estado_copilot(k):
    """(versao instalada, origem registrada do marketplace) no Copilot."""
    settings = _json(k, os.path.join(k.COPILOT, "settings.json"))
    fonte = settings.get("extraKnownMarketplaces", {}).get(MKT, {}).get("source")
    versao = k.versao_plugin(pasta_copilot(k))
    # marketplace de diretorio vira "Live Plugin": lido do clone, nunca copiado
    if (versao is None and fonte and fonte.get("source") == "directory"
            and settings.get("enabledPlugins", {}).get(ID) is not None):
        versao = k.versao_plugin(fonte.get("path", ""))
    return versao, fonte


def pasta_cursor(k):
    return os.path.join(k.CURSOR, "plugins", "local", "dev-ai-kit")


def pasta_cursor_desligada(k):
    """Onde o clone espera com a peca desligada: fora de plugins/, que o Cursor varre. O Cursor
    nao tem chave de desligar plugin local, e apagar o clone faria as copias soltas voltarem."""
    return os.path.join(k.CURSOR, "dev-ai-kit-desligado")


def estado_cursor(k, pasta=None):
    """(versao do clone nativo, url gravada do origin dele) no Cursor, ou (None, None). Vale
    so o manifesto do Cursor: clone de um commit sem ele nao e plugin do Cursor."""
    pasta = pasta or pasta_cursor(k)
    manifesto = os.path.join(pasta, ".cursor-plugin", "plugin.json")
    if not os.path.isdir(os.path.join(pasta, ".git")) or not os.path.isfile(manifesto):
        return None, None
    try:
        # o config cru, e nao o get-url, que expande o insteadOf (https vira git@ no SSH)
        url = subprocess.check_output(["git", "-C", pasta, "config", "--get", "remote.origin.url"],
                                      timeout=60, env=k.AMBIENTE_SUB).decode("utf-8").strip()
    except Exception:
        url = None
    return _json(k, manifesto).get("version"), url


def url_cursor(o):
    return o["caminho"] if o["tipo"] == "local" else "https://github.com/%s.git" % o["repo"]


_LINHA_PLUGINS = re.compile(r"^(\S+ \S+) .*loadAllPlugins completed .*\(claude=(true|false)\b")


def importacao_cursor(k):
    """True/False: o Cursor importa os plugins do Claude (Settings > Agents > Third-Party
    Imports; em portugues, Importacoes > Plugins, habilidades e configuracoes de terceiros);
    None sem nada que diga.

    A chave mora em dois lugares, e vale o primeiro que a tiver: a janela de agentes do
    Cursor 3.35, que grava na hora em molten/run-modes.json; o banco da janela do editor,
    que so grava quando a chave sai do padrao e com atraso; e, por ultimo, os logs da janela
    do editor, que registram cada carga de plugins com claude=true ou false."""
    for leitura in (_importacao_janela_de_agentes, _importacao_banco, _importacao_logs):
        valor = leitura(k)
        if valor is not None:
            return valor
    return None


def importacao_cursor_divergente(k):
    """A janela de agentes desligou a importacao e o banco da janela do editor ainda diz
    ligada: cada janela tem a sua copia da chave."""
    return _importacao_janela_de_agentes(k) is False and _importacao_banco(k) is True


def _importacao_janela_de_agentes(k):
    valor = _json(k, os.path.join(k.CURSOR_APP, "molten", "run-modes.json")).get(
        "thirdPartyExtensibility")
    return valor if isinstance(valor, bool) else None


def _importacao_banco(k):
    banco = os.path.join(k.CURSOR_APP, "User", "globalStorage", "state.vscdb")
    if not os.path.isfile(banco):
        return None
    try:
        import pathlib
        import sqlite3
        # so leitura pelo URI: o Cursor aberto continua dono do banco e do WAL
        con = sqlite3.connect(pathlib.Path(banco).as_uri() + "?mode=ro", uri=True, timeout=5)
        try:
            linha = con.execute("select value from ItemTable where key = ?",
                                ("cursor/thirdPartyExtensibilityEnabled",)).fetchone()
        finally:
            con.close()
    except Exception:
        return None
    return {"true": True, "false": False}.get(str(linha[0]).strip()) if linha else None


def _importacao_logs(k):
    """Ultima carga de plugins da sessao de log mais recente que tem uma. Sessao so com a
    janela de agentes nao carrega plugins pelo editor e fica sem a linha."""
    logs = os.path.join(k.CURSOR_APP, "logs")
    try:
        sessoes = sorted(d for d in os.listdir(logs) if os.path.isdir(os.path.join(logs, d)))
    except OSError:
        return None
    for sessao in reversed(sessoes):
        ultima = None
        for raiz, _, arquivos in os.walk(os.path.join(logs, sessao)):
            for nome in arquivos:
                if not nome.endswith(".log"):
                    continue
                try:
                    with open(os.path.join(raiz, nome), encoding="utf-8", errors="replace") as f:
                        for linha in f:
                            achado = _LINHA_PLUGINS.match(linha)
                            if achado and (ultima is None or achado.group(1) >= ultima[0]):
                                ultima = (achado.group(1), achado.group(2) == "true")
                except OSError:
                    continue
        if ultima:
            return ultima[1]
    return None


def importa_sem_clone(importacao, clone):
    """Com a importacao ligada, o importado vale e o clone e duplicata. Sem log (o Cursor
    guarda poucas sessoes), o clone que ja existe fica: so quem desligou a importacao o tem."""
    return importacao is True or (importacao is None and not clone)


def cursor_importa_do_claude(k, m):
    """O Cursor usa o dev-ai-kit importado do Claude, e nao o clone nativo. Com a importacao
    ligada, o clone duplicaria as skills e o qa, e nao ha como desligar a importacao de um
    plugin so: o Cursor segue o enabledPlugins do Claude."""
    return (k.tem(m, "claude") and bool(estado_claude(k)[0])
            and importa_sem_clone(importacao_cursor(k), bool(estado_cursor(k)[0])))


def em_dia(o, k, ferramenta):
    """O plugin desta ferramenta esta na origem pedida. Com --plugin-local, so o do Copilot,
    que le o clone ao vivo; os outros copiam, e a versao nao muda entre um teste e outro."""
    if ferramenta == "cursor":
        versao, url = estado_cursor(k)
        return (o["tipo"] != "local" and versao == k.KIT_PLUGIN_VERSAO
                and mesmo_caminho(url, url_cursor(o)))
    if o["tipo"] == "local":
        if ferramenta != "copilot":
            return False
        versao, fonte = estado_copilot(k)
        return (bool(versao) and (fonte or {}).get("source") == "directory"
                and mesmo_caminho(fonte.get("path"), o["caminho"]))
    if ferramenta == "claude":
        versao, fonte = estado_claude(k)
        return versao == k.KIT_PLUGIN_VERSAO and fonte == fonte_claude(o)
    if ferramenta == "codex":
        campos, registrado = estado_codex(k)
        url = (campos or {}).get("source", "").lower()
        return (registrado and (campos or {}).get("ref") == o["ref"]
                and url.rstrip("/").endswith(o["repo"].lower() + ".git")
                and skill_no_cache_codex(k, k.KIT_PLUGIN_VERSAO) is not None)
    versao, fonte = estado_copilot(k)
    # sem a origem gravada (formato da CLI mudou), a versao basta, como no Superpowers
    return versao == k.KIT_PLUGIN_VERSAO and (
        not fonte or (fonte.get("repo"), fonte.get("ref")) == (o["repo"], o["ref"]))


def confirmado(k, ferramenta):
    """Versao do plugin lida do disco, ou None. E o que libera tirar a copia solta."""
    if ferramenta == "claude":
        return estado_claude(k)[0]
    if ferramenta == "codex":
        campos, registrado = estado_codex(k)
        skill = skill_no_cache_codex(k)
        if campos is None or not registrado or not skill:
            return None
        raiz = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.dirname(skill)))))
        manifesto = _json(k, os.path.join(raiz, ".codex-plugin", "plugin.json"))
        return manifesto.get("version") or k.KIT_PLUGIN_VERSAO
    if ferramenta == "copilot":
        return estado_copilot(k)[0]
    if ferramenta == "cursor":
        # desligado conta: o plugin continua na maquina, como nas outras ferramentas
        return estado_cursor(k)[0] or estado_cursor(k, pasta_cursor_desligada(k))[0]
    return None


# ------------------------------------------------------------------ instalacao

def _anunciar(o, ferramenta, atual):
    print("  %-6s plugin dev-ai-kit no %s (%s -> %s)"
          % ("novo" if atual is None else "muda", ferramenta, atual or "-", descrever(o)))


def instalar_claude(k, m, aplicar):
    o = m.get("plugin_origem")
    if not o or em_dia(o, k, "claude"):
        return False
    atual = estado_claude(k)[0]
    if not aplicar:
        _anunciar(o, "Claude", atual)
        return True
    claude = shutil.which("claude")
    alvo = o["caminho"] if o["tipo"] == "local" else "%s#%s" % (o["repo"], o["ref"])
    if not claude:
        k.aviso("CLI claude fora do PATH; instale o plugin pelo Claude Code:")
        print("         /plugin marketplace add %s" % alvo)
        print("         /plugin install %s" % ID)
        return False
    fonte_antes = estado_claude(k)[1]
    # o add com outra origem troca a do marketplace; o update leva o plugin junto
    if not k.run([claude, "plugin", "marketplace", "add", alvo], "claude plugin marketplace add"):
        return False
    # o cache do Claude e por versao: com a mesma versao, o update nao traz o conteudo do clone
    # nem troca o do clone pelo da tag. Reinstala nesses casos.
    if atual is not None and (o["tipo"] == "local" or fonte_antes != fonte_claude(o)):
        if not k.run([claude, "plugin", "uninstall", ID, "--scope", "user"],
                     "claude plugin uninstall"):
            return False
        atual = None
    acao = "install" if atual is None else "update"
    if not k.run([claude, "plugin", acao, ID, "--scope", "user"], "claude plugin " + acao):
        return False
    final = estado_claude(k)[0]
    print("  ok     plugin dev-ai-kit no Claude: %s" % final if final == k.KIT_PLUGIN_VERSAO else
          "  aviso  plugin dev-ai-kit no Claude ficou em %s, esperado %s"
          % (final, k.KIT_PLUGIN_VERSAO))
    return False


def nao_commitado(k):
    """Arquivos do plugin com mudanca fora do HEAD do clone."""
    try:
        saida = subprocess.check_output(["git", "-C", k.REPO, "status", "--porcelain", "--"]
                                        + k.CAMINHOS_DO_PLUGIN, timeout=60, env=k.AMBIENTE_SUB)
    except Exception:
        return False
    return bool(saida.strip())


def instalar_codex(k, m, aplicar):
    o = m.get("plugin_origem")
    if not o or not os.path.isdir(k.CODEX) or em_dia(o, k, "codex"):
        return False
    campos, _ = estado_codex(k)
    if not aplicar:
        _anunciar(o, "Codex", None if campos is None else (campos.get("ref") or "local"))
        return True
    codex = k.codex_exe()
    if not codex:
        k.aviso("codex.exe nao encontrado; instale o plugin dev-ai-kit pela tela Plugins do Codex")
        return False
    # o Codex recusa trocar a origem de um marketplace: remove e adiciona
    if campos is not None and not k.run([codex, "plugin", "marketplace", "remove", MKT],
                                        "codex plugin marketplace remove"):
        return False
    if o["tipo"] == "local" and nao_commitado(k):
        k.aviso("o Codex copia o clone pelo git: commite plugin/ e os manifestos para ele ver"
                " a mudanca")
    origem_cli = ([o["caminho"]] if o["tipo"] == "local" else [o["repo"], "--ref", o["ref"]])
    if not k.run([codex, "plugin", "marketplace", "add"] + origem_cli,
                 "codex plugin marketplace add"):
        return False
    if not k.run([codex, "plugin", "add", ID], "codex plugin add"):
        return False
    ok = confirmado(k, "codex")
    print("  ok     plugin dev-ai-kit no Codex: %s" % descrever(o) if ok else
          "  aviso  plugin dev-ai-kit no Codex: comandos rodaram, mas a skill nao esta na copia"
          " do plugin")
    return False


def instalar_copilot(k, m, aplicar):
    o = m.get("plugin_origem")
    if not o or em_dia(o, k, "copilot"):
        return False
    exe = k.copilot_exe()
    if not exe:
        k.aviso("plugin dev-ai-kit no Copilot: falta a CLI do Copilot; rode o --aplicar depois"
                " de instalar")
        return False
    atual, fonte = estado_copilot(k)
    if not aplicar:
        _anunciar(o, "Copilot", atual)
        return True
    # trocar a origem de um marketplace ja registrado: remove e adiciona, como no Codex. Sem
    # --force a CLI recusa remover marketplace com plugin instalado, e o add seguinte tambem
    if atual is not None or fonte:
        k.run([exe, "plugin", "marketplace", "remove", MKT, "--force"],
              "copilot plugin marketplace remove")
    alvo = o["caminho"] if o["tipo"] == "local" else "%s#%s" % (o["repo"], o["ref"])
    if (k.run([exe, "plugin", "marketplace", "add", alvo], "copilot plugin marketplace add")
            and k.run([exe, "plugin", "install", ID], "copilot plugin install")):
        versao = estado_copilot(k)[0]
        print("  ok     plugin dev-ai-kit no Copilot: %s" % versao if versao else
              "  aviso  plugin dev-ai-kit no Copilot: comandos rodaram, mas a pasta do plugin"
              " nao confirma")
    return False


def mover_cursor(k, origem, destino, aplicar, aviso_previo, feito):
    """Move o clone do Cursor; falha (Cursor aberto segurando arquivo) vira aviso, nao derruba
    o --aplicar. True = algo pendente."""
    if not os.path.isdir(os.path.join(origem, ".git")):
        return False
    if not aplicar:
        print("  %s" % aviso_previo)
        return True
    if os.path.exists(destino):
        k.aviso("%s ja existe; o clone do Cursor ficou em %s" % (destino, origem))
        return True
    try:
        if not os.path.isdir(os.path.dirname(destino)):
            os.makedirs(os.path.dirname(destino))
        shutil.move(origem, destino)
    except OSError as e:
        k.aviso("nao deu para mover %s (feche o Cursor e rode de novo): %s" % (origem, e))
        return True
    print("  %s" % feito)
    return False


def tirar_cursor(k, aplicar, motivo):
    """O clone nativo do Cursor vai para o backup. True = algo pendente."""
    return mover_cursor(k, pasta_cursor(k), os.path.join(k.BACKUP, "cursor-dev-ai-kit"), aplicar,
                        "sai    plugin dev-ai-kit nativo do Cursor (%s)" % motivo,
                        "saiu   plugin dev-ai-kit nativo do Cursor (%s)" % motivo)


def instalar_cursor(k, m, aplicar):
    """Clone do repositorio publico na tag, como plugin local do Cursor, que so instala
    plugin de marketplace pela tela: pasta em plugins/local com o .cursor-plugin/plugin.json.
    So quando o Cursor nao importa o plugin do Claude (cursor_importa_do_claude)."""
    o = m.get("plugin_origem")
    if not o or k.desligada(m, PECA):
        return False
    # na previa o Claude ainda nao instalou; no --aplicar ele instala antes, e o Cursor importa
    if cursor_importa_do_claude(k, m) or (
            not aplicar and k.tem(m, "claude")
            and importa_sem_clone(importacao_cursor(k), bool(estado_cursor(k)[0]))):
        return tirar_cursor(k, aplicar, "o Cursor importa o do Claude; para usar o clone,"
                                        " desligue a importacao de terceiros no Cursor")
    if em_dia(o, k, "cursor"):
        return False
    pasta = pasta_cursor(k)
    if os.path.isdir(pasta) and not os.path.isdir(os.path.join(pasta, ".git")):
        k.aviso("%s existe e nao e um clone; plugin dev-ai-kit do Cursor nao mexido" % pasta)
        return False
    if not aplicar:
        _anunciar(o, "Cursor", estado_cursor(k)[0])
        return True
    if o["tipo"] == "local" and nao_commitado(k):
        k.aviso("o Cursor le o clone pelo git: commite plugin/ e os manifestos para ele ver"
                " a mudanca")
    url = url_cursor(o)
    # da pasta local vale o HEAD do clone; do GitHub, a tag
    ref = "HEAD" if o["tipo"] == "local" else o["ref"]
    if os.path.isdir(pasta):
        # --force: o clone feito do --plugin-local traz as tags do clone de desenvolvimento,
        # e uma delas pode apontar para outro commit que a do GitHub
        busca = ["fetch", "-q", "--force", "--depth", "1", "origin"] + (
            [ref] if o["tipo"] == "local" else ["tag", ref])
        ok = (k.run(["git", "-C", pasta, "remote", "set-url", "origin", url], "git remote do"
                    " plugin do Cursor")
              and k.run(["git", "-C", pasta] + busca, "git fetch do plugin do Cursor")
              and k.run(["git", "-C", pasta, "checkout", "-q",
                         "FETCH_HEAD" if o["tipo"] == "local" else ref],
                        "git checkout do plugin do Cursor"))
    else:
        if not os.path.isdir(os.path.dirname(pasta)):
            os.makedirs(os.path.dirname(pasta))
        # clone de pasta local ignora --depth e avisa: so o do GitHub e raso
        ok = k.run(["git", "clone", "-q"]
                   + ([] if o["tipo"] == "local" else ["--depth", "1", "--branch", ref])
                   + [url, pasta],
                   "git clone do plugin do Cursor")
    if ok:
        print("  ok     plugin dev-ai-kit no Cursor: %s (recarregue a janela do Cursor)"
              % estado_cursor(k)[0])
    return False


def instalar(k, m, aplicar):
    """Leva o plugin de cada ferramenta presente a origem pedida. True = algo pendente."""
    pendente = False
    if k.tem(m, "claude"):
        pendente = instalar_claude(k, m, aplicar) or pendente
    if k.tem(m, "codex"):
        pendente = instalar_codex(k, m, aplicar) or pendente
    if k.tem(m, "copilot"):
        pendente = instalar_copilot(k, m, aplicar) or pendente
    if k.tem(m, "cursor"):
        pendente = instalar_cursor(k, m, aplicar) or pendente
    return pendente


# ------------------------------------------------------------------ ligar e desligar

def ajustar(k, m, aplicar, religar=False):
    """Leva o plugin do Codex, do Copilot e do Cursor ao estado da peca; o do Claude vai pelo
    settings_mesclado. Ligado, so mexe com religar, como o ajustar_superpowers."""
    ligado = not k.desligada(m, PECA)
    if ligado and not religar:
        return False
    pendente = False
    # com a importacao ligada, religar o clone o poria ao lado do importado do Claude
    if k.tem(m, "cursor") and not (ligado and cursor_importa_do_claude(k, m)):
        if ligado:
            pendente = mover_cursor(k, pasta_cursor_desligada(k), pasta_cursor(k), aplicar,
                                    "liga   plugin dev-ai-kit nativo do Cursor",
                                    "ligado plugin dev-ai-kit nativo do Cursor")
        else:
            pendente = mover_cursor(k, pasta_cursor(k), pasta_cursor_desligada(k), aplicar,
                                    "deslig plugin dev-ai-kit nativo do Cursor",
                                    "deslig plugin dev-ai-kit nativo do Cursor (clone guardado"
                                    " fora de plugins/)")
    cfg = os.path.join(k.CODEX, "config.toml")
    if k.tem(m, "codex") and os.path.isfile(cfg):
        with open(cfg, encoding="utf-8", newline="") as f:
            novo = k.codex_toml_plugin(f.read(), ID, ligado)
        if novo is not None:
            pendente = True
            print("  %-6s plugin dev-ai-kit no Codex" % ("liga" if ligado else "deslig"))
            if aplicar:
                k.backup(cfg, "codex/config.toml")
                with open(cfg, "w", encoding="utf-8", newline="") as f:
                    f.write(novo)
    exe = k.copilot_exe() if k.tem(m, "copilot") else None
    if exe:
        atual = k.copilot_plugin_ligado(exe, ID)
        if atual is not None and atual != ligado:
            pendente = True
            print("  %-6s plugin dev-ai-kit no Copilot" % ("liga" if ligado else "deslig"))
            if aplicar:
                k.run([exe, "plugin", "enable" if ligado else "disable", ID], "copilot plugin")
    return pendente
