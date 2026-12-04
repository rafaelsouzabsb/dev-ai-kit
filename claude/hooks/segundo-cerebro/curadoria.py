# -*- coding: utf-8 -*-
"""Curadoria do cofre: so relatorio, nao edita nenhuma nota.

  python curadoria.py               (cofre do config.json)
  python curadoria.py --cofre D:/outro/cofre

Confere, sem modelo e sem rede:
  - versao defasada: o `versao` da nota contra o TargetFramework dos .csproj e o
    @angular/core do package.json do repositorio do projeto;
  - `versao`/`arquitetura` vazio ou com o texto do modelo em PADROES e STACK;
  - [[link]] sem nota de destino;
  - nota sem linha em nenhum indice;
  - pasta na raiz do cofre que nao e uma das categorias (acento trocado, por exemplo).

Imprime o relatorio e o grava em state/curadoria-AAAA-MM-DD.md.
"""
import argparse
import io
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sc_common import STATE_DIR, load_config  # noqa: E402

PASTA_INDICES = u"00 - ÍNDICES"
PASTAS_FORA = {PASTA_INDICES, u"_SISTEMA", u".obsidian", u".git", u".trash"}
# Copia das CATEGORIAS do instalador: este script roda sem ele.
CATEGORIAS = {PASTA_INDICES, u"01 - PADRÕES", u"02 - DECISÕES", u"03 - PREFERÊNCIAS",
              u"04 - PROJETOS", u"05 - STACK", u"06 - APRENDIZADOS"}
PASTAS_COM_VERSAO = (u"01 - PADRÕES", u"05 - STACK")
# Notas que o SessionStart ranqueia pela stack do repositorio e que nascem `cliente`
PASTAS_TECNICAS = (u"01 - PADRÕES", u"05 - STACK", u"06 - APRENDIZADOS")
# ferramental da maquina nasce global sem aprovacao (PROTOCOLO, escopo)
STACK_UNIVERSAL = {"qualquer", "n/a", "git", "windows", "claude-code", "superpowers", "codex",
                   "copilot", "cursor", "obsidian", "mcp"}
PROMOCAO = re.compile(r"promo[vç]", re.I)
PASTA_PROJETOS = u"04 - PROJETOS"
PASTAS_IGNORADAS_REPO = {"node_modules", ".git", "bin", "obj", "dist", "wwwroot", "lib",
                         "packages", ".angular", ".vs", "TestResults"}
PROFUNDIDADE_REPO = 6
PROFUNDIDADE_BUSCA = 5

CODIGO = re.compile(r"```.*?```|`[^`\n]*`", re.S)
LINK = re.compile(r"\[\[([^\]|#\n]+)")
# "medido com", "qualquer": a versao registra onde o mecanismo foi provado, nao exige
# que o projeto continue nela
VERSAO_HISTORICA = re.compile(r"qualquer|^\s*\"?medido", re.I)


def ler(caminho):
    with io.open(caminho, encoding="utf-8", errors="replace") as f:
        return f.read()


def frontmatter(texto):
    if not texto.startswith("---"):
        return {}
    fim = texto.find("\n---", 3)
    if fim < 0:
        return {}
    campos = {}
    for linha in texto[3:fim].splitlines():
        m = re.match(r"^([A-Za-z_]+):\s*(.*)$", linha)
        if m:
            campos[m.group(1)] = m.group(2).strip()
    return campos


def lista(valor):
    valor = (valor or "").split("#")[0].strip()
    if valor.startswith("[") and valor.endswith("]"):
        return [v.strip().strip("\"'") for v in valor[1:-1].split(",") if v.strip()]
    return [valor.strip("\"'")] if valor else []


def mapa(valor):
    """`{projeto: pasta, ...}` numa linha. Separa no primeiro ': ' porque a pasta tem 'D:\\'."""
    valor = (valor or "").strip()
    if not (valor.startswith("{") and valor.endswith("}")):
        return {}
    pares = {}
    for item in valor[1:-1].split(","):
        chave, sep, pasta = item.partition(": ")
        if sep and chave.strip() and pasta.strip():
            pares[chave.strip().strip("\"'").lower()] = pasta.strip().strip("\"'")
    return pares


def notas_do_cofre(cofre):
    for raiz, dirs, arqs in os.walk(cofre):
        rel = os.path.relpath(raiz, cofre)
        topo = rel.split(os.sep)[0]
        if rel != "." and (topo in PASTAS_FORA or topo.startswith(".")):
            dirs[:] = []
            continue
        for a in arqs:
            if a.endswith(".md") and rel != ".":
                yield os.path.join(raiz, a)


