# -*- coding: utf-8 -*-
"""Instalador do dev-ai-setup: orquestrador, /demanda, agente qa e segundo cérebro.

O repositório é a fonte. O instalador renderiza os arquivos para esta máquina
(caminho do cofre e mapa de clientes) e os copia para ~/.claude e para o _SISTEMA
do cofre. Notas do cofre nunca entram nem saem por aqui.

USO
  python instalar.py              mostra o que mudaria, sem gravar
  python instalar.py --diff       idem, com o diff completo de cada arquivo
  python instalar.py --aplicar    grava, com backup de tudo que sobrescreve
  python instalar.py --coletar    traz para o repositório o que foi editado no lugar

  --com-cofre / --sem-cofre       responde de antemão se o segundo cérebro entra
  --forcar                        sobrescreve também o que foi editado na máquina
  --sim                           instala sem perguntar o que falta (CLIs, Node, Playwright);
                                  nao alcanca os extras
  --extras=a,b / --sem-extras     escolhe os extras sem a pergunta (skills de terceiros, REA,
                                  curadoria agendada); --desligar=/--ligar= aceitam o id
  python instalar.py --cliente=nome=pasta[;pasta]   liga pastas a um cliente (nenhum = sem cliente)
                  [--niveis=2]    os projetos ficam dentro de uma pasta por cliente final
  python instalar.py --aplicar --remoto-cofre=URL    sincroniza o cofre com um repositório git
                  privado seu, entre estações (vazio desliga)
  python instalar.py --aplicar --espelho-cofre=PASTA copia cada commit do cofre para outro disco
  python instalar.py --status     versão do kit instalada, plugins, peças desligadas e erros
  python instalar.py --testar-mcp prova que o Context7 responde e que o MarkItDown converte
  python instalar.py --doctor     confere a máquina item a item, sem gravar nada (sai 1 se houver
                  FALHA); com --rede, roda também o teste dos MCP
                  (--aplicar termina com o mesmo doctor; --rede vale nele também)
  python instalar.py --desligar=peca[,peca]   desliga sem desinstalar; --ligar= religa
                  peças: segundo-cerebro, compactacao, orquestrador, superpowers, guarda,
                  plugin (o dev-ai-kit: /demanda, /resumo-sessao e o agente qa)
  python instalar.py --aplicar --plugin-local   instala o plugin do próprio clone, sem tag,
                  para provar uma mudança antes do --publicar
  python instalar.py --remover    desfaz a instalação (pergunta antes; o cofre fica)
  python instalar.py --gerar      regenera /demanda, /resumo-sessao e qa a partir de fontes/
  python instalar.py --empacotar  zip para compartilhar, sem histórico nem dados pessoais
  python instalar.py --publicar   leva o mesmo pacote para o repositório público (pergunta antes)
  python instalar.py --publicar-web  leva web/ para o gist público da instalação por um comando
O Superpowers fica fixo em SUPERPOWERS_REF, no Claude e no Codex. Para atualizar,
troque a constante, rode os testes e aplique.

Na primeira vez o instalador pergunta se o segundo cérebro (cofre, hooks e
Obsidian) deve ser configurado e, se sim, a pasta do cofre e os clientes. As
respostas ficam em maquina.json (fora do git); quem preferir pode preenchê-lo
antes, a partir de maquina.example.json. Sem o segundo cérebro, entram o
orquestrador, o /demanda, o agente qa e as regras em ~/.claude/regras.
"""
import difflib
import glob
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time

import cofre_remoto
import extras as kit_extras
import plataforma
import plugin_kit

REPO = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.expanduser("~")
CLAUDE = os.path.join(HOME, ".claude")
HOOKDIR = os.path.join(CLAUDE, "hooks", "segundo-cerebro")
GUARDADIR = os.path.join(CLAUDE, "hooks", "guarda")
VENV_MARKITDOWN = os.path.normpath(os.path.join(HOOKDIR, "..", "venv-markitdown"))
CONFIG = os.path.join(HOOKDIR, "config.json")
ESTADO = os.path.join(CLAUDE, "dev-ai-setup.json")
REGRAS_LOCAL = os.path.join(CLAUDE, "regras")
SETTINGS = os.path.join(CLAUDE, "settings.json")
CODEX = os.path.join(HOME, ".codex")
AGENTSMD = os.path.join(CODEX, "AGENTS.md")
AGENTS_SKILLS = os.path.join(HOME, ".agents", "skills")
CODEX_HOOKS = os.path.join(CODEX, "hooks.json")
CURSOR = os.path.join(HOME, ".cursor")
# os dados do app dizem se o Cursor importa os plugins do Claude (plugin_kit.importacao_cursor)
CURSOR_APP = os.path.join(plataforma.config_de_apps(), "Cursor")
COPILOT = os.path.join(HOME, ".copilot")
LAUNCHAGENTS = plataforma.pasta_launchagents(HOME)
VSCODE_SETTINGS = plataforma.vscode_settings()
FERRAMENTAS = ("claude", "codex", "cursor", "copilot")
PYTHON_CMD = "python" if os.name == "nt" else "python3"
LANCADOR = os.path.join(HOOKDIR, plataforma.nome_lancador())
CLAUDE_JSON = os.path.join(HOME, ".claude.json")
BACKUP = os.path.join(CLAUDE, "backups", "dev-ai-setup", time.strftime("%Y%m%d-%H%M%S"))
BACKUP_ORIGINAL = os.path.join(CLAUDE, "backups", "dev-ai-setup", "original")
BLOCO_SC = re.compile(r"<!-- segundo-cerebro:inicio -->.*?<!-- segundo-cerebro:fim -->\n?", re.S)
BLOCO_ORQ = re.compile(r"<!-- orquestrador:inicio -->.*?<!-- orquestrador:fim -->\n?", re.S)
# Lido tambem pelos hooks (sc_common.PECAS_PATH). Fica fora do ESTADO, que o --aplicar e o
# instalar-copilot.ps1 regravam do zero, e sobrevive ao --remover.
PECAS_ARQ = os.path.join(CLAUDE, "dev-ai-setup-pecas.json")
# identifica o handler da guarda no settings.json, para trocar e remover so o dele
GUARDA_MARCA = "hooks/guarda/guarda.py"
PECAS = ("segundo-cerebro", "compactacao", "orquestrador", "superpowers", "guarda", "plugin")

CONFIG_PADRAO = {
    "pasta_indices": u"00 - ÍNDICES",
    "leitura_automatica": True,
    "registro_automatico": True,
    "commit_automatico": True,
    "sincronizar_agents": True,
    "min_acoes_para_registrar": 2,
    "max_chars_roster": 4000,
    "max_chars_linha": 120,
    "ordem_indices": ["preferencias", "decisoes", "projetos", "stack", "padroes", "aprendizados"],
    "_comentario": "clientes: nome do cliente -> pastas dos projetos dele, usado para filtrar o que "
                   "entra no contexto. Caminho fora do mapa = cliente desconhecido: entra o escopo "
                   "global + o roster de titulos de todos os clientes.",
}

CATEGORIAS = [
    (u"00 - ÍNDICES", u"Índices, lidos primeiro, sempre", "7f8ea3"),
    (u"01 - PADRÕES", u"Padrões técnicos que funcionaram, ou que foram rejeitados", "43a047"),
    (u"02 - DECISÕES", u"Decisões tomadas e o raciocínio por trás", "1e88e5"),
    (u"03 - PREFERÊNCIAS", u"Estilo, ferramentas, forma de trabalhar", "8e24aa"),
    (u"04 - PROJETOS", u"Uma nota por projeto, que é o índice daquele projeto", "fb8c00"),
    (u"05 - STACK", u"Tecnologias e versões usadas em cada projeto", "00acc1"),
    (u"06 - APRENDIZADOS", u"Lições transversais, úteis em projetos futuros", "fdd835"),
]

SUPERPOWERS_REF = "v7.1.0"  # mesma versao no Claude e no Codex; troque aqui para atualizar
SUPERPOWERS_MKT = {"source": {"source": "github", "repo": "obra/superpowers",
                              "ref": SUPERPOWERS_REF}}


# ------------------------------------------------------------------ util

def ler(path):
    # utf-8-sig: o Notepad e o PowerShell 5 gravam JSON com BOM, que o json.loads recusa
    with io.open(path, encoding="utf-8-sig") as f:
        return f.read().replace("\r\n", "\n")


def ler_json(path, padrao=None):
    if not os.path.isfile(path):
        return {} if padrao is None else padrao
    try:
        dados = json.loads(ler(path))
    except ValueError as e:
        raise ValueError("%s: %s" % (path, e))
    if not isinstance(dados, dict):
        raise ValueError("%s: a raiz do JSON nao e um objeto" % path)
    return dados


PENDENCIAS = []


def falha(texto):
    print("  !!     %s" % texto.replace("\n", "\n         "))
    PENDENCIAS.append(("falha", texto))


def aviso(texto):
    print("  aviso  %s" % texto.replace("\n", "\n         "))
    PENDENCIAS.append(("aviso", texto))


def quadro_pendencias():
    """Imprime o que ficou pendente; devolve 1 se houve falha (aviso nao muda o codigo)."""
    if not PENDENCIAS:
        return 0
    print("-" * 70)
    print("Pendencias:")
    for tipo, texto in PENDENCIAS:
        marca = "!!    " if tipo == "falha" else "aviso "
        linhas = texto.split("\n")
        print("  %s %s" % (marca, linhas[0]))
        for linha in linhas[1:]:
            print("         %s" % linha)
    return 1 if any(t == "falha" for t, _ in PENDENCIAS) else 0


def gravar(path, conteudo):
    # settings em dotfiles costuma ser symlink: o replace trocaria o link por arquivo comum
    path = os.path.realpath(path)
    d = os.path.dirname(path)
    if d and not os.path.isdir(d):
        os.makedirs(d)
    # temp na mesma pasta: o os.replace so e atomico dentro do mesmo volume
    tmp = os.path.join(d or ".", ".%s.%d.tmp" % (os.path.basename(path), os.getpid()))
    try:
        with io.open(tmp, "w", encoding="utf-8", newline="\n") as f:
            f.write(conteudo)
        if os.path.exists(path):
            shutil.copymode(path, tmp)
        # no Windows o antivirus ou o indexador seguram o arquivo recem-gravado por instantes e
        # o replace falha com acesso negado
        for tentativa in range(5):
            try:
                os.replace(tmp, path)
                break
            except PermissionError:
                if tentativa == 4:
                    raise
                time.sleep(0.1 * (tentativa + 1))
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


# Sem isso um git que pede credencial trava o instalador esperando teclado.
AMBIENTE_SUB = dict(os.environ, GIT_TERMINAL_PROMPT="0")


def backup(path, rotulo):
    if os.path.isfile(path):
        destino = os.path.join(BACKUP, rotulo)
        # dois passos do mesmo --aplicar no mesmo arquivo (config.toml do Codex): o
        # backup que vale e o do original, nao o do arquivo ja mexido pelo primeiro
        if os.path.isfile(destino):
            return
        if not os.path.isdir(os.path.dirname(destino)):
            os.makedirs(os.path.dirname(destino))
        shutil.copy2(path, destino)
    guardar_original(path, rotulo)


def guardar_original(path, rotulo):
    """Copia o arquivo de antes do kit, uma vez: a rotacao dos backups nao o apaga."""
    if not os.path.isfile(path) or rotulo in ler_estado().get("instalados", {}):
        return
    destino = os.path.join(BACKUP_ORIGINAL, rotulo)
    if os.path.isfile(destino):
        return
    if not os.path.isdir(os.path.dirname(destino)):
        os.makedirs(os.path.dirname(destino))
    shutil.copy2(path, destino)


MAQUINA = os.path.join(REPO, "maquina.json")
COFRE_PADRAO = plataforma.cofre_padrao()


def resposta(pergunta):
    try:
        return input(pergunta).strip()
    except EOFError:
        sys.exit("\nSem resposta. Preencha o maquina.json (veja maquina.example.json) "
                 "ou rode com --sem-cofre.")


def sim(pergunta, padrao):
    r = resposta(pergunta + (" [S/n] " if padrao else " [s/N] ")).lower()
    return padrao if not r else r in ("s", "sim", "y", "yes")


def caminho_digitado(texto):
    """Caminho como a pessoa digitou: aspas, ~ e barra invertida resolvidos."""
    texto = texto.strip().strip('"').strip("'")
    if not texto:
        return ""
    return os.path.expanduser(texto).replace("\\", "/").rstrip("/")


def perguntar_pasta():
    while True:
        p = caminho_digitado(resposta("Pasta do cofre [%s]: " % COFRE_PADRAO)) or COFRE_PADRAO
        if not os.path.isabs(p):
            print("  Use um caminho completo, como %s." % COFRE_PADRAO)
            continue
        avisos = []
        if " " in p:
            avisos.append("tem espaco")
        if any(ord(c) > 127 for c in p):
            avisos.append("tem acento")
        if os.path.isdir(p) and os.listdir(p) and not os.path.isdir(
                os.path.join(p, CATEGORIAS[0][0])):
            avisos.append("a pasta ja existe, tem arquivos e nao parece um cofre")
        if os.path.isdir(os.path.join(p, CATEGORIAS[0][0])):
            print("  Cofre existente: sera aproveitado, sem tocar em notas nem indices.")
        if not avisos or sim("  Atencao: %s. Usar mesmo assim?" % ", ".join(avisos), False):
            return p


def perguntar_pastas(nome, niveis=None):
    while True:
        pastas = [caminho_digitado(x) for x in
                  resposta("  Pastas dos projetos de %s (separe por ;): " % nome).split(";")]
        pastas = [x for x in pastas if x]
        if not pastas:
            print("  Informe ao menos uma pasta.")
            continue
        relativas = [x for x in pastas if not os.path.isabs(x)]
        if relativas:
            print("  Use caminho completo: %s" % "; ".join(relativas))
            continue
        print("  ok     %s: %s" % (nome, "; ".join(pastas)))
        r = resposta("  Os projetos de %s ficam direto nessas pastas (1) ou dentro de uma "
                     "pasta por cliente final (2)? [1]: " % nome)
        if r.strip() == "2" and niveis is not None:
            niveis[nome] = 2
        return pastas


def perguntar_clientes(niveis=None, so_nomes=None):
    """Nome e pastas de cada cliente; com so_nomes, so as pastas desses clientes."""
    if so_nomes is not None:
        return {nome: perguntar_pastas(nome, niveis) for nome in so_nomes}
    print("Clientes: cada um isola as notas dos projetos que vivem nas pastas dele.")
    print("Caminho fora do mapa recebe so o que e global.")
    clientes = {}
    while True:
        if clientes:
            nome = resposta("  Outro cliente? Nome, ou Enter para terminar: ").lower()
        else:
            nome = resposta("  Nome do cliente (ex.: cliente-a, pessoal): ").lower()
        if not nome:
            if clientes:
                return clientes
            print("  Informe ao menos um (por exemplo pessoal, com a pasta dos seus projetos).")
            continue
        if not re.match(r"^[a-z0-9-]+$", nome):
            print("  Use so letras minusculas sem acento, numeros e hifen.")
            continue
        if nome in clientes:
            print("  %s ja foi informado." % nome)
            continue
        clientes[nome] = perguntar_pastas(nome, niveis)


def perguntar_maquina():
    print("-" * 70)
    while True:
        cofre = perguntar_pasta()
        niveis = {}
        clientes = perguntar_clientes(niveis)
        print("-" * 70)
        print("Cofre:    %s" % cofre)
        for nome, pastas in clientes.items():
            print("Cliente:  %-10s %s" % (nome, "; ".join(pastas)))
        if sim("Confirmar?", True):
            break
    gravar(MAQUINA, json.dumps(dict((json.loads(ler(MAQUINA)) if os.path.isfile(MAQUINA) else {}),
                               segundo_cerebro=True, cofre=cofre, clientes=clientes,
                               niveis=niveis),
                               ensure_ascii=False, indent=2) + "\n")
    print("Respostas salvas em maquina.json (fica fora do git).")
    print("-" * 70)
    return cofre, clientes, niveis


def detectar(args):
    """Ferramentas desta maquina. --ferramentas=claude,codex fixa a lista."""
    for a in args:
        if a.startswith("--ferramentas="):
            escolha = {x.strip() for x in a.split("=", 1)[1].split(",") if x.strip()}
            invalidas = escolha - set(FERRAMENTAS)
            if invalidas:
                sys.exit("Ferramenta desconhecida: %s (use %s)" % (
                    ", ".join(sorted(invalidas)), ", ".join(FERRAMENTAS)))
            return escolha
    achadas = set()
    if os.path.isdir(CLAUDE) or shutil.which("claude"):
        achadas.add("claude")
    if os.path.isdir(CODEX):
        achadas.add("codex")
    if os.path.isdir(CURSOR) or shutil.which("cursor"):
        achadas.add("cursor")
    if os.path.isdir(COPILOT) or shutil.which("copilot"):
        achadas.add("copilot")
    return achadas


def tem(m, ferramenta):
    if m.get("ferramentas") is None:
        m["ferramentas"] = detectar(set())
    return ferramenta in m["ferramentas"]


def maquina(args):
    m = _maquina(args)
    m["ferramentas"] = detectar(args)
    m["desligadas"] = ler_desligadas()
    return m


def maquina_somente_leitura(args):
    """A maquina como o --doctor a ve: nunca pergunta e nunca grava (nem o maquina.json).
    Sem config.json nem estado, conta como sem cofre."""
    m = {"sc": False, "cofre": None, "clientes": {}, "cfg": None}
    if os.path.isfile(CONFIG):
        m["sc"] = True
        try:
            cfg = ler_json(CONFIG)
            m.update(cofre=cfg.get("vault"), clientes=cfg.get("clientes", {}), cfg=cfg)
        except ValueError:
            pass
    else:
        m["sc"] = bool(sc_do_estado())
    m["ferramentas"] = detectar(args)
    m["desligadas"] = ler_desligadas()
    m["plugin_origem"] = plugin_kit.origem(sys.modules[__name__], args)
    m["forcar"] = False
    m["sim"] = False
    return m


def sc_do_estado():
    """A escolha do segundo cerebro gravada pelo ultimo --aplicar, ou None. Um --aplicar
    interrompido deixa o estado so com os extras: sem a chave, a escolha ainda nao foi feita."""
    est = ler_estado()
    return bool(est["segundo_cerebro"]) if "segundo_cerebro" in est else None


def ler_desligadas():
    try:
        return set(json.loads(ler(PECAS_ARQ)).get("desligadas") or [])
    except Exception:
        return set()


def desligada(m, peca):
    return peca in (m.get("desligadas") or ())


def _maquina(args):
    """Decide se o segundo cérebro entra e, se entra, o cofre e os clientes."""
    if os.path.isfile(CONFIG):
        cfg = ler_json(CONFIG)
        return {"sc": True, "cofre": cfg["vault"], "clientes": cfg["clientes"], "cfg": cfg}
    mq = ler_json(MAQUINA)
    if "--com-cofre" in args:
        sc = True
    elif "--sem-cofre" in args:
        sc = False
    elif sc_do_estado() is not None:
        sc = sc_do_estado()
    elif mq:
        sc = mq.get("segundo_cerebro", "cofre" in mq)
    else:
        sc = sim("Configurar o segundo cerebro (cofre, hooks e Obsidian)?", True)
        if not sc:
            gravar(MAQUINA, json.dumps(dict(mq, segundo_cerebro=False)) + "\n")
    if not sc:
        return {"sc": False, "cofre": None, "clientes": {}, "cfg": None}
    if "cofre" in mq:
        clientes, niveis = dict(mq.get("clientes", {})), dict(mq.get("niveis") or {})
        sem = [n for n, pastas in clientes.items() if not pastas]
        if sem:
            print("maquina.json tem cliente sem pasta: sem ela o cliente nao isola nada.")
            clientes.update(perguntar_clientes(niveis, sem))
            salvo = dict(mq, clientes=clientes)
            if niveis or "niveis" in mq:
                salvo["niveis"] = niveis
            gravar(MAQUINA, json.dumps(salvo, ensure_ascii=False, indent=2) + "\n")
        return {"sc": True, "cofre": mq["cofre"], "clientes": clientes,
                "niveis": niveis, "cfg": None}
    cofre, clientes, niveis = perguntar_maquina()
    return {"sc": True, "cofre": cofre, "clientes": clientes, "niveis": niveis, "cfg": None}


