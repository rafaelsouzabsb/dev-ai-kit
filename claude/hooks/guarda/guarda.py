# -*- coding: utf-8 -*-
"""Hook PreToolUse de guarda do dev-ai-setup.

Pede confirmação ao usuário (permissionDecision "ask") antes de: migration de banco,
publicação de DACPAC, escrita em banco por cliente SQL, git push forçado ou que apaga branch,
git reset --hard, git que descarta alteração da árvore (clean, checkout --, restore), leitura
de .env e de segredo do .NET (user-secrets e certificado .pfx/.p12). O resto passa em
silêncio. Só biblioteca padrão e Python 3.9: o CI roda nas duas pontas.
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
    return None


def motivo(entrada):
    ferramenta = entrada.get("tool_name") or ""
    dados = entrada.get("tool_input") or {}
    if ferramenta in ("Bash", "PowerShell"):
        return motivo_comando(dados.get("command") or "")
    if ferramenta == "Read":
        caminho = dados.get("file_path")
        if env_no_caminho(caminho):
            return "leitura de .env"
        return SEGREDO_DOTNET if segredo_no_texto(caminho) else None
    if ferramenta == "Grep":
        if env_no_caminho(dados.get("path")) or env_no_texto(dados.get("glob")):
            return "leitura de .env"
        if segredo_no_texto(dados.get("path")) or segredo_no_texto(dados.get("glob")):
            return SEGREDO_DOTNET
    return None


def decidir(entrada):
    """Saída do hook para a entrada, ou None quando a chamada passa sem pergunta."""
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
    saida = decidir(json.loads(bruto) if bruto.strip() else {})
    if saida:
        sys.stdout.write(json.dumps(saida, ensure_ascii=True))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        # hook que quebra nao pode travar a sessao; o erro fica no log para o --status
        registrar_erro()
    sys.exit(0)
