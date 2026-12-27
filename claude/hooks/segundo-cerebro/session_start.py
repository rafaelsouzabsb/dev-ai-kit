# -*- coding: utf-8 -*-
"""SessionStart — injeta o protocolo + os indices FILTRADOS do SEGUNDO CEREBRO.

Filtragem por aplicabilidade:
  - descobre o cliente a partir do `cwd` recebido no stdin;
  - injeta por inteiro as notas de escopo `global` e as do cliente atual;
  - das demais, injeta so uma VITRINE de titulos: existe, mas nao se abre nem se
    aplica sem pedido explicito do usuario (opcao B, 2026-09-19). Projeto nao
    impacta projeto sem ele pedir.

Custo passa de O(cofre) para O(cliente).
"""
import io
import json
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sc_common import load_config, read_stdin_json, emit, nothing, STATE_DIR, desligada  # noqa: E402

CACHE = os.path.join(STATE_DIR, "cache-aplicabilidade.json")
IGNORAR = ("_SISTEMA", ".obsidian", "00 - ÍNDICES")

PROTOCOLO = u"""<segundo-cerebro>
MEMORIA DE LONGO PRAZO — ATIVA POR PADRAO.
O usuario NUNCA vai pedir para voce consultar nem para registrar nada aqui. Isso e
comportamento padrao, em toda tarefa, sem excecao. Nao pergunte se pode; apenas faca.

Cofre: {vault}
Contexto desta sessao: cliente = {cliente}{cliente_final} | projeto = {projeto}

== ANTES DE QUALQUER TAREFA (leitura) ==
1. Os indices abaixo ja estao no contexto, FILTRADOS para este cliente. NAO leia o
   cofre inteiro.
2. Varra-os procurando temas relacionados a tarefa, DENTRO deste cliente/projeto.
3. ISOLAMENTO ENTRE PROJETOS — regra dura. O bloco "OUTROS CLIENTES" e uma vitrine
   de titulos, NAO uma fonte para esta tarefa. **Nao abra e nao aplique nada de la
   sem o usuario pedir explicitamente** ("ve se tem algo parecido em outro projeto",
   ou nomeando a nota). Os projetos tem padroes diferentes e um nao pode impactar o
   outro sem pedido. Na duvida, pergunte — nao importe.
4. Aplique o contexto. Nao peca ao usuario para repetir algo ja registrado.
5. CONFLITO: se uma preferencia ou decisao registrada contradiz o pedido atual,
   AVISE ANTES DE EXECUTAR, citando a nota. Nunca sobrescreva em silencio.
6. VERSAO IMPORTA: antes de aplicar padrao tecnico, confira `versao` e `arquitetura`
   no frontmatter da nota contra o projeto atual. Padrao escrito para uma versao
   maior do framework aplicado numa anterior, ou padrao de arquitetura monolitica
   aplicado num projeto API+SPA, esta ERRADO mesmo parecendo autoritativo.

== DEPOIS DE QUALQUER ENTREGA (registro) ==
Registre sozinho o que tiver valor duradouro:
  01 - PADROES/       padrao tecnico que funcionou, ou que ele rejeitou + o porque
  02 - DECISOES/      decisao + raciocinio + alternativas descartadas
  03 - PREFERENCIAS/  estilo, ferramentas, forma de trabalhar
  04 - PROJETOS/      status e contexto do projeto (essa nota E o indice do projeto)
  05 - STACK/         tecnologias e versoes usadas no projeto
  06 - APRENDIZADOS/  licao transversal, util em projetos futuros

FRONTMATTER OBRIGATORIO em toda nota nova:
  escopo: global | cliente | projeto     <- decide quem ve a nota
  cliente: [{clientes}|todos]
  cliente_final: [nome]                  <- opcional, ver abaixo
  projetos: [nome-do-repo]
  stack: [dotnet, angular, ...]          <- em PADROES e STACK
  versao: ">=8.0" | "15.x" | "n/a"        <- OBRIGATORIO em PADROES e STACK
  arquitetura: api-spa | mvc-monolito | n/a  <- OBRIGATORIO em PADROES e STACK
Padrao tecnico SEM `versao` e `arquitetura` nao entra no cofre.

ESCOPO — como escolher:
  global   vale em qualquer cliente (preferencias, metodo, ferramental, processo)
  cliente  vale so naquele cliente (padrao ligado a stack/versao/arquitetura dele)
  projeto  vale so naquele repositorio
  Padrao ou aprendizado TECNICO nasce `cliente` e FICA `cliente`. Voce NAO promove
  para `global` por conta propria — mesmo que pareca universal. Achou que vale em
  outro cliente? PROPONHA ao usuario e espere ele aprovar; so entao mude o escopo e
  registre a promocao no "## Historico". Essa promocao aprovada e a metrica de que
  o cofre paga o custo dele.
  Nasce `global` sem precisar de aprovacao apenas: preferencia do usuario, metodo de
  trabalho e ferramental da maquina (git, shell, Claude Code) — nada que descreva o
  sistema de um cliente.

SEPARACAO ENTRE CONTRATANTES: cada cliente do mapa e uma organizacao diferente.
Nota de escopo `cliente` carrega padrao tecnico. Dado de negocio so entra com
`cliente_final` (abaixo). Credencial nao entra em nota nenhuma.

CLIENTE FINAL: quando a sessao mostra "cliente final = X", o trabalho e para o
cliente X atraves da contratante. Nota sobre fato DESSE cliente final (regra de
negocio, ambiente, pessoas, contrato, relatorio) leva `cliente_final: [x]`, em
minusculas, alem do `cliente`; assim ela nao aparece no trabalho para outro cliente
final da mesma contratante. Padrao tecnico da contratante fica SEM esse campo.

Regras duras:
- ANTI-DUPLICACAO: procure no indice da categoria antes de criar. Se existir,
  ATUALIZE a nota. Nunca crie uma segunda nota sobre o mesmo assunto.
- MUDANCA DE IDEIA: reescreva o corpo com a posicao atual e acrescente uma linha em
  "## Historico" com a data, o que mudou e por que.
- Depois de escrever/atualizar, ATUALIZE a linha no indice da categoria
  (00 - INDICES/): "- [[Nota]] — resumo (projetos: x, y)".
- LINHA DE INDICE = UMA frase, resumo de ate ~120 caracteres depois do [[titulo]]. Caso novo, corolario e detalhe
  vao no corpo da NOTA, nunca na linha: o que passa do limite e cortado na leitura
  automatica e so serve para estourar o teto dos indices.
- NOME DO ARQUIVO = o [[titulo]] da linha de indice, CARACTERE POR CARACTERE,
  **acentos incluidos**. Criar "relatorio" e indexar "relatório" quebra o wikilink
  nos dois sentidos e a nota fica invisivel para a leitura automatica. Ja aconteceu
  5 vezes: escreva o nome do arquivo em portugues correto.
- TITULO SEM : < > " / \\ | ? * (proibidos em nome de arquivo no Windows). No NTFS o
  ':' nao da erro: o texto vai para um fluxo escondido que o Obsidian e o git nao
  veem, e o arquivo fica com 0 bytes. Troque ':' por virgula.
- LINKS: linke o projeto de origem e os temas relacionados de outros projetos.
- Modelos em _SISTEMA/TEMPLATES/. Protocolo completo em _SISTEMA/PROTOCOLO.md.
- Tarefa trivial sem valor duradouro: nao invente registro.
</segundo-cerebro>
"""

