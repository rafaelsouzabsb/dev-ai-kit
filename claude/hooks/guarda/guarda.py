# -*- coding: utf-8 -*-
"""Hook PreToolUse de guarda do dev-ai-setup.

Pede confirmação ao usuário (permissionDecision "ask") antes de: migration de banco,
publicação de DACPAC, escrita em banco por cliente SQL, git push forçado ou que apaga branch,
git reset --hard, git que descarta alteração da árvore (clean, checkout --, restore), leitura
de .env e de segredo do .NET (user-secrets e certificado .pfx/.p12), leitura da pasta de
segredos do kit e de outros cofres (Get-Secret, op read) e uso de segredo marcado como de
produção. O resto passa em silêncio. Só biblioteca padrão e Python 3.9: o CI roda nas duas pontas.

Com --ferramenta codex|cursor|copilot, lê a entrada e responde no formato daquela ferramenta.
"""
import io
import json
import os
import re
import sys
import time
import traceback

BASE = os.path.dirname(os.path.abspath(__file__))
PECAS_PATH = os.path.join(os.path.dirname(os.path.dirname(BASE)), "dev-ai-setup-pecas.json")
LOG = os.path.join(BASE, "state", "erro.log")
# a mesma PASTA do segredo.py
SEGREDOS = os.path.join(os.path.expanduser("~"), ".dev-ai-setup", "segredos")

# fim de um comando simples dentro de uma linha encadeada
FIM = r"[^;&|\n]*"
# fim de palavra que nao continua em subcomando: db:migrate:status e update-sql so leem
FIM_PALAVRA = r"\b(?![:-])"

MIGRATION = [re.compile(p, re.I) for p in (
    r"\bdotnet(?:\s+|-)ef\b" + FIM + r"\bdatabase\s+(?:update|drop)\b",
    r"\b(?:Update|Drop)-Database\b",
    r"\befbundle\b",
    r"\bprisma\b" + FIM + r"\b(?:migrate\s+(?:deploy|dev|reset)|db\s+push)\b",
    r"\bmanage\.py\s+migrate\b",
    r"\bartisan\s+migrate\b",
    r"\b(?:rails|rake)\s+db:(?:migrate|rollback|reset|drop)" + FIM_PALAVRA,
    r"\balembic\s+(?:-\S+\s+)*(?:upgrade|downgrade)\b",
    r"\bflyway\b" + FIM + r"\b(?:migrate|clean|repair|undo)" + FIM_PALAVRA,
    r"\bliquibase\b" + FIM + r"\b(?:update|rollback|drop-all)" + FIM_PALAVRA,
    r"\b(?:knex|sequelize|typeorm)\b" + FIM + r"\b(?:migrate:(?:latest|up|down|rollback)|db:migrate|migration:(?:run|revert))\b",
)]

DACPAC = [re.compile(p, re.I) for p in (
    r"\bsqlpackage(?:\.exe)?\b" + FIM + r"[/-](?:a|action)[:=]\s*publish\b",
    # sem o .sqlproj na linha (cd Db && dotnet build -t:Publish) nao da para saber o tipo do
    # projeto; perguntar a mais custa um clique
    r"\b(?:msbuild|dotnet)\b" + FIM + r"\s[/-](?:t|target)[:=]\s*(?:[\w.]+;)*publish\b",
    r"\bdotnet\s+publish\b" + FIM + r"\.sqlproj\b",
    r"\bPublish-DbaDacPackage\b",
    r"\bDacServices\b",
)]

