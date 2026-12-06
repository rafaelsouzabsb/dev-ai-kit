# -*- coding: utf-8 -*-
"""Extras: pecas de terceiros instaladas a partir do extras.json, com commit fixo.

O codigo de terceiros e baixado na hora da instalacao e nunca entra no repositorio: o
pacote publico gerado daqui nao pode redistribui-lo. Toda funcao recebe o modulo do
instalador como `k`.
"""
import glob
import hashlib
import json
import os
import posixpath
import re
import shutil
import subprocess
import tarfile
import tempfile
import time
import urllib.request

import plataforma

TIPOS = ("skill", "rea", "tarefa")
# tarefa que o app do Claude ja agenda por conta propria: rodar as duas duplica o relatorio
TAREFA_DO_APP = {"curadoria": "curadoria-mensal-cofre"}
SKILL_REA = "reverse-engineer-anything"
LICENCAS = ("LICENSE", "LICENSE.md", "LICENSE.txt", "COPYING")


def ler_manifesto(k):
    return k.ler_json(os.path.join(k.REPO, "extras.json")).get("extras", [])


def url_tar(repo, commit):
    return "https://codeload.github.com/%s/tar.gz/%s" % (repo, commit)


def baixar(repo, commit):
    fd, caminho = tempfile.mkstemp(suffix=".tar.gz")
    try:
        with os.fdopen(fd, "wb") as f, urllib.request.urlopen(url_tar(repo, commit),
                                                               timeout=60) as r:
            shutil.copyfileobj(r, f)
    except Exception:
        os.remove(caminho)
        raise
    return caminho


class PastaAusente(ValueError):
    pass


def _caminho_relativo(caminho):
    return "" if caminho in ("", "(raiz)") else caminho.strip("/")


RESERVADOS = {"CON", "PRN", "AUX", "NUL"} | {"%s%d" % (p, i) for p in ("COM", "LPT")
                                             for i in range(1, 10)}


def _validar_nome(parte, membro):
    """Nome que o Windows trataria de outro jeito: ':' e drive ou fluxo alternativo do NTFS,
    nome reservado e um dispositivo, e ponto ou espaco no fim some ao gravar."""
    if (not parte or ":" in parte or parte.split(".")[0].upper() in RESERVADOS
            or parte[-1] in ". "):
        raise ValueError("nome invalido no Windows no tar: %s" % membro)


def _membros(tar):
    """(relativo sem a pasta <repo>-<sha>/, membro) de tudo que nao e pasta. Recusa o tar
    inteiro se algum membro sair da pasta: nada e gravado nesse caso."""
    saida = []
    for mb in tar.getmembers():
        nome = mb.name.replace("\\", "/")
        partes = nome.split("/")
        if nome.startswith("/") or (len(partes[0]) > 1 and partes[0][1] == ":") or ".." in partes:
            raise ValueError("membro fora da pasta no tar: %s" % mb.name)
        if not mb.isdir() and len(partes) > 1:
            saida.append((posixpath.normpath("/".join(partes[1:])), mb))
    return saida


def extrair_pasta(tar_gz, caminho, destino):
    """Extrai `caminho` (vazio ou "(raiz)" = o repo inteiro) para `destino`; devolve os
    arquivos gravados, relativos a `destino`."""
    caminho = _caminho_relativo(caminho)
    with tarfile.open(tar_gz, "r:gz") as tar:
        membros = _membros(tar)
        prefixo = caminho + "/" if caminho else ""
        escolhidos = [(rel[len(prefixo):], mb) for rel, mb in membros if rel.startswith(prefixo)]
        if not escolhidos:
            raise PastaAusente("pasta %s nao existe no tar" % caminho)
        # link fora da pasta escolhida e normal (o mattpocock/skills tem AGENTS.md -> CLAUDE.md
        # na raiz) e nunca e gravado; dentro dela, recusa
        base = os.path.abspath(destino)
        vistos, alvos = set(), []
        for rel, mb in escolhidos:
            if mb.issym() or mb.islnk():
                raise ValueError("link no tar: %s" % mb.name)
            if not mb.isfile():
                raise ValueError("membro que nao e arquivo no tar: %s" % mb.name)
            for parte in rel.split("/"):
                _validar_nome(parte, mb.name)
            # Windows e macOS nao distinguem maiuscula: dois membros iriam para o mesmo arquivo
            if rel.lower() in vistos:
                raise ValueError("nome repetido no tar (so muda maiuscula): %s" % mb.name)
            vistos.add(rel.lower())
            alvo = os.path.abspath(os.path.join(destino, *rel.split("/")))
            if os.path.commonpath([base, alvo]) != base:
                raise ValueError("membro fora da pasta no tar: %s" % mb.name)
            alvos.append((rel, mb, alvo))
        gravados = []
        for rel, mb, alvo in alvos:
            os.makedirs(os.path.dirname(alvo), exist_ok=True)
            with open(alvo, "wb") as f:
                f.write(tar.extractfile(mb).read())
            gravados.append(rel)
    return gravados