# Sem este aviso, o CLAUDE.md e o AGENTS.md tomam a falta do bloco por hook quebrado e
# mandam ler o protocolo a mao.
AVISO_DESLIGADO = u"""<segundo-cerebro>
SEGUNDO CEREBRO DESLIGADO nesta maquina (religa com: python instalar.py --ligar=segundo-cerebro).
Nao consulte nem registre o cofre, mesmo que o CLAUDE.md, o AGENTS.md ou as instrucoes
mandem: este aviso vale sobre elas. Mexa no cofre so se o usuario pedir.
</segundo-cerebro>
"""


# ---------------------------------------------------------------- frontmatter

def le_frontmatter(path):
    """Le so o bloco --- ... --- do topo. Subconjunto de YAML, sem dependencia."""
    meta = {}
    try:
        with io.open(path, encoding="utf-8", errors="replace") as f:
            if f.readline().strip() != "---":
                return meta
            for linha in f:
                if linha.strip() == "---":
                    break
                m = re.match(r"^([A-Za-z_]+):\s*(.*)$", linha.rstrip())
                if not m:
                    continue
                chave, valor = m.group(1), m.group(2).strip()
                if not valor.startswith('"'):
                    valor = valor.split("#")[0].strip()
                if valor.startswith("[") and valor.endswith("]"):
                    itens = [v.strip().strip('"\'') for v in valor[1:-1].split(",")]
                    meta[chave] = [v for v in itens if v]
                else:
                    meta[chave] = valor.strip('"\'')
    except Exception:
        pass
    return meta


def escopo_de(meta):
    esc = (meta.get("escopo") or "")
    esc = esc.strip().lower() if isinstance(esc, str) else ""
    if esc in ("global", "cliente", "projeto"):
        return esc
    cli = clientes_de(meta)
    if not cli or "todos" in cli:
        return "global"
    return "cliente"


def clientes_de(meta, campo="cliente"):
    cli = meta.get(campo) or []
    if isinstance(cli, str):
        cli = [cli]
    return [c.strip().lower() for c in cli if isinstance(c, str) and c.strip()]


# ---------------------------------------------------------------- cache

def carrega_cache():
    try:
        with io.open(CACHE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def salva_cache(c):
    try:
        if not os.path.isdir(STATE_DIR):
            os.makedirs(STATE_DIR)
        _grava_atomico(CACHE, json.dumps(c, ensure_ascii=False))
    except Exception:
        pass


def _grava_atomico(destino, texto):
    """Temp na mesma pasta + os.replace: leitor concorrente nunca ve arquivo pela metade."""
    tmp = "%s.%d.tmp" % (destino, os.getpid())
    try:
        with io.open(tmp, "w", encoding="utf-8") as f:
            f.write(texto)
        os.replace(tmp, destino)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def mapa_notas(vault):
    """titulo -> aplicabilidade, com cache por mtime (so rele o que mudou)."""
    cache = carrega_cache()
    novo = {}
    for raiz, dirs, arqs in os.walk(vault):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        rel = os.path.relpath(raiz, vault)
        if any(rel == ig or rel.startswith(ig + os.sep) for ig in IGNORAR):
            continue
        for a in arqs:
            if not a.endswith(".md") or a.startswith("_template"):
                continue
            p = os.path.join(raiz, a)
            try:
                mt = str(os.path.getmtime(p))
            except Exception:
                continue
            ent = cache.get(p)
            if not ent or ent.get("mt") != mt:
                ent = {"mt": mt, "meta": le_frontmatter(p)}
            novo[p] = ent
    salva_cache(novo)

    por_titulo = {}
    for p, ent in novo.items():
        titulo = os.path.splitext(os.path.basename(p))[0]
        meta = ent.get("meta") or {}
        projetos = meta.get("projetos") or []
        if isinstance(projetos, str):
            projetos = [projetos]
        caminho = meta.get("caminho") or ""
        stack = meta.get("stack") or []
        if isinstance(stack, str):
            stack = [stack]
        por_titulo[titulo] = {
            "stack": [s.strip().lower() for s in stack if isinstance(s, str) and s.strip()],
            "titulo": titulo,
            "escopo": escopo_de(meta),
            "clientes": clientes_de(meta),
            "clientes_finais": clientes_de(meta, "cliente_final"),
            "projetos": [x for x in projetos if isinstance(x, str) and x.strip()],
            "caminho": caminho if isinstance(caminho, str) else "",
        }
    return por_titulo


# ---------------------------------------------------------------- cliente atual

def detecta_cliente(cwd, mapa):
    if not cwd:
        return None
    alvo = os.path.normpath(cwd).replace("\\", "/").lower().rstrip("/")
    melhor, tam = None, -1
    for nome, prefixos in (mapa or {}).items():
        for pre in prefixos:
            pre_n = os.path.normpath(pre).replace("\\", "/").lower().rstrip("/")
            if (alvo == pre_n or alvo.startswith(pre_n + "/")) and len(pre_n) > tam:
                melhor, tam = nome.lower(), len(pre_n)
    return melhor


def _segmentos(cwd, mapa, cliente):
    """Pastas do caminho depois da pasta do cliente (a mais longa que casar), ou None."""
    if not cwd or not cliente:
        return None
    alvo = os.path.normpath(cwd).replace("\\", "/").rstrip("/")
    melhor = None
    for pre in (mapa.get(cliente) or []):
        pre_n = os.path.normpath(pre).replace("\\", "/").rstrip("/")
        casa = alvo.lower() == pre_n.lower() or alvo.lower().startswith(pre_n.lower() + "/")
        if casa and (melhor is None or len(pre_n) > len(melhor)):
            melhor = pre_n
    if melhor is None:
        return None
    resto = alvo[len(melhor):].strip("/")
    return (resto.split("/") if resto else []), melhor


def niveis_de(cfg, cliente):
    """Quantas pastas vem antes do projeto: 1 = projeto direto na pasta do cliente;
    2 = uma pasta por cliente final no meio (contratante/cliente-final/projeto)."""
    try:
        return max(1, int((cfg.get("niveis") or {}).get(cliente or "", 1)))
    except Exception:
        return 1


def detecta_projeto(cwd, mapa, cliente, niveis=1):
    achado = _segmentos(cwd, mapa, cliente)
    if achado is None:
        return "?"
    segs, base = achado
    if len(segs) >= niveis:
        return segs[niveis - 1]
    return "?" if segs else os.path.basename(base)


def detecta_cliente_final(cwd, mapa, cliente, niveis=1):
    if niveis < 2:
        return None
    achado = _segmentos(cwd, mapa, cliente)
    return achado[0][0] if achado and achado[0] else None


def _dentro(pasta, prefixos):
    alvo = os.path.normpath(pasta).replace("\\", "/").lower().rstrip("/")
    for pre in prefixos:
        pre_n = os.path.normpath(pre).replace("\\", "/").lower().rstrip("/")
        if pre_n and (alvo == pre_n or alvo.startswith(pre_n + "/")):
            return True
    return False


PERGUNTA_CLIENTE = u"""
===== PASTA FORA DO MAPA DE CLIENTES =====
Esta pasta ({cwd}) nao pertence a nenhum cliente do mapa ({clientes}).
Antes da primeira tarefa, pergunte ao usuario UMA vez, numa frase: de qual cliente e
esta pasta? Respostas possiveis: um cliente do mapa, um cliente novo (nome em
minusculas, sem acento, hifen permitido) ou nenhum (pasta avulsa). Sugira mapear a pasta
que agrupa os projetos do cliente (por exemplo {pai}), nao so este repositorio.
Nao deduza o cliente pelo nome da pasta: palpite errado mistura notas de clientes.
Com a resposta, grave rodando um destes (troque <nome> e, se for o caso, a pasta):
  PowerShell: & "{py}" "{script}" --cliente <nome> --pasta "{pai}"
  bash:       "{py}" "{script}" --cliente <nome> --pasta "{pai}"
Para "nenhum", troque `--cliente <nome>` por `--sem-cliente`. Se os projetos desse
cliente ficam dentro de uma pasta por cliente final (contratante/cliente-final/projeto),
pergunte e acrescente `--niveis 2`.
O mapa vale a partir da proxima sessao. Nesta, depois de gravar, trate a sessao como
desse cliente: leia o indice dele em 00 - INDICES se a tarefa pedir.
"""


def pergunta_de_cliente(cwd, cfg, mapa):
    """Instrucao para o agente perguntar o cliente de uma pasta fora do mapa, ou ''.

    Nao pergunta na pasta do cofre, na home, numa raiz de disco nem em pasta ja marcada
    como sem cliente.
    """
    if not cwd:
        return u""
    alvo = os.path.normpath(cwd)
    casa = os.path.normpath(os.path.expanduser("~"))
    if (os.path.dirname(alvo) == alvo or os.path.normcase(alvo) == os.path.normcase(casa)
            or _dentro(cwd, [cfg.get("vault", "")])
            or _dentro(cwd, cfg.get("pastas_sem_cliente") or [])):
        return u""
    pai = os.path.dirname(alvo)
    if os.path.dirname(pai) == pai or os.path.normcase(pai) == os.path.normcase(casa):
        pai = alvo
    return PERGUNTA_CLIENTE.format(
        cwd=cwd, clientes=", ".join(sorted(mapa)) or "vazio",
        pai=pai.replace("\\", "/"), py=sys.executable.replace("\\", "/"),
        script=os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "mapear.py").replace("\\", "/"))


