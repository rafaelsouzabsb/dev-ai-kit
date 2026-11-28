# -*- coding: utf-8 -*-
"""O que muda entre Windows, macOS e Linux: pastas de configuracao, Obsidian, CLI do
Copilot e o lancador dos hooks. O resto do instalador nao testa o sistema.

As funcoes recebem o sistema, a home e o ambiente para os testes simularem os tres.
"""
import os
import shutil
import subprocess
import sys

WINDOWS, MAC, LINUX = "windows", "mac", "linux"
OBSIDIAN_FLATPAK = "md.obsidian.Obsidian"


def atual():
    if os.name == "nt":
        return WINDOWS
    return MAC if sys.platform == "darwin" else LINUX


def _ctx(sistema, home, env):
    return (sistema or atual(), home or os.path.expanduser("~"),
            os.environ if env is None else env)


def config_de_apps(sistema=None, home=None, env=None):
    """Onde apps de desktop (VS Code, Obsidian) guardam a configuracao do usuario."""
    sistema, home, env = _ctx(sistema, home, env)
    if sistema == WINDOWS:
        return env.get("APPDATA") or os.path.join(home, "AppData", "Roaming")
    if sistema == MAC:
        return os.path.join(home, "Library", "Application Support")
    return env.get("XDG_CONFIG_HOME") or os.path.join(home, ".config")


def vscode_settings(sistema=None, home=None, env=None):
    return os.path.join(config_de_apps(sistema, home, env), "Code", "User", "settings.json")


def obsidian_registro(sistema=None, home=None, env=None):
    """obsidian.json, a lista de cofres do Obsidian."""
    sistema, home, env = _ctx(sistema, home, env)
    padrao = os.path.join(config_de_apps(sistema, home, env), "obsidian")
    if sistema == LINUX:
        # flatpak e snap isolam a configuracao numa pasta propria
        for pasta in (os.path.join(home, ".var", "app", OBSIDIAN_FLATPAK, "config", "obsidian"),
                      os.path.join(home, "snap", "obsidian", "current", ".config", "obsidian")):
            if os.path.isdir(pasta) and not os.path.isdir(padrao):
                return os.path.join(pasta, "obsidian.json")
    return os.path.join(padrao, "obsidian.json")


def obsidian_exe(sistema=None, home=None, env=None):
    sistema, home, env = _ctx(sistema, home, env)
    if sistema == WINDOWS:
        for base in (env.get("LOCALAPPDATA"), env.get("ProgramFiles")):
            if base:
                for p in (os.path.join(base, "Programs", "Obsidian", "Obsidian.exe"),
                          os.path.join(base, "Obsidian", "Obsidian.exe")):
                    if os.path.isfile(p):
                        return p
        return None
    if sistema == MAC:
        for p in ("/Applications/Obsidian.app", os.path.join(home, "Applications", "Obsidian.app")):
            if os.path.isdir(p):
                return p
        return None
    for p in (os.path.join(home, ".local", "share", "flatpak", "app", OBSIDIAN_FLATPAK),
              os.path.join("/var/lib/flatpak/app", OBSIDIAN_FLATPAK)):
        if os.path.isdir(p):
            return p
    return shutil.which("obsidian", path=env.get("PATH"))


def obsidian_aberto(sistema=None):
    sistema = sistema or atual()
    try:
        if sistema == WINDOWS:
            out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq Obsidian.exe", "/NH"],
                                 capture_output=True, text=True).stdout
            return "obsidian.exe" in out.lower()
        return subprocess.run(["pgrep", "-i", "-x", "obsidian"], stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL).returncode == 0
    except Exception:
        return False


def instalador_obsidian(sistema=None):
    """(rotulo, comando) para instalar o Obsidian, ou (rotulo, None) quando e manual."""
    sistema = sistema or atual()
    if sistema == WINDOWS and shutil.which("winget"):
        return "winget", [shutil.which("winget"), "install", "-e", "--id", "Obsidian.Obsidian",
                          "--source", "winget"]
    if sistema == MAC and shutil.which("brew"):
        return "brew", [shutil.which("brew"), "install", "--cask", "obsidian"]
    return "baixe em https://obsidian.md", None


def _winget(pacote):
    return ("winget", ["install", "-e", "--id", pacote, "--source", "winget"])


