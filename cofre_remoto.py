# -*- coding: utf-8 -*-
"""Liga o cofre a um repositorio git privado (--remoto-cofre) e a um espelho em outro disco
(--espelho-cofre). Recebe o modulo do instalador como `k`, como o plugin_kit.py.

A escolha fica no config.json do hook (`remoto_cofre`, `espelho_cofre`), que e onde mora a
configuracao da maquina depois da primeira instalacao; antes dela, vale o maquina.json.
Quem sincroniza e o hook sincronizar.py: aqui so se decide se e seguro ligar.
"""
import hashlib
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request

PRAZO_CONSULTA = 30
PRAZO_COPIA = 600
GIT_MINIMO = (2, 38)  # merge-tree --write-tree
MARCA_HOOK = "# dev-ai-setup: espelho do cofre"
HOOK_ESPELHO = u"""#!/bin/sh
%s
# Copia o cofre para o remoto `backup` a cada commit e a cada merge (o que chega de outra
# estacao), em segundo plano para nao atrasar o fim de turno. O que falhar vai no commit seguinte; o erro fica no log.
log="$(git rev-parse --git-dir)/backup-erro.log"
(
  if ! saida=$(git push -q backup 'refs/heads/*:refs/heads/*' 2>&1); then
    printf '%%s %%s\\n' "$(date '+%%Y-%%m-%%d %%H:%%M:%%S')" "$saida" >> "$log"
  fi
) </dev/null >/dev/null 2>&1 &
exit 0
""" % MARCA_HOOK


def _opcao(args, nome):
    for a in args:
        if a.startswith(nome + "="):
            return a.split("=", 1)[1].strip()
    return None


def erro_nas_opcoes(args):
    """Texto do erro, ou None. Nunca repete a URL: ela pode trazer a senha."""
    url = _opcao(args, "--remoto-cofre")
    if url:
        if url.startswith("-") or re.match(r"[a-z]+::", url, re.I):
            return "--remoto-cofre: endereco de repositorio invalido"
        dono = re.match(r"([a-z][a-z0-9+.-]*)://([^/]*)@", url, re.I)
        if dono and (dono.group(1).lower() in ("http", "https") or ":" in dono.group(2)):
            return ("--remoto-cofre: a URL traz usuario, senha ou token. Ela ficaria em texto puro "
                    "na maquina; use a URL sem isso e deixe o login com o git")
    pasta = _opcao(args, "--espelho-cofre")
    if pasta and not os.path.isabs(pasta):
        return "--espelho-cofre: use o caminho completo da pasta"
    return None


def desejado(k, m, args):
    """(remoto, espelho): a opcao da linha de comando vence o que ja estava gravado."""
    gravado = m["cfg"] if m.get("cfg") is not None else k.ler_json(k.MAQUINA)
    remoto, espelho = _opcao(args, "--remoto-cofre"), _opcao(args, "--espelho-cofre")
    if remoto is None:
        remoto = gravado.get("remoto_cofre") or ""
        # O maquina.json e preenchido a mao e nao passou pela conferencia dos argumentos.
        erro = erro_nas_opcoes({"--remoto-cofre=" + remoto})
        if erro:
            k.falha(erro)
            remoto = ""
    if espelho is None:
        espelho = gravado.get("espelho_cofre") or ""
        erro = erro_nas_opcoes({"--espelho-cofre=" + espelho})
        if erro:
            k.falha(erro)
            espelho = ""
    return remoto, espelho.replace("\\", "/").rstrip("/")


# ------------------------------------------------------------------ git

def _hooks(k):
    pasta = os.path.join(k.REPO, "claude", "hooks", "segundo-cerebro")
    if pasta not in sys.path:
        sys.path.insert(0, pasta)
    import sc_common
    import sincronizar
    return sc_common, sincronizar


def _rede(k, prazo, *args):
    """(codigo, saida, erro) ou None se estourou o prazo. Sem prompt nem janela de login."""
    sc_common, _ = _hooks(k)
    return sc_common.rodar_com_prazo(["git"] + list(args), prazo, sc_common.ambiente_git())


def _url(k, cofre, nome):
    return k._git_cofre(cofre, "config", "--get", "remote.%s.url" % nome)[1].strip()