def copiar_licenca(tar_gz, destino):
    """O MIT exige o aviso junto da copia: a licenca da raiz do repo vai para a pasta da
    skill, a nao ser que a pasta ja traga a dela."""
    if any(os.path.isfile(os.path.join(destino, n)) for n in LICENCAS):
        return
    with tarfile.open(tar_gz, "r:gz") as tar:
        raiz = {rel: mb for rel, mb in _membros(tar) if "/" not in rel and mb.isfile()}
        for nome in LICENCAS:
            if nome in raiz:
                with open(os.path.join(destino, nome), "wb") as f:
                    f.write(tar.extractfile(raiz[nome]).read())
                return


def assinatura_pasta(pasta):
    h = hashlib.sha1()
    for rel in sorted(_arquivos(pasta)):
        h.update(rel.encode("utf-8") + b"\0")
        with open(os.path.join(pasta, *rel.split("/")), "rb") as f:
            h.update(f.read())
        h.update(b"\0")
    return h.hexdigest()


def _arquivos(pasta):
    saida = []
    for raiz, _, arqs in os.walk(pasta):
        for a in arqs:
            saida.append(os.path.relpath(os.path.join(raiz, a), pasta).replace(os.sep, "/"))
    return saida


def destinos_skill(k, m, nome):
    destinos = []
    if k.tem(m, "claude"):
        destinos.append(os.path.join(k.CLAUDE, "skills", nome))
    if any(k.tem(m, f) for f in ("codex", "cursor", "copilot")):
        destinos.append(os.path.join(k.AGENTS_SKILLS, nome))
    return destinos


def _destinos(k, m, extra):
    if extra["tipo"] == "tarefa":
        return []
    if extra["tipo"] == "rea":
        # o MCP so e registrado no Claude; a skill sem ele nao serve a outras ferramentas
        return [os.path.join(k.CLAUDE, "skills", SKILL_REA)] if k.tem(m, "claude") else []
    return destinos_skill(k, m, extra["nome"])


def _marca(extra):
    """(chave no estado, valor do manifesto) que diz em que versao o extra deve estar."""
    if extra["tipo"] == "tarefa":
        return ("agenda", "dia %d %s" % (extra["dia"], extra["hora"]))
    return ("versao", extra["versao"]) if extra["tipo"] == "rea" else ("commit", extra["commit"])


def rotulo_marca(extra, valor):
    return (valor or "?") if extra["tipo"] in ("rea", "tarefa") else (valor or "?")[:7]


def estado_extra(k, ident):
    return k.ler_estado().get("extras", {}).get(ident, {})


def gravar_estado_extra(k, ident, entrada):
    est = k.ler_estado()
    est.setdefault("extras", {})[ident] = entrada
    k.gravar(k.ESTADO, json.dumps(est, indent=2, sort_keys=True) + "\n")


def _rotulo(k, ident, destino):
    lado = "claude" if destino.startswith(k.CLAUDE + os.sep) else "agents"
    return "/".join(("extras", ident, lado))


def backup_pasta(k, ident, destino, original=False):
    bases = [k.BACKUP] + ([k.BACKUP_ORIGINAL] if original else [])
    for base in bases:
        copia = os.path.join(base, *_rotulo(k, ident, destino).split("/"))
        if os.path.isdir(destino) and not os.path.exists(copia):
            shutil.copytree(destino, copia)


def _resumo_diff(atual, novo):
    a, n = set(_arquivos(atual)), set(_arquivos(novo))

    def conteudo(pasta, rel):
        with open(os.path.join(pasta, *rel.split("/")), "rb") as f:
            return f.read()
    mudados = sorted(r for r in a & n if conteudo(atual, r) != conteudo(novo, r))
    linhas = []
    for sinal, lista in (("+", sorted(n - a)), ("-", sorted(a - n)), ("~", mudados)):
        if lista:
            linhas.append("%s %s" % (sinal, ", ".join(lista[:8]) + (" ..." if len(lista) > 8 else "")))
    return linhas or ["mesmo conteudo"]