def nomes_existentes(cofre):
    nomes = set()
    for raiz, dirs, arqs in os.walk(cofre):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for a in arqs:
            nomes.add(os.path.splitext(a)[0].lower())
            nomes.add(a.lower())
    return nomes


# ---------- versoes reais do repositorio ----------

def versoes_do_repo(pasta):
    """{'dotnet': {9, 3.1}, 'angular': {15}} lidos do disco."""
    achado = {"dotnet": set(), "angular": set()}
    base = pasta.rstrip("\\/").count(os.sep)
    for raiz, dirs, arqs in os.walk(pasta):
        if raiz.count(os.sep) - base >= PROFUNDIDADE_REPO:
            dirs[:] = []
        dirs[:] = [d for d in dirs if d not in PASTAS_IGNORADAS_REPO and not d.startswith(".")]
        for a in arqs:
            caminho = os.path.join(raiz, a)
            if a.endswith(".csproj"):
                for alvo in re.findall(r"<TargetFrameworks?>([^<]+)<", ler(caminho)):
                    for tf in alvo.split(";"):
                        v = versao_de_tfm(tf.strip())
                        if v is not None:
                            achado["dotnet"].add(v)
            elif a == "package.json":
                try:
                    pacote = json.loads(ler(caminho))
                except ValueError:
                    continue
                dep = dict(pacote.get("devDependencies") or {}, **(pacote.get("dependencies") or {}))
                m = re.search(r"(\d+)", str(dep.get("@angular/core", "")))
                if m:
                    achado["angular"].add(int(m.group(1)))
    return achado


def versao_de_tfm(tf):
    m = re.match(r"^netcoreapp(\d+)\.(\d+)$", tf)
    if m:
        return float("%s.%s" % m.groups())
    m = re.match(r"^net(\d+)\.\d+", tf)
    if m and int(m.group(1)) >= 5:
        return int(m.group(1))
    return None


# ---------- o que a nota afirma ----------

def afirmacoes(versao, stack):
    """Lista de (tecnologia, 'exata'|'minima', {versoes}) tirada do texto livre."""
    texto = versao or ""
    saida = []
    dotnet = set()
    for m in re.finditer(r"netcoreapp(\d+)\.(\d+)", texto):
        dotnet.add(float("%s.%s" % m.groups()))
    for m in re.finditer(r"\bnet(\d+)\.0", texto):
        dotnet.add(int(m.group(1)))
    minima_dotnet = None
    for m in re.finditer(r"(?:ASP\.NET Core|\.NET Core|\.NET)\s+(\d+(?:\.\d+)?(?:/\d+)*)(\+?)", texto):
        nums = [float(n) if "." in n else int(n) for n in m.group(1).split("/")]
        nums = [3.1 if n == 3 else n for n in nums] if "Core 3" in m.group(0) else nums
        if m.group(2):
            minima_dotnet = min(nums)
        else:
            dotnet.update(nums)
    m = re.search(r">=\s*(\d+)(?:\.\d+)?", texto)
    if m and "dotnet" in stack and not dotnet:
        minima_dotnet = int(m.group(1))
    if dotnet:
        saida.append(("dotnet", "exata", dotnet))
    if minima_dotnet is not None:
        saida.append(("dotnet", "minima", {minima_dotnet}))
    angular = {int(n) for n in re.findall(r"Angular\s+(\d+)", texto)}
    if angular:
        saida.append(("angular", "exata", angular))
    return saida


def defasagem(afirmado, real):
    """Frase do conflito, ou None. Sem versao real lida, nao ha como afirmar defasagem."""
    problemas = []
    for tec, modo, versoes in afirmado:
        achadas = real.get(tec) or set()
        if not achadas:
            continue
        if modo == "exata" and not (versoes & achadas):
            problemas.append("%s: nota diz %s, repo tem %s" % (tec, _fmt(versoes), _fmt(achadas)))
        elif modo == "minima" and max(achadas) < min(versoes):
            problemas.append("%s: nota exige >=%s, repo tem %s" % (tec, _fmt(versoes), _fmt(achadas)))
    return "; ".join(problemas) or None


def _fmt(vs):
    return "/".join(str(v) for v in sorted(vs))


# ---------- projeto -> pasta ----------