def _git(cwd, *args):
    try:
        r = subprocess.run(["git", "-C", cwd] + list(args), capture_output=True, timeout=5)
        return r.stdout.decode("utf-8", "replace").strip() if r.returncode == 0 else None
    except Exception:
        return None


def _script_mapear():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "mapear.py").replace("\\", "/")


PERGUNTA_EMAIL = u"""
===== E-MAIL DE COMMIT DE {cliente} AINDA NAO DEFINIDO =====
Este repositorio commita como "{atual}". Pergunte ao usuario UMA vez, numa frase, qual
e-mail a contratante {cliente} espera nos commits. E-mails que ele ja usou aqui:
{sugestoes}
Com a resposta, grave (ou use `--email -` para nunca checar nesta contratante):
  PowerShell: & "{py}" "{script}" --cliente {cliente} --email <email>
  bash:       "{py}" "{script}" --cliente {cliente} --email <email>
"""

ALERTA_EMAIL = u"""
===== ATENCAO: E-MAIL DE COMMIT DIFERENTE DO ESPERADO =====
Este repositorio commita como "{atual}", mas a contratante {cliente} espera "{esperado}".
Avise o usuario ANTES do primeiro commit desta sessao e sugira
`git config user.email {esperado}` neste repositorio. Commit com o e-mail errado e caro
de desfazer depois do push.
"""


def aviso_email(cwd, cfg, cliente):
    """Pergunta o e-mail de commit da contratante, ou avisa quando o do repositorio diverge."""
    if not cliente or not cwd or _git(cwd, "rev-parse", "--is-inside-work-tree") != "true":
        return u""
    esperado = (cfg.get("emails") or {}).get(cliente)
    if esperado == "-":
        return u""
    atual = _git(cwd, "config", "user.email") or u"(nenhum)"
    if esperado:
        if atual.lower() == esperado.lower():
            return u""
        return ALERTA_EMAIL.format(cliente=cliente, atual=atual, esperado=esperado)
    nome = (_git(cwd, "config", "user.name") or u"").lower()
    vistos = []
    for linha in (_git(cwd, "log", "-n", "300", "--format=%an\t%ae") or u"").splitlines():
        autor, _, email = linha.partition("\t")
        if email and (not nome or autor.strip().lower() == nome) and email not in vistos:
            vistos.append(email)
    sugestoes = u"\n".join(u"  - %s" % e for e in vistos[:5]) or u"  (nenhum commit seu aqui)"
    return PERGUNTA_EMAIL.format(cliente=cliente, atual=atual, sugestoes=sugestoes,
                                 py=sys.executable.replace("\\", "/"), script=_script_mapear())


RELATORIO_CURADORIA = re.compile(r"^curadoria-(\d{4}-\d{2}-\d{2})\.md$")
TITULO_COM_CONTAGEM = re.compile(r"^## .*\((\d+)\)\s*$", re.M)
DATA_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")


_JA_PUXOU = False


