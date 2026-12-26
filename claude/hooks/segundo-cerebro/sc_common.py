# -*- coding: utf-8 -*-
"""Utilidades compartilhadas pelos hooks do SEGUNDO CÉREBRO."""
import io
import json
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE, "config.json")
STATE_DIR = os.path.join(BASE, "state")
# ~/.claude/dev-ai-setup-pecas.json, gravado por instalar.py --ligar/--desligar. Fica fora
# do config.json porque vale tambem para pecas que nao dependem do cofre.
PECAS_PATH = os.path.join(os.path.dirname(os.path.dirname(BASE)), "dev-ai-setup-pecas.json")


def load_config():
    with io.open(CONFIG_PATH, encoding="utf-8") as f:
        return json.load(f)


def desligada(peca):
    try:
        with io.open(PECAS_PATH, encoding="utf-8") as f:
            return peca in (json.load(f).get("desligadas") or [])
    except Exception:
        return False


def read_stdin_text():
    """Lê o stdin como UTF-8.

    No Windows, o stdin em pipe usa a codificação local (cp1252), e caminho com acento
    chega corrompido: "Área" vira "Ã\x81rea" e o cliente deixa de ser reconhecido.
    O utf-8-sig tira o BOM que o pipe do PowerShell 5.1 poe na frente: com ele, o
    json.loads falha e a entrada vira vazia.
    """
    buf = getattr(sys.stdin, "buffer", None)
    if buf is None:
        return sys.stdin.read()
    return buf.read().decode("utf-8-sig", "replace")


def read_stdin_json():
    raw = read_stdin_text()
    if not raw.strip():
        return {}
    return json.loads(raw)


def emit(payload):
    """Escreve JSON puro ASCII em stdout (evita problemas de encoding no Windows)."""
    sys.stdout.write(json.dumps(payload, ensure_ascii=True))
    sys.stdout.flush()


def nothing():
    sys.exit(0)


def registrar_erro(script, detalhe=None):
    """Anota a excecao (ou o `detalhe`, quando nao ha excecao) em state/erro.log. O hook
    continua saindo com 0 (falha de hook nao pode travar a sessao), mas a falha deixa de
    ser invisivel: --status do instalador mostra."""
    try:
        import time
        import traceback
        if not os.path.isdir(STATE_DIR):
            os.makedirs(STATE_DIR)
        log = os.path.join(STATE_DIR, "erro.log")
        if os.path.isfile(log) and os.path.getsize(log) > 200000:
            os.remove(log)
        with io.open(log, "a", encoding="utf-8") as f:
            f.write(u"=== %s %s\n%s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), script,
                                          detalhe or traceback.format_exc()))
    except Exception:
        pass


def ambiente_git():
    """Ambiente para git que pode usar a rede: nada para esperando teclado ou janela de
    credencial, e as mensagens saem em ingles para poderem ser reconhecidas."""
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never",
               LC_ALL="C", LANGUAGE="C")
    env.setdefault("GIT_SSH_COMMAND", "ssh -o BatchMode=yes")
    return env


def rodar_com_prazo(cmd, timeout, env=None, cwd=None):
    """(codigo, saida, erro) ou None se nao rodou ou estourou o prazo.

    Saida e erro vao para arquivo, nao para pipe: no Windows o subprocess.run com timeout
    mata so o git.exe e fica esperando o git-remote-https, que herdou o pipe, sem prazo."""
    import subprocess
    import tempfile
    extra = {} if os.name == "nt" else {"start_new_session": True}
    with tempfile.TemporaryFile() as saida, tempfile.TemporaryFile() as erro:
        try:
            p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=saida, stderr=erro,
                                 env=env, cwd=cwd, **extra)
        except Exception:
            return None
        try:
            codigo = p.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            try:
                if os.name == "nt":
                    subprocess.call(["taskkill", "/F", "/T", "/PID", str(p.pid)],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    timeout=10)
                else:
                    import signal
                    os.killpg(p.pid, signal.SIGKILL)
            except Exception:
                pass
            try:
                p.kill()
            except Exception:
                pass
            return None
        saida.seek(0)
        erro.seek(0)
        return (codigo, saida.read().decode("utf-8", "replace"),
                erro.read().decode("utf-8", "replace"))


