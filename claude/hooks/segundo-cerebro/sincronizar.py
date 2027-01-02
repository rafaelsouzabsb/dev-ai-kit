# -*- coding: utf-8 -*-
"""Sincroniza o cofre com o repositorio git privado da pessoa (`remoto_cofre` no config.json).

    python sincronizar.py --enviar            commita o que ficou, puxa, confere credencial e envia a main
    python sincronizar.py --puxar             so traz o que a outra estacao enviou
    python sincronizar.py --liberar <commit>  falso positivo do detector, confirmado

Nada aqui resolve conflito: o merge e testado antes com `merge-tree` e so e aplicado
quando sai limpo, de modo que o disco nunca fica com marcadores. Conflito, credencial e
falha ficam em state/sincronizacao.json para o inicio da proxima sessao avisar.
"""
import io
import json
import os
import re
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sc_common  # noqa: E402
from sc_common import (ambiente_git, com_trava_do_cofre, desligada, load_config,  # noqa: E402
                       operacao_pendente, registrar_erro, renovar_trava, rodar_com_prazo, soltar_trava,
                       tomar_trava)

PRAZO_PUXAR = 5
PRAZO_ENVIAR = 20
# O primeiro leva o historico inteiro. Vale tambem depois de um envio que estourou o prazo: com
# o mesmo prazo, um anexo grande nunca terminaria de subir.
PRAZO_PRIMEIRO_ENVIO = 600
PRAZO_BUSCA_LENTA = 120
RENOVAR_A_CADA = 60
# A configuracao de diff da maquina nao pode esconder linha da varredura. Sem o --text, o git
# resume em "Binary files differ" o texto em UTF-16, que o PowerShell 5.1 grava por padrao.
DIFF_FIXO = ("--text", "--no-color", "--no-ext-diff", "--no-textconv", "--unified=0", "--no-renames",
             "--src-prefix=a/", "--dst-prefix=b/")
# Operacao local que grava (merge, checkout) nao pode morrer no meio: deixaria index.lock
# ou arquivo pela metade. O prazo dela so protege contra git travado de vez.
PRAZO_LOCAL = 600
# Rede fica fora da trava do cofre: ela so cobre merge e commit, que levam milissegundos.
ESPERA_INTEGRAR = 10
ESPERA_PUXAR = 2
ESPERA_LIBERAR = 30
# Um envio rodando e no maximo um esperando: o que espera sai depois do commit de quem
# chegou por ultimo, entao um terceiro nao tem o que acrescentar.
ESPERA_FILA = 300
# Inicio de sessao: as partes do SessionStart rodam em paralelo; uma puxa e as outras a
# esperam, para lerem os indices ja com as notas novas. O hook tem 20 s ao todo.
VALIDADE_PUXADO = 60
ESPERA_PUXADO = 9
# Quem segura esta trava e um hook de 20 s: mais velha que isto, o host matou o processo.
TRAVA_PUXAR_VELHA = 30
UM_DIA = 86400
# Commit de sexta cujo envio morreu com o app sobe no primeiro fim de turno de segunda: sem
# falha registrada, so avisa depois disto.
ATRASO_SEM_FALHA = 3 * UM_DIA
REF_LOCAL = "refs/heads/main"
REF_REMOTA = "refs/remotes/origin/main"