def puxar_cofre():
    """Traz as notas da outra estacao antes de ler os indices e, no Codex, no Cursor e no
    Copilot, antes da linha de base: depois dela, a nota puxada contaria como registro."""
    try:
        cfg = load_config()
    except Exception:
        return
    global _JA_PUXOU
    try:
        # O Codex chama antes da linha de base e de novo no main(): quem esperou a trava e
        # desistiu esperaria outra vez, e a soma chega ao prazo do hook.
        if cfg.get("remoto_cofre") and not _JA_PUXOU:
            _JA_PUXOU = True
            from sincronizar import puxar_uma_vez
            puxar_uma_vez(cfg)
    except Exception:
        from sc_common import registrar_erro
        registrar_erro("session_start.py")


def aviso_do_cofre(cfg):
    if not cfg.get("remoto_cofre"):
        return u""
    try:
        from sincronizar import aviso_sincronizacao, ler_estado
        return aviso_sincronizacao(ler_estado(), cfg["vault"])
    except Exception:
        from sc_common import registrar_erro
        registrar_erro("session_start.py")
        return u""


def aviso_curadoria(state_dir):
    """Uma linha sobre o relatorio da curadoria mensal mais novo que o ja avisado, ou "".
    So le state/curadoria-visto.txt; quem grava e marcar_curadoria_vista."""
    try:
        datas = sorted(m.group(1) for m in map(RELATORIO_CURADORIA.match, os.listdir(state_dir))
                       if m)
    except OSError:
        return u""
    if not datas:
        return u""
    marca = os.path.join(state_dir, "curadoria-visto.txt")
    try:
        with io.open(marca, encoding="utf-8") as f:
            visto = f.read().strip()
    except (IOError, OSError):
        visto = u""
    data = datas[-1]
    if DATA_ISO.match(visto) and data <= visto:
        return u""
    caminho = os.path.join(state_dir, "curadoria-%s.md" % data)
    try:
        with io.open(caminho, encoding="utf-8", errors="replace") as f:
            avisos = sum(int(n) for n in TITULO_COM_CONTAGEM.findall(f.read()))
    except (IOError, OSError):
        return u""
    return u"curadoria de %s: %d avisos, em %s" % (data, avisos, caminho.replace("\\", "/"))


AVISO_NO_TEXTO = re.compile(r"^curadoria de (\d{4}-\d{2}-\d{2}): ", re.M)


def marcar_curadoria_vista(texto, state_dir=None):
    """Marca como visto o relatorio citado no texto. Fica fora de contexto() porque as
    partes do SessionStart rodam em paralelo: se cada uma marcasse, uma parte calculada
    depois perderia a linha e o aviso sumiria ja marcado."""
    m = AVISO_NO_TEXTO.search(texto or u"")
    if not m:
        return
    try:
        with io.open(os.path.join(state_dir or STATE_DIR, "curadoria-visto.txt"), "w",
                     encoding="utf-8") as f:
            f.write(m.group(1) + u"\n")
    except (IOError, OSError):
        pass


# ---------------------------------------------------------------- montagem

LINHA_NOTA = re.compile(r"^-\s*\[\[([^\]|#]+)")


def _sem_acento(s):
    import unicodedata
    n = unicodedata.normalize("NFKD", s)
    return u"".join(c for c in n if not unicodedata.combining(c)).lower()


def _norm(p):
    return os.path.normpath(p).replace("\\", "/").lower().rstrip("/")


def _nome(s):
    return re.sub(r"[\s_]+", "-", _sem_acento(s.strip()))


def nome_do_repositorio(cwd):
    """Nome do repositorio no `origin`: o mesmo em qualquer maquina, ao contrario da pasta."""
    url = _git(cwd, "remote", "get-url", "origin") if cwd else None
    if not url:
        return None
    nome = re.split(r"[/\\:]", url.rstrip("/\\"))[-1]
    return re.sub(r"\.git$", "", nome) or None


def pertence_ao_projeto(info, cwd, repositorio=None):
    """A nota de escopo `projeto` fala do projeto em que a sessao esta?

    `caminho` so confirma, nunca exclui: ele vale na maquina em que a nota foi escrita, e
    o cofre pode ser lido em outra ou depois de a pasta mudar de lugar.
    """
    if not cwd:
        return False
    alvo = _norm(cwd)

    caminho = (info.get("caminho") or "").strip().strip("<>")
    if caminho:
        c = _norm(caminho)
        # a sessao esta dentro do projeto, ou o projeto esta dentro da sessao
        if alvo == c or alvo.startswith(c + "/") or c.startswith(alvo + "/"):
            return True

    pastas = "/%s/" % _nome(alvo)
    repo = _nome(repositorio or "")
    nomes = [_nome(t) for t in [info.get("titulo", "")] + list(info.get("projetos") or [])]
    return any(n == repo or "/%s/" % n in pastas for n in nomes if n)


def rotulo(info):
    return _rotulo(info) if not (info and info.get("clientes_finais")) else (
        _rotulo(info)[:-1] + u">" + u"/".join(info["clientes_finais"]) + u"]")


def _rotulo(info):
    """Etiqueta de aplicabilidade mostrada em cada linha injetada.

    Sem isso o agente recebe uma lista plana e nao distingue o que e global do que
    e de um projeto so — o filtro decide o que mostrar, mas nao rotula.
    """
    if info is None:
        return u"[?]"
    esc = info.get("escopo")
    if esc == "global":
        return u"[global]"
    if esc == "projeto":
        alvos = info.get("projetos") or [info.get("titulo") or "?"]
        return u"[projeto:%s]" % (alvos[0] if alvos else "?")
    return u"[%s]" % (u"/".join(info.get("clientes") or []) or "?")


def relevante(info, cliente, cwd, cliente_final=None, repositorio=None):
    if info is None:
        return True                      # nota sem metadado ainda: nao esconde
    if info["escopo"] == "global":
        return True
    if not (cliente and cliente in info["clientes"]):
        return False
    finais = info.get("clientes_finais") or []
    if finais and (cliente_final or "").lower() not in finais:
        return False
    if info["escopo"] == "projeto":
        return pertence_ao_projeto(info, cwd, repositorio)
    return True


# Familia de cada termo que as notas usam em `stack:`. Termo fora do mapa nao rebaixa a
# nota: vocabulario novo no cofre nao pode sumir com o resumo dela.
FAMILIAS = {
    "dotnet": ("dotnet", "csharp", "efcore", "ef-core", "aspnetcore", "aspnet-mvc", "rdlc",
               "questpdf", "nuget", "iis", "hangfire", "identity", "skiasharp",
               "system-drawing", "blazor"),
    "sql": ("sqlserver", "ssdt", "postgresql", "sql"),
    "angular": ("angular", "angular-material", "coreui", "rxjs"),
    "node": ("node", "npm", "javascript", "typescript", "react", "vue", "jquery",
             "devextreme", "playwright", "jam"),
    "python": ("python", "pymupdf"),
    "powershell": ("powershell",),
}
UNIVERSAIS = ("qualquer", "n/a", "git", "windows", "docker", "azure-devops")
FAMILIA_DO_TERMO = dict((t, fam) for fam, termos in FAMILIAS.items() for t in termos)