def trocas(m):
    # ordem importa no caminho inverso: o mais longo primeiro
    if not m["sc"]:
        return [("{{REGRAS_WIN}}", os.path.normpath(REGRAS_LOCAL)),
                ("{{REGRAS}}", REGRAS_LOCAL.replace("\\", "/"))]
    cofre, nomes = m["cofre"], list(m["clientes"])
    return [
        ("{{REGRAS_WIN}}", os.path.normpath(cofre + "/_SISTEMA")),
        ("{{REGRAS}}", cofre.replace("\\", "/") + "/_SISTEMA"),
        ("{{COFRE_WIN}}", os.path.normpath(cofre)),
        ("{{COFRE}}", cofre.replace("\\", "/")),
        ("{{CLIENTES}}", " | ".join(nomes)),
        ("{{CLIENTES_CURTO}}", "|".join(nomes)),
    ]


def trocar_marcas(texto, m):
    for marca, valor in trocas(m):
        texto = texto.replace(marca, valor)
    return texto


def renderizar(texto, m):
    texto = trocar_marcas(texto, m)
    if not m["sc"]:
        texto = BLOCO_SC.sub("", texto).strip("\n") + "\n"
    if desligada(m, "orquestrador"):
        texto = BLOCO_ORQ.sub("", texto)
    return texto


# Onde os marcadores de cliente aparecem nos arquivos. Desfazer por troca simples
# corrompe texto quando ha um cliente so: com "pessoal", "Dado pessoal" viraria
# "Dado {{CLIENTES}}". Por isso o caminho inverso so troca nestes contextos.
CONTEXTO_CLIENTES = {
    "{{CLIENTES}}": (r"(?<=\[)", r"(?= \| todos\])"),
    "{{CLIENTES_CURTO}}": (r"(?<=\[<)", r"(?=(?:\|todos)?>\])"),
}


def ambiguo(m):
    """No Mac e no Linux o caminho nativo e o com barra sao o mesmo texto."""
    t = dict(trocas(m))
    return any(t[k] == t.get(k.replace("_WIN", "")) for k in t if k.endswith("_WIN}}"))


def desrenderizar(texto, m, original=None):
    """Volta o arquivo instalado para o do repositorio. Com o original, desfaz tambem o
    que e ambiguo nesta maquina."""
    if original is not None and ambiguo(m):
        return desrenderizar_guiado(texto, m, original)
    return desrenderizar_simples(texto, m)


def desrenderizar_guiado(texto, m, original):
    # Quando {{COFRE}} e {{COFRE_WIN}} viram o mesmo texto, so o original sabe qual havia.
    # Linha que nao mudou volta como estava; linha nova ou editada usa o marcador comum.
    orig = original.splitlines(True)
    atual = texto.splitlines(True)
    sm = difflib.SequenceMatcher(None, [trocar_marcas(x, m) for x in orig], atual,
                                 autojunk=False)
    saida = []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            saida.extend(orig[i1:i2])
        else:
            saida.append(desrenderizar_simples("".join(atual[j1:j2]), m))
    return "".join(saida)


def desrenderizar_simples(texto, m):
    valores = dict(trocas(m))
    for marca, valor in trocas(m):
        # marcador _WIN com o mesmo valor do comum: o comum e o que se escreve no repo
        if marca.endswith("_WIN}}") and valores.get(marca.replace("_WIN", "")) == valor:
            continue
        if marca in CONTEXTO_CLIENTES:
            antes, depois = CONTEXTO_CLIENTES[marca]
            texto = re.sub(antes + re.escape(valor) + depois, marca, texto)
        else:
            texto = texto.replace(valor, marca)
    return texto


# Arquivos gerados a partir de uma fonte unica, em fontes/. Trechos de uma ferramenta so
# ficam entre <!-- claude --> ... <!-- /claude --> ou <!-- codex --> ... <!-- /codex -->.
# A variante "+plugin" e a mesma, chamando o agente pelo nome que o plugin da a ele.
FONTES = {
    "fontes/demanda.md": {"claude/skills/demanda/SKILL.md": "claude",
                          "agentes/skills/demanda/SKILL.md": "agentes",
                          "plugin/claude/skills/demanda/SKILL.md": "claude+plugin",
                          # Codex nao carrega agente de plugin: o qa dele segue solto, sem prefixo
                          "plugin/codex/skills/demanda/SKILL.md": "agentes",
                          "plugin/copilot/skills/demanda/SKILL.md": "agentes+plugin",
                          "plugin/cursor/skills/demanda/SKILL.md": "agentes"},
    "fontes/qa.md": {"claude/agents/qa.md": "claude", "codex/agents/qa.toml": "codex",
                     "cursor/agents/qa.md": "cursor", "copilot/agents/qa.agent.md": "copilot",
                     "plugin/claude/agents/qa.md": "claude",
                     "plugin/copilot/agents/qa.agent.md": "copilot",
                     "plugin/cursor/agents/qa.md": "cursor"},
    "fontes/resumo-sessao.md": {"claude/skills/resumo-sessao/SKILL.md": "claude",
                                "plugin/claude/skills/resumo-sessao/SKILL.md": "claude",
                                "plugin/cursor/skills/resumo-sessao/SKILL.md": "cursor"},
    "agentes/skills/demanda/agents/openai.yaml": {
        "plugin/codex/skills/demanda/agents/openai.yaml": "agentes"},
}

KIT_PLUGIN = "dev-ai-kit"
KIT_PLUGIN_VERSAO = "1.0.11"
KIT_PLUGIN_REF = "v" + KIT_PLUGIN_VERSAO
KIT_PLUGIN_DESCRICAO = "Skills e agentes do dev-ai-kit: /demanda, /resumo-sessao e o agente qa."
KIT_PLUGIN_PALAVRAS = ["demanda", "triagem", "qa", "resumo-sessao", "skills", "workflow"]
# Como o Codex mostra o plugin no navegador de plugins do app. Sem homepage nem repository:
# a URL leva o login do dono, e o empacotamento recusa dado pessoal.
KIT_PLUGIN_INTERFACE_CODEX = {
    "displayName": KIT_PLUGIN,
    "shortDescription": "Triagem de demanda por tamanho",
    "longDescription": "A skill demanda lê a task, classifica o tamanho e escolhe o caminho "
                       "mais barato que entrega com segurança, chamando o Superpowers só em "
                       "demanda grande.",
    "developerName": KIT_PLUGIN,
    "category": "Developer Tools",
    "capabilities": ["Interactive", "Read", "Write"],
    "defaultPrompt": ["Tenho uma demanda nova: use a skill demanda.",
                      "Classifique o tamanho desta task antes de implementar."],
}


def manifestos_do_plugin():
    """Um manifesto por ferramenta; cada um aponta so para a variante dela em plugin/."""
    base = {"name": KIT_PLUGIN, "version": KIT_PLUGIN_VERSAO, "description": KIT_PLUGIN_DESCRICAO,
            "author": {"name": KIT_PLUGIN}, "license": "MIT", "keywords": KIT_PLUGIN_PALAVRAS}
    return {
        ".claude-plugin/plugin.json": dict(base, skills="./plugin/claude/skills/",
                                           agents=["./plugin/claude/agents/qa.md"]),
        # owner sem o login: o empacotamento recusa dado pessoal
        ".claude-plugin/marketplace.json": {
            "name": KIT_PLUGIN, "owner": {"name": KIT_PLUGIN},
            "metadata": {"description": KIT_PLUGIN_DESCRICAO},
            "plugins": [dict(base, source="./", category="development")]},
        # o plugin do Codex so leva a demanda: o qa e copia solta e nao ha resumo-sessao
        ".codex-plugin/plugin.json": dict(base, skills="./plugin/codex/skills/", hooks={},
                                          description="Skill demanda do dev-ai-kit: classifica "
                                                      "a task por tamanho antes de implementar.",
                                          keywords=["demanda", "triagem", "skills", "workflow"],
                                          interface=KIT_PLUGIN_INTERFACE_CODEX),
        ".agents/plugins/marketplace.json": {
            "name": KIT_PLUGIN, "interface": {"displayName": KIT_PLUGIN},
            "plugins": [{"name": KIT_PLUGIN, "source": {"source": "url", "url": "./"},
                         "policy": {"installation": "AVAILABLE", "authentication": "ON_INSTALL"},
                         "category": "Developer Tools"}]},
        # sem este, o Copilot le o .claude-plugin e recebe a variante do Claude
        ".github/plugin/plugin.json": dict(base, skills=["./plugin/copilot/skills/"],
                                           agents=["./plugin/copilot/agents/"]),
        # o segundo-cerebro do Cursor depende do cofre da maquina e segue solto
        ".cursor-plugin/plugin.json": dict(base, displayName=KIT_PLUGIN,
                                           description="Skills e agente do dev-ai-kit:"
                                                       " /demanda, /resumo-sessao e o agente qa.",
                                           skills="./plugin/cursor/skills/",
                                           agents="./plugin/cursor/agents/"),
    }


GERADOS = ({destino for saidas in FONTES.values() for destino in saidas}
           | set(manifestos_do_plugin()))


def fonte_de(rotulo):
    if rotulo in manifestos_do_plugin():
        return "manifestos_do_plugin() no instalar.py"
    return [f for f, saidas in FONTES.items() if rotulo in saidas][0]


def para_ferramenta(texto, ferramenta):
    saida, dentro = [], None
    for linha in texto.split("\n"):
        marca = re.match(r"^<!-- (/?)(claude|agentes|codex|cursor|copilot) -->$", linha.strip())
        if marca:
            dentro = None if marca.group(1) else marca.group(2)
            continue
        if dentro is None or dentro == ferramenta:
            saida.append(linha)
    return "\n".join(saida)


SECAO_QA = "## 6. Validação com QA\n\n"
# O Cursor importa o plugin do Claude, mas la os agentes de plugin nao levam prefixo
# (conferido na tela Customize do Cursor em 2026-12-16)
NOTA_QA_CURSOR = ("- Nome do agente: `%s:qa` no Claude Code; no Cursor, que importa este plugin,"
                  " só `qa`.\n" % KIT_PLUGIN)


def variante(texto, alvo):
    ferramenta, _, plugin = alvo.partition("+")
    saida = para_ferramenta(texto, ferramenta)
    if plugin:
        saida = saida.replace("`qa`", "`%s:qa`" % KIT_PLUGIN)
    if alvo == "claude+plugin" and SECAO_QA in saida:
        saida = saida.replace(SECAO_QA, SECAO_QA + NOTA_QA_CURSOR, 1)
    return saida


def gerar(gravar_arquivos):
    """Devolve os arquivos gerados que estao diferentes da fonte (e grava, se pedido)."""
    esperados = {}
    for fonte, saidas in FONTES.items():
        texto = ler(os.path.join(REPO, fonte))
        for destino, alvo in saidas.items():
            esperados[destino] = variante(texto, alvo)
    for destino, conteudo in manifestos_do_plugin().items():
        esperados[destino] = json.dumps(conteudo, indent=2, ensure_ascii=False) + "\n"
    desatualizados = []
    for destino, novo in esperados.items():
        caminho = os.path.join(REPO, destino)
        if not os.path.isfile(caminho) or ler(caminho) != novo:
            desatualizados.append(destino)
            if gravar_arquivos:
                gravar(caminho, novo)
    return desatualizados


def mapa(m):
    """(arquivo no repo, destino na máquina, rótulo do backup)."""
    pares = []
    base = os.path.join(REPO, "claude")
    for d, _, arquivos in os.walk(base):
        if "__pycache__" in d or os.path.basename(d) == "state":
            continue
        # os scripts dos hooks servem a todas as ferramentas; o resto de claude/ so ao Claude
        if "segundo-cerebro" in d:
            if not m["sc"]:
                continue
        elif os.path.basename(d) in ("guarda", "segredo"):
            if not tem(m, "claude") and not guarda_fora_do_claude(m):
                continue
        elif not tem(m, "claude"):
            continue
        for a in sorted(arquivos):
            origem = os.path.join(d, a)
            rel = os.path.relpath(origem, base)
            pares.append((origem, os.path.join(CLAUDE, rel), "claude/" + rel.replace("\\", "/")))
    base = os.path.join(REPO, "cofre")
    if m["sc"]:
        for d, _, arquivos in os.walk(base):
            for a in sorted(arquivos):
                origem = os.path.join(d, a)
                rel = os.path.relpath(origem, base)
                pares.append((origem, os.path.join(m["cofre"], rel),
                              "cofre/" + rel.replace("\\", "/")))
    else:
        for a in ("REGRAS-TRABALHO.md", "REGRAS-CODIGO.md"):
            pares.append((os.path.join(base, "_SISTEMA", a), os.path.join(REGRAS_LOCAL, a),
                          "regras/" + a))
    # ~/.agents/skills e lido por Codex, Cursor e Copilot; cada um tem a sua pasta de agentes
    outras = [(("agentes", "skills"), AGENTS_SKILLS,
               any(tem(m, f) for f in ("codex", "cursor", "copilot"))),
              (("codex", "agents"), os.path.join(CODEX, "agents"), tem(m, "codex")),
              (("cursor", "agents"), os.path.join(CURSOR, "agents"), tem(m, "cursor")),
              (("cursor", "skills"), os.path.join(CURSOR, "skills"),
               tem(m, "cursor") and m["sc"]),
              (("copilot", "agents"), os.path.join(COPILOT, "agents"), tem(m, "copilot"))]
    for partes, destino_base, ativo in outras:
        if not ativo:
            continue
        base = os.path.join(REPO, *partes)
        for d, _, arquivos in os.walk(base):
            for a in sorted(arquivos):
                origem = os.path.join(d, a)
                rel = os.path.relpath(origem, base)
                pares.append((origem, os.path.join(destino_base, rel),
                              "%s/%s" % ("/".join(partes), rel.replace("\\", "/"))))
    substituidos = substituidos_pelo_plugin(m)
    return [par for par in pares if not par[2].startswith(substituidos)]


def substituidos_pelo_plugin(m):
    """Prefixos de rotulo das copias soltas que o plugin dev-ai-kit ja entrega nesta maquina.
    Saem do mapa e, instaladas, viram orfas. Por ferramenta e so com o plugin dela lido do
    disco: perder a /demanda e pior que te-la duas vezes."""
    k = sys.modules[__name__]
    no = {f: tem(m, f) and bool(plugin_kit.confirmado(k, f)) for f in ("claude", "codex", "copilot")}
    # com a importacao ligada, o Cursor usa o plugin do Claude, como no tirar_superpowers_cursor;
    # desligada ou sem o Claude, vale o clone nativo, que traz a variante do Cursor
    importa = tem(m, "cursor") and plugin_kit.cursor_importa_do_claude(k, m)
    nativo = tem(m, "cursor") and not importa and bool(plugin_kit.confirmado(k, "cursor"))
    no["cursor"] = importa or nativo
    # o qa importado entra sem prefixo e o solto ficaria em dobro; so com a importacao lida
    # no log, porque desligada sem o --aplicar o Cursor ficaria sem qa
    confirmada = importa and plugin_kit.importacao_cursor(k) is True
    prefixos = ["cursor/agents/qa.md"] if nativo or confirmada else []
    if no["claude"]:
        prefixos += ["claude/skills/demanda/", "claude/skills/resumo-sessao/", "claude/agents/qa.md"]
    # ~/.agents/skills e de tres ferramentas, e a skill pessoal esconde a do plugin no Copilot:
    # sai quando todas as presentes tem o plugin. O qa do Codex fica: plugin dele nao traz agente.
    leitoras = [f for f in ("codex", "copilot", "cursor") if tem(m, f)]
    if leitoras and all(no[f] for f in leitoras):
        prefixos.append("agentes/skills/demanda/")
        # o qa solto do Copilot sai junto: enquanto a demanda solta valer, ela chama `qa`
        if no["copilot"]:
            prefixos.append("copilot/agents/qa.agent.md")
    return tuple(prefixos)


# ------------------------------------------------------------------ settings

def python_exe():
    """Python para os hooks: o do sistema, nunca o de um venv que pode sumir."""
    if sys.prefix != sys.base_prefix:
        for nome in ("python.exe", os.path.join("bin", "python3")):
            cand = os.path.join(sys.base_prefix, nome)
            if os.path.isfile(cand):
                return cand
    return sys.executable


def cmd_hook(script):
    if os.name != "nt":
        return comando_sh(script)
    return cmd_python(os.path.join(HOOKDIR, script))


def cmd_python(caminho):
    # caminho absoluto primeiro: o "python" do PATH pode ser o atalho da Microsoft
    # Store, que nao roda nada. O PATH fica so de reserva se o Python mudar de lugar.
    p = caminho.replace("\\", "/")
    py = python_exe().replace("\\", "/")
    return ('PY="%s"; [ -x "$PY" ] || PY=$(command -v python 2>/dev/null || '
            'command -v python3 2>/dev/null || command -v py 2>/dev/null); "$PY" "%s"' % (py, p))


PARTES_SESSION_START = 6


def regras_cofre(cofre):
    """Permissoes Read/Edit do cofre. No Windows a forma //d/... e a do Git Bash e a
    D:/... a do PowerShell; fora dele o caminho ja e absoluto e so ganha a barra extra."""
    fwd = cofre.replace("\\", "/")
    if re.match(r"^[A-Za-z]:/", fwd):
        unix = "//" + fwd[0].lower() + fwd[2:]
        return ["Read(%s/**)" % unix, "Edit(%s/**)" % unix,
                "Read(%s/**)" % fwd, "Edit(%s/**)" % fwd]
    return ["Read(/%s/**)" % fwd, "Edit(/%s/**)" % fwd]


def regras_cofre_quebradas(cofre):
    """Regras que a versao antiga gerou para cofre fora do Windows (tirava a 1a letra)."""
    fwd = cofre.replace("\\", "/")
    if re.match(r"^[A-Za-z]:/", fwd):
        return set()
    velho = "//" + fwd[0].lower() + fwd[2:]
    return {"%s(%s/**)" % (op, velho) for op in ("Read", "Edit")}


# chave -> (padrao atual, padroes que versoes antigas do kit gravaram sem deixar registro)
# Sessao parada por 1 h com mais de 200K tokens era compactada sem estar cheia (medido
# em 2026-11-22: de 202K a 687K numa janela de 1M): idleCompaction desligado.
# Compacta em ~40% da janela de 1M: turno mais barato e contexto mais enxuto; a perda
# de cada compactacao a mais e o que o pre_compact e a reinjecao devolvem.
# modelSettings.<modelo>.autoCompactWindow, quando o app grava, vence a chave de cima.
# A regra escrita do idioma recaiu 7 vezes em dois meses: language vai no prompt do sistema.
PADROES_SETTINGS = {
    "idleCompaction": (False, ()),
    "autoCompactWindow": (400000, (750000,)),
    "language": ("portuguese", ()),
}

# O Claude Code ignora o effortLevel do topo, no settings.json do usuario, do Opus 5.5 e do
# Fable 5.2 em diante: o nivel desses modelos so vale por modelo, onde o /effort tambem grava.
ESFORCO_POR_MODELO = {
    "claude-opus-5-6": "medium",
    "claude-sonnet-5-6": "medium",
    "claude-haiku-5-5": "medium",
    "claude-fable-5-2": "medium",
}


def esforco_por_modelo(settings):
    """modelSettings com o nivel dos modelos que ainda nao tem um; o escolhido na maquina fica."""
    atual = settings.get("modelSettings")
    if atual is not None and not isinstance(atual, dict):
        return atual
    novo = dict(atual or {})
    for modelo, nivel in ESFORCO_POR_MODELO.items():
        cfg = novo.get(modelo, {})
        if isinstance(cfg, dict):
            novo[modelo] = dict({"effortLevel": nivel}, **cfg)
    return novo


def chaves_do_kit(settings, registro):
    """Decide quem e dono de cada chave de PADROES_SETTINGS: valor igual ao que o kit gravou
    (`registro`, do ESTADO) ou a um padrao antigo sem registro e do kit e segue o padrao
    atual; qualquer outro foi escolhido na maquina e fica. Devolve (valores a gravar,
    registro novo, [(chave, valor mantido, padrao)])."""
    gravar_, novo_registro, mantidas = {}, {}, []
    for chave, (padrao, antigos) in PADROES_SETTINGS.items():
        if chave not in settings or settings[chave] == padrao:
            do_kit = True
        elif chave in registro:
            do_kit = settings[chave] == registro[chave]
        else:
            do_kit = settings[chave] in antigos
        if do_kit:
            gravar_[chave] = padrao
            novo_registro[chave] = padrao
        else:
            mantidas.append((chave, settings[chave], padrao))
            if chave in registro:
                novo_registro[chave] = registro[chave]
    return gravar_, novo_registro, mantidas