class Localizador(object):
    def __init__(self, cofre, clientes):
        self.clientes = clientes or {}
        self.por_nome = {}
        self.cache = {}
        pasta = os.path.join(cofre, PASTA_PROJETOS)
        if os.path.isdir(pasta):
            for a in os.listdir(pasta):
                if a.endswith(".md"):
                    fm = frontmatter(ler(os.path.join(pasta, a)))
                    caminho = fm.get("caminho", "").strip("\"'")
                    if caminho:
                        self.por_nome[os.path.splitext(a)[0].lower()] = caminho
                    self.por_nome.update(mapa(fm.get("repos")))

    def pasta(self, projeto, clientes_da_nota):
        chave = (projeto.lower(), tuple(clientes_da_nota))
        if chave not in self.cache:
            self.cache[chave] = self._achar(projeto, clientes_da_nota)
        return self.cache[chave]

    def _achar(self, projeto, clientes_da_nota):
        caminho = self.por_nome.get(projeto.lower())
        if caminho and os.path.isdir(caminho):
            return caminho
        raizes = [r for c in clientes_da_nota for r in self.clientes.get(c, [])]
        for raiz in raizes:
            achado = _buscar_pasta(raiz, projeto.lower())
            if achado:
                return achado
        return None


def _buscar_pasta(raiz, nome):
    if not os.path.isdir(raiz):
        return None
    base = raiz.rstrip("\\/").count(os.sep)
    for atual, dirs, _ in os.walk(raiz):
        dirs[:] = [d for d in dirs if d not in PASTAS_IGNORADAS_REPO and not d.startswith(".")]
        for d in dirs:
            if d.lower() == nome:
                return os.path.join(atual, d)
        if atual.count(os.sep) - base >= PROFUNDIDADE_BUSCA:
            dirs[:] = []
    return None


# ---------- verificacoes ----------

def curar(cofre, clientes=None):
    indices = u"".join(ler(os.path.join(cofre, PASTA_INDICES, a))
                       for a in sorted(os.listdir(os.path.join(cofre, PASTA_INDICES)))
                       if a.endswith(".md")) if os.path.isdir(os.path.join(cofre, PASTA_INDICES)) else u""
    existentes = nomes_existentes(cofre)
    local = Localizador(cofre, clientes)
    achados = {"defasadas": [], "campos": [], "links": [], "fora_indice": [], "pastas_fora": [],
               "sem_repo": set(), "total": 0, "sem_stack": [], "global_sem_promocao": [],
               "duplicadas": []}
    vistos = {}
    repos = {}
    achados["pastas_fora"] = sorted(
        d for d in os.listdir(cofre)
        if os.path.isdir(os.path.join(cofre, d)) and d not in CATEGORIAS
        and d not in PASTAS_FORA and not d.startswith("."))
    for caminho in sorted(notas_do_cofre(cofre)):
        achados["total"] += 1
        nome = os.path.splitext(os.path.basename(caminho))[0]
        pasta_topo = os.path.relpath(caminho, cofre).split(os.sep)[0]
        texto = ler(caminho)
        fm = frontmatter(texto)

        vistos.setdefault(nome.lower(), []).append(pasta_topo)
        if pasta_topo in PASTAS_TECNICAS:
            stack = [t.lower() for t in lista(fm.get("stack"))]
            if not stack:
                achados["sem_stack"].append(nome)
            tecnica = stack and not set(stack) <= STACK_UNIVERSAL
            historico = texto.split(u"## Hist", 1)[1] if u"## Hist" in texto else u""
            if tecnica and fm.get("escopo", "").strip() == "global" and \
                    not PROMOCAO.search(historico):
                achados["global_sem_promocao"].append((nome, u", ".join(stack)))

        if u"[[%s" % nome not in indices:
            achados["fora_indice"].append(nome)

        for alvo in sorted(set(LINK.findall(CODIGO.sub("", texto)))):
            alvo = alvo.strip()
            if alvo and alvo.lower() not in existentes:
                achados["links"].append((nome, alvo))

        if pasta_topo in PASTAS_COM_VERSAO:
            for campo in ("versao", "arquitetura"):
                valor = fm.get(campo)
                if valor is None or valor.strip("\"' ") == "" or valor.lstrip("\"").startswith("<") \
                        or "OBRIGAT" in valor:
                    achados["campos"].append((nome, campo, valor))

        versao = fm.get("versao", "")
        if not versao or VERSAO_HISTORICA.search(versao):
            continue
        afirmado = afirmacoes(versao, lista(fm.get("stack")))
        if not afirmado:
            continue
        if pasta_topo == PASTA_PROJETOS and fm.get("caminho"):
            pastas = [(nome, fm["caminho"].strip("\"'"))]
        else:
            projetos = [p for p in lista(fm.get("projetos")) if p.lower() not in ("todos", "nome-do-repo")]
            pastas = [(p, local.pasta(p, lista(fm.get("cliente")))) for p in projetos]
        for projeto, pasta in pastas:
            if not pasta or not os.path.isdir(pasta):
                achados["sem_repo"].add(projeto)
                continue
            if pasta not in repos:
                repos[pasta] = versoes_do_repo(pasta)
            problema = defasagem(afirmado, repos[pasta])
            if problema:
                achados["defasadas"].append((nome, projeto, versao.strip("\""), problema))
    achados["duplicadas"] = sorted((n, u", ".join(sorted(p))) for n, p in vistos.items()
                                   if len(p) > 1)
    return achados


