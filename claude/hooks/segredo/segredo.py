# -*- coding: utf-8 -*-
"""Guarda token ou senha fora do chat e entrega o valor so ao comando que precisa dele.

    segredo.py guardar NOME [--producao]   pede o valor com digitacao oculta, no seu terminal
    segredo.py usar NOME -- comando        roda o comando com o valor na variavel NOME
    segredo.py listar                      mostra so os nomes
    segredo.py apagar NOME

Cifra com a DPAPI do Windows (so o mesmo usuario, na mesma maquina, abre), em
~/.dev-ai-setup/segredos. Serve para token de teste ou de baixo risco: tira o valor do chat, do
codigo e do git, mas nao protege contra o agente, que roda com o mesmo usuario. O script nunca
mostra o valor; se o comando filho mostrar, o script nao tem como impedir.
So biblioteca padrao e Python 3.9.
"""
import base64
import ctypes
import getpass
import io
import json
import os
import re
import shutil
import subprocess
import sys

# Fora do AppData de proposito: app empacotado (MSIX), como o Claude desktop, grava la numa copia
# propria que o terminal do usuario nao ve. A guarda repete este caminho.
PASTA = os.path.join(os.path.expanduser("~"), ".dev-ai-setup", "segredos")

NOME_VALIDO = re.compile(r"[A-Z][A-Z0-9_]{0,63}")
NOMES_RECUSADOS = re.compile(
    r"CON|PRN|AUX|NUL|COM\d|LPT\d"
    r"|PATH|PATHEXT|COMSPEC|SYSTEMROOT|SYSTEMDRIVE|WINDIR|TEMP|TMP|HOME|USERPROFILE|USERNAME"
    r"|APPDATA|LOCALAPPDATA|PROGRAMDATA|PYTHONPATH|PYTHONHOME|NODE_OPTIONS|PSMODULEPATH")
# a variavel de ambiente do Windows vai ate 32767, contando nome, "=" e o nulo do fim
TAMANHO_MAXIMO = 32000
CONTROLE = re.compile(r"[\x00-\x1f\x7f]")

ERRO_USO = 2
ERRO_NAO_EXECUTAVEL = 126
ERRO_NAO_ENCONTRADO = 127


class Erro(Exception):
    """Falha com mensagem pronta. A mensagem nunca leva o valor nem argumento a mais: quem erra o
    comando pode ter digitado o proprio token nele."""

    def __init__(self, texto, codigo=1):
        Exception.__init__(self, texto)
        self.codigo = codigo


# ------------------------------------------------------------------ DPAPI

class _Blob(ctypes.Structure):
    _fields_ = [("tamanho", ctypes.c_uint32), ("dados", ctypes.c_void_p)]


def _dpapi(funcao, dados):
    sem_janela = 0x1
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    memoria = ctypes.create_string_buffer(dados, len(dados))
    entrada = _Blob(len(dados), ctypes.addressof(memoria))
    saida = _Blob()
    if not getattr(crypt32, funcao)(ctypes.byref(entrada), None, None, None, None,
                                    ctypes.c_uint32(sem_janela), ctypes.byref(saida)):
        raise OSError("DPAPI recusou (erro %d do Windows)" % ctypes.get_last_error())
    try:
        return ctypes.string_at(saida.dados, saida.tamanho)
    finally:
        kernel32.LocalFree(saida.dados)


def cifrar(valor):
    return _dpapi("CryptProtectData", valor.encode("utf-8"))


def decifrar(dados):
    return _dpapi("CryptUnprotectData", dados).decode("utf-8")


# ------------------------------------------------------------------ arquivos

def conferir_nome(nome):
    if not NOME_VALIDO.fullmatch(nome) or NOMES_RECUSADOS.fullmatch(nome):
        raise Erro("nome invalido. Use so letras maiusculas sem acento, numeros e _, comecando "
                   "por letra (ex.: API_TOKEN). Ele vira o nome da variavel de ambiente, entao "
                   "nomes do sistema, como PATH e CON, sao recusados.", ERRO_USO)
    return nome