PADROES = [
    ("chave privada", re.compile(r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----")),
    ("token do GitHub", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{60,})")),
    ("token do GitLab", re.compile(r"\bglpat-[A-Za-z0-9_-]{20,}")),
    ("token da Slack", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}")),
    ("chave da AWS", re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b")),
    ("chave de API", re.compile(r"\b(?:sk-(?:ant-|proj-)?[A-Za-z0-9_-]{20,}|[sr]k_live_[A-Za-z0-9]{16,}"
                                r"|AIza[0-9A-Za-z_-]{35})")),
    ("JWT", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")),
]
URL_COM_SENHA = re.compile(r"\b[a-z][a-z0-9+.-]*://[^\s/:@]+:([^\s/@]+)@", re.I)
# A chave pode vir em JSON, em variavel de ambiente (DB_PASSWORD), em negrito, em tabela.
SENHA_COM_VALOR = re.compile(
    r"(?<![A-Za-z])(?:senha|password|passwd|pwd|secret|clientsecret|client_secret|api[_-]?key"
    r"|token|accountkey|sharedaccesskey)(?![A-Za-z])"
    r"[\"'*`]*\s*[:=|]\s*[\"'*`]*\s*([^\s\"'`,;<>|()\[\]]+)", re.I)
# Valor que comeca assim e referencia (variavel, modelo, mascara), nao a senha.
MARCADOR = ("$", "{", "%", "*", "(", "[", "<")


def _parece_senha(valor):
    if valor.startswith(MARCADOR):
        return False
    return (len(valor) >= 8 and any(c.isdigit() for c in valor)
            and any(c.isalpha() for c in valor))


def tipo_de_credencial(linha):
    """Tipo da credencial na linha, ou None. Nunca devolve o valor."""
    for tipo, padrao in PADROES:
        if padrao.search(linha):
            return tipo
    # O teste do "://" evita o custo quadratico do padrao numa linha enorme de anexo.
    for m in URL_COM_SENHA.finditer(linha) if "://" in linha else ():
        if not m.group(1).startswith(MARCADOR):
            return "URL com senha"
    for m in SENHA_COM_VALOR.finditer(linha):
        chamada = linha[m.end():m.end() + 1] == "("
        if not chamada and _parece_senha(m.group(1)):
            return "senha com valor"
    return None


def sincronizacao_ligada(cfg):
    return bool((cfg or {}).get("remoto_cofre"))


# ------------------------------------------------------------------ estado

def _arquivo_estado():
    return os.path.join(sc_common.STATE_DIR, "sincronizacao.json")


def ler_estado():
    estado = {"ultimo_ok": None, "ultimo_erro": None, "motivo": None, "conflito": [],
              "credencial": [], "liberados": [], "a_frente": None, "atras": None,
              "parado_desde": None, "sujo_desde": None, "marcador": []}
    try:
        with io.open(_arquivo_estado(), encoding="utf-8") as f:
            estado.update(json.load(f))
    except (IOError, OSError, ValueError):
        pass
    return estado


def _gravar_estado(estado):
    caminho = _arquivo_estado()
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    tmp = "%s.%d.tmp" % (caminho, os.getpid())
    with io.open(tmp, "w", encoding="utf-8") as f:
        f.write(json.dumps(estado, ensure_ascii=False, indent=1))
    for tentativa in range(20):
        try:
            os.replace(tmp, caminho)
            return
        except PermissionError:  # Windows: outro processo esta lendo o arquivo
            if tentativa == 19:
                raise
            time.sleep(0.05)


def _mudar_estado(vault, muda):
    """Le, muda e grava sob trava: o inicio de sessao e o envio gravam ao mesmo tempo, e sem
    ela um apagaria os `liberados` ou as `trocas` que o outro acabou de anotar."""
    token = tomar_trava(vault, "estado", espera=2, velha=TRAVA_PUXAR_VELHA)
    try:
        estado = ler_estado()
        muda(estado)
        _gravar_estado(estado)
    finally:
        soltar_trava(vault, token, "estado")


# O envio que chegou ate aqui ja tinha puxado: o conflito anterior foi resolvido.
DEPOIS_DE_PUXAR = ("credencial", "erro-varredura", "marcador", "erro-push", "push-recusado")
# E o que chegou ao push passou pelas duas varreduras.
DEPOIS_DE_VARRER = ("erro-push", "push-recusado")


def _registrar(vault, r, envio=False, sujo=None):
    agora = time.strftime(FORMATO)
    a_frente, atras = _distancia(vault)
    parado_desde = _parado_desde(vault)

    def muda(estado):
        estado["motivo"] = r["motivo"]
        if r["ok"]:
            estado["ultimo_ok"] = agora
            estado["conflito"] = []
            if envio:  # puxar nao varre: nao sabe se a credencial saiu
                estado["credencial"], estado["marcador"] = [], []
            # O erro do envio continua valendo depois de um pull que deu certo.
            if envio or (estado["ultimo_erro"] or {}).get("acao") == "puxar":
                estado["ultimo_erro"] = None
        elif r["motivo"] == "conflito":
            estado["conflito"] = r["conflito"]
        elif r["motivo"] == "credencial":
            estado["credencial"], estado["marcador"] = r["credencial"], r.get("marcador") or []
        elif r["motivo"] == "marcador":
            estado["credencial"], estado["marcador"] = [], r["marcador"]
        else:
            acao, antes = "enviar" if envio else "puxar", estado["ultimo_erro"] or {}
            estado["ultimo_erro"] = {"quando": agora, "motivo": r["motivo"], "acao": acao,
                                     "desde": antes.get("desde") if antes.get("acao") == acao
                                     else agora,
                                     "detalhe": (r.get("detalhe") or "")[:500]}
        if r["motivo"] in DEPOIS_DE_PUXAR:
            estado["conflito"] = []
        if r["motivo"] in DEPOIS_DE_VARRER:
            estado["credencial"], estado["marcador"] = [], []
        if sujo is not None:
            estado["sujo_desde"] = (estado["sujo_desde"] or agora) if sujo else None
        estado["a_frente"], estado["atras"] = a_frente, atras
        estado["parado_desde"] = parado_desde
    _mudar_estado(vault, muda)


FORMATO = "%Y-%m-%d %H:%M:%S"
TROCAS_GUARDADAS = 20


def _assinatura_cofre(vault):
    try:
        from codex_stop import assinatura_cofre
        return assinatura_cofre(vault)
    except Exception:
        registrar_erro("sincronizar.py")
        return None


def _anotar_troca(vault, antes, depois):
    """O Codex, o Cursor e o Copilot medem o registro pela assinatura das notas; o par
    antes/depois do merge deixa o fim de turno descontar o que veio da outra estacao."""
    if not antes or not depois or antes == depois:
        return

    def muda(estado):
        trocas = [t for t in estado.get("trocas") or [] if t[0] != antes]
        estado["trocas"] = (trocas + [[antes, depois]])[-TROCAS_GUARDADAS:]
    try:
        _mudar_estado(vault, muda)
    except OSError:  # o merge ja esta feito: perder o desconto nao pode parar o envio
        registrar_erro("sincronizar.py")


# ------------------------------------------------------------------ git

def _git(vault, prazo, *args):
    return rodar_com_prazo(["git", "-C", vault, "-c", "core.quotepath=false"] + list(args),
                           prazo, ambiente_git())


def _ok(vault, *args):
    r = _git(vault, PRAZO_LOCAL, *args)
    return r is not None and r[0] == 0


def _saida(vault, *args):
    r = _git(vault, PRAZO_LOCAL, *args)
    return r[1] if r is not None and r[0] == 0 else None


def _existe(vault, ref):
    return _ok(vault, "rev-parse", "--verify", "-q", ref + "^{commit}")


def _distancia(vault):
    if not (_existe(vault, REF_LOCAL) and _existe(vault, REF_REMOTA)):
        return None, None
    s = _saida(vault, "rev-list", "--left-right", "--count", "%s...%s" % (REF_LOCAL, REF_REMOTA))
    try:
        frente, atras = s.split()
        return int(frente), int(atras)
    except (AttributeError, ValueError):
        return None, None


def _parado_desde(vault):
    """Data do commit mais antigo que ainda nao subiu. O `ultimo_ok` nao serve para isso:
    puxar da certo mesmo quando o envio falha ha dias."""
    if not _existe(vault, REF_REMOTA):
        return None  # nada subiu ainda: a data do historico nao diz desde quando falha
    faixa = "%s..%s" % (REF_REMOTA, REF_LOCAL)
    datas = [int(d) for d in (_saida(vault, "log", "--format=%ct", faixa) or "").split()]
    return time.strftime(FORMATO, time.localtime(min(datas))) if datas else None


def _res(ok, motivo, **extra):
    r = {"ok": ok, "motivo": motivo, "conflito": [], "credencial": []}
    r.update(extra)
    return r


def _falha(r, motivo):
    if r is None:
        return _res(False, "sem-resposta")
    return _res(False, motivo, detalhe=r[2].strip())


def _travado(vault):
    return os.path.exists(os.path.join(vault, ".git", "index.lock"))


# ------------------------------------------------------------------ puxar

def _garantir_driver(vault):
    """O driver mora no .git/config, que nao viaja com o clone: sem ele, o arquivo que o
    .gitattributes manda manter local cai no merge de texto e trava a sincronizacao."""
    try:
        with io.open(os.path.join(vault, ".gitattributes"), encoding="utf-8") as f:
            if "merge=keep-local" not in f.read():
                return
    except (IOError, OSError):
        return
    if (_saida(vault, "config", "merge.keep-local.driver") or "").strip() != "true":
        _git(vault, PRAZO_LOCAL, "config", "merge.keep-local.name", "mantem a versao desta estacao")
        _git(vault, PRAZO_LOCAL, "config", "merge.keep-local.driver", "true")


def _fora_da_main(vault):
    if (_saida(vault, "symbolic-ref", "-q", "--short", "HEAD") or "").strip() == "main":
        return None
    # O rebase parado solta o HEAD: mandar voltar para a main o deixaria pela metade.
    return _res(False, "rebase-pendente" if operacao_pendente(vault) == "rebase"
                else "fora-da-main")


def _puxar(vault, prazo, espera=ESPERA_INTEGRAR):
    """Fetch fora da trava (so mexe em refs/remotes); merge sob a trava do cofre."""
    fora = _fora_da_main(vault)
    if fora:
        return fora
    if operacao_pendente(vault):
        # Sob a trava, para nao confundir com o merge que outro processo esta fazendo agora. E
        # antes do fetch: sem rede, o aviso mandaria comecar o merge que ja esta aberto.
        _, pendente = com_trava_do_cofre(vault, lambda: operacao_pendente(vault), espera=espera)
        if pendente:
            return _res(False, pendente + "-pendente")
    # Refspec com curinga: num remoto ainda vazio o fetch passa sem erro.
    r = _git(vault, prazo, "fetch", "-q", "--no-tags", "origin",
             "+refs/heads/*:refs/remotes/origin/*")
    if r is None or r[0]:
        return _falha(r, "erro-fetch")
    rodou, r = com_trava_do_cofre(vault, lambda: _integrar(vault), espera=espera)
    return r if rodou else _res(False, "ocupado")


def _integrar(vault):
    fora = _fora_da_main(vault)
    if fora:
        return fora
    if operacao_pendente(vault):
        return _res(False, operacao_pendente(vault) + "-pendente")
    if not _existe(vault, REF_REMOTA):
        return _res(True, "remoto-vazio")
    if not _existe(vault, "HEAD"):
        return _res(False, "sem-commit")
    if _ok(vault, "merge-base", "--is-ancestor", REF_REMOTA, "HEAD"):
        return _res(True, "em-dia")
    if not _ok(vault, "merge-base", "HEAD", REF_REMOTA):
        return _res(False, "historicos-sem-relacao")
    _garantir_driver(vault)
    teste = _git(vault, PRAZO_LOCAL, "merge-tree", "--write-tree", "--name-only",
                 "--no-messages", "-z", "HEAD", REF_REMOTA)
    if teste is None or teste[0] not in (0, 1):
        return _falha(teste, "erro-merge")
    if teste[0] == 1:
        arquivos = []
        for nome in teste[1].split("\0")[1:]:
            if nome and nome not in arquivos:
                arquivos.append(nome)
        return _res(False, "conflito", conflito=arquivos)
    if _travado(vault):
        return _res(False, "index-travado")
    antes = _assinatura_cofre(vault)
    m = _git(vault, PRAZO_LOCAL, "merge", "-q", "--ff", "--no-autostash", "--no-edit", REF_REMOTA)
    if m is None or m[0]:
        if os.path.exists(os.path.join(vault, ".git", "MERGE_HEAD")):
            _git(vault, PRAZO_LOCAL, "merge", "--abort")
            return _falha(m, "conflito-inesperado")
        if m is not None and "would be overwritten" in m[2]:
            return _falha(m, "arvore-suja")
        return _falha(m, "erro-merge")
    _anotar_troca(vault, antes, _assinatura_cofre(vault))
    return _res(True, "puxado")


# ------------------------------------------------------------------ credencial

class VarreduraFalhou(Exception):
    pass


def _caminho_do_diff(alvo):
    alvo = alvo.rstrip("\t")
    if alvo.startswith('"') and alvo.endswith('"'):
        alvo = alvo[1:-1].replace('\\"', '"').replace("\\t", "\t").replace("\\\\", "\\")
    return alvo[2:] if alvo.startswith("b/") else None


def _linhas_adicionadas(vault, commit):
    """(arquivo, numero da linha, texto) de cada linha que o commit acrescenta. No merge,
    o --remerge-diff mostra so o que a resolucao escreveu alem do merge automatico."""
    r = _git(vault, PRAZO_LOCAL, "show", "--format=", *(DIFF_FIXO + ("--remerge-diff", commit)))
    if r is None or r[0]:
        raise VarreduraFalhou(commit)
    return _ler_adicionadas(r[1])


def _ler_adicionadas(diff):
    arquivo, numero, cabecalho = None, 0, False
    # So \n: o splitlines quebra tambem em U+2028, \r e outros, e o resto da linha perderia o +.
    for linha in diff.split("\n"):
        if linha.startswith("diff --git "):
            arquivo, cabecalho = None, True
        elif cabecalho and linha.startswith("+++ "):
            arquivo = _caminho_do_diff(linha[4:])
            if arquivo is None and linha[4:].strip() != "/dev/null":
                raise VarreduraFalhou(linha[4:])
        elif linha.startswith("@@"):
            cabecalho = False
            m = re.search(r"\+(\d+)", linha)
            numero = int(m.group(1)) if m else 0
        elif not cabecalho and linha.startswith("+") and arquivo:
            yield arquivo, numero, linha[1:]
            numero += 1


def _tipo_na_linha(texto):
    """O NUL pode ser metade de um caractere UTF-16 (tirar) ou o fim de um texto dentro de um
    arquivo binario (separar): procura dos dois jeitos, e dos dois juntos."""
    formas = [texto]
    if "\0" in texto:
        formas += [texto.replace("\0", ""), re.sub("\0{2,}", " ", texto).replace("\0", "")]
    return next((t for t in map(tipo_de_credencial, formas) if t), None)


def credenciais_pendentes(vault, local=REF_LOCAL):
    """Credencial nos commits que ainda nao subiram, commit a commit, sem o valor."""
    faixa = "%s..%s" % (REF_REMOTA, local) if _existe(vault, REF_REMOTA) else local
    lista = _saida(vault, "rev-list", "--reverse", faixa)
    if lista is None:
        raise VarreduraFalhou(faixa)
    liberados = set(ler_estado()["liberados"])
    achados = []
    for c in lista.split():
        if c in liberados:
            continue
        for arquivo, numero, texto in _linhas_adicionadas(vault, c):
            tipo = _tipo_na_linha(texto)
            if tipo:
                achados.append({"commit": c, "arquivo": arquivo, "linha": numero, "tipo": tipo})
    return achados


def arquivos_com_marcador(vault, local=REF_LOCAL):
    """Arquivos que subiriam com marcador de conflito. Olha o resultado, e nao commit a commit:
    corrigir num commit novo basta."""
    if not _existe(vault, REF_REMOTA):
        return []
    r = _git(vault, PRAZO_LOCAL, "diff", *(DIFF_FIXO + (REF_REMOTA, local)))
    if r is None or r[0]:
        raise VarreduraFalhou("marcador")
    achados = {}
    for arquivo, _, texto in _ler_adicionadas(r[1]):
        texto = texto.replace("\0", "").lstrip("\ufeff\ufffd")  # o BOM vem antes do marcador
        if texto.startswith(("<<<<<<< ", ">>>>>>> ")):
            achados.setdefault(arquivo, set()).add(texto[0])
    return sorted(a for a, lados in achados.items() if len(lados) == 2)


# ------------------------------------------------------------------ enviar

def _commitar_o_que_ficou(vault, commitar):
    """O commit do fim de turno pode ter pulado por esperar a trava: leva agora. Devolve se
    ainda sobrou nota sem commit, ou None quando nao da para saber."""
    try:
        com_trava_do_cofre(vault, commitar, espera=ESPERA_INTEGRAR)
    except Exception:
        registrar_erro("sincronizar.py")
    resta = _saida(vault, "status", "--porcelain", "--untracked-files=normal")
    return None if resta is None else bool(resta.strip())


def _enviar(vault, prazo):
    detalhe, anterior = "", ler_estado()["ultimo_erro"] or {}
    demorou = anterior.get("acao") == "enviar" and anterior.get("motivo") == "sem-resposta"
    prazo_push = PRAZO_PRIMEIRO_ENVIO if demorou else prazo
    if demorou:
        prazo = max(prazo, PRAZO_BUSCA_LENTA)
    for _ in range(3):
        p = _puxar(vault, prazo)
        if not p["ok"]:
            return p
        if not _existe(vault, REF_LOCAL):
            return _res(False, "sem-commit")
        # O commit e fixado antes da varredura e e ele que sobe: o que outra sessao commitar
        # daqui em diante fica para o proximo envio, que o examina.
        local = (_saida(vault, "rev-parse", REF_LOCAL) or "").strip()
        if not local:
            return _res(False, "erro-varredura")
        try:
            achados = credenciais_pendentes(vault, local)
            marcados = arquivos_com_marcador(vault, local)
        except (VarreduraFalhou, MemoryError):  # anexo gigante: sem isto, pararia sem aviso
            return _res(False, "erro-varredura")
        if achados:
            return _res(False, "credencial", credencial=achados, marcador=marcados)
        if marcados:
            return _res(False, "marcador", marcador=marcados)
        if _existe(vault, REF_REMOTA) and local == (_saida(vault, "rev-parse", REF_REMOTA) or "").strip():
            return _res(True, "em-dia")
        # Ref de destino explicita: so a main.
        if not _existe(vault, REF_REMOTA):
            prazo_push = PRAZO_PRIMEIRO_ENVIO
        r = _git(vault, prazo_push, "push", "-q", "--no-follow-tags", "origin",
                 "%s:refs/heads/main" % local)
        if r is None:
            return _res(False, "sem-resposta")
        if r[0] == 0:
            return _res(True, "enviado")
        detalhe = r[2].strip()
        if not re.search(r"fetch first|non-fast-forward", r[2]):
            return _falha(r, "erro-push")
    return _res(False, "push-recusado", detalhe=detalhe)


def _registrado(vault, r, envio=False, sujo=None):
    if r["motivo"] != "ocupado":
        _registrar(vault, r, envio, sujo)
    return r


def puxar(vault, prazo=PRAZO_PUXAR, espera=ESPERA_PUXAR):
    r = _puxar(vault, prazo, espera)
    # Quem commitou a mao resolveu a nota parada; nota ainda por commitar nao diz nada aqui.
    limpo = _saida(vault, "status", "--porcelain", "--untracked-files=normal") == ""
    return _registrado(vault, r, sujo=False if limpo else None)


def enviar(vault, prazo=PRAZO_ENVIAR, commitar=None):
    sujo = _commitar_o_que_ficou(vault, commitar) if commitar else False
    return _registrado(vault, _enviar(vault, prazo), envio=True, sujo=sujo)


def _arquivo_puxado(vault):
    return sc_common.arquivo_trava(vault, "puxado")[:-len(".lock")]


def _puxado_agora(vault):
    try:
        return time.time() - os.path.getmtime(_arquivo_puxado(vault)) < VALIDADE_PUXADO
    except OSError:
        return False


def puxar_uma_vez(cfg):
    """Inicio de sessao, em qualquer ferramenta. Nunca levanta: sem rede, a sessao abre com
    as notas que ja estao no disco."""
    try:
        vault = (cfg or {}).get("vault")
        if not vault or not sincronizacao_ligada(cfg) or desligada("segundo-cerebro"):
            return
        if _puxado_agora(vault):
            return
        token = tomar_trava(vault, "puxar", ESPERA_PUXADO, TRAVA_PUXAR_VELHA)
        if token is None:
            return
        try:
            if _puxado_agora(vault):
                return
            try:
                executar("--puxar", cfg)
            finally:
                # Tambem na falha: sem rede, cada parte gastaria o prazo inteiro de novo.
                with io.open(_arquivo_puxado(vault), "w", encoding="utf-8") as f:
                    f.write(time.strftime(FORMATO))
        finally:
            soltar_trava(vault, token, "puxar")
    except Exception:
        registrar_erro("sincronizar.py")


# ------------------------------------------------------------------ aviso

ARQUIVOS_NO_AVISO = 5
TERMINAR = ("Termine com o usuario. Arquivos que faltam:\n`{git} -c core.quotepath=false diff --name-only --diff-filter=U`\n"
            "Em cada um, grave a versao escolhida, sem sobrar `<<<<<<<` nem `>>>>>>>`, e marque com\n"
            "`{git} add -- '<arquivo>'` (nunca `add -A`: levaria os que faltam). No fim:\n")
SEM_ABORT = "Nao use --abort: descarta tambem as notas editadas depois que isto parou."
# Todo comando leva a pasta: o agente roda de dentro do projeto, e sem ela mesclaria ou
# trocaria a branch do repositorio de trabalho.
PRECISA_DE_ALGUEM = {
    "merge-pendente": "alguem comecou um merge no cofre e nao terminou; ate la, nenhuma nota e\n"
                      "commitada. " + TERMINAR + "`{git} commit --no-edit`.\n" + SEM_ABORT,
    "rebase-pendente": "alguem comecou um rebase no cofre e nao terminou; ate la, nenhuma nota e\n"
                       "commitada. " + TERMINAR + "`{git} -c core.editor=true rebase --continue`.\n"
                       + SEM_ABORT,
    "fora-da-main": "o cofre esta em outra branch, e so a main e sincronizada. Volte com\n"
                    "`{git} switch main` depois de conferir com o usuario por que saiu dela.",
    "origin-diferente": "a pasta do cofre nao tem um `origin` igual ao `remoto_cofre` do\n"
                        "config.json; nada sobe nem desce ate os dois serem iguais.",
    "historicos-sem-relacao": "o cofre e o remoto nao tem commit em comum. Nada sera mesclado; o\n"
                              "usuario precisa dizer qual dos dois historicos vale. Se este cofre so tem o\n"
                              "esqueleto, `python instalar.py --aplicar`, na pasta do kit, traz o conteudo\n"
                              "do repositorio; se tem nota, ele recusa e diz qual.",
}


def _aspas(texto):
    """Aspas simples valem no bash e no PowerShell, e nenhum dos dois expande `$` dentro."""
    # As aspas tipograficas tambem fecham a string no PowerShell.
    return '"%s"' % texto if re.search("['\u2018-\u201b]", texto) else "'%s'" % texto


def _passou(quando, agora, limite=UM_DIA):
    try:
        return agora - time.mktime(time.strptime(quando, FORMATO)) > limite
    except (TypeError, ValueError):
        return False


def _lista_curta(itens):
    linhas = ["  - " + i for i in itens[:ARQUIVOS_NO_AVISO]]
    if len(itens) > ARQUIVOS_NO_AVISO:
        linhas.append("  - e mais %d" % (len(itens) - ARQUIVOS_NO_AVISO))
    return "\n".join(linhas)


def aviso_sincronizacao(estado, vault, agora=None):
    """Bloco para o contexto da sessao, ou vazio quando nao ha o que dizer."""
    return _bloco(pendencias(estado, vault, agora))


def pendencias(estado, vault, agora=None, script=None):
    """Lista de "TITULO: o que houve e o que fazer". `script` e o caminho deste arquivo nos
    comandos sugeridos: o --doctor importa a copia do kit e fala da instalada."""
    script = script or os.path.abspath(__file__)
    agora = agora or time.time()
    motivo = estado.get("motivo")
    comando = "git -C " + _aspas(vault)
    if motivo in ("merge-pendente", "rebase-pendente"):
        return ["PARADA: " + PRECISA_DE_ALGUEM[motivo].replace("{git}", comando)]
    itens = []
    if estado.get("conflito"):
        itens.append(
            "CONFLITO: a mesma nota mudou nas duas estacoes. Nada foi mesclado e o envio esta\n"
            "parado. Mostre os dois lados ao usuario, um arquivo por vez, e deixe a escolha com\n"
            "ele. Para juntar: `{git} merge origin/main`. ".replace("{git}", comando)
            + (TERMINAR + "`{git} commit --no-edit`.\nOs dois lados de cada um:\n").replace(
                "{git}", comando)
            + _lista_curta(["%s diff main origin/main -- %s" % (comando, _aspas(a))
                            for a in estado["conflito"]]))
    if estado.get("credencial"):
        itens.append(
            "CREDENCIAL: o envio esta parado porque um commit do cofre parece ter uma.\n"
            + _lista_curta(["%s:%s (%s), commit %s" % (a.get("arquivo"), a.get("linha"),
                                                     a.get("tipo"), a.get("commit"))
                            for a in estado["credencial"]])
            + "\nSe for real, apagar a linha num commit novo nao basta: ela continua no historico,\n"
              "que ainda nao subiu e pode ser refeito com o usuario; a credencial deve ser trocada.\n"
              "Se o usuario confirmar que e engano:\n"
            + _lista_curta(['python "%s" --liberar %s' % (script, c)
                            for c in dict.fromkeys(a.get("commit") for a in estado["credencial"])]))
    if estado.get("marcador"):
        itens.append("MARCADOR DE CONFLITO: o envio esta parado porque estas notas foram commitadas\n"
                     "com `<<<<<<<` e `>>>>>>>`. Escolha com o usuario o texto que vale e regrave; se\n"
                     "for um exemplo dentro da nota, recue a linha com um espaco.\n"
                     + _lista_curta(estado["marcador"]))
    if motivo in PRECISA_DE_ALGUEM:
        itens.append("PARADA: " + PRECISA_DE_ALGUEM[motivo].replace("{git}", comando))
    elif not itens:
        erro = estado.get("ultimo_erro") or {}
        causa = "\nUltima falha: %s em %s. %s" % (
            erro.get("motivo"), erro.get("quando"),
            " ".join((erro.get("detalhe") or "").split())[:200]) if erro else ""
        if erro and motivo == erro.get("motivo") and (
                not estado.get("ultimo_ok") or _passou(estado["ultimo_ok"], agora)):
            desde = "desde " + estado["ultimo_ok"] if estado.get("ultimo_ok") else "ate agora"
            itens.append("SEM SINCRONIZAR %s: as notas da outra estacao podem faltar nos\n"
                         "indices abaixo.%s" % (desde, causa))
        else:
            falhou = erro.get("acao") == "enviar"
            desde = estado.get("parado_desde") or (erro.get("desde") if falhou else None)
            if _passou(desde, agora, UM_DIA if falhou else ATRASO_SEM_FALHA):
                itens.append("ENVIO ATRASADO: ha nota desde %s que nao subiu para o remoto.%s"
                             % (desde, causa))
    if _passou(estado.get("sujo_desde"), agora):
        itens.append(
            "NOTA SEM COMMIT desde %s: o commit automatico do cofre nao consegue gravar. Se\n"
            "existir %s e nenhum programa estiver usando o cofre, o usuario pode apagar esse\n"
            "arquivo." % (estado["sujo_desde"], os.path.join(vault, ".git", "index.lock")))
    return itens


def _bloco(itens):
    if not itens:
        return ""
    return ("\n== SINCRONIZACAO DO COFRE ==\nConte isto ao usuario no comeco da resposta. Nao "
            "resolva sozinho.\n" + "\n".join(itens) + "\n")


def _um_envio_por_vez(vault, func):
    token = tomar_trava(vault, "envio")
    if token is None:
        fila = tomar_trava(vault, "fila")
        if fila is None:
            return _res(False, "na-fila")
        try:
            token = tomar_trava(vault, "envio", ESPERA_FILA)
        finally:
            soltar_trava(vault, fila, "fila")
        if token is None:
            return _res(False, "ocupado")
    # Renovada enquanto este processo vive: so a trava de um envio morto envelhece.
    fim = threading.Event()

    def renova():
        while not fim.wait(RENOVAR_A_CADA):
            renovar_trava(vault, "envio")
    renovador = threading.Thread(target=renova, daemon=True)
    renovador.start()
    try:
        return func()
    finally:
        fim.set()
        renovador.join()
        soltar_trava(vault, token, "envio")


def _liberar(vault, commit):
    sha = (_saida(vault, "rev-parse", "--verify", "-q", commit + "^{commit}") or "").strip()
    if not sha:
        return _res(False, "commit-inexistente")

    def muda(estado):
        if sha not in estado["liberados"]:
            estado["liberados"].append(sha)
        estado["credencial"] = [a for a in estado["credencial"] if a.get("commit") != sha]
    _mudar_estado(vault, muda)
    return _res(True, "liberado")


def liberar(vault, commit):
    rodou, r = com_trava_do_cofre(vault, lambda: _liberar(vault, commit), espera=ESPERA_LIBERAR)
    return r if rodou else _res(False, "ocupado")


def _mesmo_remoto(a, b):
    def norm(u):
        u = (u or "").strip().rstrip("/\\")
        if os.path.isabs(u):
            return os.path.normcase(os.path.normpath(u))
        return re.sub(r"\.git$", "", u)
    return norm(a) == norm(b)


def executar(acao, cfg, *args):
    cfg = cfg or {}
    vault = cfg.get("vault")
    if not vault or not sincronizacao_ligada(cfg):
        return _res(False, "desligada")
    if acao == "--liberar" and args:
        return liberar(vault, args[0])
    # O valor gravado, e nao o `remote get-url`: este aplica o `insteadOf` da maquina.
    origin = (_saida(vault, "config", "--get", "remote.origin.url") or "").strip()
    if not _mesmo_remoto(origin, cfg["remoto_cofre"]):
        return _registrado(vault, _res(False, "origin-diferente"), envio=acao == "--enviar")
    if acao == "--enviar":
        commitar = None
        if cfg.get("commit_automatico", True):
            from stop import _commit
            commitar = lambda: _commit(vault, "envio")  # noqa: E731
        return _um_envio_por_vez(vault, lambda: enviar(vault, commitar=commitar))
    if acao == "--puxar":
        return puxar(vault)
    return _res(False, "acao-desconhecida")


def main(argv):
    try:
        r = executar(argv[0] if argv else "", load_config(), *argv[1:])
    except Exception:
        registrar_erro("sincronizar.py")
        return 0
    print(r["motivo"])  # quem le e a pessoa; o hook roda com a saida descartada
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