def avisar_chaves_mantidas(settings, mantidas):
    for chave, valor, padrao in mantidas:
        print("  ok     settings.json: %s %s mantido, escolhido na maquina (padrao do kit: %s)"
              % (chave, json.dumps(valor), json.dumps(padrao)))
    por_modelo = sorted(nome for nome, cfg in (settings.get("modelSettings") or {}).items()
                        if isinstance(cfg, dict) and "autoCompactWindow" in cfg
                        and cfg["autoCompactWindow"] != settings.get("autoCompactWindow"))
    if por_modelo:
        print("  nota   settings.json: modelSettings define autoCompactWindow em %d modelo(s)"
              " e vence a chave de cima; o kit nao mexe nele (seletor do app)" % len(por_modelo))


NAVEGADOR_EMBUTIDO = "mcp__Claude_Browser"


def playwright_no_claude():
    return "playwright" in ler_json(CLAUDE_JSON, {}).get("mcpServers", {})


def navegador_embutido_claude(settings, bloquear):
    """Nega ao Claude o navegador do app. Sem o Playwright a regra sai: o embutido e a reserva."""
    perms = settings.get("permissions", {})
    deny = [r for r in perms.get("deny", []) if r != NAVEGADOR_EMBUTIDO]
    if bloquear:
        deny.append(NAVEGADOR_EMBUTIDO)
    if deny:
        settings.setdefault("permissions", {})["deny"] = deny
    else:
        perms.pop("deny", None)


def settings_mesclado(m):
    s = ler_json(SETTINGS)
    novo = json.loads(json.dumps(s))
    novo["attribution"] = {"commit": "", "pr": "", "sessionUrl": False}
    novo.setdefault("extraKnownMarketplaces", {})["superpowers-dev"] = SUPERPOWERS_MKT
    plugins = novo.setdefault("enabledPlugins", {})
    if desligada(m, "superpowers"):
        plugins["superpowers@superpowers-dev"] = False
    else:
        plugins.setdefault("superpowers@superpowers-dev", True)
    # so depois de o Claude ter registrado essa origem: tag ainda nao publicada no
    # settings.json vira erro em toda sessao
    if m.get("plugin_origem") and (plugin_kit.estado_claude(sys.modules[__name__])[1]
                                   == plugin_kit.fonte_claude(m["plugin_origem"])):
        novo["extraKnownMarketplaces"][plugin_kit.MKT] = {
            "source": plugin_kit.fonte_claude(m["plugin_origem"])}
        if desligada(m, plugin_kit.PECA):
            plugins[plugin_kit.ID] = False
        else:
            plugins.setdefault(plugin_kit.ID, True)
    novo.update(chaves_do_kit(s, ler_estado().get("settings_kit", {}))[0])
    novo["modelSettings"] = esforco_por_modelo(s)
    hooks = novo.setdefault("hooks", {})
    # a guarda vale com ou sem o cofre: ela trava a regra de confirmacao do REGRAS-TRABALHO
    grupos = []
    for g in hooks.get("PreToolUse", []):
        resto = [h for h in g.get("hooks", []) if GUARDA_MARCA not in json.dumps(h)]
        if resto:
            grupos.append(dict(g, hooks=resto))
    grupos.append({"matcher": "Bash|PowerShell|Read|Grep", "hooks": [
        {"type": "command", "command": cmd_python(os.path.join(GUARDADIR, "guarda.py")),
         "shell": "bash", "timeout": 10}]})
    hooks["PreToolUse"] = grupos
    navegador_embutido_claude(novo, playwright_no_claude())
    if not m["sc"]:
        return s, novo
    for evento, script, msg, limite, matcher, partes in (
            # uma entrada por parte: o teto de 10K do Claude Code vale por hook, e o
            # contexto do segundo cerebro passa de 20 mil
            ("SessionStart", "session_start.py", "Lendo o segundo cerebro...", 20, None,
             PARTES_SESSION_START),
            # hook proprio: o Claude Code mede o teto de 10K de cada hook separadamente
            ("SessionStart", "reinjecao.py", "Devolvendo o que a compactacao guardou...", 20,
             "compact", 1),
            ("PreCompact", "pre_compact.py", "Guardando o essencial antes de compactar...", 30, None, 1),
            ("PostCompact", "post_compact.py", "Guardando o resumo da compactacao...", 30, None, 1),
            ("Stop", "stop.py", "Verificando registro no segundo cerebro...", 60, None, 1)):
        # troca o handler do segundo cerebro (mesmo antigo) e preserva os de terceiros
        # o comando chama o script direto (.../segundo-cerebro/stop.py) ou pelo
        # lancador (.../segundo-cerebro/executar.sh stop.py)
        alvo = re.compile(r"segundo-cerebro/(?:\S*\s+)?" + re.escape(script))
        grupos = []
        for g in hooks.get(evento, []):
            resto = [h for h in g.get("hooks", []) if not alvo.search(json.dumps(h))]
            if resto:
                grupos.append(dict(g, hooks=resto))
        args = [" --parte %d" % k for k in range(1, partes + 1)] if partes > 1 else [""]
        grupo = {"hooks": [{"type": "command", "command": cmd_hook(script) + a,
                            "shell": "bash", "timeout": limite, "statusMessage": msg}
                           for a in args]}
        if matcher:
            grupo = dict({"matcher": matcher}, **grupo)
        grupos.append(grupo)
        hooks[evento] = grupos
    perms = novo.setdefault("permissions", {})
    allow = perms.setdefault("allow", [])
    regras = regras_cofre(m["cofre"])
    quebradas = regras_cofre_quebradas(m["cofre"])
    allow[:] = [r for r in allow if r not in quebradas]
    for r in regras:
        if r not in allow:
            allow.append(r)
    addl = perms.setdefault("additionalDirectories", [])
    if os.path.normpath(m["cofre"]) not in addl:
        addl.append(os.path.normpath(m["cofre"]))
    return s, novo


# ------------------------------------------------------------------ cofre

def esqueleto_cofre(cofre, aplicar):
    faltando = []
    for nome, _, _ in CATEGORIAS:
        if not os.path.isdir(os.path.join(cofre, nome)):
            faltando.append(nome)
    idx = os.path.join(cofre, CATEGORIAS[0][0])
    if not os.path.isfile(os.path.join(idx, u"ÍNDICE MESTRE.md")):
        faltando.append(u"índices")
    if not os.path.isdir(os.path.join(cofre, ".git")):
        faltando.append("git do cofre")
    if not aplicar:
        return faltando + ajustes_git_cofre(cofre, False)
    if not faltando:
        return ajustes_git_cofre(cofre, True)

    for nome, _, _ in CATEGORIAS:
        d = os.path.join(cofre, nome)
        if not os.path.isdir(d):
            os.makedirs(d)
    mestre = [u"---\ntipo: indice\n---\n\n# \U0001f9e0 ÍNDICE MESTRE\n\n",
              u"> Memória de longo prazo, alimentada automaticamente por Claude Code e Codex.\n",
              u"> Este arquivo guarda ponteiros, nunca conteúdo.\n\n",
              u"| Categoria | Índice |\n|---|---|\n"]
    for nome, desc, _ in CATEGORIAS[1:]:
        curto = nome.split(" - ")[1]
        titulo = u"ÍNDICE - " + curto
        mestre.append(u"| %s | [[%s]] |\n" % (curto.capitalize(), titulo))
        arq = os.path.join(idx, titulo + ".md")
        if not os.path.isfile(arq):
            gravar(arq, u"---\ntipo: indice\ncategoria: %s\n---\n\n# ÍNDICE: %s\n\n%s\n\n"
                        u"> Uma linha por nota: `- [[Nota]]: resumo (projetos: x)`\n"
                        u"> Se a nota já existe, **atualize a linha**, não crie outra.\n\n"
                        u"## Notas\n\n_(vazio)_\n\n---\n← [[ÍNDICE MESTRE]]\n"
                        % (nome, curto, desc))
    mestre.append(u"\n\nProtocolo completo: [[PROTOCOLO]]\n")
    arq = os.path.join(idx, u"ÍNDICE MESTRE.md")
    if not os.path.isfile(arq):
        gravar(arq, u"".join(mestre))

    snippet = os.path.join(cofre, ".obsidian", "snippets", "segundo-cerebro-cores.css")
    if not os.path.isfile(snippet):
        css = [u"/* SEGUNDO CÉREBRO: cores por categoria */\n"]
        for nome, _, cor in CATEGORIAS:
            css.append(u'.nav-folder-title[data-path^="%s"] { border-left: 4px solid #%s; '
                       u'color: #%s; font-weight: 600; }\n' % (nome, cor, cor))
            css.append(u'.nav-file-title[data-path^="%s/"] { color: #%s; }\n' % (nome, cor))
        gravar(snippet, u"".join(css))
        ap = os.path.join(cofre, ".obsidian", "appearance.json")
        if not os.path.isfile(ap):
            gravar(ap, json.dumps({"enabledCssSnippets": ["segundo-cerebro-cores"]}, indent=2))
    if not os.path.isdir(os.path.join(cofre, ".git")):
        iniciar_git(cofre)
    return faltando + ajustes_git_cofre(cofre, True)


def iniciar_git(cofre):
    try:
        subprocess.check_call(["git", "-C", cofre, "init", "-b", "main", "-q"],
                              timeout=60, env=AMBIENTE_SUB)
        for k, v in (("core.autocrlf", "false"), ("core.quotepath", "false")):
            subprocess.check_call(["git", "-C", cofre, "config", k, v],
                                  timeout=60, env=AMBIENTE_SUB)
        return True
    except Exception as e:
        falha("git init do cofre falhou: %r" % e)
        return False


# O indice cresce nas duas estacoes ao mesmo tempo: a uniao junta as linhas novas. A
# configuracao do Obsidian e reescrita pelo app ao fechar: vale a da estacao.
GITATTRIBUTES = [u"* text=auto eol=lf", u"/00*/*.md merge=union",
                 u".obsidian/*.json merge=keep-local"]
# _SISTEMA e gerado pelo instalador com o caminho e os clientes de cada maquina.
GITIGNORE = [u".obsidian/workspace.json", u".obsidian/workspace-mobile.json", u".trash/",
             u"_SISTEMA/"]


def _linhas_que_faltam(path, linhas):
    existentes = set(ler(path).splitlines()) if os.path.isfile(path) else set()
    return [l for l in linhas if l not in existentes]


def _acrescentar(path, linhas):
    atual = ler(path) if os.path.isfile(path) else u""
    if atual and not atual.endswith(u"\n"):
        atual += u"\n"
    gravar(path, atual + u"".join(l + u"\n" for l in linhas))


def _git_cofre(cofre, *args):
    """(codigo, saida, erro). Sem git, ou git travado, vale como falha: o --diff segue."""
    try:
        r = subprocess.run(["git", "-C", cofre, "-c", "core.quotepath=false"] + list(args),
                           capture_output=True, timeout=600, env=AMBIENTE_SUB)
    except (OSError, subprocess.SubprocessError) as e:
        return 1, u"", u"%r" % e
    return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")


ESPERA_ADOCAO = 30


def sob_trava(cofre, func):
    """(rodou, resultado) sob a trava dos hooks instalados, nao a da copia do repositorio."""
    sys.path.insert(0, os.path.join(REPO, "claude", "hooks", "segundo-cerebro"))
    import sc_common
    estado, sc_common.STATE_DIR = sc_common.STATE_DIR, os.path.join(HOOKDIR, "state")
    try:
        return sc_common.com_trava_do_cofre(cofre, func, espera=ESPERA_ADOCAO)
    finally:
        sc_common.STATE_DIR = estado


def ajustes_git_cofre(cofre, aplicar):
    """Regras de merge e quebra de linha, _SISTEMA fora do git. No cofre que ja tem
    historico, cada mudanca no git sai num commit proprio, feito sob a trava dos hooks.
    Sem aplicar, devolve o que falta; aplicando, o que foi feito."""
    itens = []
    attrs, ignore = os.path.join(cofre, ".gitattributes"), os.path.join(cofre, ".gitignore")
    falta_attrs, falta_ignore = _linhas_que_faltam(attrs, GITATTRIBUTES), _linhas_que_faltam(ignore, GITIGNORE)
    if falta_attrs:
        itens.append(".gitattributes")
    if falta_ignore:
        itens.append(".gitignore")
    tem_git = os.path.isdir(os.path.join(cofre, ".git"))
    sem_driver = tem_git and _git_cofre(cofre, "config", "merge.keep-local.driver")[1].strip() != "true"
    if sem_driver:
        itens.append("driver keep-local")
    tem_head = tem_git and _git_cofre(cofre, "rev-parse", "-q", "--verify", "HEAD")[0] == 0
    # Com -text, o CRLF e de proposito e o --renormalize nao o toca.
    crlf = tem_head and any(l.split()[0] in ("i/crlf", "i/mixed") and "attr/-text" not in l
                            for l in _git_cofre(cofre, "ls-files", "--eol")[1].splitlines() if l.strip())
    sistema = tem_head and bool(_git_cofre(cofre, "ls-files", "--", "_SISTEMA")[1].strip())
    if crlf:
        itens.append("quebra de linha normalizada")
    if sistema:
        itens.append("_SISTEMA fora do git")
    if not aplicar or not itens:
        return itens

    feito = []
    if falta_attrs:
        # No git, a ultima regra vence: as do kit entram antes, e as da pessoa continuam valendo.
        atual = ler(attrs) if os.path.isfile(attrs) else u""
        gravar(attrs, u"".join(l + u"\n" for l in falta_attrs) + atual)
        feito.append(".gitattributes")
    if falta_ignore:
        _acrescentar(ignore, falta_ignore)
        feito.append(".gitignore")
    if not tem_git:
        return feito
    if sem_driver:
        _git_cofre(cofre, "config", "merge.keep-local.name", "mantem a versao desta estacao")
        if _git_cofre(cofre, "config", "merge.keep-local.driver", "true")[0] == 0:
            feito.append("driver keep-local")
    if tem_head:
        rodou, commits = sob_trava(cofre, lambda: _commits_de_adocao(cofre, crlf, sistema))
        if rodou:
            feito += commits
        else:
            aviso("cofre: os hooks estao usando o git do cofre; rode o --aplicar de novo")
    return feito


def _commits_de_adocao(cofre, crlf, sistema):
    feito = []
    if _git_cofre(cofre, "diff", "--cached", "--quiet")[0]:
        aviso("cofre: ha mudanca em stage no git do cofre; faca o commit dela e rode o "
              "--aplicar de novo")
        return feito
    # So o rastreado conta: o --renormalize leva o conteudo atual dele junto, e o arquivo
    # novo ele nem toca.
    sujo = [l[3:] for l in _git_cofre(cofre, "status", "--porcelain")[1].splitlines()
            if not l.startswith("??") and l[3:] not in (".gitattributes", ".gitignore")]
    _git_cofre(cofre, "add", "--", ".gitattributes", ".gitignore")
    normaliza = False
    if crlf:
        if sujo:
            aviso("cofre: quebra de linha nao normalizada, ha %d arquivo(s) sem commit; "
                  "rode o --aplicar de novo depois do commit" % len(sujo))
        else:
            normaliza = _git_cofre(cofre, "add", "--renormalize", "--", ".")[0] == 0
    if _git_cofre(cofre, "diff", "--cached", "--quiet")[0]:
        r = _git_cofre(cofre, "commit", "-q", "-m", "kit: regras de merge e quebra de linha do cofre")
        if r[0]:
            _git_cofre(cofre, "reset", "-q")
            falha("cofre: o commit das regras de merge falhou:\n%s" % r[2].strip())
            return feito
        if normaliza:
            feito.append("quebra de linha normalizada")
    if sistema:
        _git_cofre(cofre, "rm", "-r", "-q", "--cached", "--", "_SISTEMA")
        r = _git_cofre(cofre, "commit", "-q", "-m", "kit: _SISTEMA passa a ser gerado pelo instalador")
        if r[0]:
            _git_cofre(cofre, "reset", "-q")
            falha("cofre: o commit que tira o _SISTEMA do git falhou:\n%s" % r[2].strip())
            return feito
        feito.append("_SISTEMA fora do git")
    return feito


# ------------------------------------------------------------------ obsidian

def obsidian_exe():
    return plataforma.obsidian_exe()


def obsidian_registro():
    return plataforma.obsidian_registro()


def cofre_registrado(cofre):
    try:
        cofres = json.loads(ler(obsidian_registro())).get("vaults", {})
    except Exception:
        return False
    alvo = os.path.normcase(os.path.normpath(cofre))
    return any(os.path.normcase(os.path.normpath(v.get("path", ""))) == alvo
               for v in cofres.values())


def obsidian_aberto():
    return plataforma.obsidian_aberto()


def obsidian(m, aplicar):
    instalado = obsidian_exe() is not None
    registrado = cofre_registrado(m["cofre"])
    if not aplicar:
        if not instalado:
            print("  novo   Obsidian (%s)" % plataforma.instalador_obsidian()[0])
        if not registrado:
            print("  novo   cofre aberto no Obsidian")
        return not (instalado and registrado)
    if not instalado:
        rotulo, comando = plataforma.instalador_obsidian(sim=bool(m.get("sim")))
        if comando:
            print("  ...    instalando o Obsidian pelo %s" % rotulo)
            subprocess.call(comando)
        if obsidian_exe() is None:
            aviso("Obsidian nao instalado. Baixe em https://obsidian.md e rode de novo.")
        else:
            print("  ok     Obsidian instalado")
    if registrado:
        return
    if obsidian_aberto():
        aviso("feche o Obsidian e rode --aplicar de novo para registrar o cofre,")
        print("         ou abra no Obsidian: Abrir pasta como cofre -> %s"
              % os.path.normpath(m["cofre"]))
        return
    arq = obsidian_registro()
    try:
        dados = json.loads(ler(arq)) if os.path.isfile(arq) else {}
    except Exception:
        aviso("%s ilegivel; abra o cofre pelo Obsidian" % arq)
        return
    backup(arq, "obsidian/obsidian.json")
    dados.setdefault("vaults", {})[os.urandom(8).hex()] = {
        "path": os.path.normpath(m["cofre"]), "ts": int(time.time() * 1000), "open": True}
    gravar(arq, json.dumps(dados))
    print("  ok     cofre registrado no Obsidian")


# ------------------------------------------------------------------ superpowers

def run(cmd, rotulo, timeout=600, env=None):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout, env=env or AMBIENTE_SUB)
    except subprocess.TimeoutExpired:
        falha("%s passou de %ds e foi interrompido" % (rotulo, timeout))
        return False
    except OSError as e:
        falha("%s nao rodou: %s" % (rotulo, e))
        return False
    if r.returncode != 0:
        falha("%s falhou: %s" % (rotulo, (r.stderr or r.stdout).strip()[:300]))
        return False
    return True


def superpowers_versao():
    """Versao do Superpowers instalada no Claude, ou None."""
    arq = os.path.join(CLAUDE, "plugins", "installed_plugins.json")
    try:
        entradas = json.loads(ler(arq)).get("plugins", {}).get("superpowers@superpowers-dev")
        return entradas[0].get("version") if entradas else None
    except Exception:
        return None


def _semver(tag):
    m = re.match(r"^v(\d+)\.(\d+)\.(\d+)$", tag)
    return tuple(int(x) for x in m.groups()) if m else None


def _rodar_com_prazo(cmd, timeout, env):
    """(codigo, saida) ou None se nao rodou ou estourou o prazo (ver sc_common)."""
    sys.path.insert(0, os.path.join(REPO, "claude", "hooks", "segundo-cerebro"))
    from sc_common import rodar_com_prazo
    r = rodar_com_prazo(cmd, timeout, env)
    return None if r is None else r[:2]


# Consulta so de leitura num repositorio publico: nada pode parar esperando teclado. BatchMode
# cobre o insteadOf que troca https por ssh; lowSpeed derruba conexao que aceita e trava.
AMBIENTE_CONSULTA = dict(AMBIENTE_SUB, GIT_SSH_COMMAND="ssh -o BatchMode=yes",
                         GCM_INTERACTIVE="never")