def _identidade(k, cofre):
    return all(k._git_cofre(cofre, "config", c)[1].strip() for c in ("user.name", "user.email"))


def versao_do_git(k):
    m = re.search(r"(\d+)\.(\d+)", k._git_cofre(k.REPO, "--version")[1])
    return (int(m.group(1)), int(m.group(2))) if m else (0, 0)


def _sem_relacao(k, cofre):
    """O repositorio ja foi baixado e nao tem commit em comum com o cofre."""
    return (k._git_cofre(cofre, "rev-parse", "-q", "--verify", "refs/remotes/origin/main")[0] == 0
            and k._git_cofre(cofre, "merge-base", "HEAD", "refs/remotes/origin/main")[0] != 0)


def _leitura_anonima(url):
    """True se qualquer pessoa le o repositorio, False se ele e local ou nega a leitura sem
    login, None se nao deu para saber. Sem o git: um `insteadOf` da maquina trocaria a URL
    pela que usa a chave ssh."""
    if os.path.isabs(url) or url.startswith("file://"):
        return False
    # A porta so existe com ssh://: em git@host:123/x, 123 e o dono do repositorio.
    porta = r"(?::\d+)?/" if url.startswith("ssh://") else r":/?"
    m = re.match(r"(?:ssh://)?(?:[^@/]+@)?(?:ssh\.|altssh\.)?"
                 r"(github\.com|gitlab\.com|bitbucket\.org)" + porta + r"(.+)$", url)
    if m:
        url = "https://%s/%s" % m.groups()
    if not re.match(r"https?://", url):
        return None
    negado = True
    base = url.rstrip("/")
    for alvo in [base] + ([] if base.endswith(".git") else [base + ".git"]):
        try:
            with urllib.request.urlopen(alvo + "/info/refs?service=git-upload-pack",
                                        timeout=PRAZO_CONSULTA) as r:
                corpo = r.read(200)
        except urllib.error.HTTPError as e:
            # 407, 429 e 503 sao do proxy ou do servidor: nada dizem do repositorio.
            negado = negado and e.code in (401, 403, 404)
            continue
        except Exception:
            return None
        if b"# service=git-upload-pack" in corpo or re.match(rb"[0-9a-f]{40}\t", corpo):
            return True
        negado = False
    return False if negado else None


# ------------------------------------------------------------------ remoto

DO_SISTEMA_OPERACIONAL = (".DS_Store", "Thumbs.db", "desktop.ini")


def _arquivo_da_pessoa(k, cofre):
    """O primeiro arquivo que nao e do esqueleto nem copia exata do que esta no remoto (sobra
    de um recebimento que parou no meio), ou None."""
    no_remoto = {}
    for item in k._git_cofre(cofre, "ls-tree", "-r", "-z", "refs/remotes/origin/main")[1].split("\0"):
        if "\t" in item:
            dados, rel = item.split("\t", 1)
            no_remoto[rel] = dados.split()[2]
    linha_de_nota = re.compile(r"^\s*-\s*\[\[", re.M)
    for pasta, subpastas, nomes in os.walk(cofre):
        if pasta == cofre:
            subpastas[:] = [s for s in subpastas if s not in (".git", ".obsidian", "_SISTEMA", ".trash")]
            nomes = [n for n in nomes if n not in (".gitattributes", ".gitignore")]
        for nome in nomes:
            if nome in DO_SISTEMA_OPERACIONAL:
                continue
            rel = os.path.relpath(os.path.join(pasta, nome), cofre).replace("\\", "/")
            indice = (os.path.basename(pasta).startswith("00 - ") and nome.endswith(".md")
                      and u"ÍNDICE" in nome)
            if not indice and rel not in no_remoto:
                return rel
            try:
                with open(os.path.join(pasta, nome), "rb") as f:
                    corpo = f.read()
            except OSError:  # preso em outro programa: na duvida, e da pessoa
                return rel
            if no_remoto.get(rel) == hashlib.sha1(b"blob %d\0" % len(corpo) + corpo).hexdigest():
                continue
            if not indice or linha_de_nota.search(corpo.decode("utf-8", "replace")):
                return rel
    return None


