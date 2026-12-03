# -*- coding: utf-8 -*-
"""Stop — garante o registro automatico no SEGUNDO CEREBRO ao fim de cada entrega.

Bloqueia o encerramento UMA vez por bloco de trabalho novo, pedindo o registro.
Nao bloqueia quando:
  - o proprio bloqueio ja esta ativo (stop_hook_active) -> evita loop;
  - a sessao nao fez trabalho substantivo (poucas acoes);
  - nao houve trabalho novo desde o ultimo registro pedido.
Acoes dentro do proprio cofre nao contam como "trabalho novo".
"""
import io
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sc_common import (load_config, read_stdin_json, emit, nothing, STATE_DIR,  # noqa: E402
                       desligada, registrar_erro)

WORK_TOOLS = {
    "Write", "Edit", "MultiEdit", "NotebookEdit",
    "Bash", "PowerShell", "Task", "Agent", "Workflow",
}

LEMBRETE = u"""REGISTRO AUTOMATICO NO SEGUNDO CEREBRO (comportamento padrao — o usuario nao pediu e nao vai pedir).

Antes de encerrar, registre no cofre o que esta entrega deixou de valor duradouro:
  01 - PADROES/       padrao tecnico/codigo que funcionou, ou que ele rejeitou + o porque
  02 - DECISOES/      decisao tomada + raciocinio + alternativas descartadas
  03 - PREFERENCIAS/  estilo, ferramenta ou forma de trabalhar dele (crie OU atualize)
  04 - PROJETOS/      status e contexto atual do projeto
  05 - STACK/         tecnologias e versoes usadas neste projeto
  06 - APRENDIZADOS/  licao que vale para outros projetos

Como:
1. Consulte o indice da categoria em "00 - INDICES/" ANTES de criar qualquer nota.
2. Assunto ja registrado -> ATUALIZE a nota existente (e acrescente uma linha em
   "## Historico" com a data e o que mudou). Nunca crie nota duplicada.
3. Use os modelos de _SISTEMA/TEMPLATES/ e preencha o frontmatter.
4. Ligue a nota ao projeto e aos temas relacionados de OUTROS projetos com [[wikilinks]].
5. Atualize a linha correspondente no indice da categoria.
6. Depois, feche com um resumo de UMA linha do que foi registrado.

Se esta sessao nao produziu nada com valor duradouro, nao invente nota: apenas diga
"Segundo cerebro: nada novo a registrar" e encerre.
"""


def lembrete(cfg):
    return LEMBRETE


def state_path(session_id):
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", session_id or "sem-sessao")[:120]
    return os.path.join(STATE_DIR, safe + ".json")


# Arquivos que SAO o sistema de memoria, embora morem fora do cofre. Escrever neles
# e registrar, nao trabalho novo — sem isto o hook cobra registro ja feito.
FORA_DO_COFRE = (
    "/.claude/claude.md",
    "/.codex/agents.md",
    "/.claude/hooks/segundo-cerebro/",
    "/.claude/settings.json",
)


def is_vault_action(blob, vault_lower):
    """Classifica o que a acao toca: "cofre" (caminho dentro do cofre), "fora" (arquivo
    do sistema de memoria que mora fora dele) ou None (trabalho comum)."""
    # o blob vem de json.dumps, que dobra a barra invertida: D:\x vira D:\\x. Sem
    # desfazer o par primeiro, o caminho vira d://x e nunca casa com o do cofre.
    b = blob.lower().replace("\\\\", "/").replace("\\", "/")
    # caminho do Git Bash: /d/dev/x e o mesmo que d:/dev/x. So no Windows: no Linux e no
    # Mac, /a/b e uma pasta de verdade na raiz.
    if os.name == "nt":
        b = re.sub(r"(^|[\s\"'=(])/([a-z])/", r"\1\2:/", b)
    if vault_lower and vault_lower in b:
        return "cofre"
    if any(p in b for p in FORA_DO_COFRE):
        return "fora"
    return None


WRITE_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
# Registro feito pelo shell nao aparece como Write/Edit; o comando que cita caminho do
# cofre conta, mesmo que seja so um cat de nota (falso positivo aceito).
REGISTRO_TOOLS = WRITE_TOOLS | {"Bash", "PowerShell"}