def superpowers_estavel_mais_nova(timeout=10):
    """Tag estavel mais nova do Superpowers no GitHub, ou None sem resposta. So le."""
    r = _rodar_com_prazo(["git", "-c", "http.lowSpeedLimit=1", "-c", "http.lowSpeedTime=%d" % timeout,
                          "ls-remote", "--tags", "--refs",
                          "https://github.com/obra/superpowers.git"],
                         timeout, AMBIENTE_CONSULTA)
    if r is None or r[0] != 0:
        return None
    # pre-release (v8.0.0-beta.1) nao casa com o _semver e fica de fora
    tags = [l.rsplit("refs/tags/", 1)[-1] for l in r[1].splitlines() if "refs/tags/" in l]
    estaveis = [t for t in tags if _semver(t)]
    return max(estaveis, key=_semver) if estaveis else None


def instalar_superpowers(aplicar):
    """Leva o Superpowers do Claude para SUPERPOWERS_REF. True = algo pendente."""
    atual, alvo = superpowers_versao(), SUPERPOWERS_REF.lstrip("v")
    if atual == alvo:
        return False
    if not aplicar:
        print("  %-6s plugin Superpowers no Claude (%s -> %s)"
              % ("novo" if atual is None else "muda", atual or "-", alvo))
        return True
    claude = shutil.which("claude")
    if not claude:
        aviso("CLI claude fora do PATH; instale pelo Claude Code:")
        print("         /plugin marketplace add obra/superpowers#%s" % SUPERPOWERS_REF)
        print("         /plugin install superpowers@superpowers-dev")
        return False
    # o add com outro ref troca a origem do marketplace; o update leva o plugin junto
    if not run([claude, "plugin", "marketplace", "add", "obra/superpowers#" + SUPERPOWERS_REF],
               "claude plugin marketplace add"):
        return False
    acao = "install" if atual is None else "update"
    if not run([claude, "plugin", acao, "superpowers@superpowers-dev", "--scope", "user"],
               "claude plugin " + acao):
        return False
    final = superpowers_versao()
    print("  ok     Superpowers no Claude: %s" % final if final == alvo else
          "  aviso  Superpowers no Claude ficou em %s, esperado %s" % (final, alvo))
    return False


# ------------------------------------------------------------------ modos

def ler_estado():
    try:
        return json.loads(ler(ESTADO))
    except Exception:
        return {}


def assinatura(texto):
    return hashlib.sha1(texto.encode("utf-8")).hexdigest()


def mesclar_json(caminho, alterar, criar=True):
    """Texto novo do JSON depois de alterar(dados), ou None se nada muda. Arquivo que nao
    e JSON puro (com comentario, por exemplo) fica como esta, com aviso."""
    if not os.path.isfile(caminho):
        if not criar:
            return None
        dados = {}
    else:
        try:
            dados = json.loads(ler(caminho))
        except Exception:
            aviso("%s nao e JSON puro; ajuste a mao" % caminho)
            return None
    antes = json.dumps(dados, sort_keys=True)
    alterar(dados)
    if json.dumps(dados, sort_keys=True) == antes and os.path.isfile(caminho):
        return None
    return json.dumps(dados, ensure_ascii=False, indent=2) + "\n"


PLAYWRIGHT_VERSAO = "0.0.86"
PLAYWRIGHT = {"command": "npx", "args": ["@playwright/mcp@" + PLAYWRIGHT_VERSAO]}
CONTEXT7_URL = "https://mcp.context7.com/mcp"
# versao fixa, como o Superpowers. O markitdown-mcp ainda e alfa: o pip so instala com a
# versao exata (ou --pre), e ele ja puxa o markitdown[all] da faixa dele.
MARKITDOWN_MCP_VERSAO = "0.0.1a8"
MARKITDOWN_PACOTES = ["markitdown[all]==0.1.9", "markitdown-mcp==" + MARKITDOWN_MCP_VERSAO]


def python_markitdown():
    """Python do venv do MarkItDown, ou None se o venv nao existe."""
    sub = ("Scripts", "python.exe") if os.name == "nt" else ("bin", "python")
    py = os.path.join(VENV_MARKITDOWN, *sub)
    return py if os.path.isfile(py) else None


def python310():
    """Primeiro Python 3.10+ que roda de verdade (o atalho da Microsoft Store existe no PATH
    e nao executa nada), ou None."""
    candidatos = [[python_exe()]]
    if os.name == "nt":
        candidatos += [["py", "-3.%d" % v] for v in range(13, 9, -1)]
    candidatos += [["python3.%d" % v] for v in range(13, 9, -1)]
    candidatos += [["python3"], ["python"]]
    sonda = "import sys; print('%d.%d' % sys.version_info[:2]); print(sys.executable)"
    for cand in candidatos:
        if shutil.which(cand[0]) is None and not os.path.isfile(cand[0]):
            continue
        try:
            r = subprocess.run(cand + ["-c", sonda], capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=30, env=AMBIENTE_SUB)
        except Exception:
            continue
        linhas = r.stdout.splitlines() if r.returncode == 0 else []
        if len(linhas) < 2 or not re.match(r"^\d+\.\d+$", linhas[0].strip()):
            continue
        versao = tuple(int(x) for x in linhas[0].strip().split("."))
        if versao >= (3, 10) and linhas[1].strip():
            return linhas[1].strip()
    return None


def python_do_mcp_markitdown():
    """Python que o MCP do MarkItDown usa: o do venv; sem venv, o dos hooks."""
    return python_markitdown() or python_exe()