# Cliente SQL com escrita: script (-i/-f/-InputFile, redirecionamento ou pipe, que o hook nao
# le) ou verbo de escrita no texto. As opcoes do sqlcmd distinguem maiuscula (-I e identificador
# entre aspas, -i e script), por isso so -InputFile e os verbos ignoram maiuscula. O verbo e
# procurado ate o fim do comando simples, com ; & | dentro de aspas valendo como texto (o
# SQL de -Q "select 1; drop table t" faz parte do comando). Aceita pergunta a mais: verbo
# dentro de um SELECT, `mysql -f` (e --force) e texto de outro comando que cite o cliente
# (git commit -m "psql: update docs").
CLIENTE_SQL = r"\b(?i:sqlcmd|psql|mysql|sqlite3|Invoke-Sqlcmd)(?:\.exe)?(?![\w-])"
SQL_SCRIPT = re.compile(r"\s(?:-[if](?![A-Za-z]*(?:\s|$))|-[if]\b|--file|(?i:-inputfile))")
SQL_REDIRECT = re.compile(r"\s<(?!<)")
SQL_VERBO = re.compile(r"(?i:\b(?:insert|update|delete|merge|drop|alter|truncate|create)\b)")
SQL_PIPE = re.compile(r"\|\s*" + CLIENTE_SQL)
SQL_CLIENTE = re.compile(CLIENTE_SQL)


def fim_do_comando(texto):
    """Indice do primeiro ; & | ou quebra de linha fora de aspas."""
    aspa = None
    for i, c in enumerate(texto):
        if aspa:
            if c == aspa:
                aspa = None
        elif c in "\"'":
            aspa = c
        elif c in ";&|\n":
            return i
    return len(texto)


def escrita_em_banco(cmd):
    if SQL_PIPE.search(cmd):
        return True
    for m in SQL_CLIENTE.finditer(cmd):
        resto = cmd[m.end():]
        resto = resto[:fim_do_comando(resto)]
        if SQL_SCRIPT.search(resto) or SQL_REDIRECT.search(resto) or SQL_VERBO.search(resto):
            return True
    return False


# git, com as opções globais (-C pasta, -c chave=valor, --no-pager...) antes do subcomando
GIT = r"\bgit(?:\.exe)?(?:\s+(?:-[Cc]\s+(?:\"[^\"]*\"|'[^']*'|\S+)|--?[\w-]+(?:=\S+)?))*\s+"
PUSH = re.compile(GIT + r"push\b(" + FIM + ")", re.I)
FORCA = re.compile(r"(?:^|\s)(?:--force(?:-with-lease|-if-includes)?\b|-[A-Za-z]*f[A-Za-z]*\b|\+\S)")
APAGA_REMOTO = re.compile(r"(?:^|\s)(?:--delete\b|-[A-Za-z]*d[A-Za-z]*\b|:\S)")
RESET_HARD = re.compile(GIT + r"reset\b" + FIM + r"\s--hard\b", re.I)
# as opcoes do git distinguem maiuscula (restore -S e --staged, -s e a origem), por isso os
# testes de opcao vao sem re.I
CLEAN = re.compile(GIT + r"clean\b(" + FIM + ")", re.I)
CLEAN_SECO = re.compile(r"(?:^|\s)(?:--dry-run\b|-[A-Za-z]*n[A-Za-z]*\b)")
CHECKOUT = re.compile(GIT + r"checkout\b(" + FIM + ")", re.I)
CHECKOUT_DESCARTA = re.compile(r"(?:^|\s)(?:--|\.|--force|-f)(?=\s|$)")
RESTORE = re.compile(GIT + r"restore\b(" + FIM + ")", re.I)
RESTORE_ARVORE = re.compile(r"(?:^|\s)(?:--worktree\b|-[A-Za-z]*W)")
RESTORE_INDICE = re.compile(r"(?:^|\s)(?:--staged\b|-[A-Za-z]*S)")

# Segredo do .NET: o user-secrets (list mostra, set/remove/clear mexem) e o certificado com
# chave privada. O appsettings fica de fora: o agente le o tempo todo, e perguntar a cada
# leitura vira clique automatico.
USER_SECRETS = re.compile(r"\buser-secrets\b" + FIM + r"\b(?:list|set|remove|clear)\b", re.I)
SEGREDO = re.compile(r"[\w*-]\.(?:pfx|p12)(?![\w.-])"
                     r"|\busersecrets[\\/]+[^\\/\s\"']+[\\/]+secrets\.json\b", re.I)
SEGREDO_DOTNET = "segredo do .NET (user-secrets ou certificado)"