def _plano(k, m, extra, entrada):
    """(destino, acao) de cada destino; acao: novo, muda, troca, adotar, ou None."""
    assinaturas = entrada.get("assinaturas", {})
    recusados = entrada.get("adotado", {})
    chave, valor = _marca(extra)
    plano = []
    for destino in _destinos(k, m, extra):
        if not os.path.isdir(destino):
            plano.append((destino, "novo"))
        elif destino in assinaturas:
            if assinatura_pasta(destino) != assinaturas[destino]:
                if m.get("forcar"):
                    plano.append((destino, "troca"))
                else:
                    k.aviso("EDITADO NA MAQUINA  extra %s (%s); --forcar troca pela versao"
                            " do manifesto" % (extra["id"], destino))
                    plano.append((destino, None))
            elif entrada.get(chave) != valor:
                plano.append((destino, "muda"))
            else:
                plano.append((destino, None))
        elif m.get("forcar"):
            plano.append((destino, "troca"))
        elif recusados.get(destino) is False:
            plano.append((destino, None))
        else:
            plano.append((destino, "adotar"))
    return plano


mover = os.replace
ESPERA_RENAME = (30, 0.1)


def _mover_com_espera(origem, destino):
    """Antivirus e indexador do Windows abrem o arquivo recem-copiado para varrer; enquanto o
    handle vive, renomear a pasta que o contem da acesso negado (mesmo com FILE_SHARE_DELETE).
    O handle solta em milissegundos, mas na maquina carregada demora: espera antes de desistir."""
    tentativas, pausa = ESPERA_RENAME
    for i in range(tentativas):
        try:
            return mover(origem, destino)
        except PermissionError:
            if i == tentativas - 1:
                raise
            time.sleep(pausa)


def trocar_pasta(origem, destino):
    """Copia origem para destino trocando a pasta inteira por rename, sem meio-termo. A obra
    fica fora da pasta skills (que as ferramentas leem) e no mesmo volume, para o rename
    valer; o que sobrar dela nunca e carregado como skill."""
    skills = os.path.dirname(destino)
    os.makedirs(skills, exist_ok=True)
    obra = tempfile.mkdtemp(prefix=".dev-ai-setup-extras-", dir=os.path.dirname(skills))
    novo, velho = os.path.join(obra, "novo"), os.path.join(obra, "velho")
    try:
        shutil.copytree(origem, novo)
        if os.path.isdir(destino):
            _mover_com_espera(destino, velho)
        try:
            _mover_com_espera(novo, destino)
        except OSError:
            if os.path.isdir(velho):
                _mover_com_espera(velho, destino)
            raise
    finally:
        shutil.rmtree(obra, ignore_errors=True)


def _gravar_entrada(k, ident, entrada):
    limpa = dict(entrada)
    if not limpa.get("adotado"):
        limpa.pop("adotado", None)
    gravar_estado_extra(k, ident, limpa)


def _mostrar_plano(extra, plano):
    ident, rotulo = extra["id"], rotulo_marca(extra, _marca(extra)[1])
    for destino, acao in plano:
        if acao == "adotar":
            print("  fora   extra %s: %s ja existe, fora do kit (o --aplicar pergunta se"
                  " troca pela versao %s)" % (ident, destino, rotulo))
        else:
            print("  %-6s extra %s -> %s (%s)" % (acao, ident, destino, rotulo))


def _aplicar_plano(k, m, extra, plano, stage, entrada):
    """Troca cada destino do plano pela pasta `stage`, perguntando antes de adotar o que ja
    existe. Devolve (mudou, todos, entrada); a marca de versao so avanca com todos os
    destinos trocados, senao o que ficou na versao antiga pareceria em dia no proximo
    --aplicar."""
    ident = extra["id"]
    chave, valor = _marca(extra)
    rotulo = rotulo_marca(extra, valor)
    entrada = dict(entrada)
    entrada["assinaturas"] = dict(entrada.get("assinaturas", {}))
    entrada["adotado"] = dict(entrada.get("adotado", {}))
    mudou, todos = False, True
    for destino, acao in plano:
        if acao == "adotar":
            print("  extra %s: %s ja existe, fora do kit. Diferenca para a versao %s:" % (
                ident, destino, rotulo))
            for linha in _resumo_diff(destino, stage):
                print("         " + linha)
            # o --sim nao alcanca a troca; sem terminal nao e recusa, o proximo --aplicar pergunta
            resposta = k.perguntar_sn("Trocar %s pela versao do manifesto (%s)?" % (destino,
                                                                                    rotulo))
            if resposta is None:
                k.aviso("extra %s: sem terminal, troca de %s nao decidida; rode --aplicar num"
                        " terminal" % (ident, destino))
                todos = False
                continue
            if not resposta:
                entrada["adotado"][destino] = False
                _gravar_entrada(k, ident, entrada)
                print("  ficou  extra %s (%s, fora do kit)" % (ident, destino))
                continue
        try:
            backup_pasta(k, ident, destino, original=destino not in entrada["assinaturas"])
            trocar_pasta(stage, destino)
        except OSError as e:
            k.falha("extra %s: nao consegui gravar %s (%s); a versao anterior ficou" % (
                ident, destino, e))
            todos = False
            continue
        # estado gravado a cada destino: se o proximo falhar, este nao vira "fora do kit"
        entrada["assinaturas"][destino] = assinatura_pasta(destino)
        entrada["adotado"].pop(destino, None)
        _gravar_entrada(k, ident, entrada)
        mudou = True
        print("  ok     extra %s -> %s (%s)" % (ident, destino, rotulo))
    if todos:
        entrada[chave] = valor
        _gravar_entrada(k, ident, entrada)
    return mudou, todos, entrada