def markitdown_versao(timeout=60):
    """Versao do markitdown-mcp no venv do MarkItDown ou, sem venv, no Python dos hooks."""
    try:
        r = subprocess.run([python_do_mcp_markitdown(), "-c",
                            "import importlib.metadata as m, markitdown_mcp;"
                            "print(m.version('markitdown-mcp'))"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=timeout, env=AMBIENTE_SUB)
    except Exception:
        return None
    if r.returncode != 0:
        return None
    return r.stdout.strip() or None


def mcp_servidores(playwright=True):
    """MCP do kit no formato do Cursor. O MarkItDown so entra com o pacote instalado: sem
    ele, o servidor registrado quebraria em toda sessao."""
    s = {"playwright": dict(PLAYWRIGHT)} if playwright else {}
    s["context7"] = {"url": CONTEXT7_URL}
    if markitdown_versao():
        s["markitdown"] = {"command": python_do_mcp_markitdown(), "args": ["-m", "markitdown_mcp"]}
    return s


def playwright_no_vscode():
    """O VS Code guarda os MCP no mcp.json dele, que aceita comentario: procura no texto."""
    mcp = os.path.join(os.path.dirname(VSCODE_SETTINGS), "mcp.json")
    return os.path.isfile(mcp) and "@playwright/mcp" in ler(mcp)


def configs_json(m):
    """MCP e commit sem atribuicao no Cursor e no Copilot: (destino, rotulo, texto)."""
    saida = []

    def mcp(copilot):
        servidores = mcp_servidores()

        def alterar(d):
            atuais = d.setdefault("mcpServers", {})
            for nome, spec in servidores.items():
                if copilot:
                    spec = dict(spec, type="http" if "url" in spec else "stdio", tools=["*"])
                atuais.setdefault(nome, spec)
        return alterar

    def cursor_atribuicao(d):
        a = d.setdefault("attribution", {})
        a["attributeCommitsToAgent"] = False
        a["attributePRsToAgent"] = False

    def copilot_atribuicao(d):
        d["includeCoAuthoredBy"] = False

    def vscode(d):
        d["git.addAICoAuthor"] = "off"
        # sem o Playwright, o navegador integrado e o unico do agente
        if playwright_no_vscode():
            d["workbench.browser.enableChatTools"] = False

    itens = []
    if tem(m, "cursor"):
        itens += [(os.path.join(CURSOR, "mcp.json"), "cursor/mcp.json", mcp(False), True),
                  (os.path.join(CURSOR, "cli-config.json"), "cursor/cli-config.json",
                   cursor_atribuicao, False)]
    if tem(m, "copilot"):
        itens += [(os.path.join(COPILOT, "mcp-config.json"), "copilot/mcp-config.json",
                   mcp(True), True),
                  (os.path.join(COPILOT, "settings.json"), "copilot/settings.json",
                   copilot_atribuicao, True),
                  (VSCODE_SETTINGS, "vscode/settings.json", vscode, False)]
    for destino, rotulo, alterar, criar in itens:
        texto = mesclar_json(destino, alterar, criar)
        if texto is not None:
            saida.append((destino, rotulo, texto))
    return saida


def espelhos(m):
    """Arquivos gerados na instalacao a partir de outro do repo: (origem, destino,
    rotulo, texto). Tem protecao de edicao como os do mapa, mas nao entram no --coletar."""
    saida = []
    origem = os.path.join(REPO, "cofre", "_SISTEMA", "AGENTS-CODEX.md")
    if tem(m, "codex") or tem(m, "copilot"):
        texto = renderizar(ler(origem), m)
    # sem o cofre, o Codex recebe so as regras: o resto do arquivo e do segundo cerebro
    if tem(m, "codex"):
        saida.append((origem, AGENTSMD, "codex/AGENTS.md", texto))
    if tem(m, "copilot"):
        saida.append((origem, os.path.join(COPILOT, "copilot-instructions.md"),
                      "copilot/copilot-instructions.md", texto))
        saida.append((origem, os.path.join(COPILOT, "instructions", "dev-ai-setup.instructions.md"),
                      "copilot/instructions/dev-ai-setup.instructions.md",
                      '---\napplyTo: "**"\n---\n\n' + texto))
    return saida


def alvos(m):
    for origem, destino, rotulo in mapa(m):
        yield origem, destino, rotulo, (renderizar(ler(origem), m) if origem.endswith(".md")
                                        else ler(origem))
    for item in espelhos(m):
        yield item


def comparar(m, mostrar_diff, silencioso=False):
    """Devolve (mudancas, settings_novo, conflitos, em_dia). Nao grava nada; silencioso
    tambem nao imprime (o doctor so quer o resultado).

    conflito = o destino foi editado na maquina desde a ultima instalacao (a
    assinatura gravada no estado nao bate). Ele nao e sobrescrito sem --forcar.
    """
    def dizer(texto):
        if not silencioso:
            print(texto)

    instalados = ler_estado().get("instalados", {})
    mudancas, conflitos, em_dia = [], [], {}
    for origem, destino, rotulo, novo in alvos(m):
        atual = ler(destino) if os.path.isfile(destino) else None
        if atual == novo:
            em_dia[rotulo] = assinatura(novo)
            continue
        if (atual is not None and rotulo in instalados
                and instalados[rotulo] != assinatura(atual) and not m.get("forcar")):
            conflitos.append(rotulo)
            dizer("  EDITADO NA MAQUINA  %s" % rotulo)
            continue
        mudancas.append((origem, destino, rotulo, novo))
        dizer("  %-6s %s" % ("novo" if atual is None else "muda", rotulo))
        if mostrar_diff and atual is not None:
            for linha in difflib.unified_diff(atual.splitlines(), novo.splitlines(),
                                              "instalado", "repositorio", lineterm="", n=1):
                dizer("         " + linha)
    if (m["sc"] or guarda_fora_do_claude(m)) and usa_lancador(m):
        lanc = lancador_texto()
        if not os.path.isfile(LANCADOR) or ler(LANCADOR) != lanc.replace("\r\n", "\n"):
            rotulo = "claude/hooks/segundo-cerebro/" + os.path.basename(LANCADOR)
            mudancas.append((None, LANCADOR, rotulo, lanc))
            dizer("  muda   ~/.%s" % rotulo)
    hooks = codex_hooks_json(m)
    if hooks is not None:
        mudancas.append((None, CODEX_HOOKS, "codex/hooks.json", hooks))
        dizer("  muda   ~/.codex/hooks.json (hooks do kit)")
    for destino, rotulo, texto in configs_json(m) + hooks_cursor_copilot(m):
        mudancas.append((None, destino, rotulo, texto))
        dizer("  muda   %s" % rotulo)
    antes, depois = settings_mesclado(m) if tem(m, "claude") else ({}, {})
    settings_novo = None
    if antes != depois:
        settings_novo = depois
        chaves = sorted(k for k in set(antes) | set(depois) if antes.get(k) != depois.get(k))
        dizer("  muda   ~/.claude/settings.json (%s)" % ", ".join(chaves))
    if conflitos:
        dizer("         -> o arquivo mudou na maquina desde a ultima instalacao e ficou como")
        dizer("            esta. Traga para o repo com --coletar, ou descarte com --forcar.")
    return mudancas, settings_novo, conflitos, em_dia


def validar_configs(m):
    """(caminho, erro) dos JSON/TOML do usuario que o --aplicar vai mesclar. Ausente nao e erro."""
    erros = []
    json_arqs = [SETTINGS, CONFIG, ESTADO, CLAUDE_JSON, CODEX_HOOKS,
                 os.path.join(CURSOR, "hooks.json"), os.path.join(CURSOR, "mcp.json"),
                 os.path.join(COPILOT, "mcp-config.json"), os.path.join(COPILOT, "settings.json")]
    for arq in json_arqs:
        try:
            ler_json(arq)
        except (ValueError, OSError) as e:
            erros.append((arq, str(e).replace(arq + ": ", "", 1)))
    toml = os.path.join(CODEX, "config.toml")
    if os.path.isfile(toml):
        try:
            import tomllib
        except ImportError:
            aviso("TOML nao validado (Python < 3.11)")
        else:
            try:
                tomllib.loads(ler(toml))
            except (tomllib.TOMLDecodeError, OSError) as e:
                erros.append((toml, str(e)))
    return erros


def _prefixo_do_rotulo(rotulo, m=None):
    """(pasta no repo, pasta na maquina, resto) do rotulo, ou None se nao e arquivo do mapa."""
    cofre = m.get("cofre") if m else None
    tabela = (("claude/", os.path.join(REPO, "claude"), CLAUDE),
              ("cofre/", os.path.join(REPO, "cofre"), cofre),
              ("regras/", os.path.join(REPO, "cofre", "_SISTEMA"), REGRAS_LOCAL),
              ("agentes/skills/", os.path.join(REPO, "agentes", "skills"), AGENTS_SKILLS),
              ("codex/agents/", os.path.join(REPO, "codex", "agents"), os.path.join(CODEX, "agents")),
              ("cursor/agents/", os.path.join(REPO, "cursor", "agents"),
               os.path.join(CURSOR, "agents")),
              ("cursor/skills/", os.path.join(REPO, "cursor", "skills"),
               os.path.join(CURSOR, "skills")),
              ("copilot/agents/", os.path.join(REPO, "copilot", "agents"),
               os.path.join(COPILOT, "agents")))
    for prefixo, repo, maquina_ in tabela:
        if rotulo.startswith(prefixo):
            resto = rotulo[len(prefixo):]
            if not resto or ".." in resto.split("/") or os.path.isabs(resto):
                return None
            # o lancador e gerado na instalacao: nao existe no repo, nunca e orfao
            if rotulo == "claude/hooks/segundo-cerebro/" + os.path.basename(LANCADOR):
                return None
            return repo, maquina_, resto
    return None


def origem_do_rotulo(rotulo):
    """Arquivo do repo de onde o rotulo vem; None para espelho, gerado ou rotulo desconhecido."""
    achado = _prefixo_do_rotulo(rotulo)
    return os.path.join(achado[0], *achado[2].split("/")) if achado else None


def destino_do_rotulo(rotulo, m):
    achado = _prefixo_do_rotulo(rotulo, m)
    if not achado or not achado[1]:
        return None
    return os.path.join(achado[1], *achado[2].split("/"))


def orfaos(m, instalados):
    """(rotulo, destino) do que o kit instalou e a origem saiu do repo, ou que o plugin passou
    a entregar. So isso conta: ferramenta nao detectada hoje ou cofre desligado nao tornam
    nada orfao."""
    saida = []
    substituidos = substituidos_pelo_plugin(m)
    for rotulo in sorted(instalados):
        origem = origem_do_rotulo(rotulo)
        if origem is None or (os.path.exists(origem) and not rotulo.startswith(substituidos)):
            continue
        if rotulo.startswith(("cofre/", "claude/hooks/segundo-cerebro/")) and not m["sc"]:
            continue
        destino = destino_do_rotulo(rotulo, m)
        if destino and os.path.isfile(destino):
            saida.append((rotulo, destino))
    return saida


def tirar_pastas_vazias(destino):
    bases = (CLAUDE, CODEX, CURSOR, COPILOT, AGENTS_SKILLS, REGRAS_LOCAL)
    d = os.path.dirname(destino)
    while any(d.startswith(b + os.sep) for b in bases) and os.path.isdir(d) and not os.listdir(d):
        os.rmdir(d)
        d = os.path.dirname(d)


def tirar_orfaos(m, instalados):
    substituidos = substituidos_pelo_plugin(m)
    for rotulo, destino in orfaos(m, instalados):
        motivo = "o plugin dev-ai-kit entrega" if rotulo.startswith(substituidos) else "fora do repo"
        if assinatura(ler(destino)) != instalados[rotulo]:
            print("  ficou  %s (%s, editado na maquina)" % (rotulo, motivo))
            continue
        backup(destino, rotulo)
        os.remove(destino)
        del instalados[rotulo]
        print("  saiu   %s (%s)" % (rotulo, motivo))
        tirar_pastas_vazias(destino)


def aplicar_cofre(m, args):
    """Repositorio privado, esqueleto, config.json do hook e espelho, nesta ordem."""
    eu = sys.modules[__name__]
    remoto, espelho = cofre_remoto.desejado(eu, m, args)
    remoto_ok = not remoto or cofre_remoto.ligar_remoto(eu, m, remoto)
    falta = esqueleto_cofre(m["cofre"], True)
    if falta:
        print("  ok     cofre: criado %s" % ", ".join(falta))
    if m["cfg"] is None:
        cfg = dict(CONFIG_PADRAO, vault=m["cofre"].replace("\\", "/"), clientes=m["clientes"])
        if m.get("niveis"):
            cfg["niveis"] = m["niveis"]
        gravar(CONFIG, json.dumps(cfg, ensure_ascii=False, indent=2) + "\n")
        m["cfg"] = cfg
        print("  ok     config.json criado")
    else:
        faltando = [k for k in CONFIG_PADRAO if k not in m["cfg"]]
        # 24000 era o padrao gravado pelo instalador antigo: so o valor mexido a mao fica
        obsoleta = m["cfg"].get("max_chars_indices") == 24000
        if faltando or obsoleta:
            backup(CONFIG, "config.json")
            for k in faltando:
                m["cfg"][k] = CONFIG_PADRAO[k]
            if obsoleta:
                del m["cfg"]["max_chars_indices"]
            gravar(CONFIG, json.dumps(m["cfg"], ensure_ascii=False, indent=2) + "\n")
            if faltando:
                print("  ok     config.json: chaves novas %s" % ", ".join(faltando))
            if obsoleta:
                print("  ok     config.json: max_chars_indices padrao antigo removido")
    # So depois do cofre pronto: com a chave gravada, os hooks passam a sincronizar.
    if remoto_ok:
        cofre_remoto.gravar_escolha(eu, m, "remoto_cofre", remoto)
    if not espelho or cofre_remoto.ligar_espelho(eu, m, espelho):
        cofre_remoto.gravar_escolha(eu, m, "espelho_cofre", espelho)


def aplicar(m, args=None):
    """Grava tudo; com `args` (o --aplicar do main), antes pergunta e grava a escolha dos extras.
    A escolha vem depois da pre-checagem para config invalida nao deixar nada gravado."""
    erros = validar_configs(m)
    if erros:
        falha("config do usuario invalida; nada foi gravado. Corrija e rode de novo:\n" +
              "\n".join("%s: %s" % e for e in erros))
        return -1
    if args is not None:
        kit_extras.escolhidos(sys.modules[__name__], m, args)
    instalar_dependencias(m, True)
    instalar_markitdown(m, True)
    if tem(m, "claude"):
        instalar_superpowers(True)
    if tem(m, "codex"):
        instalar_superpowers_codex(True)
    if tem(m, "cursor"):
        instalar_superpowers_cursor(True)
    if tem(m, "copilot"):
        instalar_superpowers_copilot(True)
    instalar_plugin_kit(m, True)
    # depois da instalacao, que pode religar o plugin
    ajustar_superpowers(m, True)
    ajustar_plugin_kit(m, True)
    if m["sc"]:
        aplicar_cofre(m, args or set())

    registro_settings = None
    if tem(m, "claude"):
        atual = ler_json(SETTINGS)
        _, registro_settings, mantidas = chaves_do_kit(
            atual, ler_estado().get("settings_kit", {}))
        avisar_chaves_mantidas(atual, mantidas)
    mudancas, settings_novo, conflitos, em_dia = comparar(m, False)
    # assinatura do que esta instalado: e ela que revela edicao feita na maquina depois
    instalados = ler_estado().get("instalados", {})
    instalados.update(em_dia)
    for origem, destino, rotulo, novo in mudancas:
        backup(destino, rotulo)
        gravar(destino, novo)
        if destino == LANCADOR and os.name != "nt":
            os.chmod(destino, 0o755)
        if origem is not None:
            instalados[rotulo] = assinatura(novo)
        if rotulo == "codex/hooks.json":
            aviso("o Codex so roda hook aprovado: abra o Codex e aprove os hooks do kit")
            print("         (guarda e segundo cerebro; tela de hooks, ou /hooks na CLI)")
    tirar_orfaos(m, instalados)
    if settings_novo is not None:
        backup(SETTINGS, "settings.json")
        gravar(SETTINGS, json.dumps(settings_novo, ensure_ascii=False, indent=2) + "\n")
    novo_estado = {"segundo_cerebro": m["sc"], "instalados": instalados,
                   "commit": commit_repo(), "aplicado_em": time.strftime("%Y-%m-%d %H:%M")}
    if "extras" in ler_estado():
        novo_estado["extras"] = ler_estado()["extras"]
    if registro_settings is not None:
        novo_estado["settings_kit"] = registro_settings
    elif "settings_kit" in ler_estado():
        novo_estado["settings_kit"] = ler_estado()["settings_kit"]
    gravar(ESTADO, json.dumps(novo_estado, indent=2, sort_keys=True) + "\n")
    # extra quebrado nao pode barrar o resto do --aplicar, que sem isso falharia a cada rodada
    try:
        extras_mudaram = kit_extras.instalar_extras(sys.modules[__name__], m, True)
    except Exception as e:
        falha("extras: %s" % e)
        extras_mudaram = False
    limpar_antigos()
    if m["sc"]:
        st = os.path.join(HOOKDIR, "state")
        if not os.path.isdir(st):
            os.makedirs(st)
        obsidian(m, True)
    codex = mcp_codex(m, True)
    codex = agentes_codex(m, True) or codex
    instalar_mcp_claude(m, True)
    if os.path.isdir(BACKUP):
        print("  backup %s" % BACKUP)
    return len(mudancas) + (settings_novo is not None) + codex + extras_mudaram


def vazamentos(texto, m):
    """Nomes e pastas de cliente no texto. O repo circula entre maquinas de clientes
    diferentes, entao nada disso pode subir. "pessoal" e palavra comum e fica de fora."""
    achados = []
    t = texto.replace("\\", "/").lower()
    for nome, pastas in m["clientes"].items():
        if nome != "pessoal" and re.search(r"\b%s\b" % re.escape(nome), texto, re.I):
            achados.append(nome)
        for p in pastas:
            p = p.replace("\\", "/").rstrip("/").lower()
            if p and p in t and p not in achados:
                achados.append(p)
    return achados


def coletar(m):
    n, bloqueados = 0, []
    for origem, destino, rotulo in mapa(m):
        if not os.path.isfile(destino):
            continue
        if not m["sc"] and rotulo == "claude/CLAUDE.md":
            print("  pulado %s (sem o segundo cerebro a secao do cofre nao esta instalada;"
                  " edite no repositorio)" % rotulo)
            continue
        if desligada(m, "orquestrador") and rotulo == "claude/CLAUDE.md":
            print("  pulado %s (com o orquestrador desligado a secao dele nao esta instalada;"
                  " edite no repositorio)" % rotulo)
            continue
        atual = ler(destino)
        texto = desrenderizar(atual, m, ler(origem)) if origem.endswith(".md") else atual
        if texto == ler(origem):
            continue
        if rotulo in GERADOS:
            print("  pulado %s: e gerado; leve a mudanca para %s e rode --gerar"
                  % (rotulo, fonte_de(rotulo)))
            continue
        achados = vazamentos(texto, m)
        if achados and not m.get("forcar"):
            bloqueados.append(rotulo)
            print("  BLOQUEADO %s: cita cliente (%s)" % (rotulo, ", ".join(achados)))
            continue
        gravar(origem, texto)
        n += 1
        print("  coletado %s" % rotulo)
    if bloqueados:
        print("Arquivos com cliente nao foram coletados. Tire a citacao na maquina e rode de")
        print("novo, ou use --forcar se tiver certeza (o repo vai para maquinas de outros clientes).")
    print("%d arquivo(s) coletado(s). Confira com git diff e commite." % n)


def commit_repo():
    try:
        c = subprocess.check_output(["git", "-C", REPO, "rev-parse", "--short", "HEAD"],
                                    stderr=subprocess.DEVNULL, timeout=30,
                                    env=AMBIENTE_SUB).decode("utf-8", "replace").strip()
        sujo = subprocess.check_output(["git", "-C", REPO, "status", "--porcelain"],
                                       stderr=subprocess.DEVNULL, timeout=30,
                                       env=AMBIENTE_SUB).decode("utf-8", "replace").strip()
        return c + ("+alteracoes" if sujo else "")
    except Exception:
        return "?"


def limpar_antigos():
    """Mantem os 10 backups mais novos e apaga estado de sessao com mais de 30 dias."""
    base = os.path.dirname(BACKUP)
    if os.path.isdir(base):
        pastas = sorted(d for d in os.listdir(base)
                        if d != "original" and os.path.isdir(os.path.join(base, d)))
        for d in pastas[:-10]:
            shutil.rmtree(os.path.join(base, d), ignore_errors=True)
    st = os.path.join(HOOKDIR, "state")
    if os.path.isdir(st):
        limite = time.time() - 30 * 86400
        for a in os.listdir(st):
            p = os.path.join(st, a)
            velho = os.path.isfile(p) and os.path.getmtime(p) < limite
            if velho and (a.endswith(".json") and not a.startswith("cache-")
                          or a.startswith("resumo-") and a.endswith(".md")
                          or a.startswith(("ss-", "compact-"))):
                try:
                    os.remove(p)
                except OSError:
                    pass
        relatorios = sorted(a for a in os.listdir(st)
                            if a.startswith("curadoria-") and a.endswith(".md"))
        for a in relatorios[:-12]:
            try:
                os.remove(os.path.join(st, a))
            except OSError:
                pass


def status(m):
    est = ler_estado()
    print("  kit instalado : %s em %s" % (est.get("commit", "?"), est.get("aplicado_em", "?")))
    print("  kit no repo   : %s" % commit_repo())
    print("  Superpowers   : Claude %s, Codex %s, Cursor %s, Copilot %s (fixado %s)" % (
        superpowers_versao() or "-", superpowers_codex_estado()[0] or "-",
        "importa do Claude" if tem(m, "cursor") and superpowers_cursor_importa()
        else versao_plugin(superpowers_cursor_pasta()) or "-",
        versao_plugin(superpowers_copilot_pasta()) or "-", SUPERPOWERS_REF))
    k = sys.modules[__name__]
    no_cursor = ("importa do Claude" if tem(m, "cursor") and plugin_kit.cursor_importa_do_claude(k, m)
                 else plugin_kit.confirmado(k, "cursor") or "-")
    print("  Plugin kit    : Claude %s, Codex %s, Copilot %s, Cursor %s (fixado %s)" % tuple(
        [plugin_kit.confirmado(k, f) or "-" for f in ("claude", "codex", "copilot")]
        + [no_cursor, KIT_PLUGIN_REF]))
    print("  arquivos      : %d com assinatura" % len(est.get("instalados", {})))
    print("  desligadas    : %s" % (", ".join(sorted(m.get("desligadas") or ())) or "nenhuma"))
    for i, linha in enumerate(kit_extras.linhas_status(sys.modules[__name__], m)):
        print("  %-13s : %s" % ("extras" if i == 0 else "", linha))
    try:
        claude_mcp = sorted(ler_json(CLAUDE_JSON, {}).get("mcpServers", {}))
    except (ValueError, OSError):
        claude_mcp = []
    print("  MCP no Claude : %s; MarkItDown %s (fixado %s)" % (
        ", ".join(claude_mcp) or "nenhum", markitdown_versao() or "-", MARKITDOWN_MCP_VERSAO))
    log = os.path.join(HOOKDIR, "state", "erro.log")
    if os.path.isfile(log):
        linhas = [l for l in ler(log).splitlines() if l.startswith("=== ")]
        print("  erros de hook : %d registrados, ultimo %s" % (
            len(linhas), linhas[-1][4:] if linhas else "?"))
        print("                  detalhe em %s" % log)
    else:
        print("  erros de hook : nenhum")
    log = os.path.join(GUARDADIR, "state", "erro.log")
    if os.path.isfile(log):
        print("  erros guarda  : %d registrados, detalhe em %s" % (
            len([l for l in ler(log).splitlines() if l.startswith("=== ")]), log))


def dono_do_remoto():
    try:
        url = subprocess.check_output(["git", "-C", REPO, "remote", "get-url", "origin"],
                                      stderr=subprocess.DEVNULL, timeout=30,
                                      env=AMBIENTE_SUB).decode("utf-8", "replace").strip()
    except Exception:
        return None
    dono = re.search(r"[:/]([^/:]+)/[^/]+?(?:\.git)?$", url)
    return dono.group(1) if dono else None


def identificadores_pessoais(m):
    """Tudo que identifica quem montou o kit: nome, clientes e pastas deles, identidade
    git e o dono do repositorio remoto. Nada disso pode ir no pacote."""
    termos = set()
    if m.get("nome"):
        termos.add(m["nome"])
    for nome, pastas in (m.get("clientes") or {}).items():
        if nome != "pessoal":
            termos.add(nome)
        for p in pastas:
            # a pasta inteira e o ultimo nome dela: os dois identificam
            p = p.replace("\\", "/").rstrip("/")
            termos.add(p)
            ultimo = p.rsplit("/", 1)[-1]
            if len(ultimo) >= 4:
                termos.add(ultimo)
    for chave in ("user.name", "user.email"):
        for escopo in ("--global", "--local"):
            try:
                v = subprocess.check_output(["git", "-C", REPO, "config", escopo, chave],
                                            stderr=subprocess.DEVNULL, timeout=30,
                                            env=AMBIENTE_SUB).decode("utf-8", "replace").strip()
            except Exception:
                v = ""
            if v:
                termos.add(v)
                termos.update(x for x in re.split(r"[\s@.]+", v) if len(x) >= 4)
    dono = dono_do_remoto()
    if dono:
        termos.add(dono)
    # pedacos de e-mail que sao provedores, nao pessoas (inclusive o noreply do GitHub,
    # <id>+<login>@users.noreply.github.com, cujo pedaco pessoal e o <id>+<login>); e os
    # caminhos padrao que o proprio kit sugere (D:/Dev/AI/segundo-cerebro e acima)
    comuns = {"gmail", "outlook", "hotmail", "yahoo", "users", "noreply", "github"}
    caminho = COFRE_PADRAO.lower()
    while "/" in caminho:
        comuns.add(caminho)
        caminho = caminho.rsplit("/", 1)[0]
    return sorted(t for t in termos if t.lower() not in comuns)


GIST_WEB = "ab109e9c9c6701d12ab4028f71cc34b5"
BLOCO_WEB = re.compile(r"<!-- web:inicio -->.*?<!-- web:fim -->\n?", re.S)


def publicar_web():
    """Leva os scripts de web/ para o gist publico e confere que ele serve o mesmo texto."""
    import urllib.request
    gh = shutil.which("gh")
    if not gh:
        falha("falta o GitHub CLI (gh)")
        return 1
    falhou = 0
    for nome in sorted(os.listdir(os.path.join(REPO, "web"))):
        local = os.path.join(REPO, "web", nome)
        if not run([gh, "gist", "edit", GIST_WEB, "--filename", nome, local], "gh gist edit " + nome):
            falhou = 1
            continue
        try:
            dono = subprocess.check_output([gh, "api", "gists/" + GIST_WEB, "--jq", ".owner.login"],
                                           stderr=subprocess.DEVNULL, timeout=60,
                                           env=AMBIENTE_SUB).decode("utf-8", "replace").strip()
            url = "https://gist.githubusercontent.com/%s/%s/raw/%s" % (dono, GIST_WEB, nome)
            servido = urllib.request.urlopen(url, timeout=20).read().decode("utf-8")
        except Exception as e:
            aviso("%s publicado, mas nao deu para conferir: %s" % (nome, e))
            continue
        if servido.replace("\r\n", "\n") == ler(local):
            print("  ok     %s publicado e conferido" % nome)
        else:
            # a URL raw tem cache de alguns minutos: diferenca logo depois da edicao e normal
            aviso("%s publicado; a URL raw ainda serve a versao anterior (cache)" % nome)
    return falhou


def preparar_pacote(pasta):
    """Ajusta a copia exportada: tira historico de decisoes pessoais, o clone do repo e a
    instalacao pela web, que aponta para o repositorio privado de quem montou o kit."""
    for p in glob.glob(os.path.join(pasta, "cofre", "_SISTEMA", "*.md")):
        t = ler(p)
        if "\n## Histórico" in t:
            t = t[:t.index("\n## Histórico")].rstrip("\n").rstrip("-").rstrip("\n") + "\n"
            gravar(p, t)
    historico = os.path.join(pasta, "cofre", "_SISTEMA", "HISTORICO-REGRAS.md")
    if os.path.isfile(historico):
        os.remove(historico)
    readme = os.path.join(pasta, "README.md")
    if os.path.isfile(readme):
        texto = BLOCO_WEB.sub("", ler(readme))
        texto = texto.replace("### 1. Clone o repositório", "### 1. Descompacte o pacote")
        gravar(readme, re.sub(r"(?m)^git clone \S+ (\S+)$",
                              r"# descompacte o pacote numa pasta, por exemplo \1, e entre nela",
                              texto))
    if os.path.isdir(os.path.join(pasta, "web")):
        shutil.rmtree(os.path.join(pasta, "web"))


def termos_no_texto(texto, termos):
    plano = texto.replace("\\", "/").lower()
    return [t for t in termos if re.search(r"(?<!\w)%s(?!\w)" % re.escape(t.lower()), plano)]


def achar_pessoais(pasta, termos):
    achados = []
    for raiz, _, arquivos in os.walk(pasta):
        for a in arquivos:
            if a == "LICENSE":
                continue  # o aviso de copyright leva o nome do autor por definicao
            p = os.path.join(raiz, a)
            try:
                texto = ler(p)
            except Exception:
                continue
            for t in termos_no_texto(texto, termos):
                achados.append("%s: %s" % (os.path.relpath(p, pasta), t))
    return achados


def montar_pacote(m, tmp, testar=True):
    """Exporta o ultimo commit para tmp/dev-ai-setup, tira o que e pessoal e confere.
    Devolve (pasta, commit, termos verificados), ou None com o motivo ja impresso."""
    import tarfile
    if not os.path.exists(os.path.join(REPO, ".git")):
        falha("o comando precisa rodar no repositorio git do kit, nao num pacote")
        return None
    sujo = subprocess.check_output(["git", "-C", REPO, "status", "--porcelain"], timeout=60,
                                   env=AMBIENTE_SUB).decode("utf-8", "replace").strip()
    if sujo:
        aviso("ha alteracao nao commitada; o pacote sai do ultimo commit, sem ela")
    commit = subprocess.check_output(["git", "-C", REPO, "rev-parse", "--short", "HEAD"],
                                     timeout=60, env=AMBIENTE_SUB).decode("utf-8", "replace").strip()
    pasta = os.path.join(tmp, "dev-ai-setup")
    os.makedirs(pasta)
    arq = subprocess.run(["git", "-C", REPO, "archive", "--format=tar", "HEAD"],
                         capture_output=True, check=True, timeout=120,
                         env=AMBIENTE_SUB).stdout
    with tarfile.open(fileobj=io.BytesIO(arq)) as tar:
        try:
            tar.extractall(pasta, filter="data")
        except TypeError:
            # Python sem o filtro, como o 3.9 das Command Line Tools do macOS
            tar.extractall(pasta)
    preparar_pacote(pasta)

    termos = identificadores_pessoais(m)
    achados = achar_pessoais(pasta, termos)
    if achados:
        falha("o pacote citaria dados pessoais; nada foi gerado:")
        for a in achados:
            print("         " + a)
        return None

    if testar:
        r = subprocess.run([sys.executable, "-m", "unittest", "discover", "tests"],
                           cwd=pasta, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=600, env=AMBIENTE_SUB)
        if r.returncode != 0:
            falha("os testes falharam dentro do pacote; nada foi gerado:")
            print(r.stderr[-2000:])
            return None
    for raiz, pastas, _ in os.walk(pasta):
        for d in [d for d in pastas if d == "__pycache__"]:
            shutil.rmtree(os.path.join(raiz, d), ignore_errors=True)
    return pasta, commit, termos


def empacotar(m, destino=None, testar=True):
    """Gera um zip do kit, do ultimo commit, sem historico e sem nada que identifique
    quem o montou. Recusa gerar se achar dado pessoal ou se os testes falharem."""
    import tempfile
    import zipfile
    tmp = tempfile.mkdtemp(prefix="dev-ai-setup-")
    try:
        montado = montar_pacote(m, tmp, testar)
        if not montado:
            return 1
        pasta, commit, termos = montado
        destino = destino or os.path.join(REPO, "dist", "dev-ai-setup-%s-%s.zip"
                                          % (time.strftime("%Y%m%d"), commit))
        if not os.path.isdir(os.path.dirname(destino)):
            os.makedirs(os.path.dirname(destino))
        n = 0
        with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
            for raiz, _, arquivos in os.walk(pasta):
                for a in sorted(arquivos):
                    p = os.path.join(raiz, a)
                    z.write(p, os.path.relpath(p, tmp))
                    n += 1
        print("  ok     %s" % destino)
        print("         %d arquivos, commit %s, %d termos pessoais verificados" % (n, commit, len(termos)))
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# so o nome: o dono vem do origin na hora, porque o login escrito aqui iria no pacote
NOME_PUBLICO = "dev-ai-kit"


def readme_publico(texto, url):
    """Do README do pacote para o do repositorio publico: o titulo e o passo 1, que no
    pacote manda descompactar, passam a apontar para o clone publico."""
    nome = re.sub(r"\.git$", "", url.rstrip("/").replace("\\", "/").rsplit("/", 1)[-1])
    texto = re.sub(r"\A# .*", "# " + nome, texto)
    fim_intro = texto.index("\n\n", texto.index("\n\n") + 2)
    texto = (texto[:fim_intro] + " Dentro da máquina, o kit se chama `dev-ai-setup` "
             "(pastas de backup, estado e instruções)." + texto[fim_intro:])
    texto = texto.replace("### 1. Descompacte o pacote", "### 1. Clone o repositório")
    texto = re.sub(r"(?m)^# descompacte o pacote numa pasta, por exemplo (\S+), e entre nela$",
                   lambda mt: "git clone %s %s" % (url, mt.group(1)), texto)
    return texto.replace("D:/Dev/AI/dev-ai-setup", "D:/Dev/AI/" + nome).replace(
        "`~/dev-ai-setup`", "`~/%s`" % nome)


def espelhar(origem, destino):
    """destino passa a ter exatamente o conteudo de origem, menos o .git dele: o que
    sumiu da fonte some tambem, que copiar por cima nao faria."""
    for item in os.listdir(destino):
        if item == ".git":
            continue
        p = os.path.join(destino, item)
        if os.path.isdir(p):
            shutil.rmtree(p)
        else:
            os.remove(p)
    for item in os.listdir(origem):
        p = os.path.join(origem, item)
        if os.path.isdir(p):
            shutil.copytree(p, os.path.join(destino, item))
        else:
            shutil.copy2(p, destino)


def autor_publico():
    """(login, e-mail noreply do GitHub) para o commit publico: nem o nome civil do
    user.name nem o e-mail real vao para o repositorio aberto."""
    try:
        login, id_ = subprocess.check_output(
            ["gh", "api", "user", "--jq", '"\\(.login) \\(.id)"'],
            stderr=subprocess.DEVNULL, timeout=60,
            env=AMBIENTE_SUB).decode("utf-8", "replace").split()
    except Exception:
        return None
    return (login, "%s+%s@users.noreply.github.com" % (id_, login))


CAMINHOS_DO_PLUGIN = ["plugin", ".claude-plugin", ".codex-plugin", ".agents/plugins",
                      ".github/plugin", ".cursor-plugin"]


def conteudo_do_plugin(git, ref=None):
    """Arquivos do plugin como (modo, sha, caminho): os do indice, ou os do commit ref."""
    if ref:
        comando, campos = ["ls-tree", "-r", ref], (0, 2)
    else:
        comando, campos = ["ls-files", "-s"], (0, 1)
    saida = subprocess.check_output(git + comando + ["--"] + CAMINHOS_DO_PLUGIN, timeout=120,
                                    env=AMBIENTE_SUB).decode("utf-8", "replace")
    arquivos = set()
    for linha in saida.splitlines():
        cabeca, _, caminho = linha.partition("\t")
        partes = cabeca.split()
        arquivos.add((partes[campos[0]], partes[campos[1]], caminho))
    return arquivos


COMMIT_PUBLICO = "Versao gerada do commit %s do kit"
RELEASE_PREFIXO = "kit-"


def nome_da_release(tags, hoje=None):
    """kit-AAAA.MM.DD; da segunda publicacao do dia em diante, com .2, .3..."""
    base = RELEASE_PREFIXO + (hoje or time.strftime("%Y.%m.%d"))
    nome, n = base, 1
    while nome in tags:
        n += 1
        nome = "%s.%d" % (base, n)
    return nome


def escapar_markdown(texto):
    """O GitHub le <data> como HTML e some com ele nas notas."""
    return re.sub(r"([\\`*_<>\[\]])", r"\\\1", texto)


def mudancas_da_release(git, commit, termos):
    """Assuntos dos commits do kit desde a publicacao anterior. O historico do kit e privado:
    so sai o assunto, e o que citar dado pessoal fica de fora."""
    log = subprocess.run(git + ["log", "--format=%s", "HEAD"], capture_output=True, timeout=120,
                         env=AMBIENTE_SUB).stdout.decode("utf-8", "replace")
    publicados = re.findall(r"(?m)^%s$" % (COMMIT_PUBLICO % "([0-9a-f]+)"), log)
    anterior = next((c for c in publicados if c != commit), None)
    if not anterior:
        return []
    r = subprocess.run(["git", "-C", REPO, "log", "--no-merges", "--reverse", "--format=%s",
                        "%s..%s" % (anterior, commit)], capture_output=True, timeout=120,
                       env=AMBIENTE_SUB)
    if r.returncode != 0:
        return []
    return [a for a in r.stdout.decode("utf-8", "replace").splitlines()
            if a and not termos_no_texto(a, termos)]


def criar_release(url, nome, sha, notas):
    """Release com a tag dela no commit publicado. Devolve o erro, ou None se deu certo."""
    try:
        r = subprocess.run(["gh", "release", "create", nome, "--repo", re.sub(r"\.git$", "", url),
                            "--target", sha, "--title", nome, "--notes-file", "-"],
                           input=notas, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=120, env=AMBIENTE_SUB)
    except Exception as e:
        return str(e)
    return None if r.returncode == 0 else (r.stderr.strip() or "gh saiu com %d" % r.returncode)


def publicar(m, url=None, autor=None, testar=True, release=criar_release):
    """Leva o pacote do ultimo commit para o repositorio publico: mesmas checagens do
    --empacotar, espelho num clone temporario, um commit por versao e push. O plugin vai
    junto na tag v<KIT_PLUGIN_VERSAO>, que as maquinas instalam: tag existente com outro
    conteudo de plugin e recusada, senao a maquina na tag antiga nunca recebe a mudanca.
    Cada publicacao ganha uma release kit-<data>, que nao mexe na tag do plugin."""
    import tempfile
    if not url:
        dono = dono_do_remoto()
        if not dono:
            falha("sem remoto origin no GitHub: nao da para saber o dono do repositorio publico")
            return 1
        url = "https://github.com/%s/%s.git" % (dono, NOME_PUBLICO)
    autor = autor or autor_publico()
    if not autor:
        falha("falta o git user.name ou o login do gh (gh auth login) para o autor do commit")
        return 1
    tmp = tempfile.mkdtemp(prefix="dev-ai-setup-")
    try:
        montado = montar_pacote(m, tmp, testar)
        if not montado:
            return 1
        pasta, commit, termos = montado
        readme = os.path.join(pasta, "README.md")
        if os.path.isfile(readme):
            gravar(readme, readme_publico(ler(readme), url))
        clone = os.path.join(tmp, "publico")
        r = subprocess.run(["git", "clone", "-q", url, clone], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=300, env=AMBIENTE_SUB)
        if r.returncode != 0:
            falha("nao deu para clonar %s:\n%s" % (url, r.stderr.strip()))
            return 1
        espelhar(pasta, clone)
        git = ["git", "-C", clone, "-c", "user.name=" + autor[0], "-c", "user.email=" + autor[1]]
        subprocess.run(git + ["add", "-A"], check=True, capture_output=True, timeout=120,
                       env=AMBIENTE_SUB)
        tag = KIT_PLUGIN_REF
        tem_tag = subprocess.run(git + ["rev-parse", "-q", "--verify", "refs/tags/" + tag],
                                 capture_output=True, timeout=60, env=AMBIENTE_SUB).returncode == 0
        if tem_tag and conteudo_do_plugin(git, tag) != conteudo_do_plugin(git):
            falha("o plugin mudou desde a tag %s; suba KIT_PLUGIN_VERSAO no instalar.py, rode"
                  " --gerar e commite antes de publicar" % tag)
            return 1
        sem_mudanca = not subprocess.check_output(git + ["status", "--porcelain"], timeout=120,
                                                  env=AMBIENTE_SUB).strip()
        tem_release = sem_mudanca and bool(subprocess.check_output(
            git + ["tag", "--points-at", "HEAD", "--list", RELEASE_PREFIXO + "*"], timeout=60,
            env=AMBIENTE_SUB).strip())
        if sem_mudanca and tem_tag and tem_release:
            print("  ok     %s ja tem o conteudo do commit %s; nada a publicar" % (url, commit))
            return 0
        if sem_mudanca:
            print("  %s ja tem o conteudo do commit %s; falta %s" % (url, commit, " e ".join(
                (["a tag " + tag] if not tem_tag else []) +
                (["a release"] if not tem_release else []))))
        else:
            print(subprocess.check_output(git + ["diff", "--cached", "--stat"], timeout=120,
                                          env=AMBIENTE_SUB).decode("utf-8", "replace").rstrip())
        print("  autor  %s <%s>, %d termos pessoais verificados" % (autor[0], autor[1], len(termos)))
        print("  plugin %s" % (("tag %s mantida" % tag) if tem_tag else ("tag %s nova" % tag)))
        tags = subprocess.check_output(git + ["tag"], timeout=60,
                                       env=AMBIENTE_SUB).decode("utf-8", "replace").split()
        nome = nome_da_release(tags)
        notas = "".join("- %s\n" % escapar_markdown(a) for a in mudancas_da_release(git, commit, termos))
        notas += "%sPlugin: %s%s\n" % ("\n" if notas else "", tag,
                                       " (sem mudança)" if tem_tag else " (versão nova)")
        if not tem_release:
            print("  release %s:\n    %s" % (nome, notas.strip().replace("\n", "\n    ")))
        if not (m.get("sim") or sim("Publicar em %s?" % url, False)):
            print("Nada foi publicado.")
            return 0
        if not sem_mudanca:
            subprocess.run(git + ["commit", "-q", "-m", COMMIT_PUBLICO % commit],
                           check=True, capture_output=True, timeout=120, env=AMBIENTE_SUB)
        refs = ["HEAD:main"]
        if not tem_tag:
            subprocess.run(git + ["tag", tag], check=True, capture_output=True, timeout=60,
                           env=AMBIENTE_SUB)
            refs.append("refs/tags/" + tag)
        # atomico: a tag nao chega ao remoto sem o commit dela, nem o commit sem a tag
        r = subprocess.run(git + ["push", "-q", "--atomic", "origin"] + refs, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=300,
                           env=AMBIENTE_SUB)
        if r.returncode != 0:
            falha("o push falhou:\n%s" % r.stderr.strip())
            return 1
        print("  ok     publicado em %s (commit %s do kit%s)"
              % (url, commit, "" if tem_tag else ", tag " + tag))
        if not tem_release:
            sha = subprocess.check_output(git + ["rev-parse", "HEAD"], timeout=60,
                                          env=AMBIENTE_SUB).decode("ascii").strip()
            erro = release(url, nome, sha, notas)
            if erro:
                falha("o conteudo foi publicado, mas a release %s nao saiu; rode --publicar de"
                      " novo:\n%s" % (nome, erro))
                return 1
            print("  ok     release %s" % nome)
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def remover(m):
    """Desfaz o que o kit instalou. O cofre, o config.json e os plugins ficam."""
    est = ler_estado()
    instalados = est.get("instalados", {})
    destinos = {rotulo: destino for _, destino, rotulo, _ in alvos(m)}
    print("Remove: arquivos e skills extras instalados pelo kit (os editados na maquina")
    print("ficam), hooks do segundo cerebro (Claude, Codex, Cursor e Copilot), a guarda")
    print("e o executar.cmd.")
    print("Fica: o cofre e o _SISTEMA, o config.json do hook, os plugins, o Obsidian e os")
    print("segredos guardados (~/.dev-ai-setup/segredos).")
    if not sim("Remover?", False):
        print("Nada foi removido.")
        return 0
    for rotulo, sha in sorted(instalados.items()):
        destino = destinos.get(rotulo)
        if rotulo.startswith("cofre/") or not destino or not os.path.isfile(destino):
            continue
        if assinatura(ler(destino)) != sha:
            print("  ficou  %s (editado na maquina)" % rotulo)
            continue
        backup(destino, rotulo)
        os.remove(destino)
        print("  saiu   %s" % rotulo)
        d = os.path.dirname(destino)
        while d.startswith(CLAUDE) or d.startswith(AGENTS_SKILLS) or d.startswith(CODEX):
            if os.path.isdir(d) and not os.listdir(d) and d not in (CLAUDE, CODEX, AGENTS_SKILLS):
                os.rmdir(d)
                d = os.path.dirname(d)
            else:
                break
    tirar_orfaos(m, instalados)
    kit_extras.remover_extras(sys.modules[__name__])
    for arq, rotulo in ((SETTINGS, "settings.json"), (CODEX_HOOKS, "codex/hooks.json")):
        if not os.path.isfile(arq):
            continue
        dados = ler_json(arq)
        hooks = dados.get("hooks", {})
        for evento in list(hooks):
            grupos = []
            for g in hooks[evento]:
                resto = [h for h in g.get("hooks", []) if "segundo-cerebro" not in json.dumps(h)
                         and GUARDA_MARCA not in json.dumps(h)
                         and MARCA_GUARDA_EXTERNA not in json.dumps(h)]
                if resto:
                    grupos.append(dict(g, hooks=resto))
            if grupos:
                hooks[evento] = grupos
            else:
                del hooks[evento]
        if arq == SETTINGS:
            navegador_embutido_claude(dados, False)
        backup(arq, rotulo)
        gravar(arq, json.dumps(dados, ensure_ascii=False, indent=2) + "\n")
        print("  saiu   hooks do kit de %s" % rotulo)
    cursor_hooks = os.path.join(CURSOR, "hooks.json")
    if os.path.isfile(cursor_hooks):
        try:
            dados = json.loads(ler(cursor_hooks))
        except Exception:
            dados = None
        if dados is not None:
            hooks = dados.get("hooks", {})
            for evento in list(hooks):
                hooks[evento] = [h for h in hooks[evento] if "segundo-cerebro" not in json.dumps(h)
                                 and MARCA_GUARDA_EXTERNA not in json.dumps(h)]
                if not hooks[evento]:
                    del hooks[evento]
            backup(cursor_hooks, "cursor/hooks.json")
            gravar(cursor_hooks, json.dumps(dados, ensure_ascii=False, indent=2) + "\n")
            print("  saiu   hooks do kit de cursor/hooks.json")
    for arq in (LANCADOR, ESTADO, os.path.join(COPILOT, "hooks", "segundo-cerebro.json"),
                os.path.join(COPILOT, "hooks", "guarda.json")):
        if os.path.isfile(arq):
            backup(arq, os.path.basename(arq))
            os.remove(arq)
    if os.path.isdir(BACKUP):
        print("  backup %s" % BACKUP)
    print("Pronto. Reinicie as ferramentas.")
    return 0


def lancador_texto():
    return plataforma.texto_lancador(python_exe())


def guarda_fora_do_claude(m):
    return any(tem(m, f) for f in ("codex", "cursor", "copilot"))


# o lancador roda o script relativo a pasta dele (hooks/segundo-cerebro)
SCRIPT_GUARDA = "../guarda/guarda.py"
MARCA_GUARDA_EXTERNA = "guarda/guarda.py"


def codex_hooks_json(m):
    """hooks.json do Codex com SessionStart e Stop do segundo cerebro e a guarda no
    PreToolUse, ou None se em dia. Preserva hooks de terceiros; troca so os do kit.
    A guarda entra mesmo com a peca desligada: o guarda.py le o estado a cada chamada.
    """
    if not tem(m, "codex"):
        return None
    atual = ler(CODEX_HOOKS) if os.path.isfile(CODEX_HOOKS) else None
    try:
        dados = json.loads(atual) if atual else {}
    except Exception:
        aviso("~/.codex/hooks.json ilegivel; hooks do Codex nao instalados")
        return None

    def q(p):
        return '"%s"' % p if " " in p else p

    hooks = dados.setdefault("hooks", {})
    entradas = [("PreToolUse", SCRIPT_GUARDA + " --ferramenta codex",
                 {"timeout": 10, "statusMessage": "Guarda do dev-ai-setup..."})]
    if m["sc"]:
        entradas += [
            ("SessionStart", "codex_session_start.py",
             {"timeout": 20, "statusMessage": "Lendo o segundo cerebro...",
              "additionalContextLimit": 9000}),
            ("Stop", "codex_stop.py",
             {"timeout": 30, "statusMessage": "Verificando registro no segundo cerebro..."})]
    for evento, script, extra in entradas:
        marca = MARCA_GUARDA_EXTERNA if evento == "PreToolUse" else "segundo-cerebro"
        grupos = [g for g in hooks.get(evento, [])
                  if not any(marca in json.dumps(h) for h in g.get("hooks", []))]
        # no Windows o hook chama o executar.cmd, que guarda o caminho do Python. Assim a
        # definicao do hook nao muda quando o Python muda, e o Codex nao pede nova aprovacao.
        handler = {"type": "command",
                   "command": comando_sh(script),
                   "commandWindows": "cmd /d /c %s %s" % (q(LANCADOR), script)}
        handler.update(extra)
        grupos.append({"hooks": [handler]})
        hooks[evento] = grupos
    novo = json.dumps(dados, ensure_ascii=False, indent=2) + "\n"
    return None if novo == atual else novo


def usa_lancador(m):
    # no Windows o hook do Claude roda pelo Git Bash e dispensa o .cmd; fora dele, todos usam o .sh
    if os.name != "nt":
        return True
    return (any(tem(m, f) for f in ("codex", "cursor", "copilot"))
            or kit_extras.usa_lancador(sys.modules[__name__], m))


def comando_ps(script):
    """Cursor e Copilot rodam o hook pelo PowerShell no Windows."""
    return "& '%s' %s" % (LANCADOR, script)


def comando_sh(script):
    if os.name != "nt":
        return '"%s" %s' % (LANCADOR, script)
    script, _, args = script.partition(" ")
    caminho = os.path.normpath(os.path.join(HOOKDIR, script)).replace("\\", "/")
    return ('python3 "%s" %s' % (caminho, args)).rstrip()


def hooks_cursor_copilot(m):
    """(destino, rotulo, texto) dos hooks do kit (guarda e segundo cerebro) no Cursor e
    no Copilot.

    No Cursor, mescla em ~/.cursor/hooks.json e troca so as entradas do kit.
    No Copilot, ~/.copilot/hooks/guarda.json e segundo-cerebro.json sao todos do kit.
    """
    cmd = comando_ps if os.name == "nt" else comando_sh
    saida = []
    guarda = SCRIPT_GUARDA + " --ferramenta "
    if tem(m, "cursor"):
        def alterar(d):
            d["version"] = d.get("version") or 1
            hooks = d.setdefault("hooks", {})
            # o beforeReadFile so aceita allow/deny; o shell aceita ask
            entradas = [("beforeShellExecution", guarda + "cursor", {"timeout": 10}),
                        ("beforeReadFile", guarda + "cursor", {"timeout": 10})]
            if m["sc"]:
                entradas += [
                    ("sessionStart", "cursor_session_start.py", {"timeout": 20}),
                    # um followup so: o mesmo trabalho nao e cobrado duas vezes
                    ("stop", "cursor_stop.py", {"timeout": 30, "loop_limit": 1})]
            for evento, script, extra in entradas:
                marca = MARCA_GUARDA_EXTERNA if script.startswith(SCRIPT_GUARDA) \
                    else "segundo-cerebro"
                resto = [h for h in hooks.get(evento, []) if marca not in json.dumps(h)]
                hooks[evento] = resto + [dict({"command": cmd(script)}, **extra)]
        destino = os.path.join(CURSOR, "hooks.json")
        texto = mesclar_json(destino, alterar)
        if texto is not None:
            saida.append((destino, "cursor/hooks.json", texto))
    if tem(m, "copilot"):
        def handler(script, tempo):
            return {"type": "command", "bash": comando_sh(script),
                    "powershell": comando_ps(script), "timeoutSec": tempo}
        arquivos = [("guarda.json", {"preToolUse": [handler(guarda + "copilot", 10)]})]
        if m["sc"]:
            arquivos.append(("segundo-cerebro.json", {
                "sessionStart": [handler("copilot_session_start.py", 20)],
                "agentStop": [handler("copilot_stop.py", 30)]}))
        for nome, hooks in arquivos:
            destino = os.path.join(COPILOT, "hooks", nome)
            texto = json.dumps({"version": 1, "hooks": hooks}, ensure_ascii=False, indent=2) + "\n"
            if not os.path.isfile(destino) or ler(destino) != texto:
                saida.append((destino, "copilot/hooks/" + nome, texto))
    return saida


def codex_exe():
    """O app desktop traz o codex.exe fora do PATH; o caminho fica no config.toml."""
    achado = shutil.which("codex")
    if achado:
        return achado
    cfg = os.path.join(CODEX, "config.toml")
    if os.path.isfile(cfg):
        m = re.search(r"CODEX_CLI_PATH\s*=\s*['\"]([^'\"]+)['\"]", ler(cfg))
        if m and os.path.isfile(m.group(1)):
            return m.group(1)
    return None


def superpowers_codex_estado():
    """(ref do marketplace, plugin ligado?) no config.toml do Codex."""
    cfg = os.path.join(CODEX, "config.toml")
    texto = ler(cfg) if os.path.isfile(cfg) else ""
    bloco = re.search(r"\[marketplaces\.superpowers-dev\]([^\[]*)", texto)
    ref = None
    if bloco:
        achado = re.search(r'^ref\s*=\s*"([^"]+)"', bloco.group(1), re.M)
        ref = achado.group(1) if achado else ""
    return ref, 'plugins."superpowers@superpowers-dev"' in texto


def instalar_superpowers_codex(aplicar):
    """Leva o Superpowers do Codex para SUPERPOWERS_REF. True = algo pendente."""
    if not os.path.isdir(CODEX):
        return False
    ref, ligado = superpowers_codex_estado()
    if ref == SUPERPOWERS_REF and ligado:
        return False
    if not aplicar:
        print("  %-6s plugin Superpowers no Codex (%s -> %s)"
              % ("novo" if ref is None else "muda", ref or "sem versao fixa", SUPERPOWERS_REF))
        return True
    codex = codex_exe()
    if not codex:
        aviso("codex.exe nao encontrado; instale o Superpowers pela tela Plugins do Codex")
        return False
    # o Codex recusa trocar a origem de um marketplace: remove e adiciona com o ref
    if ref is not None and not run([codex, "plugin", "marketplace", "remove", "superpowers-dev"],
                                   "codex plugin marketplace remove"):
        return False
    if not run([codex, "plugin", "marketplace", "add", "obra/superpowers", "--ref", SUPERPOWERS_REF],
               "codex plugin marketplace add"):
        return False
    if not run([codex, "plugin", "add", "superpowers@superpowers-dev"], "codex plugin add"):
        return False
    ref, ligado = superpowers_codex_estado()
    print("  ok     Superpowers no Codex: %s" % ref if ref == SUPERPOWERS_REF and ligado else
          "  aviso  Superpowers no Codex: comandos rodaram, mas o config.toml nao confirma")
    return False


def versao_plugin(pasta):
    """Versao do plugin pelo manifesto de qualquer ferramenta, ou None."""
    for rel in ("plugin.json", os.path.join(".cursor-plugin", "plugin.json"),
                os.path.join(".claude-plugin", "plugin.json")):
        arq = os.path.join(pasta, rel)
        if os.path.isfile(arq):
            try:
                return json.loads(ler(arq)).get("version")
            except Exception:
                return None
    return None


def superpowers_cursor_pasta():
    return os.path.join(CURSOR, "plugins", "local", "superpowers")


def superpowers_cursor_importa():
    """O Cursor usa o Superpowers importado do Claude, na versao fixa, e nao o clone."""
    return (superpowers_versao() == SUPERPOWERS_REF.lstrip("v")
            and plugin_kit.importa_sem_clone(plugin_kit.importacao_cursor(sys.modules[__name__]),
                                             os.path.isdir(os.path.join(superpowers_cursor_pasta(),
                                                                        ".git"))))


def instalar_superpowers_cursor(aplicar):
    """Clone do Superpowers na tag fixa, como plugin local do Cursor. True = algo pendente.

    O Cursor so instala plugin de marketplace pela tela; pasta em plugins/local com o
    .cursor-plugin/plugin.json (que o repositorio do Superpowers ja traz) e o caminho
    por arquivo.
    """
    pasta = superpowers_cursor_pasta()
    if superpowers_cursor_importa():
        return tirar_superpowers_cursor(pasta, aplicar)
    atual = versao_plugin(pasta)
    if atual == SUPERPOWERS_REF.lstrip("v"):
        return False
    if os.path.isdir(pasta) and not os.path.isdir(os.path.join(pasta, ".git")):
        aviso("%s existe e nao e um clone; Superpowers do Cursor nao mexido" % pasta)
        return False
    if not aplicar:
        print("  %-6s plugin Superpowers no Cursor (%s -> %s)"
              % ("novo" if atual is None else "muda", atual or "ausente", SUPERPOWERS_REF))
        return True
    if os.path.isdir(pasta):
        ok = (run(["git", "-C", pasta, "fetch", "-q", "--depth", "1", "origin", "tag",
                   SUPERPOWERS_REF], "git fetch do Superpowers")
              and run(["git", "-C", pasta, "checkout", "-q", SUPERPOWERS_REF],
                      "git checkout do Superpowers"))
    else:
        ok = run(["git", "clone", "-q", "--depth", "1", "--branch", SUPERPOWERS_REF,
                  "https://github.com/obra/superpowers.git", pasta], "git clone do Superpowers")
    if ok:
        print("  ok     Superpowers no Cursor: %s (recarregue a janela do Cursor)"
              % versao_plugin(pasta))
    return False


def tirar_superpowers_cursor(pasta, aplicar):
    """Com a importacao dos plugins do Claude ligada no Cursor e o Superpowers do Claude na
    versao fixa, o clone proprio do kit duplicaria as skills. Vai para o backup. True = algo
    pendente."""
    if not os.path.isdir(os.path.join(pasta, ".git")):
        return False
    if not aplicar:
        print("  sai    plugin Superpowers local do Cursor (o Cursor importa o do Claude)")
        return True
    destino = os.path.join(BACKUP, "cursor-superpowers")
    try:
        if not os.path.isdir(BACKUP):
            os.makedirs(BACKUP)
        shutil.move(pasta, destino)
    except OSError as e:
        aviso("nao deu para mover %s (feche o Cursor e rode de novo): %s" % (pasta, e))
        return True
    print("  saiu   plugin Superpowers local do Cursor; o Cursor usa o importado do Claude")
    return False


def copilot_exe():
    """A CLI do Copilot. O copilot do PATH pode ser o atalho do VS Code (copilot-shim),
    que so manda instalar a CLI."""
    # o atalho costuma vir antes no PATH, e o which sozinho so devolve o primeiro
    for pasta in os.environ.get("PATH", "").split(os.pathsep):
        if not pasta or "copilot-shim" in pasta.lower():
            continue
        achado = shutil.which("copilot", path=pasta)
        if achado:
            return achado
    return None


def codex_toml_plugin(texto, ident, ligado):
    """config.toml com o plugin ligado ou desligado, ou None se nada muda. A CLI do Codex
    nao tem plugin disable; o app grava o enabled na secao do plugin."""
    valor = "true" if ligado else "false"
    achado = re.search(r'(\[plugins\."%s"\][^\[]*?^enabled\s*=\s*)(true|false)' % re.escape(ident),
                       texto, re.M | re.S)
    if not achado or achado.group(2) == valor:
        return None
    return texto[:achado.start(2)] + valor + texto[achado.end(2):]


def codex_toml_superpowers(texto, ligado):
    return codex_toml_plugin(texto, "superpowers@superpowers-dev", ligado)


def copilot_plugin_ligado(exe, ident):
    """True/False pelo `copilot plugin list`, ou None se o plugin nao aparece."""
    r = subprocess.run([exe, "plugin", "list"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=120, env=AMBIENTE_SUB)
    for linha in (r.stdout or "").splitlines():
        if ident in linha:
            return "[disabled]" not in linha
    return None


def copilot_superpowers_ligado(exe):
    return copilot_plugin_ligado(exe, "superpowers@superpowers-dev")


def instalar_plugin_kit(m, aplicar):
    return plugin_kit.instalar(sys.modules[__name__], m, aplicar)


def ajustar_plugin_kit(m, aplicar, religar=False):
    return plugin_kit.ajustar(sys.modules[__name__], m, aplicar, religar)


def ajustar_superpowers(m, aplicar, religar=False):
    """Leva o Superpowers do Codex e do Copilot ao estado da peca. O do Claude vai pelo
    settings_mesclado, e o Cursor segue o Claude enquanto importa dele. True = algo pendente.

    Ligado, so mexe com religar (o --ligar): como o setdefault do Claude, o --aplicar nao
    religa o plugin que alguem desligou na mao."""
    ligado = not desligada(m, "superpowers")
    if ligado and not religar:
        return False
    pendente = False
    cfg = os.path.join(CODEX, "config.toml")
    if tem(m, "codex") and os.path.isfile(cfg):
        # newline="": o config.toml e do app do Codex, e o CRLF dele fica
        with io.open(cfg, encoding="utf-8", newline="") as f:
            novo = codex_toml_superpowers(f.read(), ligado)
        if novo is not None:
            pendente = True
            print("  %-6s plugin Superpowers no Codex" % ("liga" if ligado else "deslig"))
            if aplicar:
                backup(cfg, "codex/config.toml")
                with io.open(cfg, "w", encoding="utf-8", newline="") as f:
                    f.write(novo)
    exe = copilot_exe() if tem(m, "copilot") else None
    if exe:
        atual = copilot_superpowers_ligado(exe)
        if atual is not None and atual != ligado:
            pendente = True
            print("  %-6s plugin Superpowers no Copilot" % ("liga" if ligado else "deslig"))
            if aplicar:
                run([exe, "plugin", "enable" if ligado else "disable",
                     "superpowers@superpowers-dev"], "copilot plugin")
    if not ligado and tem(m, "cursor") and os.path.isdir(superpowers_cursor_pasta()):
        aviso("Superpowers do Cursor e um clone local: desligue pela tela de plugins")
    return pendente


def superpowers_copilot_pasta():
    return os.path.join(COPILOT, "installed-plugins", "superpowers-dev", "superpowers")


def instalar_superpowers_copilot(aplicar):
    """Superpowers pela CLI do Copilot, no mesmo marketplace e tag do Claude e do Codex.
    O VS Code usa os plugins que a CLI instala. True = algo pendente."""
    atual = versao_plugin(superpowers_copilot_pasta())
    if atual == SUPERPOWERS_REF.lstrip("v"):
        return False
    exe = copilot_exe()
    if not exe:
        aviso("Superpowers no Copilot: falta a CLI do Copilot (%s); rode o "
              "--aplicar depois de instalar" % plataforma.dica_copilot_cli())
        return False
    if not aplicar:
        print("  %-6s plugin Superpowers no Copilot (%s -> %s)"
              % ("novo" if atual is None else "muda", atual or "ausente", SUPERPOWERS_REF))
        return True
    # trocar a tag de um marketplace ja registrado: remove e adiciona, como no Codex. Sem
    # --force a CLI recusa remover marketplace com plugin instalado, e o add seguinte tambem
    if atual is not None:
        run([exe, "plugin", "marketplace", "remove", "superpowers-dev", "--force"],
            "copilot plugin marketplace remove")
    if (run([exe, "plugin", "marketplace", "add", "obra/superpowers#" + SUPERPOWERS_REF],
            "copilot plugin marketplace add")
            and run([exe, "plugin", "install", "superpowers@superpowers-dev"],
                    "copilot plugin install")):
        versao = versao_plugin(superpowers_copilot_pasta())
        print("  ok     Superpowers no Copilot: %s" % versao if versao else
              "  aviso  Superpowers no Copilot: comandos rodaram, mas a pasta do plugin nao confirma")
    return False


# ------------------------------------------------------------------ dependencias

PLAYWRIGHT_ADD = ["mcp", "add", "--scope", "user", "playwright", "--", "npx",
                  "@playwright/mcp@" + PLAYWRIGHT_VERSAO]


def perguntar_sn(pergunta):
    """True, False, ou None quando nao ha terminal para responder."""
    try:
        r = input(pergunta + " [s/N] ").strip().lower()
    except EOFError:
        return None
    return r in ("s", "sim", "y", "yes")


def confirmar(pergunta, m):
    """Pergunta antes de instalar algo. --sim aceita tudo; sem terminal, a resposta e nao."""
    if m.get("sim"):
        return True
    return bool(perguntar_sn(pergunta))


def atualizar_path():
    os.environ["PATH"] = plataforma.path_atualizado(os.environ.get("PATH", ""))
    AMBIENTE_SUB["PATH"] = os.environ["PATH"]


def instalar_pacote(cmd):
    # sem capturar a saida: o brew e o winget mostram o progresso do download
    ok = subprocess.call(cmd) == 0
    atualizar_path()
    return ok


def playwright_pendente(m):
    if not tem(m, "claude"):
        return False
    try:
        return "playwright" not in ler_json(CLAUDE_JSON, {}).get("mcpServers", {})
    except (ValueError, OSError):
        return False


def dependencia_presente(nome):
    if nome == "copilot":
        return copilot_exe() is not None
    return shutil.which("npx" if nome == "node" else nome) is not None


def dependencias(m):
    """O que falta para o kit funcionar inteiro: (nome, comando para mostrar, argv)."""
    faltam = []
    if tem(m, "claude") and not dependencia_presente("claude"):
        faltam.append("claude")
    if tem(m, "copilot") and not dependencia_presente("copilot"):
        faltam.append("copilot")
    if playwright_pendente(m) and not dependencia_presente("node"):
        faltam.append("node")
    return [(n,) + plataforma.instalacao(n, sim=bool(m.get("sim"))) for n in faltam]


def instalar_dependencias(m, aplicar):
    """Oferece instalar o que falta, uma pergunta por item. True = algo pendente."""
    pendente = False
    for nome, texto, cmd in dependencias(m):
        rotulo = plataforma.NOMES[nome]
        if texto is None:
            aviso("falta %s; instale pelo gerenciador de pacotes do sistema" % rotulo)
            continue
        if cmd is None:
            gerenciador = texto.split()[0]
            aviso("falta %s (%s), mas falta o %s" % (rotulo, texto, gerenciador))
            if gerenciador == "brew":
                print("         Homebrew: %s" % plataforma.HOMEBREW)
            continue
        if not aplicar:
            print("  novo   %s (%s)" % (rotulo, texto))
            pendente = True
            continue
        if not confirmar("  Instalar %s com: %s?" % (rotulo, texto), m):
            print("  pulado %s" % rotulo)
            continue
        if not instalar_pacote(cmd):
            falha("a instalacao de %s falhou" % rotulo)
        elif dependencia_presente(nome):
            print("  ok     %s instalado" % rotulo)
        else:
            # o winget poe no PATH do proximo terminal, nao no deste processo
            aviso("%s instalado; abra um terminal novo e rode --aplicar de novo" % rotulo)
    return pendente


def mcp_pendentes_claude(m):
    """(nome, argv do claude) dos MCP do kit que faltam no Claude."""
    if not tem(m, "claude"):
        return []
    try:
        atuais = ler_json(CLAUDE_JSON, {}).get("mcpServers", {})
    except (ValueError, OSError):
        return []
    cmds = [("playwright", PLAYWRIGHT_ADD),
            ("context7", ["mcp", "add", "--scope", "user", "--transport", "http", "context7",
                          CONTEXT7_URL])]
    if markitdown_versao():
        cmds.append(("markitdown", ["mcp", "add", "--scope", "user", "markitdown", "--",
                                    python_do_mcp_markitdown(), "-m", "markitdown_mcp"]))
    return [(nome, cmd) for nome, cmd in cmds if nome not in atuais]


MCP_MOTIVO = {"playwright": "o agente qa precisa",
              "context7": "documentacao da biblioteca na versao do projeto",
              "markitdown": "PDF, Word, Excel e PowerPoint viram Markdown na maquina"}


def instalar_mcp_claude(m, aplicar):
    """Playwright, Context7 e MarkItDown no Claude, um por pergunta. True = algo pendente."""
    faltam = mcp_pendentes_claude(m)
    if not faltam:
        return False
    if not aplicar:
        for nome, cmd in faltam:
            print("  novo   MCP %s no Claude, %s (claude %s)" % (nome, MCP_MOTIVO[nome], " ".join(cmd)))
        return True
    claude = shutil.which("claude")
    for nome, cmd in faltam:
        texto = "claude " + " ".join(cmd)
        falta = "claude" if not claude else ("Node" if nome == "playwright" and
                                             not shutil.which("npx") else None)
        if falta:
            aviso("MCP %s ausente (%s); falta o %s. Depois rode:"
                  % (nome, MCP_MOTIVO[nome], falta))
            print("         " + texto)
            continue
        if not confirmar("  Adicionar o MCP %s ao Claude (%s)?" % (nome, MCP_MOTIVO[nome]), m):
            print("  pulado MCP %s" % nome)
            continue
        if run([claude] + cmd, "claude mcp add " + nome):
            print("  ok     MCP %s no Claude" % nome)
    return False


def instalar_markitdown(m, aplicar):
    """MarkItDown num venv proprio (o pip do sistema recusa em Linux e macOS, PEP 668).
    True = algo pendente."""
    atual = markitdown_versao()
    if atual == MARKITDOWN_MCP_VERSAO:
        return False
    venv_py = python_markitdown()
    cmds = []
    if venv_py is None:
        py = python310()
        if py is None:
            aviso("MarkItDown precisa de Python 3.10 ou mais novo, e nao achei um. Instale um "
                  "(python.org, winget install Python.Python.3.13, brew install python ou o "
                  "gerenciador da distro) e rode --aplicar de novo")
            return False
        cmds.append([py, "-m", "venv", VENV_MARKITDOWN])
        venv_py = os.path.join(VENV_MARKITDOWN, *(("Scripts", "python.exe") if os.name == "nt"
                                                  else ("bin", "python")))
    cmds.append([venv_py, "-m", "pip", "install", "--disable-pip-version-check"]
                + MARKITDOWN_PACOTES)
    texto = " && ".join(" ".join('"%s"' % c if " " in c or "[" in c else c for c in cmd)
                        for cmd in cmds)
    if not aplicar:
        print("  %-6s MarkItDown (%s -> %s): %s" % ("novo" if atual is None else "muda",
                                                   atual or "-", MARKITDOWN_MCP_VERSAO, texto))
        return True
    if not confirmar("  Instalar o MarkItDown com: %s?" % texto, m):
        print("  pulado MarkItDown")
        return False
    if all(instalar_pacote(cmd) for cmd in cmds) and markitdown_versao() == MARKITDOWN_MCP_VERSAO:
        print("  ok     MarkItDown %s" % MARKITDOWN_MCP_VERSAO)
    else:
        falha("a instalacao do MarkItDown falhou; o MCP dele fica de fora. Rode a mao:")
        print("         " + texto)
    return False


CODEX_MCP = re.compile(r'^\s*\[?\s*mcp_servers\s*\.\s*(?:"([^"]+)"|\'([^\']+)\'|([A-Za-z0-9_-]+))',
                       re.M)
CODEX_MCP_TABELA = re.compile(r'^\s*\[\s*mcp_servers\s*\]([^\[]*)', re.M)


def codex_mcp_existentes(texto):
    """Nomes dos servidores ja declarados, em qualquer forma que o TOML aceita. None se o
    arquivo nao e TOML valido: ai o kit nao mexe."""
    texto = texto.lstrip("\ufeff")
    try:
        import tomllib
    except ImportError:
        nomes = {a or b or c for a, b, c in CODEX_MCP.findall(texto)}
        for bloco in CODEX_MCP_TABELA.findall(texto):
            nomes |= set(re.findall(r'^\s*["\']?([A-Za-z0-9_-]+)["\']?\s*[=.]', bloco, re.M))
        return nomes
    try:
        return set(tomllib.loads(texto).get("mcp_servers", {}))
    except tomllib.TOMLDecodeError:
        return None


def codex_toml_mcp(texto, servidores):
    """config.toml com os MCP que faltam acrescentados no fim, ou None se nada muda. Secao
    que ja existe fica como esta, mesmo diferente da do kit."""
    existentes = codex_mcp_existentes(texto)
    if existentes is None:
        return None
    nl = "\r\n" if "\r\n" in texto else "\n"
    blocos = []
    for nome, spec in servidores.items():
        if nome in existentes:
            continue
        linhas = ["[mcp_servers.%s]" % nome]
        if "url" in spec:
            linhas.append("url = %s" % json.dumps(spec["url"]))
        else:
            linhas.append("command = %s" % json.dumps(spec["command"]))
            linhas.append("args = [%s]" % ", ".join(json.dumps(a) for a in spec["args"]))
        blocos.append(nl.join(linhas) + nl)
    if not blocos:
        return None
    if texto and not texto.endswith(nl):
        texto += nl
    return texto + nl.join(blocos) if not texto else texto + nl + nl.join(blocos)


def mcp_codex(m, aplicar):
    """Context7 e MarkItDown no config.toml do Codex. True = algo pendente."""
    if not tem(m, "codex") or not os.path.isdir(CODEX):
        return False
    cfg = os.path.join(CODEX, "config.toml")
    texto = ""
    if os.path.isfile(cfg):
        # newline="": o config.toml e do app do Codex, e o CRLF dele fica
        with io.open(cfg, encoding="utf-8", newline="") as f:
            texto = f.read()
    servidores = mcp_servidores(playwright=False)
    if codex_mcp_existentes(texto) is None:
        aviso("~/.codex/config.toml nao e TOML valido; os MCP do Codex ficam de fora")
        return False
    novo = codex_toml_mcp(texto, servidores)
    if novo is None:
        return False
    faltam = [n for n in servidores if n not in codex_mcp_existentes(texto)]
    print("  novo   MCP %s no Codex (~/.codex/config.toml)" % ", ".join(faltam))
    if aplicar:
        if os.path.isfile(cfg):
            backup(cfg, "codex/config.toml")
        with io.open(cfg, "w", encoding="utf-8", newline="") as f:
            f.write(novo)
    return True


# Sem isso o subagente do Codex herda o modelo e o esforco do principal, o mais caro. O
# pedido explicito no spawn vence o padrao: e por ele que a revisao da /demanda fica no
# modelo forte (testado na 0.178, Windows, conferindo o turn_context da sessao).
CODEX_SUBAGENTE = (("default_subagent_model", "gpt-6.2-sol"),
                   ("default_subagent_reasoning_effort", "medium"))
CODEX_AGENTS = re.compile(r'^[ \t]*\[[ \t]*agents[ \t]*\][ \t]*(?:#[^\r\n]*)?(?:\r?\n|$)', re.M)


def codex_agents_existentes(texto):
    """Chaves de [agents] ja presentes. None se o arquivo nao e TOML valido."""
    texto = texto.lstrip("\ufeff")
    try:
        import tomllib
    except ImportError:
        return {k for k, _ in CODEX_SUBAGENTE if re.search(r'^\s*(?:agents\s*\.\s*)?%s\s*=' % k,
                                                           texto, re.M)}
    try:
        agents = tomllib.loads(texto).get("agents", {})
    except tomllib.TOMLDecodeError:
        return None
    # agents que nao e tabela ([[agents]], agents = 5) e TOML valido: a mescla e que recusa
    return set(agents) if isinstance(agents, dict) else set()


def codex_agents_sem_risco(texto):
    """Sem tomllib nao ha como validar o resultado: so mescla a forma simples, um [agents]
    no maximo e nenhum agents definido de outro jeito nem string multilinha que esconda um
    cabecalho falso."""
    if '"""' in texto or "'''" in texto:
        return False
    if re.search(r'^\s*(?:agents\s*[.=]|\[\[\s*["\']?agents|\[\s*["\']agents)', texto, re.M):
        return False
    return len(CODEX_AGENTS.findall(texto)) <= 1


def codex_modelos():
    """Slugs do catalogo local do Codex, ou None se nao ha catalogo para conferir."""
    try:
        dados = json.loads(ler(os.path.join(CODEX, "models_cache.json")))
        return {m["slug"] for m in dados["models"] if isinstance(m, dict) and "slug" in m}
    except (OSError, ValueError, KeyError, TypeError):
        return None


def codex_toml_agents(texto, chaves):
    """config.toml com as chaves que faltam em [agents], ou None se nada muda ou se a
    mesclagem nao daria um TOML com elas. Valor que ja existe fica como esta."""
    existentes = codex_agents_existentes(texto)
    if existentes is None:
        return None
    faltam = [(k, v) for k, v in chaves if k not in existentes]
    if not faltam:
        return None
    bom = "\ufeff" if texto.startswith("\ufeff") else ""
    texto = texto[len(bom):]
    try:
        import tomllib
    except ImportError:
        tomllib = None
        if not codex_agents_sem_risco(texto):
            return None
    nl = "\r\n" if "\r\n" in texto else "\n"
    linhas = "".join("%s = %s%s" % (k, json.dumps(v), nl) for k, v in faltam)
    cabecalho = CODEX_AGENTS.search(texto)
    if cabecalho:
        fim = cabecalho.end()
        if not texto[cabecalho.start():fim].endswith("\n"):
            linhas = nl + linhas
        novo = texto[:fim] + linhas + texto[fim:]
    else:
        if texto and not texto.endswith(nl):
            texto += nl
        novo = texto + (nl if texto else "") + "[agents]" + nl + linhas
    if tomllib is None:
        return bom + novo
    # agents definido por chave pontuada ou tabela inline nao aceita um [agents] depois:
    # o Codex recusaria o arquivo inteiro, entao o kit nao mexe
    try:
        agents = tomllib.loads(novo).get("agents", {})
    except tomllib.TOMLDecodeError:
        return None
    ok = isinstance(agents, dict) and all(agents.get(k) == v for k, v in faltam)
    return bom + novo if ok else None


def agentes_codex(m, aplicar):
    """Modelo e esforco padrao do subagente no config.toml do Codex. True = algo pendente."""
    if not tem(m, "codex") or not os.path.isdir(CODEX) or desligada(m, "orquestrador"):
        return False
    cfg = os.path.join(CODEX, "config.toml")
    texto = ""
    if os.path.isfile(cfg):
        with io.open(cfg, encoding="utf-8", newline="") as f:
            texto = f.read()
    if codex_agents_existentes(texto) is None:
        aviso("~/.codex/config.toml nao e TOML valido; o padrao do subagente fica de fora")
        return False
    chaves = CODEX_SUBAGENTE
    modelos = codex_modelos()
    modelo = dict(chaves)["default_subagent_model"]
    if ("default_subagent_model" not in codex_agents_existentes(texto)
            and modelos is not None and modelo not in modelos):
        aviso("modelo %s fora do catalogo do Codex; o subagente fica com o modelo do principal"
              % modelo)
        chaves = tuple(c for c in chaves if c[0] != "default_subagent_model")
    novo = codex_toml_agents(texto, chaves)
    if novo is None:
        if any(k not in codex_agents_existentes(texto) for k, _ in chaves):
            aviso("[agents] do ~/.codex/config.toml em forma que o kit nao mescla; "
                  "o padrao do subagente fica de fora")
        return False
    faltam = [k for k, _ in chaves if k not in codex_agents_existentes(texto)]
    print("  novo   %s no Codex (~/.codex/config.toml)" % ", ".join(faltam))
    if aplicar:
        if os.path.isfile(cfg):
            backup(cfg, "codex/config.toml")
        with io.open(cfg, "w", encoding="utf-8", newline="") as f:
            f.write(novo)
    return True


# ------------------------------------------------------------------ teste dos MCP

# o cliente mora nos hooks porque a curadoria instalada tambem o usa, sem o repositorio
sys.path.insert(0, os.path.join(REPO, "claude", "hooks", "segundo-cerebro"))
import mcp_cliente  # noqa: E402

MCP_PROTOCOLO = mcp_cliente.PROTOCOLO
mcp_inicio = mcp_cliente.inicio
mcp_chamada = mcp_cliente.chamada
mcp_texto = mcp_cliente.texto
resposta_http = mcp_cliente.resposta_http
mcp_http = mcp_cliente.http


def mcp_stdio(cmd, mensagens, timeout=120):
    return mcp_cliente.stdio(cmd, mensagens, timeout, AMBIENTE_SUB)


def testar_context7():
    respostas = mcp_http(CONTEXT7_URL, mcp_inicio() + [
        mcp_chamada(2, "resolve-library-id", {"libraryName": "react", "query": "useState"})])
    texto = mcp_texto(respostas.get(2))
    if "/facebook/react" not in texto and "/reactjs/" not in texto:
        raise RuntimeError("resposta sem a biblioteca: %s" % texto[:200])
    return "resolve-library-id achou o React"


def testar_markitdown():
    import tempfile
    pasta = tempfile.mkdtemp()
    try:
        arq = os.path.join(pasta, "prova.html")
        gravar(arq, "<html><body><h1>Prova do kit</h1><p>ok</p></body></html>\n")
        r = subprocess.run([python_do_mcp_markitdown(), "-m", "markitdown", arq], capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=120,
                           env=AMBIENTE_SUB)
        if "# Prova do kit" not in r.stdout:
            raise RuntimeError("CLI: %s" % (r.stderr or r.stdout).strip()[-300:])
        import pathlib
        uri = pathlib.Path(arq).as_uri()
        respostas = mcp_stdio([python_do_mcp_markitdown(), "-m", "markitdown_mcp"], mcp_inicio() + [
            mcp_chamada(2, "convert_to_markdown", {"uri": uri})])
        if "# Prova do kit" not in mcp_texto(respostas.get(2)):
            raise RuntimeError("MCP: resposta sem o titulo")
    finally:
        shutil.rmtree(pasta, ignore_errors=True)
    return "HTML virou Markdown pela CLI e pelo MCP"


def testar_mcp():
    """Prova que os MCP do kit funcionam de ponta a ponta. True = tudo ok."""
    ok = True
    testes = [("Context7", testar_context7)]
    if markitdown_versao():
        testes.append(("MarkItDown", testar_markitdown))
    else:
        falha("MarkItDown nao instalado: %s" % (
            "precisa de Python 3.10 ou mais novo" if sys.version_info < (3, 10) else
            "rode %s instalar.py --aplicar e aceite o pip" % PYTHON_CMD))
        ok = False
    for nome, teste in testes:
        try:
            print("  ok     %s: %s" % (nome, teste()))
        except Exception as e:
            falha("%s falhou: %s" % (nome, e))
            ok = False
    return ok


def mapear_cliente(valor, niveis=None):
    """--cliente=nome=pasta[;pasta]: liga pastas a um cliente no config.json instalado.
    Com nome "nenhum", marca as pastas como sem cliente."""
    sys.path.insert(0, os.path.join(REPO, "claude", "hooks", "segundo-cerebro"))
    import mapear
    nome, _, pastas = valor.partition("=")
    pastas = [caminho_digitado(p) for p in pastas.split(";") if p.strip()]
    if not nome.strip() or not pastas:
        print("Uso: %s instalar.py --cliente=nome=pasta[;pasta]" % PYTHON_CMD)
        return 2
    if not os.path.isfile(CONFIG):
        falha("segundo cerebro nao instalado nesta maquina (falta %s)" % CONFIG)
        return 1
    cliente = None if nome.strip().lower() == "nenhum" else nome
    for pasta in pastas:
        try:
            print("  ok     " + mapear.mapear(pasta, cliente, CONFIG,
                                              niveis if cliente else None))
        except ValueError as e:
            falha("%s" % e)
            return 1
    print("Vale a partir da proxima sessao.")
    return 0


def gravar_desligadas(desligadas):
    gravar(PECAS_ARQ, json.dumps({"desligadas": sorted(desligadas)}, indent=2) + "\n")


def reescrever(m, rotulo):
    """Renderiza de novo um arquivo instalado pelo kit, com a protecao de edicao do
    --aplicar: arquivo que o kit nao instalou, ou editado na maquina, fica."""
    est = ler_estado()
    instalados = est.get("instalados", {})
    for _, destino, r, novo in alvos(m):
        if r != rotulo:
            continue
        atual = ler(destino) if os.path.isfile(destino) else None
        if atual == novo:
            return
        if rotulo not in instalados:
            aviso("%s nao foi instalado pelo kit; rode --aplicar" % rotulo)
            return
        if (atual is not None and instalados[rotulo] != assinatura(atual)
                and not m.get("forcar")):
            print("  EDITADO NA MAQUINA  %s: ficou como esta (use --forcar ou --coletar)" % rotulo)
            return
        backup(destino, rotulo)
        gravar(destino, novo)
        instalados[rotulo] = assinatura(novo)
        est["instalados"] = instalados
        gravar(ESTADO, json.dumps(est, indent=2, sort_keys=True) + "\n")
        print("  muda   %s" % rotulo)


def alternar_pecas(m, ligar, valor):
    nomes = {x.strip() for x in valor.split(",") if x.strip()}
    ids_extras = [e["id"] for e in kit_extras.ler_manifesto(sys.modules[__name__])]
    invalidas = nomes - set(PECAS) - set(ids_extras)
    if invalidas or not nomes:
        falha("peca desconhecida: %s (use %s)" % (", ".join(sorted(invalidas)) or "nenhuma",
                                                  ", ".join(PECAS + tuple(ids_extras))))
        return 1
    antes = set(m.get("desligadas") or ())
    depois = antes - nomes if ligar else antes | nomes
    mudou = antes ^ depois
    if not mudou:
        print("Nada muda, ja %s: %s." % ("ligada(s)" if ligar else "desligada(s)",
                                          ", ".join(sorted(nomes))))
        return 0
    gravar_desligadas(depois)
    m["desligadas"] = depois
    for p in sorted(mudou):
        print("  %-6s %s" % ("liga" if ligar else "deslig", p))
    if "superpowers" in mudou:
        if tem(m, "claude") and os.path.isfile(SETTINGS):
            def alterar(d):
                d.setdefault("enabledPlugins", {})["superpowers@superpowers-dev"] = ligar
            texto = mesclar_json(SETTINGS, alterar, False)
            if texto is not None:
                backup(SETTINGS, "settings.json")
                gravar(SETTINGS, texto)
                print("  muda   ~/.claude/settings.json (enabledPlugins)")
        ajustar_superpowers(m, True, religar=ligar)
    if plugin_kit.PECA in mudou:
        if tem(m, "claude") and os.path.isfile(SETTINGS):
            def alterar(d):
                d.setdefault("enabledPlugins", {})[plugin_kit.ID] = ligar
            texto = mesclar_json(SETTINGS, alterar, False)
            if texto is not None:
                backup(SETTINGS, "settings.json")
                gravar(SETTINGS, texto)
                print("  muda   ~/.claude/settings.json (enabledPlugins)")
        ajustar_plugin_kit(m, True, religar=ligar)
    for ident in sorted(mudou & set(ids_extras)):
        if ligar:
            kit_extras.religar_extra(sys.modules[__name__], m, ident)
        else:
            kit_extras.tirar_extra(sys.modules[__name__], ident)
    if "orquestrador" in mudou and tem(m, "claude"):
        reescrever(m, "claude/CLAUDE.md")
    if mudou & {"segundo-cerebro", "compactacao"}:
        instalado = os.path.join(HOOKDIR, "sc_common.py")
        if not m["sc"]:
            aviso("os hooks nao estao instalados (sem o segundo cerebro); a escolha fica")
            print("         gravada e vale quando forem")
        elif not os.path.isfile(instalado) or "def desligada(" not in ler(instalado):
            falha("os hooks instalados sao de antes do --desligar e nao leem a escolha:")
            print("         rode %s instalar.py --aplicar para valer" % PYTHON_CMD)
    if "guarda" in mudou and not os.path.isfile(os.path.join(GUARDADIR, "guarda.py")):
        aviso("a guarda nao esta instalada; a escolha fica gravada e vale depois do")
        print("         %s instalar.py --aplicar" % PYTHON_CMD)
    if os.path.isdir(BACKUP):
        print("  backup %s" % BACKUP)
    print("Desligadas: %s. Vale a partir da proxima sessao." % (", ".join(sorted(depois)) or "nenhuma"))
    return 0


OPCOES = {"--aplicar", "--diff", "--status", "--remover", "--coletar", "--gerar",
          "--com-cofre", "--sem-cofre", "--forcar", "--sim", "--testar-mcp",
          "--empacotar", "--publicar", "--publicar-web", "--plugin-local", "--doctor", "--rede",
          "--sem-extras"}
OPCOES_VALOR = {"--ferramentas=", "--cliente=", "--niveis=", "--ligar=", "--desligar=", "--extras=",
                "--remoto-cofre=", "--espelho-cofre="}


def opcoes_invalidas(args):
    return sorted(a for a in args if a not in OPCOES
                  and not any(a.startswith(p) for p in OPCOES_VALOR))


def main():
    args = set(sys.argv[1:])
    invalidas = opcoes_invalidas(args)
    if invalidas:
        validas = sorted(OPCOES) + sorted(p + "valor" for p in OPCOES_VALOR)
        sys.stderr.write("Opcao desconhecida: %s\nOpcoes validas: %s\n" % (
            ", ".join(invalidas), ", ".join(validas)))
        raise SystemExit(2)
    if "--rede" in args and not ({"--doctor", "--aplicar"} & args):
        sys.stderr.write("Opcao --rede so vale junto com --doctor ou --aplicar\n")
        raise SystemExit(2)
    erro_extras = kit_extras.validar_flags(sys.modules[__name__], args)
    if erro_extras:
        sys.stderr.write("%s\n" % erro_extras)
        raise SystemExit(2)
    erro_cofre = cofre_remoto.erro_nas_opcoes(args)
    if erro_cofre:
        sys.stderr.write("%s\n" % erro_cofre)
        raise SystemExit(2)
    del PENDENCIAS[:]
    try:
        r = _principal(args)
    except ValueError as e:
        falha(str(e))
        r = 1
    return 1 if quadro_pendencias() else r


def _principal(args):
    niveis = [a.split("=", 1)[1] for a in args if a.startswith("--niveis=")]
    for a in args:
        if a.startswith("--cliente="):
            return mapear_cliente(a.split("=", 1)[1], niveis[0] if niveis else None)
    if "--gerar" in args:
        feitos = gerar(True)
        print("gerados a partir de fontes/: %s" % (", ".join(feitos) or "nada mudou"))
        return 0
    if gerar(False):
        falha("arquivos gerados fora de sincronia com fontes/: rode %s instalar.py --gerar" % PYTHON_CMD)
        return 1
    # terminal aberto antes de uma instalacao nao enxerga o PATH novo dela
    atualizar_path()
    if "--doctor" in args:
        import doctor
        return doctor.imprimir(doctor.rodar(sys.modules[__name__], maquina_somente_leitura(args),
                                            rede="--rede" in args))
    m = maquina(args)
    m["plugin_origem"] = plugin_kit.origem(sys.modules[__name__], args)
    m["forcar"] = "--forcar" in args
    m["sim"] = "--sim" in args
    print("ferramentas: %s" % ", ".join(
        "%s %s" % (f, "sim" if f in m["ferramentas"] else "nao") for f in FERRAMENTAS))
    if m["sc"]:
        print("dev-ai-setup  cofre=%s  clientes=%s" % (m["cofre"], ", ".join(m["clientes"])))
    else:
        print("dev-ai-setup  sem segundo cerebro  regras=%s" % REGRAS_LOCAL.replace("\\", "/"))
        if any(a.startswith(("--remoto-cofre=", "--espelho-cofre=")) for a in args):
            falha("--remoto-cofre e --espelho-cofre precisam do segundo cerebro (--com-cofre)")
            return 1
    print("-" * 70)
    if "--coletar" in args:
        coletar(m)
        return 0
    if "--status" in args:
        status(m)
        return 0
    if "--remover" in args:
        return remover(m)
    for a in args:
        if a.startswith("--ligar=") or a.startswith("--desligar="):
            return alternar_pecas(m, a.startswith("--ligar="), a.split("=", 1)[1])
    if "--empacotar" in args:
        return empacotar(m)
    if "--publicar" in args:
        return publicar(m)
    if "--publicar-web" in args:
        return publicar_web()
    if "--testar-mcp" in args:
        return 0 if testar_mcp() else 1
    if "--aplicar" in args:
        n = aplicar(m, args)
        if n < 0:
            return 1
        print("-" * 70)
        import doctor
        itens = doctor.rodar(sys.modules[__name__], m, rede="--rede" in args)
        doctor.imprimir(itens)
        for i in itens:
            if i.nivel != "OK":
                texto = "%s: %s%s" % (i.grupo, i.nome, " (%s)" % i.detalhe if i.detalhe else "")
                if i.correcao:
                    texto += "\n" + i.correcao
                (falha if i.nivel == "FALHA" else aviso)(texto)
        print("%d destino(s) atualizado(s). Reinicie as ferramentas para valer." % n)
        return 0
    falta = esqueleto_cofre(m["cofre"], False) if m["sc"] else []
    if m["sc"]:
        falta = cofre_remoto.previa(sys.modules[__name__], m, args) + falta
    if falta:
        print("  novo   cofre: %s" % ", ".join(falta))
    mudancas, s, conflitos, _ = comparar(m, "--diff" in args)
    extras = obsidian(m, False) if m["sc"] else False
    extras = instalar_dependencias(m, False) or extras
    extras = instalar_markitdown(m, False) or extras
    extras = instalar_mcp_claude(m, False) or extras
    extras = mcp_codex(m, False) or extras
    extras = agentes_codex(m, False) or extras
    if tem(m, "claude"):
        extras = instalar_superpowers(False) or extras
    if tem(m, "codex"):
        extras = instalar_superpowers_codex(False) or extras
    if tem(m, "cursor"):
        extras = instalar_superpowers_cursor(False) or extras
    if tem(m, "copilot"):
        extras = instalar_superpowers_copilot(False) or extras
    extras = ajustar_superpowers(m, False) or extras
    extras = instalar_plugin_kit(m, False) or extras
    extras = ajustar_plugin_kit(m, False) or extras
    extras = kit_extras.instalar_extras(sys.modules[__name__], m, False) or extras
    faltam = kit_extras.sem_escolha(sys.modules[__name__], m)
    if faltam:
        print("  " + kit_extras.AVISO_SEM_ESCOLHA % ", ".join(faltam))
    print("-" * 70)
    if not (mudancas or s or falta or extras or conflitos):
        print("Tudo em dia.")
        selo = ler_estado().get("commit")
        if selo and selo != commit_repo():
            print("selo do kit em %s; rode --aplicar para atualizar" % selo)
    else:
        print("Nada foi gravado. Para aplicar: %s instalar.py --aplicar" % PYTHON_CMD)
    return 0


if __name__ == "__main__":
    sys.exit(main())