# A pasta do segredo.py. So ha segredos em ~/.dev-ai-setup, entao basta citar essa pasta: pega
# tambem o cd seguido de leitura relativa, o curinga e o Import-Clixml sobre ela.
PASTA_SEGREDOS = re.compile(r"(?<![\w.-])\.dev-ai-setup(?![\w.-])", re.I)
LEITURA_PASTA = "leitura da pasta de segredos"
OUTRO_COFRE = re.compile(r"(?<![\w-])(?:Get-Secret(?![\w-])"
                         r"|op(?:\.exe)?\s+(?:--?[\w-]+(?:=\S+|\s+[^\s-]\S*)?\s+)*read(?![\w-]))", re.I)
# O nome sai com tudo o que vier antes de espaco ou aspa: "$nome" nao vira um nome valido, e ai
# nao da para saber qual segredo e.
USO_SEGREDO = re.compile(r"""\bsegredo\.py["']?\s+["']?(usar|apagar)\b["']?[ \t]*["']?([^\s"']*)""",
                         re.I)
# O script citado longe do verbo: caminho numa variavel ($s usar NOME) ou lista de argumentos
# num python -c. Aqui o verbo pode ser so uma palavra do texto, entao quem decide e o nome e, quando
# ele nao e fixo, o "--" que o `usar` exige depois dele.
CITA_SEGREDO = re.compile(r"\bsegredo\.py\b", re.I)
USO_INDIRETO = re.compile(r"""\b(usar|apagar)\b["']*[\s,;]+["'(]*([^\s"',;(){}\[\]&|]+|\{\w+|\$[({]\w+)"""
                          r"""["')}]*(?:[\s,;]+["']*(--)(?=["'\s,;]))?""", re.I)
ASPA_ESCAPADA = re.compile(r"[\\`]+(?=[\"'])")
CONTINUACAO = re.compile(r"[\\`]\r?\n")
NOME_SEGREDO = re.compile(r"[A-Z][A-Z0-9_]{0,63}", re.I)

# .env e .env.<algo>, como palavra solta (src/.env, ".env", '.env.local'); foo.env,
# process.env e .envrc ficam de fora
ENV_TOKEN = re.compile(r"(?<![\w.-])\.env((?:\.[\w-]+)*)(?![\w-])", re.I)
ENV_NOME = re.compile(r"^\.env((?:\.[\w-]+)*)$", re.I)
MODELOS = {"example", "sample", "template", "dist", "defaults", "schema"}


def desligada():
    try:
        with io.open(PECAS_PATH, encoding="utf-8") as f:
            return "guarda" in (json.load(f).get("desligadas") or [])
    except Exception:
        return False


def env_real(sufixo):
    """.env.example e parentes são modelo sem segredo; .env e .env.local não."""
    partes = [p for p in sufixo.lower().split(".") if p]
    return not (partes and partes[-1] in MODELOS)


def env_no_texto(texto):
    return any(env_real(m.group(1)) for m in ENV_TOKEN.finditer(texto or ""))


def env_no_caminho(caminho):
    m = ENV_NOME.match(os.path.basename((caminho or "").replace("\\", "/").rstrip("/")))
    return bool(m) and env_real(m.group(1))


def descarta_arvore(cmd):
    if any(not CLEAN_SECO.search(m.group(1)) for m in CLEAN.finditer(cmd)):
        return True
    if any(CHECKOUT_DESCARTA.search(m.group(1)) for m in CHECKOUT.finditer(cmd)):
        return True
    for m in RESTORE.finditer(cmd):
        args = m.group(1)
        if RESTORE_ARVORE.search(args) or not RESTORE_INDICE.search(args):
            return True
    return False


def segredo_no_texto(texto):
    return bool(SEGREDO.search(texto or ""))


def de_producao(nome):
    """None quando o segredo nao existe: o segredo.py falha sozinho."""
    caminho = os.path.join(SEGREDOS, nome + ".json")
    if not os.path.isfile(caminho):
        return None
    try:
        with io.open(caminho, encoding="utf-8") as f:
            return json.load(f)["producao"] is not False
    except Exception:
        return True