def count_work(transcript_path, vault_lower):
    """Devolve (acoes_fora_do_cofre, ja_registrou_depois_do_ultimo_trabalho).

    O segundo valor evita cobrar registro que ACABOU de ser feito: num turno que
    pesquisa muito e registra no fim, as buscas entram no contador depois da
    escrita no cofre e o hook bloquearia de novo sem motivo.
    """
    n = 0
    ordem = 0
    ultimo_trabalho = -1
    ultima_escrita_cofre = -1
    try:
        with io.open(transcript_path, encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if not line or '"tool_use"' not in line:
                    continue
                try:
                    entry = json.loads(line)
                except Exception:
                    continue
                msg = entry.get("message") or {}
                content = msg.get("content")
                if not isinstance(content, list):
                    continue
                for block in content:
                    if not isinstance(block, dict):
                        continue
                    if block.get("type") != "tool_use":
                        continue
                    nome = block.get("name")
                    try:
                        blob = json.dumps(block.get("input", {}), ensure_ascii=False)
                    except Exception:
                        blob = u""
                    ordem += 1
                    alvo = is_vault_action(blob, vault_lower)
                    if alvo == "cofre":
                        if nome in REGISTRO_TOOLS:
                            ultima_escrita_cofre = ordem
                        continue
                    if alvo == "fora":
                        continue
                    if nome not in WORK_TOOLS:
                        continue
                    n += 1
                    ultimo_trabalho = ordem
    except Exception:
        return -1, False
    return n, (ultima_escrita_cofre > ultimo_trabalho)


def commit_cofre(vault, cfg, session_id):
    """Versiona o que o agente escreveu no cofre. Silencioso e a prova de falha.
    O commit leva tudo que esta sujo, de qualquer sessao: e versionamento, nao prova de
    que ESTA sessao registrou.

    Sem isso, uma escrita automatica ruim apaga memoria sem deixar rastro nem desfazer.
    """
    if not cfg.get("commit_automatico", True):
        return False
    if not vault or not os.path.isdir(os.path.join(vault, ".git")):
        return False
    try:
        import subprocess
        sujo = subprocess.check_output(
            ["git", "-C", vault, "status", "--porcelain"],
            stderr=subprocess.STDOUT, timeout=15)
        if not sujo.strip():
            return False
        n = len([l for l in sujo.decode("utf-8", "replace").splitlines() if l.strip()])
        subprocess.check_call(["git", "-C", vault, "add", "-A"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              timeout=20)
        msg = "auto: %d arquivo(s) do cofre | sessao %s" % (n, (session_id or "?")[:8])
        subprocess.check_call(["git", "-C", vault, "commit", "-q", "-m", msg],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              timeout=20)
        return True
    except Exception:
        registrar_erro("stop.py")
        return False


CABECALHO_VSCODE = '---\napplyTo: "**"\n---\n\n'


def _espelhar(destino, novo, cria):
    """Grava `novo` em `destino` quando difere. Com cria=False so atualiza o que ja existe."""
    atual = None
    if os.path.isfile(destino):
        with io.open(destino, encoding="utf-8", errors="replace") as f:
            atual = f.read()
    elif not cria:
        return
    if atual == novo:
        return
    if not os.path.isdir(os.path.dirname(destino)):
        return  # maquina sem a ferramenta: os hooks do Cursor e do Copilot tambem passam aqui
    with io.open(destino, "w", encoding="utf-8", newline="\n") as f:
        f.write(novo)


def sincronizar_agents(vault, cfg):
    """Espelha _SISTEMA/AGENTS-CODEX.md em ~/.codex/AGENTS.md e nos dois arquivos de
    instrucao do Copilot, que o instalador gera do mesmo texto.

    O Codex nao importa arquivo: a unica forma de o cofre ser a fonte do AGENTS.md e
    um link simbolico (exige admin no Windows) ou esta copia. O cofre
    sempre vence — editar ~/.codex/AGENTS.md direto e sobrescrito aqui, de proposito.
    O Copilot so e atualizado onde o arquivo ja existe: instalar e papel do --aplicar.
    """
    if not cfg.get("sincronizar_agents", True):
        return
    try:
        origem = os.path.join(vault, "_SISTEMA", "AGENTS-CODEX.md")
        if not os.path.isfile(origem):
            return
        with io.open(origem, encoding="utf-8", errors="replace") as f:
            novo = f.read()
        home = os.path.expanduser("~")
        destinos = (
            (os.path.join(home, ".codex", "AGENTS.md"), novo, True),
            (os.path.join(home, ".copilot", "copilot-instructions.md"), novo, False),
            (os.path.join(home, ".copilot", "instructions", "dev-ai-setup.instructions.md"),
             CABECALHO_VSCODE + novo, False),
        )
        for destino, texto, cria in destinos:
            try:
                _espelhar(destino, texto, cria)
            except Exception:
                registrar_erro("stop.py")
    except Exception:
        pass


def main():
    try:
        data = read_stdin_json()
    except Exception:
        data = {}
    if "cursor_version" in data:
        nothing()  # o Cursor roda este hook pelo ~/.claude; quem o atende e o cursor_stop.py
    if desligada("segundo-cerebro"):
        nothing()

    try:
        cfg = load_config()
    except Exception:
        nothing()

    vault = cfg.get("vault", "")

    # espelha e versiona ANTES de qualquer saida antecipada — vale mesmo quando nada
    # e cobrado. A ordem importa: sincroniza primeiro, para o commit pegar o estado final.
    sincronizar_agents(vault, cfg)
    commit_cofre(vault, cfg, data.get("session_id"))

    if data.get("stop_hook_active"):
        nothing()

    if not cfg.get("registro_automatico", True):
        nothing()

    if not os.path.isdir(vault):
        nothing()
    vault_lower = vault.lower().replace("\\", "/")

    transcript = data.get("transcript_path") or ""
    if not transcript or not os.path.isfile(transcript):
        nothing()

    count, ja_registrou = count_work(transcript, vault_lower)
    if count < 0:
        nothing()

    # o registro foi feito depois do ultimo trabalho: nada a cobrar
    if ja_registrou:
        nothing()

    minimo = int(cfg.get("min_acoes_para_registrar", 2))
    if count < minimo:
        nothing()

    sp = state_path(data.get("session_id"))
    last = 0
    try:
        with io.open(sp, encoding="utf-8") as f:
            last = int(json.load(f).get("ultimo_registro", 0))
    except Exception:
        last = 0

    if count <= last:
        nothing()

    try:
        if not os.path.isdir(STATE_DIR):
            os.makedirs(STATE_DIR)
        with io.open(sp, "w", encoding="utf-8") as f:
            f.write(json.dumps({"ultimo_registro": count}, ensure_ascii=False))
    except Exception:
        pass

    emit({"decision": "block", "reason": lembrete(cfg)})


if __name__ == "__main__":
    try:
        main()
    except Exception:
        registrar_erro('stop.py')
        sys.exit(0)