def instalar_skill(k, m, extra, aplicar, baixar=baixar):
    """Instala o extra nos destinos das ferramentas; devolve True se ha (ou houve) mudanca."""
    ident, sha7 = extra["id"], extra["commit"][:7]
    entrada = estado_extra(k, ident)
    plano = [(d, a) for d, a in _plano(k, m, extra, entrada) if a]
    if not plano:
        return False
    if not aplicar:
        _mostrar_plano(extra, plano)
        return True
    url = url_tar(extra["repo"], extra["commit"])
    tmp = tempfile.mkdtemp()
    tar = None
    try:
        try:
            tar = baixar(extra["repo"], extra["commit"])
        except Exception as e:
            k.falha("extra %s: download de %s falhou (%s)" % (ident, url, e))
            return False
        stage = os.path.join(tmp, ident)
        try:
            extrair_pasta(tar, extra.get("caminho", ""), stage)
            copiar_licenca(tar, stage)
        except PastaAusente:
            k.falha("extra %s: pasta %s nao existe no commit %s de %s" % (
                ident, extra.get("caminho") or "(raiz)", sha7, extra["repo"]))
            return False
        except (ValueError, tarfile.TarError, OSError) as e:
            k.falha("extra %s: tar de %s recusado (%s); nada foi gravado" % (ident, url, e))
            return False
        return _aplicar_plano(k, m, extra, plano, stage, entrada)[0]
    finally:
        if tar and os.path.isfile(tar):
            os.remove(tar)
        shutil.rmtree(tmp, ignore_errors=True)


def _rodar(cmd, timeout=60, env=None):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=timeout, env=env)
    except (OSError, subprocess.TimeoutExpired):
        return None


def _tupla(texto):
    achou = re.match(r"v?(\d+)\.(\d+)\.(\d+)", texto.strip())
    return tuple(int(x) for x in achou.groups()) if achou else None


_COMPARADOR = re.compile(r"^(\^|>=|<=|>|<|=)?v?(\d+)(?:\.(\d+))?(?:\.(\d+))?$")


def _confere(versao, termo):
    achou = _COMPARADOR.match(termo)
    if not achou:
        return False
    op, partes = achou.group(1) or "=", tuple(int(x or 0) for x in achou.groups()[1:])
    if op == "^":
        maior, menor, ajuste = partes
        teto = ((maior + 1, 0, 0) if maior else (0, menor + 1, 0) if menor
                else (0, 0, ajuste + 1))
        return partes <= versao < teto
    return {"=": versao == partes, ">=": versao >= partes, "<=": versao <= partes,
            ">": versao > partes, "<": versao < partes}[op]


def satisfaz(versao, faixa):
    """Faixa no estilo do `engines.node` do npm: `^x.y.z`, `>=`, `>`, `<`, `<=`, `=`, termos
    separados por espaco (E) e alternativas por `||` (OU)."""
    for alternativa in faixa.split("||"):
        termos = alternativa.split()
        if termos and all(_confere(versao, t) for t in termos):
            return True
    return False


def _ordem_nvm(caminho):
    achou = re.findall(r"v(\d+)\.(\d+)\.(\d+)", caminho)
    return tuple(int(x) for x in achou[-1]) if achou else (0, 0, 0)


def candidatos_node():
    """Node do PATH primeiro, depois os do nvm, do mais novo para o mais velho."""
    achados = [shutil.which("node")]
    if os.name == "nt":
        base = os.environ.get("APPDATA")
        padrao = os.path.join(base, "nvm", "v*", "node.exe") if base else None
    else:
        padrao = os.path.expanduser("~/.nvm/versions/node/*/bin/node")
    if padrao:
        achados += sorted(glob.glob(padrao), key=_ordem_nvm, reverse=True)
    return [c for c in achados if c]