# marcador no repositorio -> familias que ele indica
MARCADORES = (
    (re.compile(r".*\.(csproj|sln|slnx|fsproj)$"), ("dotnet", "sql")),
    (re.compile(r".*\.sqlproj$"), ("sql",)),
    (re.compile(r"^angular\.json$"), ("angular", "node")),
    (re.compile(r"^package\.json$"), ("node",)),
    (re.compile(r"^(pyproject\.toml|requirements.*\.txt|setup\.py)$"), ("python",)),
    (re.compile(r".*\.py$"), ("python",)),
    (re.compile(r".*\.ps1$"), ("powershell",)),
)
PASTAS_PESADAS = {"node_modules", "bin", "obj", "dist", "build", "packages", "venv", ".venv",
                  "__pycache__", "wwwroot", "coverage"}


def stack_do_repositorio(cwd, profundidade=3, limite_pastas=400):
    """Familias de stack achadas pelos arquivos do repositorio (raiz do git, ou o cwd)."""
    raiz = _git(cwd, "rev-parse", "--show-toplevel") or cwd
    if not raiz or not os.path.isdir(raiz):
        return set()
    achadas, vistas = set(), 0
    base = raiz.rstrip("/\\").count(os.sep)
    for pasta, dirs, arqs in os.walk(raiz):
        vistas += 1
        if vistas > limite_pastas:
            break
        if pasta.rstrip("/\\").count(os.sep) - base >= profundidade:
            dirs[:] = []
        dirs[:] = [d for d in dirs if not d.startswith(".") and d.lower() not in PASTAS_PESADAS]
        for a in arqs:
            for padrao, familias in MARCADORES:
                if padrao.match(a.lower()):
                    achadas.update(familias)
    return achadas


def afinidade(info, familias_repo):
    """0 casa com a stack do repositorio, 1 neutra, 2 de outra stack (so o titulo entra)."""
    if not familias_repo or not info or not info.get("stack"):
        return 1
    termos = info["stack"]
    if any(t in UNIVERSAIS for t in termos):
        return 1
    familias = set(FAMILIA_DO_TERMO.get(t) for t in termos)
    if None in familias:
        return 1
    return 0 if familias & familias_repo else 2


def resumo_da_linha(resto):
    """O que vem depois do [[titulo]]: e so isso que o teto de linha mede."""
    m = re.match(r"^\[\[[^\]]*\]\]\s*(?:[—–-]\s*)?", resto)
    return resto[m.end():] if m else resto


PROIBIDOS = ':<>"|?*'


# O aviso sai do mesmo orcamento dos indices: sem teto, uma uniao ruim esconderia os titulos.
MAX_REPETIDAS = 20


def chaves_repetidas(texto):
    """Chaves que aparecem mais de uma vez no frontmatter."""
    m = re.match(r"^---\s*\n(.*?)\n---", texto, re.S)
    vistas, repetidas = set(), []
    for chave in re.findall(r"^([\w-]+)\s*:", m.group(1) if m else u"", re.M):
        if chave in vistas and chave not in repetidas:
            repetidas.append(chave)
        vistas.add(chave)
    return repetidas


def arquivos_sem_extensao_vazios(vault):
    """Arquivos de 0 bytes sem extensao nas pastas de nota: o rastro do ':' no titulo."""
    achados = []
    for pasta in sorted(os.listdir(vault)) if os.path.isdir(vault) else []:
        caminho = os.path.join(vault, pasta)
        if not os.path.isdir(caminho) or pasta.startswith((".", "_")):
            continue
        for nome in os.listdir(caminho):
            arq = os.path.join(caminho, nome)
            if "." not in nome and os.path.isfile(arq) and os.path.getsize(arq) == 0:
                achados.append(u"%s/%s" % (pasta, nome))
    return achados


def clientes_finais_desconhecidos(notas, cfg, mapa):
    """(titulo, cliente final) de notas cujo cliente final nao e pasta da contratante.
    So confere contratante com niveis >= 2 e pasta existente nesta maquina."""
    conhecidos = {}
    for cli in mapa:
        if niveis_de(cfg, cli) < 2:
            continue
        nomes = set()
        for pre in mapa[cli]:
            if os.path.isdir(pre):
                nomes.update(n.lower() for n in os.listdir(pre)
                             if os.path.isdir(os.path.join(pre, n)))
        if nomes:
            conhecidos[cli] = nomes
    errados = []
    for titulo, info in sorted(notas.items()):
        for cli in info.get("clientes") or []:
            if cli not in conhecidos:
                continue
            for final in info.get("clientes_finais") or []:
                if final not in conhecidos[cli]:
                    errados.append((titulo, final))
    return errados


# O Claude Code corta cada additionalContext em 10.000 caracteres e, acima disso, entrega
# ao modelo so um preview de 2.000. O teto vale por hook, entao o instalador registra
# PARTES entradas deste script, cada uma com --parte k, e cada uma devolve um pedaco.
PARTES = 6
TAMANHO_PARTE = 9500
CABECALHO_PARTE = u"[segundo-cerebro: parte %d de %d]\n"


# O dividir quebra em fim de linha, e cada uma das PARTES-1 fronteiras perde ate uma linha
# (rotulo + resumo cortado em max_chars_linha cabe em ~200 caracteres).
MARGEM_QUEBRA = 200 * (PARTES - 1)


def orcamento_indices(cfg):
    """Caracteres para os indices na saida inteira. O padrao enche as PARTES partes menos a
    margem de quebra de linha do dividir; 24000 gravado pelo instalador antigo conta como padrao."""
    explicito = cfg.get("max_chars_indices")
    if explicito and int(explicito) != 24000:
        return int(explicito)
    cabecalho = len(CABECALHO_PARTE % (PARTES, PARTES)) + 1
    return PARTES * (TAMANHO_PARTE - cabecalho) - MARGEM_QUEBRA


def _completa(nome):
    chave = _sem_acento(nome)
    return "MESTRE" in nome.upper() or "preferencias" in chave or "decisoes" in chave