def _receber(k, cofre):
    """Troca o esqueleto local pelo conteudo do remoto, com copia do que havia. Devolve
    (arquivo que impede a troca, resultado do git). Roda sob a trava, e a conferencia tambem:
    um fim de turno poderia commitar uma nota enquanto se espera por ela."""
    da_pessoa = _arquivo_da_pessoa(k, cofre)
    if da_pessoa:
        return da_pessoa, None
    if any(n != ".git" for n in os.listdir(cofre)):
        destino = os.path.join(k.BACKUP, "cofre")
        if not os.path.exists(destino):
            try:
                shutil.copytree(cofre, destino, ignore=shutil.ignore_patterns(".git"))
            except OSError as e:  # shutil.Error tambem: sem a copia inteira, nada e trocado
                shutil.rmtree(destino, ignore_errors=True)
                return None, (1, "", str(e)[:300])
    antes = k._git_cofre(cofre, "rev-parse", "-q", "--verify", "refs/heads/main")[1].strip()
    # Fora do indice, o _SISTEMA desta maquina nao e apagado pelo checkout.
    k._git_cofre(cofre, "rm", "-r", "-q", "--cached", "--ignore-unmatch", "--", "_SISTEMA")
    r = k._git_cofre(cofre, "checkout", "-q", "-f", "--no-track", "-B", "main",
                     "refs/remotes/origin/main")
    if r[0]:
        # O git move a main mesmo quando um arquivo aberto em outro programa nao e trocado. Sem
        # voltar, o esqueleto que sobrou viraria um commit que esvazia os indices do remoto.
        if antes:
            k._git_cofre(cofre, "update-ref", "refs/heads/main", antes)
            k._git_cofre(cofre, "read-tree", antes)
        else:
            k._git_cofre(cofre, "update-ref", "-d", "refs/heads/main")
            k._git_cofre(cofre, "read-tree", "--empty")
    return None, r