def node_compativel(faixa, candidatos=None):
    """Caminho do primeiro `node` cuja versao satisfaz a faixa, ou None."""
    vistos = set()
    for caminho in candidatos_node() if candidatos is None else candidatos:
        real = os.path.normcase(os.path.realpath(caminho))
        if real in vistos:
            continue
        vistos.add(real)
        r = _rodar([caminho, "--version"])
        versao = _tupla(r.stdout) if r is not None and r.returncode == 0 else None
        if versao and satisfaz(versao, faixa):
            return caminho
    return None


def _npm(node):
    return os.path.join(os.path.dirname(node), "npm.cmd" if os.name == "nt" else "npm")


def _env_node(k, node):
    """O script do npm no POSIX chama `env node`: sem o Node escolhido na frente do PATH ele
    rodaria (e compilaria dependencias) com outro."""
    env = dict(k.AMBIENTE_SUB)
    env["PATH"] = os.path.dirname(node) + os.pathsep + env.get("PATH", "")
    return env


def raiz_global(k, node):
    """Pasta node_modules global do npm daquele Node, ou None."""
    r = _rodar([_npm(node), "root", "-g"], env=_env_node(k, node))
    saida = r.stdout.strip() if r is not None and r.returncode == 0 else ""
    return saida or None


def _pacote_json(pasta):
    try:
        with open(os.path.join(pasta, "package.json"), encoding="utf-8") as f:
            dados = json.load(f)
        return dados if isinstance(dados, dict) else {}
    except (OSError, ValueError):
        return {}


def versao_pacote(pasta):
    return _pacote_json(pasta).get("version")


def entrada_mcp(pasta):
    """Arquivo que o `bin` do pacote aponta (o que o MCP roda), ou None."""
    bin_ = _pacote_json(pasta).get("bin")
    if isinstance(bin_, dict):
        bin_ = bin_.get("rea-agents") or next(iter(bin_.values()), None)
    return os.path.join(pasta, *bin_.split("/")) if isinstance(bin_, str) else None


def mcp_registrado(k, nome="rea"):
    """True ou False; None se o ~/.claude.json nao pode ser lido."""
    try:
        return nome in k.ler_json(k.CLAUDE_JSON, {}).get("mcpServers", {})
    except (ValueError, OSError):
        return None


def _preparar_skill_rea(pacote, stage):
    shutil.copytree(os.path.join(pacote, "skills", SKILL_REA), stage)
    if not any(os.path.isfile(os.path.join(stage, n)) for n in LICENCAS):
        for nome in LICENCAS:
            if os.path.isfile(os.path.join(pacote, nome)):
                shutil.copy(os.path.join(pacote, nome), os.path.join(stage, nome))
                break


def instalar_rea(k, m, extra, aplicar):
    """Pacote npm com o Node que satisfaz a faixa, skill do pacote e MCP no Claude. True se ha
    (ou houve) mudanca."""
    if not k.tem(m, "claude"):
        return False
    ident, versao = extra["id"], extra["versao"]
    node = node_compativel(extra["node"])
    if not node:
        k.aviso("REA precisa de Node %s e nao achei um (PATH e nvm). Instale um (nvm install 24"
                " ou nodejs.org) e rode --aplicar de novo" % extra["node"])
        return False
    raiz = raiz_global(k, node)
    if not raiz:
        k.falha("extra %s: `npm root -g` falhou com o npm de %s" % (ident, node))
        return False
    pacote = os.path.join(raiz, extra["pacote"])
    mudou = False
    if versao_pacote(pacote) != versao:
        cmd = [_npm(node), "install", "-g", "%s@%s" % (extra["pacote"], versao)]
        if not aplicar:
            print("  novo   extra %s: %s (Node %s)" % (ident, " ".join(cmd), node))
            return True
        if not k.run(cmd, "npm install -g %s@%s" % (extra["pacote"], versao), timeout=1800,
                     env=_env_node(k, node)):
            return False
        if versao_pacote(pacote) != versao:
            k.falha("extra %s: o npm terminou mas %s nao esta em %s" % (ident, extra["pacote"],
                                                                      pacote))
            return False
        mudou = True
    entrada = estado_extra(k, ident)
    plano = [(d, a) for d, a in _plano(k, m, extra, entrada) if a]
    pendente = bool(plano)
    if plano and not aplicar:
        _mostrar_plano(extra, plano)
    elif plano:
        tmp = tempfile.mkdtemp()
        try:
            stage = os.path.join(tmp, SKILL_REA)
            try:
                _preparar_skill_rea(pacote, stage)
            except OSError as e:
                k.falha("extra %s: skill do pacote ilegivel (%s)" % (ident, e))
            else:
                mudou = _aplicar_plano(k, m, extra, plano, stage, entrada)[0] or mudou
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    if mcp_registrado(k) is False:
        entrada_do_mcp = entrada_mcp(pacote)
        if not entrada_do_mcp:
            k.falha("extra %s: pacote sem bin em %s; MCP rea nao registrado" % (ident, pacote))
            return mudou if aplicar else pendente
        cmd = ["mcp", "add", "--scope", "user", "rea", "--", node, entrada_do_mcp, "mcp"]
        if not aplicar:
            print("  novo   MCP rea no Claude (claude %s)" % " ".join(cmd))
            return True
        claude = shutil.which("claude")
        if not claude:
            k.aviso("MCP rea ausente; falta o claude. Depois rode:\n         claude "
                    + " ".join(cmd))
        elif k.run([claude] + cmd, "claude mcp add rea"):
            print("  ok     MCP rea no Claude")
            mudou = True
    return mudou if aplicar else pendente