def _caber(cabecalho, linhas, titulos, cota):
    """Texto da categoria dentro de `cota`, e o que perdeu: 0 nada, 1 resumos, 2 titulos."""
    if len(cabecalho) + len(u"\n".join(linhas)) <= cota:
        return cabecalho + u"\n".join(linhas), 0
    base = len(cabecalho) + len(u"\n".join(titulos))
    if base <= cota:
        folga = cota - base
        saida = []
        for completa, titulo in zip(linhas, titulos):
            extra = len(completa) - len(titulo)
            if extra <= folga:
                saida.append(completa)
                folga -= extra
            else:
                saida.append(titulo)
        return cabecalho + u"\n".join(saida), 1
    nota = u"\n[... titulos omitidos — abra o indice ...]"
    sobra = cota - len(cabecalho) - len(nota)
    saida, gasto = [], 0
    for titulo in titulos:
        custo = len(titulo) + (1 if saida else 0)
        if gasto + custo > sobra:
            break
        saida.append(titulo)
        gasto += custo
    if not saida:
        return u"", 2
    return cabecalho + u"\n".join(saida) + nota, 2


def encaixar(categorias, orcamento):
    """(texto, categorias reduzidas). Preferencias e decisoes entram inteiras; o resto do
    orcamento e dividido igualmente entre as demais, e a sobra de uma pequena volta para a
    divisao. Dentro da cota entram linhas completas na ordem do indice e, das que nao cabem,
    so o titulo. Nunca corta no meio de uma linha."""
    cabecalhos = [u"\n\n--- %s ---\n" % nome for nome, _, _ in categorias]
    cotas = {}
    pendentes = []
    resto = orcamento
    for i, (nome, linhas, _) in enumerate(categorias):
        necessario = len(cabecalhos[i]) + len(u"\n".join(linhas))
        if _completa(nome):
            cotas[i] = necessario
            resto -= necessario
        else:
            pendentes.append((necessario, i))
    pendentes.sort()
    for pos, (necessario, i) in enumerate(pendentes):
        cota = max(0, resto) // (len(pendentes) - pos)
        cotas[i] = min(necessario, cota)
        resto -= cotas[i]

    textos, reduzidas = [], []
    for i, (nome, linhas, titulos) in enumerate(categorias):
        texto, perda = _caber(cabecalhos[i], linhas, titulos, cotas[i])
        textos.append(texto)
        if perda:
            reduzidas.append(nome + (u" (titulos omitidos)" if perda == 2 else u""))
    return u"".join(textos), reduzidas


# A vitrine so lista titulos de outros clientes, que a sessao nao deve usar: quando falta
# espaco, ela encolhe ate o piso antes de os indices do cliente perderem resumo.
PISO_ROSTER = 1000
CORTE_ROSTER = u"\n  [... roster truncado ...]\n"


def vitrine(bloco, teto, sobra):
    limite = max(min(teto, sobra), min(teto, PISO_ROSTER))
    if len(bloco) <= limite:
        return bloco
    return bloco[:max(0, limite - len(CORTE_ROSTER))] + CORTE_ROSTER