def relatorio(achados, quando=None):
    quando = quando or time.strftime("%Y-%m-%d")
    linhas = [u"# Curadoria do cofre (%s)" % quando, u"",
              u"%d notas lidas. Nada foi alterado: o que fazer com cada item fica com você." % achados["total"],
              u""]

    def secao(titulo, itens, fmt, explica):
        linhas.append(u"## %s (%d)" % (titulo, len(itens)))
        if not itens:
            linhas.extend([u"Nada.", u""])
            return
        linhas.append(explica)
        linhas.extend(fmt(i) for i in itens)
        linhas.append(u"")

    secao(u"Versão defasada", achados["defasadas"],
          lambda i: u"- **%s** (%s): `%s` → %s" % i,
          u"A nota continua sendo injetada, mas o projeto mudou de versão. Revalidar ou "
          u"ajustar `versao`.")
    secao(u"Campo obrigatório vazio ou de modelo", achados["campos"],
          lambda i: u"- **%s**: `%s` = %s" % (i[0], i[1], i[2] if i[2] is not None else u"(ausente)"),
          u"Em PADRÕES e STACK, `versao` e `arquitetura` decidem se a nota vale no projeto.")
    secao(u"Link sem nota de destino", achados["links"],
          lambda i: u"- **%s** → `[[%s]]`" % i,
          u"Pode ser nota a escrever; se não for, o link está errado.")
    secao(u"Nota fora dos índices", achados["fora_indice"],
          lambda i: u"- %s" % i,
          u"Sem linha no índice, a nota nunca é injetada.")
    secao(u"Pasta fora das categorias", achados["pastas_fora"],
          lambda i: u"- `%s`" % i,
          u"Nota nessa pasta não é indexada nem injetada. Costuma ser variação de acento de "
          u"uma categoria (`01 - PADROES` ao lado de `01 - PADRÕES`).")
    secao(u"Mesmo título em duas pastas", achados.get("duplicadas", []),
          lambda i: u"- **%s**: %s" % i,
          u"O hook indexa pelo título: só uma das duas chega ao contexto. Funda ou renomeie.")
    secao(u"Nota técnica global sem promoção registrada", achados.get("global_sem_promocao", []),
          lambda i: u"- **%s** (stack: %s)" % i,
          u"Padrão técnico nasce `cliente` e só vira `global` com aprovação registrada no "
          u"`## Histórico`. Confirme a promoção ou volte o escopo para o cliente.")
    secao(u"Nota técnica sem stack", achados.get("sem_stack", []),
          lambda i: u"- %s" % i,
          u"Sem `stack:`, o início da sessão não consegue pôr a nota à frente no repositório "
          u"da mesma stack nem recuá-la nos outros. Use `qualquer` quando valer em todos.")
    if achados["sem_repo"]:
        linhas.append(u"_Projetos sem pasta localizada (versão não conferida): %s._"
                      % u", ".join(sorted(achados["sem_repo"])))
        linhas.append(u"")
    return u"\n".join(linhas)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cofre")
    ap.add_argument("--sem-gravar", action="store_true")
    args = ap.parse_args(argv)
    config = {}
    try:
        config = load_config()
    except (IOError, OSError, ValueError):
        pass
    cofre = args.cofre or config.get("vault")
    if not cofre or not os.path.isdir(cofre):
        sys.stderr.write("cofre nao encontrado: %s\n" % cofre)
        return 2
    texto = relatorio(curar(cofre, config.get("clientes")))
    if not args.sem_gravar:
        if not os.path.isdir(STATE_DIR):
            os.makedirs(STATE_DIR)
        destino = os.path.join(STATE_DIR, "curadoria-%s.md" % time.strftime("%Y-%m-%d"))
        with io.open(destino, "w", encoding="utf-8") as f:
            f.write(texto + u"\n")
        texto += u"\n_Gravado em %s_\n" % destino.replace("\\", "/")
    out = getattr(sys.stdout, "buffer", None)
    if out is not None:
        out.write(texto.encode("utf-8"))
        out.flush()
    else:
        sys.stdout.write(texto)
    return 0


if __name__ == "__main__":
    sys.exit(main())