def tarefa_agendada(k, extra):
    """True/False conforme o agendador do sistema; so le."""
    nome = extra["id"]
    r = _rodar(plataforma.consultar_agendada(nome), env=k.AMBIENTE_SUB)
    if r is None:
        return False
    return plataforma.agendada(nome, r.returncode, r.stdout)


def comando_da_tarefa(k, extra):
    """Texto do agendador que diz o que a tarefa roda (so leitura), ou None se nao deu para
    ler. No Windows e o XML da tarefa: a saida em lista tem rotulos traduzidos."""
    nome = extra["id"]
    sistema = plataforma.atual()
    if sistema == plataforma.MAC:
        try:
            return k.ler(os.path.join(k.LAUNCHAGENTS, plataforma.identificador(nome) + ".plist"))
        except OSError:
            return None
    comando = (["schtasks", "/Query", "/TN", plataforma.identificador(nome), "/XML"]
               if sistema == plataforma.WINDOWS else ["crontab", "-l"])
    r = _rodar(comando, env=k.AMBIENTE_SUB)
    return r.stdout if r is not None and r.returncode == 0 else None


def tarefa_usa_o_lancador(k, extra):
    """True/False se a tarefa agendada aponta para o lancador atual (que precisa existir);
    None se o comando dela nao pode ser lido."""
    if not os.path.isfile(k.LANCADOR):
        return False
    texto = comando_da_tarefa(k, extra)
    if texto is None or not k.LANCADOR.isascii():
        return None
    limpo = texto.replace('"', "").replace("&amp;", "&")
    if plataforma.atual() == plataforma.WINDOWS:
        return k.LANCADOR.lower() in limpo.lower()
    return k.LANCADOR in limpo


def _argv_tarefa(k, extra):
    return [k.LANCADOR, extra["script"]]


def _agendar(k, extra):
    nome = extra["id"]
    plano = plataforma.agendar_mensal(nome, _argv_tarefa(k, extra), extra["dia"], extra["hora"],
                                      agentes=k.LAUNCHAGENTS)
    rotulo = "agendar %s" % nome
    if isinstance(plano, list):
        return all(k.run(c, rotulo, timeout=60) for c in plano)
    if "arquivo" in plano:
        k.gravar(plano["arquivo"], plano["texto"])
        return all(k.run(c, rotulo, timeout=60) for c in plano["comandos"])
    atual = _rodar(["crontab", "-l"], env=k.AMBIENTE_SUB)
    texto = atual.stdout if atual is not None and atual.returncode == 0 else ""
    return _gravar_crontab(k, plataforma.crontab_com(texto, plano["linha"], plano["marca"]),
                           rotulo)


def _gravar_crontab(k, texto, rotulo):
    fd, caminho = tempfile.mkstemp(suffix=".cron")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(texto)
        return k.run(["crontab", caminho], rotulo, timeout=60)
    finally:
        os.remove(caminho)


def _desagendar(k, extra):
    nome = extra["id"]
    plano = plataforma.desagendar(nome, agentes=k.LAUNCHAGENTS)
    rotulo = "desagendar %s" % nome
    if isinstance(plano, list):
        return all(k.run(c, rotulo, timeout=60) for c in plano)
    if "arquivo" in plano:
        ok = all(k.run(c, rotulo, timeout=60) for c in plano["comandos"])
        if ok and os.path.isfile(plano["arquivo"]):
            os.remove(plano["arquivo"])
        return ok
    atual = _rodar(["crontab", "-l"], env=k.AMBIENTE_SUB)
    texto = atual.stdout if atual is not None and atual.returncode == 0 else ""
    return _gravar_crontab(k, plataforma.crontab_sem(texto, plano["marca"]), rotulo)