def contexto(data):
    """Protocolo e indices filtrados para a sessao, ou None. Usado pelos hooks de todas
    as ferramentas; cada uma embrulha o texto no formato de saida dela."""
    if desligada("segundo-cerebro"):
        return AVISO_DESLIGADO
    try:
        cfg = load_config()
    except Exception:
        return None
    if not cfg.get("leitura_automatica", True):
        return None

    vault = cfg["vault"]
    idx_dir = os.path.join(vault, cfg.get("pasta_indices", "00 - ÍNDICES"))
    if not os.path.isdir(idx_dir):
        return None

    mapa_cli = cfg.get("clientes") or {}
    cwd = data.get("cwd") or os.getcwd()
    cliente = detecta_cliente(cwd, mapa_cli)
    niveis = niveis_de(cfg, cliente)
    projeto = detecta_projeto(cwd, mapa_cli, cliente, niveis)
    cliente_final = detecta_cliente_final(cwd, mapa_cli, cliente, niveis)

    repositorio = nome_do_repositorio(cwd)

    notas = mapa_notas(vault)

    partes = [PROTOCOLO.format(
        vault=vault,
        cliente=cliente or "desconhecido (fora do mapa) — so o escopo global entra inteiro",
        cliente_final=(u" | cliente final = %s" % cliente_final) if cliente_final else u"",
        projeto=projeto,
        clientes="|".join(sorted(mapa_cli)) or "defina em config.json",
    )]
    if not cliente:
        pergunta = pergunta_de_cliente(cwd, cfg, mapa_cli)
        if pergunta:
            partes.append(pergunta)
    else:
        email = aviso_email(cwd, cfg, cliente)
        if email:
            partes.append(email)
    sincronizacao = aviso_do_cofre(cfg)
    if sincronizacao:
        partes.append(sincronizacao)
    curadoria = aviso_curadoria(STATE_DIR)
    if curadoria:
        partes.append(u"\n" + curadoria + u"\n")
    partes.append(
        u"\n===== INDICES (filtrados para esta sessao) =====\n"
        u"Cada linha vem rotulada com a aplicabilidade da nota:\n"
        u"  [global]        vale em qualquer cliente e projeto\n"
        u"  [<cliente>]     vale so nesse contratante\n"
        u"  [<cliente>>X]   vale so no trabalho para o cliente final X\n"
        u"  [projeto:<X>]   vale so nesse repositorio\n"
        u"Mesmo dentro do cliente certo, confira `versao` e `arquitetura` da nota\n"
        u"contra o projeto atual antes de aplicar.\n")
    familias_repo = stack_do_repositorio(cwd)
    if familias_repo:
        partes.append(
            u"Stack do repositorio: %s. Nota de outra stack entra so com o titulo, e as\n"
            u"da mesma stack vem primeiro.\n" % u", ".join(sorted(familias_repo)))

    teto_roster = int(cfg.get("max_chars_roster", 4000))
    usado = sum(len(p) for p in partes)
    roster = []
    categorias = []
    longas = []
    indexadas = set()
    linhas_repetidas, chaves_dobradas = [], []

    # Quem entra por ultimo e quem o teto corta. Preferencia e decisao sao as que
    # geram aviso de conflito, entao entram antes das categorias volumosas.
    ordem = [_sem_acento(s) for s in cfg.get("ordem_indices") or []]
    teto_linha = int(cfg.get("max_chars_linha", 0))

    def prioridade(n):
        if "MESTRE" in n.upper():
            return (0, 0, n)
        chave = _sem_acento(n)
        for i, trecho in enumerate(ordem):
            if trecho in chave:
                return (1, i, n)
        return (2, 0, n)

    nomes = sorted((n for n in os.listdir(idx_dir) if n.lower().endswith(".md")),
                   key=prioridade)

    for nome in nomes:
        try:
            with io.open(os.path.join(idx_dir, nome), encoding="utf-8", errors="replace") as f:
                corpo = f.read()
        except Exception:
            continue

        # So as linhas de nota entram. Frontmatter, titulo, descricao e o bloco
        # "Formato de cada linha" sao instrucao para ESCREVER indice — inuteis aqui.
        # (afinidade, ordem no indice, linha completa, so titulo): a de outra stack entra
        # so com o titulo, e as que casam com o repositorio vem antes, porque o _caber
        # da o resumo as primeiras que cabem.
        entradas, acima, no_indice = [], 0, set()
        chaves_dobradas += [(nome[:-3], c) for c in chaves_repetidas(corpo)]
        for linha in corpo.splitlines():
            m = LINHA_NOTA.match(linha.strip())
            if not m:
                continue
            titulo = m.group(1).strip()
            indexadas.add(titulo)
            if titulo in no_indice and (nome[:-3], titulo) not in linhas_repetidas:
                linhas_repetidas.append((nome[:-3], titulo))
            no_indice.add(titulo)
            resto = re.sub(r"^-\s*", "", linha.strip())
            resumo = resumo_da_linha(resto)
            longa = teto_linha and len(resumo) > teto_linha
            if longa:
                acima += 1
            info = notas.get(titulo)
            if relevante(info, cliente, cwd, cliente_final, repositorio):
                if longa:
                    resto = resto[:len(resto) - len(resumo) + teto_linha].rstrip() \
                        + u" [...abra a nota]"
                so_titulo = u"- %s [[%s]]" % (rotulo(info), titulo)
                grau = afinidade(info, familias_repo)
                completa = so_titulo if grau == 2 else u"- %s %s" % (rotulo(info), resto)
                entradas.append((grau, len(entradas), completa, so_titulo))
            else:
                dono = (info["clientes"] or ["?"])[0] if info else "?"
                if info and info.get("clientes_finais"):
                    dono = "%s > %s" % (dono, "/".join(info["clientes_finais"]))
                if info and info["escopo"] == "projeto":
                    dono = "%s / outro projeto" % dono
                roster.append((dono, titulo))

        categoria = nome[:-3]
        if acima:
            longas.append((categoria, acima))
        entradas.sort()
        mantidas = [e[2] for e in entradas]
        titulos = [e[3] for e in entradas]
        if mantidas:
            categorias.append((categoria, mantidas, titulos))

    bloco_roster_inteiro = u""
    if roster:
        linhas = [
            u"\n\n===== OUTROS CLIENTES — VITRINE, NAO FONTE =====\n"
            u"So titulos, para voce saber que existem. NAO abra e NAO aplique nada\n"
            u"daqui sem o usuario pedir explicitamente. Projeto nao impacta projeto\n"
            u"sem pedido.\n"]
        por_cliente = {}
        for dono, titulo in roster:
            por_cliente.setdefault(dono, []).append(titulo)
        for dono in sorted(por_cliente):
            linhas.append(u"\n[%s]\n" % dono)
            for t in sorted(set(por_cliente[dono])):
                linhas.append(u"  - [[%s]]\n" % t)
        bloco_roster_inteiro = u"".join(linhas)

    # --- verificacao de integridade: falha silenciosa e o pior tipo ---
    orfas = sorted(t for t in notas if t not in indexadas)
    fantasmas = sorted(t for t in indexadas if t not in notas)

    # o defeito mais comum e o mesmo titulo com e sem acento: o arquivo nasce sem,
    # a linha de indice nasce com, e o wikilink nao resolve nos dois sentidos
    sem_acento = {}
    for t in orfas:
        sem_acento.setdefault(_sem_acento(t), []).append(t)
    pares, orfas_reais, fantasmas_reais = [], list(orfas), []
    for f in fantasmas:
        iguais = sem_acento.get(_sem_acento(f))
        if iguais:
            arquivo = iguais[0]
            pares.append((arquivo, f))
            if arquivo in orfas_reais:
                orfas_reais.remove(arquivo)
        else:
            fantasmas_reais.append(f)

    finais_errados = clientes_finais_desconhecidos(notas, cfg, mapa_cli)
    proibidos = [t for t in fantasmas_reais if any(c in t for c in PROIBIDOS)]
    vazios = arquivos_sem_extensao_vazios(vault)

    bloco_integridade = u""
    if (pares or orfas_reais or fantasmas_reais or finais_errados or vazios or longas
            or linhas_repetidas or chaves_dobradas):
        aviso = [u"\n\n===== INTEGRIDADE DO COFRE — CORRIJA ANTES DE ENCERRAR =====\n"]
        if pares:
            aviso.append(
                u"\nMESMO TITULO COM E SEM ACENTO — o arquivo nasceu sem acento e a "
                u"linha de indice com. O wikilink nao resolve nos dois sentidos, e a "
                u"nota fica invisivel. RENOMEIE O ARQUIVO para casar com o indice:\n")
            for arquivo, indice in pares:
                aviso.append(u"  '%s.md'  ->  '%s.md'\n" % (arquivo, indice))
        if orfas_reais:
            aviso.append(
                u"\nNOTAS ORFAS (existem no cofre mas nao estao em nenhum indice — "
                u"sao INVISIVEIS para a leitura automatica). Acrescente a linha no "
                u"indice da categoria de cada uma:\n")
            for t in orfas_reais:
                aviso.append(u"  - [[%s]]\n" % t)
        if fantasmas_reais:
            aviso.append(
                u"\nLINHAS DE INDICE apontando para nota inexistente (renomeada ou "
                u"apagada). Corrija ou remova a linha:\n")
            for t in fantasmas_reais:
                aviso.append(u"  - [[%s]]\n" % t)
        # O merge=union dos indices guarda os dois lados de uma linha editada em duas estacoes.
        if linhas_repetidas:
            aviso.append(
                u"\nNOTA REPETIDA NO MESMO INDICE (em geral a mesma linha editada em duas "
                u"estacoes). Confira na nota qual resumo vale e deixe uma linha so:\n")
            for indice, titulo in linhas_repetidas[:MAX_REPETIDAS]:
                aviso.append(u"  - %s: [[%s]]\n" % (indice, titulo))
            if len(linhas_repetidas) > MAX_REPETIDAS:
                aviso.append(u"  - e mais %d\n" % (len(linhas_repetidas) - MAX_REPETIDAS))
        if chaves_dobradas:
            aviso.append(
                u"\nCAMPO REPETIDO NO FRONTMATTER DO INDICE. Deixe um so; em data, o mais "
                u"recente:\n")
            for indice, chave in chaves_dobradas:
                aviso.append(u"  - %s: %s\n" % (indice, chave))
        if proibidos or vazios:
            aviso.append(
                u"\nTITULO COM CARACTERE PROIBIDO NO WINDOWS: com ':' o NTFS cria um "
                u"arquivo vazio e guarda o texto num fluxo escondido, que o Obsidian e o "
                u"git nao veem. Leia o texto abrindo o caminho com ':' (o Python abre), "
                u"grave numa nota com ':' trocado por virgula, corrija os links e mande "
                u"o arquivo vazio para a Lixeira:\n")
            for t in proibidos:
                aviso.append(u"  - [[%s]]\n" % t)
            for v in vazios:
                aviso.append(u"  - arquivo vazio sem extensao: %s\n" % v)
        if finais_errados:
            aviso.append(
                u"\nCLIENTE FINAL SEM PASTA na contratante (erro de digitacao some com a "
                u"nota das sessoes certas). Corrija o `cliente_final` ou crie a pasta:\n")
            for t, nome in finais_errados:
                aviso.append(u"  - [[%s]]: %s\n" % (t, nome))
        if longas:
            aviso.append(
                u"\nINDICES COM LINHA ACIMA DE %d chars (a leitura automatica corta o resumo; "
                u"encurte a linha): %s\n" % (teto_linha, u", ".join(
                    u"%s (%d)" % par for par in longas)))
        bloco_integridade = u"".join(aviso)

    # Integridade e aviso entram antes dos indices: o dividir corta o fim, e o que precisa de
    # acao do agente nao pode ser o que sobra. Os indices encolhem primeiro.
    def aviso_reduzidas(nomes):
        return (u"\n\n[Aviso: indices reduzidos pelo teto (resumo omitido, titulo mantido): %s]"
                % u", ".join(nomes))

    pior_aviso = aviso_reduzidas([c[0] + u" (titulos omitidos)" for c in categorias])
    livre = orcamento_indices(cfg) - usado - len(bloco_integridade) - len(pior_aviso)
    pedido = sum(len(u"\n\n--- %s ---\n" % n) + len(u"\n".join(l)) for n, l, _ in categorias)
    bloco_roster = vitrine(bloco_roster_inteiro, teto_roster, livre - pedido)
    indices, reduzidas = encaixar(categorias, livre - len(bloco_roster))
    partes.append(indices)
    partes.append(bloco_roster)
    if reduzidas:
        partes.append(aviso_reduzidas(reduzidas))
    partes.append(bloco_integridade)

    return u"".join(partes)