def arquivo_de(nome):
    return os.path.join(PASTA, conferir_nome(nome) + ".json")


def conferir_pasta():
    """Recusa pasta que sincroniza ou que pode ir para um commit."""
    real = os.path.realpath(PASTA)
    nuvens = [os.path.normcase(os.path.realpath(os.environ[v]))
              for v in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial") if os.environ.get(v)]
    atual = real
    while True:
        if (os.path.normcase(atual) in nuvens
                or os.path.basename(atual).lower().startswith("onedrive")):
            raise Erro("a pasta %s fica dentro do OneDrive; nada foi gravado." % PASTA)
        if os.path.exists(os.path.join(atual, ".git")):
            raise Erro("a pasta %s fica dentro do repositorio git %s; nada foi gravado."
                       % (PASTA, atual))
        acima = os.path.dirname(atual)
        if acima == atual:
            return
        atual = acima


def ler_registro(nome):
    caminho = arquivo_de(nome)
    if not os.path.isfile(caminho):
        raise Erro("nao ha segredo com esse nome. Veja os nomes com: listar")
    try:
        with io.open(caminho, encoding="utf-8") as f:
            registro = json.load(f)
        return {"producao": bool(registro["producao"]),
                "dado": base64.b64decode(registro["dado"], validate=True)}
    except PermissionError:
        raise Erro("sem permissao para ler o arquivo do segredo.")
    except (OSError, ValueError, KeyError, TypeError):
        raise Erro("o arquivo do segredo esta danificado. Apague e guarde de novo.")


def gravar_registro(nome, dado, producao):
    os.makedirs(PASTA, exist_ok=True)
    destino = arquivo_de(nome)
    provisorio = destino + ".tmp"
    with io.open(provisorio, "w", encoding="utf-8") as f:
        json.dump({"versao": 1, "producao": producao,
                   "dado": base64.b64encode(dado).decode("ascii")}, f)
    os.replace(provisorio, destino)


# ------------------------------------------------------------------ terminal

def tem_terminal():
    """Se a entrada e um console de verdade. O isatty() nao serve: no Windows ele responde True
    para o NUL, que e a entrada dos comandos rodados por agente."""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.GetStdHandle.restype = ctypes.c_void_p
    kernel32.GetConsoleMode.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    entrada_padrao = ctypes.c_uint32(-10 & 0xFFFFFFFF)
    modo = ctypes.c_uint32()
    return bool(kernel32.GetConsoleMode(kernel32.GetStdHandle(entrada_padrao),
                                        ctypes.byref(modo)))


def exigir_terminal():
    if not tem_terminal():
        raise Erro("guardar so roda num terminal interativo, com voce digitando o valor. Abra o "
                   "PowerShell (o Git Bash nao serve) e rode o comando la. Nao cole o valor no "
                   "chat.", ERRO_USO)


def pedir_valor():
    valor = getpass.getpass("Valor (nao aparece na tela): ")
    if not valor:
        raise Erro("valor vazio; nada foi gravado.", ERRO_USO)
    if CONTROLE.search(valor):
        raise Erro("o valor veio com caractere de controle; nada foi gravado. No console antigo o "
                   "Ctrl+V entra como caractere: cole com o botao direito do mouse.", ERRO_USO)
    if len(valor) > TAMANHO_MAXIMO:
        raise Erro("valor longo demais para uma variavel de ambiente; nada foi gravado.", ERRO_USO)
    return valor


# ------------------------------------------------------------------ acoes

def guardar(args):
    producao = "--producao" in args
    nomes = [a for a in args if a != "--producao"]
    if len(nomes) != 1:
        raise Erro("uso: guardar NOME [--producao]. O valor nunca vai no comando: ele e pedido "
                   "depois, sem aparecer na tela. Se voce digitou o valor aqui, ele ficou no "
                   "historico do terminal: troque o token.", ERRO_USO)
    nome = conferir_nome(nomes[0])
    exigir_terminal()
    conferir_pasta()
    if os.path.exists(arquivo_de(nome)):
        try:
            # trocar o valor nao pode rebaixar um segredo de producao sem querer
            producao = producao or ler_registro(nome)["producao"]
        except Erro:
            producao = True
        if input("%s ja existe. Trocar o valor? [s/N] " % nome).strip().lower() not in ("s", "sim"):
            print("Nada foi gravado.")
            return 1
    gravar_registro(nome, cifrar(pedir_valor()), producao)
    print("Guardado: %s%s" % (nome, " (producao)" if producao else ""))
    return 0


def codigo_de_saida(codigo):
    """O Windows devolve codigo de 32 bits sem sinal (0xC000013A no Ctrl+C) e o sys.exit so
    repassa o que cabe num inteiro com sinal."""
    return codigo - (1 << 32) if codigo >= 1 << 31 else codigo


def rodar(comando, ambiente):
    # o CreateProcess so acha .exe pelo nome; npm, az e afins sao .cmd
    programa = shutil.which(comando[0], path=ambiente.get("PATH"))
    if not programa:
        raise Erro("comando nao encontrado depois do --.", ERRO_NAO_ENCONTRADO)
    try:
        filho = subprocess.Popen([programa] + comando[1:], env=ambiente)
    except (OSError, ValueError):
        raise Erro("o Windows nao conseguiu iniciar o comando.", ERRO_NAO_EXECUTAVEL)
    while True:
        try:
            return codigo_de_saida(filho.wait())
        except KeyboardInterrupt:
            # o Ctrl+C chega aos dois; quem decide o codigo de saida e o filho
            continue


def usar(args):
    if len(args) < 3 or args[1] != "--":
        raise Erro("uso: usar NOME -- comando [argumentos]", ERRO_USO)
    nome = conferir_nome(args[0])
    registro = ler_registro(nome)
    try:
        valor = decifrar(registro["dado"])
    except (OSError, ValueError):
        raise Erro("o Windows nao abriu o segredo. So o usuario que guardou, nesta maquina, "
                   "consegue. No Codex com o sandbox elevated o comando roda com outro usuario: "
                   "peca aprovacao para rodar este comando fora do sandbox.")
    ambiente = dict(os.environ)
    ambiente[nome] = valor
    return rodar(args[2:], ambiente)


def listar(args):
    if args:
        raise Erro("uso: listar", ERRO_USO)
    arquivos = sorted(os.listdir(PASTA)) if os.path.isdir(PASTA) else []
    nomes = [a[:-5] for a in arquivos if a.endswith(".json") and NOME_VALIDO.fullmatch(a[:-5])]
    if not nomes:
        print("Nenhum segredo guardado.")
    for nome in nomes:
        try:
            marca = " (producao)" if ler_registro(nome)["producao"] else ""
        except Erro:
            marca = " (danificado)"
        print(nome + marca)
    return 0


def apagar(args):
    if len(args) != 1:
        raise Erro("uso: apagar NOME", ERRO_USO)
    caminho = arquivo_de(args[0])
    if not os.path.isfile(caminho):
        raise Erro("nao ha segredo com esse nome. Veja os nomes com: listar")
    os.remove(caminho)
    print("Apagado: %s" % args[0])
    return 0


ACOES = {"guardar": guardar, "usar": usar, "listar": listar, "apagar": apagar}


def main(argv):
    if argv in (["-h"], ["--help"]):
        print(__doc__.strip())
        return 0
    if not argv or argv[0] not in ACOES:
        raise Erro("acoes: guardar, usar, listar, apagar. Detalhes com --help.", ERRO_USO)
    if os.name != "nt":
        raise Erro("por enquanto so funciona no Windows (usa a DPAPI). Nada foi gravado.", ERRO_USO)
    return ACOES[argv[0]](argv[1:])


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except Erro as erro:
        sys.stderr.write("segredo: %s\n" % erro)
        sys.exit(erro.codigo)
    except KeyboardInterrupt:
        sys.stderr.write("\nsegredo: cancelado.\n")
        sys.exit(130)
    except Exception as erro:
        # sem traceback nem texto: a mensagem de uma excecao pode citar o valor
        sys.stderr.write("segredo: erro inesperado (%s).\n" % type(erro).__name__)
        sys.exit(1)
