# -*- coding: utf-8 -*-
"""Hook PreToolUse de guarda do dev-ai-setup.

Pede confirmação ao usuário (permissionDecision "ask") antes de: migration de banco,
publicação de DACPAC, git push --force, git reset --hard e leitura de .env. O resto
passa em silêncio. Só biblioteca padrão e Python 3.9: o CI roda nas duas pontas.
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

# git, com as opções globais (-C pasta, -c chave=valor, --no-pager...) antes do subcomando
GIT = r"\bgit(?:\.exe)?(?:\s+(?:-[Cc]\s+(?:\"[^\"]*\"|'[^']*'|\S+)|--?[\w-]+(?:=\S+)?))*\s+"
PUSH = re.compile(GIT + r"push\b(" + FIM + ")", re.I)
FORCA = re.compile(r"(?:^|\s)(?:--force(?:-with-lease|-if-includes)?\b|-[A-Za-z]*f[A-Za-z]*\b|\+\S)")
RESET_HARD = re.compile(GIT + r"reset\b" + FIM + r"\s--hard\b", re.I)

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


def motivo_comando(cmd):
    if any(p.search(cmd) for p in MIGRATION):
        return "migration de banco"
    if any(p.search(cmd) for p in DACPAC):
        return "publicacao de DACPAC"
    for m in PUSH.finditer(cmd):
        if FORCA.search(m.group(1)):
            return "git push forcado"
    if RESET_HARD.search(cmd):
        return "git reset --hard"
    if env_no_texto(cmd):
        return "leitura de .env"
    return None


def motivo(entrada):
    ferramenta = entrada.get("tool_name") or ""
    dados = entrada.get("tool_input") or {}
    if ferramenta in ("Bash", "PowerShell"):
        return motivo_comando(dados.get("command") or "")
    if ferramenta == "Read":
        return "leitura de .env" if env_no_caminho(dados.get("file_path")) else None
    if ferramenta == "Grep":
        if env_no_caminho(dados.get("path")) or env_no_texto(dados.get("glob")):
            return "leitura de .env"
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