def instalar_tarefa(k, m, extra, aplicar):
    """Agenda a tarefa mensal no agendador do sistema. True se ha (ou houve) mudanca."""
    if not m.get("sc"):
        return False
    app = TAREFA_DO_APP.get(extra["id"])
    if app and os.path.isdir(os.path.join(k.CLAUDE, "scheduled-tasks", app)):
        k.aviso("a tarefa %s do app do Claude faz o mesmo que a curadoria do kit; apague-a no app"
                " (Claude, Scheduled tasks) para o relatorio nao sair duas vezes. O kit nao mexe"
                " nela" % app)
    ident = extra["id"]
    if plataforma.atual() == plataforma.LINUX and not shutil.which("crontab"):
        k.aviso("tarefa %s nao agendada: falta o comando crontab (instale o cron e rode"
                " --aplicar de novo)" % ident)
        return False
    if tarefa_agendada(k, extra):
        return False
    rotulo = "dia %d as %s" % (extra["dia"], extra["hora"])
    if not aplicar:
        print("  novo   tarefa %s (%s, %s)" % (ident, rotulo, extra["script"]))
        return True
    if not _agendar(k, extra):
        return False
    entrada = dict(estado_extra(k, ident))
    entrada[_marca(extra)[0]] = _marca(extra)[1]
    gravar_estado_extra(k, ident, entrada)
    print("  ok     tarefa %s agendada (%s)" % (ident, rotulo))
    return True


def usa_lancador(k, m):
    """True se uma tarefa agendada aceita roda pelo lancador (no Windows ele so existe quando
    alguem precisa dele)."""
    escolhidos = k.ler_estado().get("extras", {})
    return bool(m.get("sc")) and any(
        e.get("tipo") == "tarefa" and escolhidos.get(e["id"], {}).get("aceito")
        and not k.desligada(m, e["id"]) for e in ler_manifesto(k))


def _instalar(k, m, extra, aplicar):
    if extra["tipo"] == "tarefa":
        return instalar_tarefa(k, m, extra, aplicar)
    if extra["tipo"] == "rea":
        return instalar_rea(k, m, extra, aplicar)
    return instalar_skill(k, m, extra, aplicar, baixar=baixar)


def instalar_extras(k, m, aplicar):
    """Instala os extras aceitos (a escolha fica no estado do kit)."""
    escolhidos = k.ler_estado().get("extras", {})
    pendente = False
    for extra in ler_manifesto(k):
        if (extra.get("tipo") in TIPOS and escolhidos.get(extra["id"], {}).get("aceito")
                and not k.desligada(m, extra["id"])):
            pendente = _instalar(k, m, extra, aplicar) or pendente
    return pendente


def remover_extras(k):
    """Tira as pastas de extra cuja assinatura bate com a gravada; editadas ficam. Tarefas
    agendadas pelo kit saem do agendador."""
    escolhidos = k.ler_estado().get("extras", {})
    for extra in ler_manifesto(k):
        if (extra.get("tipo") == "tarefa" and escolhidos.get(extra["id"], {}).get("agenda")
                and tarefa_agendada(k, extra) and _desagendar(k, extra)):
            print("  saiu   tarefa %s do agendador" % extra["id"])
    for ident, entrada in sorted(escolhidos.items()):
        for destino, sig in sorted(entrada.get("assinaturas", {}).items()):
            if not os.path.isdir(destino):
                continue
            if assinatura_pasta(destino) != sig:
                print("  ficou  extra %s (%s, editado na maquina)" % (ident, destino))
                continue
            backup_pasta(k, ident, destino)
            shutil.rmtree(destino)
            print("  saiu   extra %s (%s)" % (ident, destino))


def _estado_do_extra(k, m, extra, entrada):
    if k.desligada(m, extra["id"]):
        return "desligado"
    if extra["tipo"] == "tarefa":
        return "instalado" if tarefa_agendada(k, extra) else "pendente"
    destinos = _destinos(k, m, extra)
    if destinos and all(os.path.isdir(d) for d in destinos) and entrada.get(_marca(extra)[0]):
        return "instalado"
    return "pendente"


def _oferecido(m, extra):
    """A tarefa agendada roda o script do cofre: sem o segundo cerebro nao ha o que agendar."""
    return extra.get("tipo") in TIPOS and (extra["tipo"] != "tarefa" or bool(m.get("sc")))


def linhas_status(k, m):
    """Uma linha por extra aceito (so os tipos que o kit ja instala)."""
    escolhidos = k.ler_estado().get("extras", {})
    linhas = []
    for extra in ler_manifesto(k):
        entrada = escolhidos.get(extra["id"], {})
        if (extra.get("tipo") not in TIPOS or not entrada.get("aceito")
                or not _oferecido(m, extra)):
            continue
        marca = rotulo_marca(extra, entrada.get(_marca(extra)[0]) or _marca(extra)[1])
        linhas.append("%s %s (%s)" % (extra["id"], marca, _estado_do_extra(k, m, extra, entrada)))
    return linhas or ["nenhum"]