def ligar_remoto(k, m, url):
    """Confere e liga o `origin`. Roda antes do esqueleto: criado antes, ele viraria um
    commit sem relacao com o remoto. Devolve True se o remoto pode ser gravado no config."""
    cofre, cfg = m["cofre"], m.get("cfg") or {}
    _, sincronizar = _hooks(k)
    tem_git = os.path.isdir(os.path.join(cofre, ".git"))
    atual = _url(k, cofre, "origin") if tem_git else ""
    # Sem relacao: outra estacao enviou primeiro, e e aqui que o esqueleto da lugar a ela.
    if cfg.get("remoto_cofre") == url and sincronizar._mesmo_remoto(atual, url) \
            and not _sem_relacao(k, cofre):
        return True
    if versao_do_git(k) < GIT_MINIMO:
        k.falha("cofre: a sincronizacao precisa do git %d.%d ou mais novo" % GIT_MINIMO)
        return False
    if atual and not sincronizar._mesmo_remoto(atual, url) \
            and not sincronizar._mesmo_remoto(atual, cfg.get("remoto_cofre")):
        k.falha("cofre: ja existe um `origin` que o kit nao criou, apontando para outro lugar. "
                "Confira e remova com:\ngit -C \"%s\" remote remove origin" % cofre)
        return False
    anonima = _leitura_anonima(url)
    if anonima:
        k.falha("cofre: o repositorio do --remoto-cofre e publico: qualquer pessoa leria as "
                "notas. Torne-o privado e rode de novo")
        return False
    r = _rede(k, PRAZO_CONSULTA, "ls-remote", "--heads", "--", url)
    if r is None or r[0]:
        k.falha("cofre: o repositorio do --remoto-cofre nao respondeu. Faca o login uma vez no "
                "terminal e rode de novo:\ngit ls-remote %s\n%s" % (url, r[2].strip() if r else ""))
        return False
    if anonima is None:
        k.aviso("cofre: nao deu para conferir se o repositorio do cofre e privado; confira no site")
    ramos = [l.split("\t")[1] for l in r[1].splitlines() if "\t" in l]
    if ramos and "refs/heads/main" not in ramos:
        k.falha("cofre: o repositorio do --remoto-cofre tem conteudo, mas nao tem a branch main")
        return False

    if not tem_git:
        os.makedirs(cofre, exist_ok=True)
        if not k.iniciar_git(cofre):
            return False
    if not _identidade(k, cofre):
        k.falha("cofre: o git desta maquina nao tem nome e e-mail, e sem eles nenhum commit sai. "
                "Configure e rode de novo:\ngit config --global user.name \"Seu Nome\"\n"
                "git config --global user.email \"voce@exemplo.com\"")
        return False
    if k._git_cofre(cofre, "symbolic-ref", "-q", "--short", "HEAD")[1].strip() != "main":
        k.falha("cofre: a branch atual nao e a main, a unica que sincroniza")
        return False

    if ramos:
        # Pela URL, e nao pelo `origin`: na recusa, o cofre fica como estava.
        r = _rede(k, PRAZO_COPIA, "-C", cofre, "fetch", "-q", "--no-tags", "--", url,
                  "+refs/heads/main:refs/remotes/origin/main")
        if r is None or r[0]:
            k.falha("cofre: nao foi possivel baixar o repositorio do cofre\n%s"
                    % (r[2].strip() if r else "sem resposta"))
            return False
        com_base = k._git_cofre(cofre, "merge-base", "HEAD", "refs/remotes/origin/main")[0] == 0
        if not com_base:
            rodou, resultado = k.sob_trava(cofre, lambda: _receber(k, cofre))
            da_pessoa, r = resultado if rodou else (None, None)
            if da_pessoa:
                k._git_cofre(cofre, "update-ref", "-d", "refs/remotes/origin/main")
                k.falha("cofre: este cofre e o do repositorio tem conteudo e nao tem commit em "
                        "comum; nada foi mudado. Impede a troca, por exemplo: %s\nDecida qual vale: "
                        "mova as notas daqui, e tambem os indices que as citam, para outra pasta e "
                        "rode de novo (o repositorio vem inteiro), ou use um repositorio vazio"
                        % da_pessoa)
                return False
            if not rodou or r[0]:
                k.falha("cofre: nao foi possivel trazer o conteudo do repositorio. Feche o Obsidian "
                        "e o que mais estiver usando o cofre e rode de novo\n%s"
                        % (r[2].strip() if rodou else "os hooks estao usando o cofre; rode de novo"))
                return False
            print("  ok     cofre: conteudo do repositorio trazido")
            if _url(k, cofre, "backup"):
                k.aviso("cofre: o espelho guarda o historico do esqueleto que saiu e vai recusar o "
                        "novo. Ligue outro, numa pasta vazia, com --espelho-cofre=PASTA")
    if not sincronizar._mesmo_remoto(atual, url):
        if atual:
            # O remove leva as refs do remoto antigo, que fariam commits parecerem ja enviados.
            k._git_cofre(cofre, "remote", "remove", "origin")
        r = k._git_cofre(cofre, "remote", "add", "origin", url)
        if r[0]:
            k.falha("cofre: nao foi possivel gravar o origin\n%s" % r[2].strip())
            return False
    print("  ok     cofre: ligado ao repositorio %s; o envio sai no fim de cada resposta" % url)
    return True


# ------------------------------------------------------------------ espelho

def _hook(k, cofre, nome):
    """(caminho do hook, situacao): "ok", "falta", "outro" ou "fora" (core.hooksPath
    apontando para uma pasta que serve a outros repositorios)."""
    pasta = k._git_cofre(cofre, "rev-parse", "--git-path", "hooks")[1].strip()
    pasta = os.path.normpath(os.path.join(cofre, pasta))
    arq = os.path.join(pasta, nome)
    if not os.path.normcase(os.path.abspath(pasta)).startswith(
            os.path.normcase(os.path.abspath(cofre)) + os.sep):
        return arq, "fora"
    if not os.path.isfile(arq):
        return arq, "falta"
    with open(arq, encoding="utf-8", errors="replace") as f:
        texto = f.read()
    # Feito a mao tambem serve: quem ja envia ao `backup` nao precisa de um segundo envio.
    ativo = "\n".join(l for l in texto.splitlines() if not l.lstrip().startswith("#"))
    return arq, "ok" if re.search(r"git\s+push\b.*\bbackup\b", ativo) else "outro"


def espelho_em_dia(k, cofre, pasta):
    _, sincronizar = _hooks(k)
    # post-merge com outra coisa ja foi avisado ao ligar; nao ha o que o kit corrija nele.
    return (sincronizar._mesmo_remoto(_url(k, cofre, "backup"), pasta)
            and _hook(k, cofre, "post-commit")[1] == "ok"
            and _hook(k, cofre, "post-merge")[1] != "falta")