# So a trava de processo morto deve envelhecer: a do cofre cobre operacao local e curta, e a
# do envio e renovada por quem a segura.
TRAVA_VELHA = 600


def operacao_pendente(vault):
    """"merge" ou "rebase" que alguem comecou no cofre e nao terminou, ou None."""
    def ha(nome):
        return os.path.exists(os.path.join(vault, ".git", nome))
    if ha("rebase-merge") or ha("rebase-apply"):
        return "rebase"
    return "merge" if ha("MERGE_HEAD") else None


def arquivo_trava(vault, nome="cofre"):
    chave = os.path.normcase(os.path.abspath(vault)).encode("utf-8")
    import hashlib
    return os.path.join(STATE_DIR, "%s-%s.lock" % (nome, hashlib.sha1(chave).hexdigest()[:12]))


def renovar_trava(vault, nome="cofre"):
    try:
        os.utime(arquivo_trava(vault, nome), None)
    except OSError:
        pass


def _dono(caminho):
    try:
        with io.open(caminho, encoding="ascii", errors="replace") as f:
            return f.read()
    except (IOError, OSError):
        return None


def _so_um(fd):
    """Exclusividade do sistema sobre o arquivo aberto, sem esperar: OSError se outro a tem.
    Some com o processo, entao quem morre com ela nao deixa outra trava abandonada."""
    if os.name == "nt":
        import msvcrt
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)


def _tomar_velha(caminho, velha):
    """Tira do caminho a trava abandonada. A idade e lida e a trava removida por um de cada vez:
    sem isso, quem a achou velha levaria embora a nova que outro criou nesse intervalo. O
    arquivo .guarda fica no disco de proposito: apaga-lo reabriria a mesma corrida."""
    import time
    try:
        fd = os.open(caminho + ".guarda", os.O_CREAT | os.O_RDWR)
    except OSError:
        return False
    try:
        _so_um(fd)
        if time.time() - os.path.getmtime(caminho) <= velha:
            return False
        os.remove(caminho)
        return True
    except OSError:
        return False
    finally:
        os.close(fd)


def tomar_trava(vault, nome="cofre", espera=0, velha=TRAVA_VELHA):
    """O token de quem tomou a trava, ou None se nao conseguiu dentro da espera."""
    import time
    import uuid
    caminho = arquivo_trava(vault, nome)
    try:
        os.makedirs(STATE_DIR, exist_ok=True)
    except OSError:
        return None
    token = "%d %s" % (os.getpid(), uuid.uuid4().hex)
    limite = time.time() + espera
    while True:
        try:
            fd = os.open(caminho, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        # No Windows, arquivo em exclusao pendente responde PermissionError: tambem e ocupado.
        except (FileExistsError, PermissionError):
            if _tomar_velha(caminho, velha):
                continue
            if time.time() >= limite:
                return None
            time.sleep(0.1)
        except OSError:
            return None
    try:
        os.write(fd, token.encode("ascii"))
    finally:
        os.close(fd)
    return token


def soltar_trava(vault, token, nome="cofre"):
    caminho = arquivo_trava(vault, nome)
    if token and _dono(caminho) == token:
        try:
            os.remove(caminho)
        except OSError:
            pass


def com_trava_do_cofre(vault, func, espera=0, nome="cofre"):
    """(rodou, resultado). Uma trava so por cofre, para o commit automatico e para a
    sincronizacao: sem ela, o `add -A` do fim de turno pode cair no meio de um merge."""
    token = tomar_trava(vault, nome, espera)
    if token is None:
        return False, None
    try:
        return True, func()
    finally:
        soltar_trava(vault, token, nome)