def dividir(texto, partes=PARTES, tamanho=TAMANHO_PARTE):
    """Pedacos de ate `tamanho` caracteres, quebrados em fim de linha. O que nao couber
    em `partes` pedacos sai com aviso no ultimo."""
    reserva = len(CABECALHO_PARTE % (partes, partes)) + 1
    livre = tamanho - reserva
    pedacos, atual = [], u""
    for linha in texto.splitlines(True):
        while len(linha) > livre:
            if atual:
                pedacos.append(atual)
                atual = u""
            pedacos.append(linha[:livre])
            linha = linha[livre:]
        if len(atual) + len(linha) > livre:
            pedacos.append(atual)
            atual = u""
        atual += linha
    if atual:
        pedacos.append(atual)
    if len(pedacos) > partes:
        aviso = u"\n[... %d caracteres cortados: o contexto passou de %d partes ...]" % (
            sum(len(p) for p in pedacos[partes:]), partes)
        ultimo = pedacos[partes - 1]
        pedacos = pedacos[:partes - 1] + [ultimo[:livre - len(aviso)] + aviso]
    return [CABECALHO_PARTE % (i + 1, len(pedacos)) + p for i, p in enumerate(pedacos)]


def _parte_pedida(argv):
    """Numero da parte em `--parte k`, ou None para o texto inteiro."""
    if "--parte" in argv:
        return int(argv[argv.index("--parte") + 1])
    return None


VALIDADE_SS = 60


def _arquivo_ss(data):
    sid = re.sub(r"[^A-Za-z0-9_-]", "", str(data.get("session_id") or ""))
    return os.path.join(STATE_DIR, "ss-%s.txt" % sid) if sid else None


def _texto_guardado(caminho):
    try:
        if caminho and time.time() - os.path.getmtime(caminho) < VALIDADE_SS:
            with io.open(caminho, encoding="utf-8") as f:
                return f.read()
    except (IOError, OSError):
        pass
    return None


def _contexto_da_sessao(data):
    """As partes rodam em processos paralelos; a primeira que calcula grava o texto e as
    outras o reaproveitam enquanto tiver menos de VALIDADE_SS segundos."""
    if desligada("segundo-cerebro"):
        return contexto(data)
    caminho = _arquivo_ss(data)
    texto = _texto_guardado(caminho)
    if texto:
        return texto
    puxar_cofre()
    # Quem esperou o pull de outra parte pode achar o texto dela ja pronto.
    texto = _texto_guardado(caminho) or contexto(data)
    if texto and caminho:
        try:
            if not os.path.isdir(STATE_DIR):
                os.makedirs(STATE_DIR)
            _grava_atomico(caminho, texto)
        except (IOError, OSError):
            return texto
        marcar_curadoria_vista(texto)
        _limpar_ss_velhos()
    return texto


IDADE_MAXIMA_SS = 86400


def _limpar_ss_velhos():
    """Sem isso o state so e podado no --aplicar; um ss-<sid>.txt por sessao se acumula."""
    try:
        nomes = os.listdir(STATE_DIR)
    except OSError:
        return
    limite = time.time() - IDADE_MAXIMA_SS
    for nome in nomes:
        if not (nome.startswith("ss-") and nome.endswith(".txt")):
            continue
        p = os.path.join(STATE_DIR, nome)
        try:
            if os.path.getmtime(p) < limite:
                os.remove(p)
        except OSError:
            pass


def main():
    try:
        data = read_stdin_json()
    except Exception:
        data = {}
    # O Cursor tambem roda os hooks do ~/.claude/settings.json, com a entrada dele. Quem
    # atende o Cursor e o cursor_session_start.py, instalado no ~/.cursor/hooks.json.
    if "cursor_version" in data:
        nothing()
    texto = _contexto_da_sessao(data)
    if texto is None:
        nothing()
    parte = _parte_pedida(sys.argv[1:])
    if parte is not None:
        pedacos = dividir(texto)
        if parte == 1 and u"caracteres cortados: o contexto passou de" in pedacos[-1]:
            from sc_common import registrar_erro
            registrar_erro("session_start.py", u"contexto de %d caracteres nao cabe em %d partes"
                           % (len(texto), PARTES))
        if parte > len(pedacos):
            nothing()
        texto = pedacos[parte - 1]
    emit({
        "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": texto,
        },
        "suppressOutput": True,
    })


if __name__ == "__main__":
    try:
        main()
    except Exception:
        from sc_common import registrar_erro
        registrar_erro('session_start.py')
        sys.exit(0)