def ligar_espelho(k, m, pasta):
    cofre, cfg = m["cofre"], m.get("cfg") or {}
    _, sincronizar = _hooks(k)
    if cfg.get("espelho_cofre") == pasta and espelho_em_dia(k, cofre, pasta):
        return True
    dentro = os.path.normcase(os.path.abspath(pasta)) + os.sep
    if dentro.startswith(os.path.normcase(os.path.abspath(cofre)) + os.sep):
        k.falha("espelho do cofre: a pasta nao pode ficar dentro do proprio cofre")
        return False
    atual = _url(k, cofre, "backup")
    if atual and not sincronizar._mesmo_remoto(atual, pasta) \
            and not sincronizar._mesmo_remoto(atual, cfg.get("espelho_cofre")):
        k.falha("espelho do cofre: ja existe um remoto `backup` apontando para outro lugar. "
                "Confira e remova com:\ngit -C \"%s\" remote remove backup" % cofre)
        return False
    arq, situacao = _hook(k, cofre, "post-commit")
    if situacao in ("outro", "fora"):
        k.falha("espelho do cofre: %s; nada foi mudado"
                % ("ja existe um post-commit que faz outra coisa em %s" % arq if situacao == "outro"
                   else "o core.hooksPath aponta o post-commit para fora do cofre"))
        return False
    try:
        if not os.path.isdir(pasta) or not os.listdir(pasta):
            os.makedirs(pasta, exist_ok=True)
            subprocess.check_call(["git", "init", "-q", "--bare", "-b", "main", pasta],
                                  timeout=60, env=k.AMBIENTE_SUB)
        elif k._git_cofre(pasta, "rev-parse", "--is-bare-repository")[1].strip() != "true":
            k.falha("espelho do cofre: a pasta %s tem outra coisa; use uma pasta vazia" % pasta)
            return False
    except (OSError, subprocess.SubprocessError) as e:
        k.falha("espelho do cofre: nao foi possivel criar %s: %s" % (pasta, e))
        return False
    if not sincronizar._mesmo_remoto(atual, pasta):
        if atual:
            k._git_cofre(cofre, "remote", "remove", "backup")
        k._git_cofre(cofre, "remote", "add", "backup", pasta)
    if k._git_cofre(cofre, "rev-parse", "-q", "--verify", "HEAD")[0] == 0:
        # Os commits que o instalador acabou de fazer disparam o post-commit, e os dois envios
        # disputam a mesma ref.
        for _ in range(4):
            r = k._git_cofre(cofre, "push", "-q", "backup", "refs/heads/*:refs/heads/*")
            if not r[0]:
                break
            time.sleep(1)
        if r[0]:
            k.falha("espelho do cofre: a primeira copia falhou\n%s" % r[2].strip())
            return False
    for arq, situacao in (_hook(k, cofre, "post-commit"), _hook(k, cofre, "post-merge")):
        if situacao == "falta":
            k.gravar(arq, HOOK_ESPELHO)
            if os.name != "nt":
                os.chmod(arq, 0o755)
        elif situacao == "outro":
            k.aviso("espelho do cofre: o post-merge faz outra coisa e ficou como esta; o que chega "
                    "de outra estacao so vai para o espelho no commit seguinte")
    print("  ok     cofre: espelho em %s" % pasta)
    return True


# ------------------------------------------------------------------ instalador

def gravar_escolha(k, m, chave, valor):
    if (m["cfg"].get(chave) or "") == valor:
        return
    k.backup(k.CONFIG, "config.json")
    if valor:
        m["cfg"][chave] = valor
    else:
        m["cfg"].pop(chave, None)
    k.gravar(k.CONFIG, k.json.dumps(m["cfg"], ensure_ascii=False, indent=2) + "\n")


def previa(k, m, args):
    remoto, espelho = desejado(k, m, args)
    cfg, itens = m.get("cfg") or {}, []
    if remoto != (cfg.get("remoto_cofre") or ""):
        itens.append("ligar ao repositorio %s" % remoto if remoto else "parar de sincronizar")
    if espelho != (cfg.get("espelho_cofre") or ""):
        itens.append("espelho em %s" % espelho if espelho else "esquecer o espelho")
    return itens