def validar_flags(k, args):
    """Texto do erro das flags de extras, ou None se estao certas."""
    pedidos = [a.split("=", 1)[1] for a in args if a.startswith("--extras=")]
    if pedidos and "--sem-extras" in args:
        return "--extras= e --sem-extras nao combinam"
    validos = [e["id"] for e in ler_manifesto(k)]
    ids = {x.strip() for p in pedidos for x in p.split(",") if x.strip()}
    if pedidos and not ids:
        return "--extras= sem nenhum id (validos: %s)" % ", ".join(validos)
    invalidos = sorted(ids - set(validos))
    if invalidos:
        return "extra desconhecido: %s (validos: %s)" % (", ".join(invalidos), ", ".join(validos))
    return None


def _pergunta(extra):
    return "Instalar o extra %s (%s; licenca %s)?" % (
        extra["id"], extra.get("descricao", "").strip(), extra.get("licenca", "?"))


def escolhidos(k, m, args):
    """Aplica --extras=/--sem-extras, ou pergunta o que ainda nao foi respondido (padrao Nao;
    o --sim nao vale aqui), grava as respostas e devolve os extras aceitos. Extra de tipo que
    o kit ainda nao instala nao e perguntado."""
    manifesto = [e for e in ler_manifesto(k) if _oferecido(m, e)]
    liga = {x.strip() for a in args if a.startswith("--extras=")
            for x in a.split("=", 1)[1].split(",") if x.strip()}
    for extra in ler_manifesto(k):
        entrada = dict(estado_extra(k, extra["id"]))
        if extra["id"] in liga:
            resposta = True
        elif "--sem-extras" in args and extra in manifesto:
            resposta = False
        elif liga or "aceito" in entrada or extra not in manifesto:
            continue
        else:
            # sem terminal nao e recusa: fica sem resposta e o proximo --aplicar pergunta
            resposta = k.perguntar_sn(_pergunta(extra))
            if resposta is None:
                continue
        if entrada.get("aceito") != resposta:
            entrada["aceito"] = resposta
            gravar_estado_extra(k, extra["id"], entrada)
    faltam = sem_escolha(k, m)
    if faltam:
        k.aviso(AVISO_SEM_ESCOLHA % ", ".join(faltam))
    aceitos = k.ler_estado().get("extras", {})
    return [e for e in manifesto if aceitos.get(e["id"], {}).get("aceito")]


AVISO_SEM_ESCOLHA = ("extras nao escolhidos (%s): rode --aplicar num terminal ou use"
                     " --extras=")


def sem_escolha(k, m=None):
    escolhas = k.ler_estado().get("extras", {})
    return [e["id"] for e in ler_manifesto(k)
            if (e.get("tipo") in TIPOS and (m is None or _oferecido(m, e))
                and "aceito" not in escolhas.get(e["id"], {}))]


def tirar_extra(k, ident):
    """Desliga um extra: tira as pastas cuja assinatura bate (com backup); editada fica, com
    aviso. O que saiu perde a assinatura, para o --ligar tratar como instalacao nova."""
    entrada = dict(estado_extra(k, ident))
    extra = next((e for e in ler_manifesto(k) if e["id"] == ident), None)
    if extra and extra.get("tipo") == "tarefa":
        if tarefa_agendada(k, extra) and _desagendar(k, extra):
            print("  saiu   tarefa %s do agendador" % ident)
            entrada.pop(_marca(extra)[0], None)
            _gravar_entrada(k, ident, entrada)
        return
    assinaturas = dict(entrada.get("assinaturas", {}))
    for destino, sig in sorted(assinaturas.items()):
        if not os.path.isdir(destino):
            del assinaturas[destino]
        elif assinatura_pasta(destino) != sig:
            k.aviso("extra %s: %s foi editado na maquina e ficou (apague a pasta se nao a quer)"
                    % (ident, destino))
        else:
            backup_pasta(k, ident, destino)
            shutil.rmtree(destino)
            del assinaturas[destino]
            print("  saiu   extra %s (%s)" % (ident, destino))
    entrada["assinaturas"] = assinaturas
    _gravar_entrada(k, ident, entrada)


def religar_extra(k, m, ident):
    """Reinstala na hora um extra aceito que estava desligado."""
    extra = next((e for e in ler_manifesto(k) if e["id"] == ident), None)
    if not extra or extra.get("tipo") not in TIPOS:
        return
    if not estado_extra(k, ident).get("aceito"):
        k.aviso("extra %s nao foi aceito; rode --aplicar --extras=%s" % (ident, ident))
        return
    _instalar(k, m, extra, True)