# Por dependencia e sistema, os gerenciadores na ordem de preferencia. No Homebrew a CLI
# do Copilot e o cask copilot-cli: o formula "copilot" e outro programa.
PACOTES = {
    "claude": {WINDOWS: [_winget("Anthropic.ClaudeCode")],
               MAC: [("brew", ["install", "--cask", "claude-code"])],
               LINUX: [("npm", ["install", "-g", "@anthropic-ai/claude-code"])]},
    "copilot": {WINDOWS: [_winget("GitHub.Copilot")],
                MAC: [("brew", ["install", "--cask", "copilot-cli"])],
                LINUX: [("npm", ["install", "-g", "@github/copilot"])]},
    "node": {WINDOWS: [_winget("OpenJS.NodeJS.LTS")],
             MAC: [("brew", ["install", "node"])],
             LINUX: []},
}
NOMES = {"claude": "CLI do Claude", "copilot": "CLI do Copilot", "node": "Node"}
# pede a senha de administrador; o kit so mostra o comando oficial
HOMEBREW = ('/bin/bash -c "$(curl -fsSL '
            'https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"')


def instalacao(nome, sistema=None, achar=shutil.which):
    """(comando para mostrar, argv para rodar) que instala a dependencia.

    argv e None quando o gerenciador nao esta instalado; os dois sao None quando nao ha
    jeito automatico neste sistema (Node no Linux, que varia por distribuicao).
    """
    opcoes = PACOTES[nome].get(sistema or atual(), [])
    for gerenciador, args in opcoes:
        exe = achar(gerenciador)
        if exe:
            return " ".join([gerenciador] + args), [exe] + args
    if opcoes:
        gerenciador, args = opcoes[0]
        return " ".join([gerenciador] + args), None
    return None, None


def dica_copilot_cli(sistema=None):
    return instalacao("copilot", sistema, achar=lambda _: None)[0]


def path_do_registro():
    """Pastas do PATH gravadas no registro (usuario e maquina), ja expandidas."""
    import winreg
    chaves = ((winreg.HKEY_CURRENT_USER, "Environment"),
              (winreg.HKEY_LOCAL_MACHINE,
               r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"))
    pastas = []
    for raiz, caminho in chaves:
        try:
            with winreg.OpenKey(raiz, caminho) as k:
                valor = winreg.QueryValueEx(k, "Path")[0]
        except OSError:
            continue
        pastas += [os.path.expandvars(p) for p in valor.split(";") if p]
    return pastas


def path_atualizado(atual_path, sistema=None, registro=None):
    """PATH deste processo com as pastas que um instalador acabou de registrar.

    No Windows o winget grava o PATH no registro, e so terminais abertos depois o veem.
    As pastas novas entram no fim, para nao passar na frente das que ja estavam.
    """
    if (sistema or atual()) != WINDOWS:
        return atual_path
    try:
        novas = registro() if registro else path_do_registro()
    except Exception:
        return atual_path
    pastas = [p for p in atual_path.split(os.pathsep) if p]
    vistas = {os.path.normcase(p.rstrip("\\/")) for p in pastas}
    for p in novas:
        chave = os.path.normcase(p.rstrip("\\/"))
        if chave not in vistas:
            vistas.add(chave)
            pastas.append(p)
    return os.pathsep.join(pastas)


def cofre_padrao(sistema=None, home=None):
    sistema, home, _ = _ctx(sistema, home, {})
    if sistema == WINDOWS:
        return "D:/Dev/AI/segundo-cerebro"
    return os.path.join(home, "segundo-cerebro").replace("\\", "/")


def nome_lancador(sistema=None):
    return "executar.cmd" if (sistema or atual()) == WINDOWS else "executar.sh"


def texto_lancador(python, sistema=None):
    """Roda o script do hook passado como argumento com o Python desta maquina.

    Guardar o caminho absoluto evita os atalhos que nao rodam nada: o python da
    Microsoft Store no Windows, o python3 do macOS sem as Command Line Tools.
    """
    if (sistema or atual()) == WINDOWS:
        return ("@echo off\r\n"
                "rem Gerado pelo dev-ai-setup. Roda o script do hook passado como argumento.\r\n"
                'set "PY=%s"\r\n'
                'if not exist "%%PY%%" set "PY=py"\r\n'
                '"%%PY%%" "%%~dp0%%~1" %%2 %%3 %%4 %%5 %%6 %%7 %%8 %%9\r\n'
                "exit /b %%ERRORLEVEL%%\r\n" % python)
    return ("#!/bin/sh\n"
            "# Gerado pelo dev-ai-setup. Roda o script do hook passado como argumento.\n"
            'PY="%s"\n'
            '[ -x "$PY" ] || PY=$(command -v python3 || command -v python)\n'
            'SCRIPT="$(dirname "$0")/$1"\n'
            'shift\n'
            'exec "$PY" "$SCRIPT" "$@"\n' % python)