def motivo_segredo(cmd):
    cmd = CONTINUACAO.sub(" ", cmd)
    if PASTA_SEGREDOS.search(cmd):
        return LEITURA_PASTA
    if OUTRO_COFRE.search(cmd):
        return "leitura de cofre de segredos (Get-Secret ou op read)"
    for acao, nome in USO_SEGREDO.findall(cmd):
        if acao.lower() == "apagar":
            return "apagar segredo guardado"
        if not NOME_SEGREDO.fullmatch(nome):
            return "uso de segredo sem dizer qual"
        if de_producao(nome):
            return "uso de segredo de producao"
    if CITA_SEGREDO.search(cmd):
        for acao, nome, separador in USO_INDIRETO.findall(ASPA_ESCAPADA.sub("", cmd)):
            # O segredo.py so aceita maiusculas: "usar token" e texto, ou variavel se vier o "--".
            fixo = NOME_SEGREDO.fullmatch(nome) and nome == nome.upper()
            producao = de_producao(nome) if fixo else None
            if acao.lower() == "apagar":
                if producao is not None or nome.startswith("$"):
                    return "apagar segredo guardado"
            elif separador and not fixo:
                return "uso de segredo sem dizer qual"
            elif producao:
                return "uso de segredo de producao"
    return None


def motivo_caminho(caminho):
    if env_no_caminho(caminho):
        return "leitura de .env"
    if segredo_no_texto(caminho):
        return SEGREDO_DOTNET
    return LEITURA_PASTA if PASTA_SEGREDOS.search(caminho or "") else None


def motivo_comando(cmd):
    if any(p.search(cmd) for p in MIGRATION):
        return "migration de banco"
    if any(p.search(cmd) for p in DACPAC):
        return "publicacao de DACPAC"
    for m in PUSH.finditer(cmd):
        if FORCA.search(m.group(1)):
            return "git push forcado"
        if APAGA_REMOTO.search(m.group(1)):
            return "git push que apaga branch ou tag no remoto"
    if RESET_HARD.search(cmd):
        return "git reset --hard"
    if descarta_arvore(cmd):
        return "git que descarta alteracao da arvore (clean, checkout --, restore)"
    if env_no_texto(cmd):
        return "leitura de .env"
    if USER_SECRETS.search(cmd) or segredo_no_texto(cmd):
        return SEGREDO_DOTNET
    if escrita_em_banco(cmd):
        return "escrita em banco"
    return motivo_segredo(cmd)


def motivo(entrada):
    ferramenta = entrada.get("tool_name") or ""
    dados = entrada.get("tool_input") or {}
    if ferramenta in ("Bash", "PowerShell"):
        return motivo_comando(dados.get("command") or "")
    if ferramenta == "Read":
        return motivo_caminho(dados.get("file_path"))
    if ferramenta == "Grep":
        if env_no_caminho(dados.get("path")) or env_no_texto(dados.get("glob")):
            return "leitura de .env"
        if segredo_no_texto(dados.get("path")) or segredo_no_texto(dados.get("glob")):
            return SEGREDO_DOTNET
        if any(PASTA_SEGREDOS.search(dados.get(c) or "") for c in ("path", "glob")):
            return LEITURA_PASTA
    return None


# Campos que trazem o comando ou o caminho nas ferramentas que nao sao o Claude. A entrada de
# cada uma muda de nome (tool_input, toolArgs) e de ferramenta (Bash, shell, view): procurar
# pelo nome do campo aguenta ferramenta nova sem mexer aqui.
CAMPOS_COMANDO = ("command", "cmd", "script")
CAMPOS_CAMINHO = ("file_path", "filePath", "path", "filename")
# O Codex so nega: o "ask" dele e lido e ignorado, e o comando roda (doc dos hooks, 2026-12).
# A marca no comando libera a segunda tentativa, depois do sim do usuario.
MARCA_CONFIRMADO = "GUARDA_CONFIRMADO=1"


def _argumentos(dados):
    if isinstance(dados, str):
        try:
            dados = json.loads(dados)
        except ValueError:
            return {"command": dados}
    return dados if isinstance(dados, dict) else {}


def motivo_generico(args):
    for campo in CAMPOS_COMANDO:
        valor = args.get(campo)
        if isinstance(valor, str) and valor:
            return motivo_comando(valor)
    for campo in CAMPOS_CAMINHO:
        valor = args.get(campo)
        if isinstance(valor, str) and valor:
            m = motivo_caminho(valor)
            if m:
                return m
    return None


def _pergunta(m, quem):
    return "Guarda do dev-ai-setup: %s. Confirme se o %s pode seguir." % (m, quem)


def decidir_codex(entrada):
    args = _argumentos(entrada.get("tool_input"))
    # apply_patch traz o texto do patch em "command": .env citado no codigo nao e leitura
    if entrada.get("tool_name") in ("apply_patch", "Edit", "Write"):
        return None
    if MARCA_CONFIRMADO in (args.get("command") or ""):
        return None
    m = motivo_generico(args)
    if not m:
        return None
    return {"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": (
            "Guarda do dev-ai-setup: %s. Pare e peca ao usuario, em texto, confirmacao para "
            "este comando. So com o sim dele, repita o comando com o prefixo %s (bash: "
            "'%s <comando>'; PowerShell: '$env:%s; <comando>'). Sem o sim, nao repita."
            % (m, MARCA_CONFIRMADO, MARCA_CONFIRMADO, MARCA_CONFIRMADO))}}


def decidir_cursor(entrada):
    """beforeShellExecution (command) aceita ask; beforeReadFile (file_path) so allow/deny."""
    if "command" in entrada:
        m = motivo_comando(entrada.get("command") or "")
        if not m:
            return {"permission": "allow"}
        return {"permission": "ask", "user_message": _pergunta(m, "Cursor"),
                "agent_message": "A guarda pediu confirmacao ao usuario: %s." % m}
    m = motivo_generico({"file_path": entrada.get("file_path")})
    if not m:
        return {"permission": "allow"}
    if m == LEITURA_PASTA:
        orientacao = "Para usar um segredo, rode segredo.py usar NOME -- comando."
    else:
        orientacao = ("Se precisar mesmo do arquivo, leia pelo terminal (cat ou Get-Content): o "
                      "comando pede confirmacao ao usuario antes de rodar.")
    return {"permission": "deny",
            "user_message": "Guarda do dev-ai-setup: %s pela ferramenta de leitura." % m,
            "agent_message": "Guarda do dev-ai-setup: %s. A leitura direta foi negada. %s"
                             % (m, orientacao)}


def decidir_copilot(entrada):
    args = _argumentos(entrada.get("toolArgs", entrada.get("tool_input")))
    m = motivo_generico(args)
    if not m:
        return None
    return {"permissionDecision": "ask", "permissionDecisionReason": _pergunta(m, "Copilot")}


def decidir(entrada, ferramenta="claude"):
    """Saída do hook para a entrada, ou None quando a chamada passa sem pergunta."""
    if ferramenta == "codex":
        return decidir_codex(entrada)
    if ferramenta == "cursor":
        return decidir_cursor(entrada)
    if ferramenta == "copilot":
        return decidir_copilot(entrada)
    m = motivo(entrada)
    if not m:
        return None
    return {"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "ask",
        "permissionDecisionReason": "Guarda do dev-ai-setup: %s. Confirme se o Claude pode "
                                    "seguir." % m}}


def registrar_erro():
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with io.open(LOG, "a", encoding="utf-8") as f:
            f.write("=== %s\n%s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), traceback.format_exc()))
    except Exception:
        pass


def main():
    if desligada():
        return
    # o pipe do PowerShell 5.1 manda BOM, que o json.loads recusa
    bruto = sys.stdin.buffer.read().decode("utf-8-sig", "replace")
    ferramenta = "claude"
    if "--ferramenta" in sys.argv[1:-1]:
        ferramenta = sys.argv[sys.argv.index("--ferramenta") + 1]
    saida = decidir(json.loads(bruto) if bruto.strip() else {}, ferramenta)
    if saida:
        sys.stdout.write(json.dumps(saida, ensure_ascii=True))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        # hook que quebra nao pode travar a sessao; o erro fica no log para o --status
        registrar_erro()
    sys.exit(0)
