# -*- coding: utf-8 -*-
"""--doctor: so leitura, e cada OK vem de um comando que rodou de verdade (aqui, falso)."""
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_instalar as base  # noqa: E402
import plataforma  # noqa: E402

import doctor  # noqa: E402

instalar = base.instalar

try:
    import tomllib
except ImportError:
    tomllib = None


def _mudo(f, *a, **kw):
    saida = io.StringIO()
    sys.stdout, antigo = saida, sys.stdout
    try:
        return f(*a, **kw), saida.getvalue()
    finally:
        sys.stdout = antigo


class Falso:
    """subprocess.run falso: respostas por (nome do executavel, primeiro argumento)."""

    def __init__(self, respostas=None, padrao="1.0.0\n"):
        self.respostas = respostas or {}
        self.padrao = padrao
        self.chamadas = []

    def __call__(self, cmd, **kw):
        self.chamadas.append((cmd, kw))
        nome = os.path.splitext(os.path.basename(cmd[0]))[0].lower()
        chave = (nome, cmd[1] if len(cmd) > 1 else "")
        r = self.respostas.get(chave, self.respostas.get((nome, None), self.padrao))
        if isinstance(r, BaseException):
            raise r
        rc, out = r if isinstance(r, tuple) else (0, r)
        return subprocess.CompletedProcess(cmd, rc, stdout=out, stderr="")


def achar(itens, grupo, nome=None, nivel=None):
    return [i for i in itens if i.grupo == grupo and (nome is None or nome in i.nome)
            and (nivel is None or i.nivel == nivel)]


class Imprimir(unittest.TestCase):
    def test_falha_devolve_1_e_aviso_so_0(self):
        item = doctor.Item
        com_falha = [item("base", "git", "OK", "2.4", None),
                     item("base", "bash", "FALHA", "nao achou", "instale o Git for Windows")]
        r, saida = _mudo(doctor.imprimir, com_falha)
        self.assertEqual(r, 1)
        self.assertIn("  OK     base: git (2.4)", saida)
        self.assertIn("  FALHA  base: bash (nao achou)", saida)
        self.assertIn("         -> instale o Git for Windows", saida)
        self.assertIn("doctor: 1 ok, 0 aviso(s), 1 falha(s)", saida)
        so_aviso = [item("base", "git", "AVISO", "", "atualize")]
        r, saida = _mudo(doctor.imprimir, so_aviso)
        self.assertEqual(r, 0)
        self.assertIn("  AVISO  base: git\n", saida)


class RodarComPrazo(unittest.TestCase):
    """Processos de verdade: a classe Doctor troca o subprocess.run por um falso."""

    def test_rodar_com_prazo_nao_espera_o_neto_que_segura_a_saida(self):
        # o git.exe some e o git-remote-https fica: aqui, um python que deixa um neto dormindo
        neto = "import time; time.sleep(30)"
        filho = ("import subprocess, sys, time; subprocess.Popen([sys.executable, '-c', %r]);"
                 " time.sleep(30)" % neto)
        inicio = time.time()
        r = instalar._rodar_com_prazo([sys.executable, "-c", filho], 1, dict(os.environ))
        self.assertIsNone(r)
        self.assertLess(time.time() - inicio, 15)
        self.assertEqual(instalar._rodar_com_prazo([sys.executable, "-c", "print('v1')"], 10,
                                                   dict(os.environ)), (0, "v1\n" if os.name != "nt" else "v1\r\n"))


class Doctor(base.EdicaoNaMaquina):
    def setUp(self):
        super().setUp()
        self.falso = Falso()
        for alvo, valor in (("doctor.subprocess.run", self.falso),
                            ("doctor.shutil.which", lambda n, path=None: "/bin/" + n),
                            ("doctor._windows", lambda: False)):
            p = mock.patch(alvo, valor)
            p.start()
            self.addCleanup(p.stop)
        self.mc = mock.patch.object(instalar, "commit_repo", lambda: "abc1234")
        self.mc.start()
        self.addCleanup(self.mc.stop)
        self.k = instalar

    def estado(self, **extra):
        instalar.gravar(instalar.ESTADO, json.dumps(dict({"commit": "abc1234", "instalados": {}},
                                                         **extra)))

    def test_selo_diferente_do_head_e_aviso(self):
        self.estado(commit="velho99")
        itens = doctor.instalacao(self.k, self.m)
        a = achar(itens, "instalacao", "selo")
        self.assertEqual([i.nivel for i in a], ["AVISO"])
        self.assertIn("--aplicar", a[0].correcao)

    def test_selo_igual_e_ok(self):
        self.estado()
        self.assertEqual(achar(doctor.instalacao(self.k, self.m), "instalacao", "selo")[0].nivel,
                         "OK")

    def test_arquivo_editado_na_maquina_e_aviso(self):
        _mudo(instalar.aplicar, self.m)
        alvo = os.path.join(instalar.REGRAS_LOCAL, "REGRAS-CODIGO.md")
        instalar.gravar(alvo, instalar.ler(alvo) + "\neditado\n")
        itens, saida = _mudo(doctor.instalacao, self.k, self.m)
        self.assertEqual(saida, "")
        a = achar(itens, "instalacao", "editado", "AVISO")
        self.assertEqual(len(a), 1)
        self.assertIn("regras/REGRAS-CODIGO.md", a[0].detalhe)

    def test_config_json_invalido_e_falha(self):
        self.estado()
        instalar.gravar(instalar.CONFIG, "{ nao e json")
        a = achar(doctor.instalacao(self.k, self.m), "instalacao", "config.json")
        self.assertEqual([i.nivel for i in a], ["FALHA"])

    def test_config_json_valido_e_ok(self):
        self.estado()
        instalar.gravar(instalar.CONFIG, "{}")
        a = achar(doctor.instalacao(self.k, self.m), "instalacao", "config.json")
        self.assertEqual([i.nivel for i in a], ["OK"])

    def test_superpowers_velho_e_falha_com_aplicar(self):
        instalar.gravar(os.path.join(instalar.CLAUDE, "plugins", "installed_plugins.json"),
                        json.dumps({"plugins": {"superpowers@superpowers-dev":
                                                [{"version": "7.0.1"}]}}))
        with mock.patch.object(instalar, "SUPERPOWERS_REF", "v7.0.2"):
            itens = doctor.superpowers(self.k, self.m)
        a = achar(itens, "superpowers", "claude")
        self.assertEqual([i.nivel for i in a], ["FALHA"])
        self.assertIn("--aplicar", a[0].correcao)
        self.assertIn("7.0.1", a[0].detalhe)

    def test_superpowers_na_versao_e_ok(self):
        instalar.gravar(os.path.join(instalar.CLAUDE, "plugins", "installed_plugins.json"),
                        json.dumps({"plugins": {"superpowers@superpowers-dev":
                                                [{"version": "7.0.2"}]}}))
        with mock.patch.object(instalar, "SUPERPOWERS_REF", "v7.0.2"):
            a = achar(doctor.superpowers(self.k, self.m), "superpowers", "claude")
        self.assertEqual([i.nivel for i in a], ["OK"])

    def test_superpowers_versao_nova_publicada_e_aviso(self):
        casos = (("v7.1.0", "v7.2.0", "AVISO"), ("v7.1.0", "v8.0.0", "AVISO"),
                 ("v7.9.0", "v7.10.0", "AVISO"),  # comparado como texto, daria OK
                 ("v7.10.0", "v7.9.0", "OK"),     # comparado como texto, daria AVISO
                 ("v7.1.0", "v7.1.0", "OK"), ("v7.1.0", "v7.0.2", "OK"), ("v7.1.0", None, "OK"))
        for fixa, nova, nivel in casos:
            with mock.patch.object(instalar, "SUPERPOWERS_REF", fixa), \
                    mock.patch.object(instalar, "superpowers_estavel_mais_nova",
                                      lambda timeout=10, n=nova: n):
                a = achar(doctor.superpowers(self.k, self.m), "superpowers", "versao nova")
            self.assertEqual([i.nivel for i in a], [nivel], (fixa, nova))
            if nivel == "AVISO":
                self.assertIn(nova, a[0].detalhe)
                self.assertIn("SUPERPOWERS_REF", a[0].correcao)

    def test_superpowers_versao_nova_nao_consulta_sem_ferramenta(self):
        chamadas = []
        m = dict(self.m, ferramentas=set())
        with mock.patch.object(instalar, "superpowers_estavel_mais_nova",
                               lambda timeout=10: chamadas.append(1)):
            self.assertEqual(doctor.superpowers(self.k, m), [])
        self.assertEqual(chamadas, [])

    def test_superpowers_estavel_mais_nova_le_as_tags_do_git(self):
        saida = "".join("%040d\trefs/tags/%s\n" % (0, t) for t in
                        ("v6.4.2", "v7.10.0", "v7.9.1", "v8.0.0-beta.1", "release-7", "v7.1.0"))
        chamadas = []

        def rodar(resposta):
            def f(cmd, timeout, env):
                chamadas.append((cmd, timeout, env))
                return resposta
            return f
        original = self.orig["superpowers_estavel_mais_nova"]
        with mock.patch.object(instalar, "_rodar_com_prazo", rodar((0, saida))):
            self.assertEqual(original(timeout=3), "v7.10.0")
        cmd, timeout, env = chamadas[0]
        self.assertEqual(cmd[0], "git")
        self.assertIn("ls-remote", cmd)
        self.assertIn("http.lowSpeedTime=3", cmd)
        self.assertEqual(timeout, 3)
        self.assertIn("BatchMode=yes", env["GIT_SSH_COMMAND"])
        self.assertEqual(env["GIT_TERMINAL_PROMPT"], "0")
        # codigo diferente de zero vale como sem resposta, mesmo com tag na saida
        for resposta in ((128, saida), None, (0, "")):
            with mock.patch.object(instalar, "_rodar_com_prazo", rodar(resposta)):
                self.assertIsNone(original(timeout=3), resposta)

    def test_superpowers_do_cursor_segue_a_importacao(self):
        instalar.gravar(os.path.join(instalar.CLAUDE, "plugins", "installed_plugins.json"),
                        json.dumps({"plugins": {"superpowers@superpowers-dev":
                                                [{"version": "7.0.2"}]}}))
        m = dict(self.m, ferramentas=set(self.m["ferramentas"]) | {"claude", "cursor"})
        with mock.patch.object(instalar, "SUPERPOWERS_REF", "v7.0.2"):
            a = achar(doctor.superpowers(self.k, m), "superpowers", "cursor")
            self.assertEqual([i.nivel for i in a], ["AVISO"])
            self.assertIn("Third-Party Imports", a[0].correcao)
            # importacao desligada: vale o clone do kit, que ainda nao existe
            instalar.gravar(os.path.join(instalar.CURSOR_APP, "logs", "20261216T1", "agent.log"),
                            "2026-12-16 10:00:00.000 [info] loadAllPlugins completed in 1ms"
                            " (claude=false)\n")
            a = achar(doctor.superpowers(self.k, m), "superpowers", "cursor")
        self.assertEqual([i.nivel for i in a], ["FALHA"])

    def test_dois_claude_no_path_e_aviso(self):
        pastas = []
        for n in ("a", "b"):
            p = os.path.join(self.tmp, "bin" + n)
            os.makedirs(p)
            for nome in ("claude", "claude.cmd", "claude.exe"):
                open(os.path.join(p, nome), "w").close()
            pastas.append(p)
        with mock.patch.dict(os.environ, {"PATH": os.pathsep.join(pastas)}):
            itens = doctor.clis(self.k, self.m)
        a = achar(itens, "clis", "mais de um claude", "AVISO")
        self.assertEqual(len(a), 1)
        self.assertIn(pastas[0], a[0].detalhe)
        self.assertIn(pastas[1], a[0].detalhe)

    def test_pasta_que_e_link_para_a_mesma_instalacao_nao_conta_duas_vezes(self):
        original = os.path.realpath
        # a pasta temporaria do CI ja fica atras de link (/var -> /private/var no macOS,
        # nome curto RUNNER~1 no Windows): sem resolver a base, "real" nunca bate consigo
        base = original(self.tmp)
        real = os.path.join(base, "nvm", "v22")
        link = os.path.join(base, "nodejs")
        os.makedirs(real)
        os.makedirs(link)
        for pasta in (real, link):
            open(os.path.join(pasta, "claude.cmd"), "w").close()
        falso = lambda p: real if os.path.normcase(p) == os.path.normcase(link) else original(p)
        with mock.patch.dict(os.environ, {"PATH": os.pathsep.join([link, real])}),                 mock.patch("os.path.realpath", falso):
            itens = doctor.clis(self.k, self.m)
        self.assertEqual(achar(itens, "clis", "mais de um claude"), [])

    def test_correcao_do_playwright_e_da_ferramenta(self):
        antigo = {"command": "npx", "args": ["@playwright/mcp@latest"]}
        for ferr, arquivo, esperado in (
                ("claude", instalar.CLAUDE_JSON, "claude mcp remove playwright --scope user"),
                ("cursor", os.path.join(instalar.CURSOR, "mcp.json"), "~/.cursor/mcp.json"),
                ("copilot", os.path.join(instalar.COPILOT, "mcp-config.json"),
                 "~/.copilot/mcp-config.json")):
            instalar.gravar(arquivo, json.dumps({"mcpServers": {"playwright": antigo}}))
            m = dict(self.m, ferramentas={ferr})
            a = achar(doctor.mcp(self.k, m, False), "mcp", ferr + "/playwright")
            self.assertEqual(a[0].nivel, "AVISO")
            self.assertIn(esperado, a[0].correcao)
            self.assertIn("--aplicar", a[0].correcao)
            if ferr != "claude":
                self.assertNotIn("claude mcp remove", a[0].correcao)

    def test_um_claude_no_path_nao_avisa(self):
        p = os.path.join(self.tmp, "bin")
        os.makedirs(p)
        open(os.path.join(p, "claude.cmd"), "w").close()
        open(os.path.join(p, "claude.exe"), "w").close()
        with mock.patch.dict(os.environ, {"PATH": p}):
            itens = doctor.clis(self.k, self.m)
        self.assertEqual(achar(itens, "clis", "mais de um claude"), [])
        self.assertEqual(achar(itens, "clis", "claude", "OK")[0].nivel, "OK")

    def test_claude_abaixo_da_versao_dos_modelos_atuais_avisa(self):
        self.assertIsNone(doctor._claude_antigo("2.1.354 (Claude Code)"))
        self.assertIsNone(doctor._claude_antigo("2.2.0 (Claude Code)"))
        self.assertIsNone(doctor._claude_antigo("sem numero"))
        self.assertIsNone(doctor._claude_antigo(None))
        p = os.path.join(self.tmp, "bin")
        os.makedirs(p)
        for nome in ("claude", "claude.cmd", "claude.exe"):
            open(os.path.join(p, nome), "w").close()
            os.chmod(os.path.join(p, nome), 0o755)
        # 99 < 354: a comparacao e por numero, nao por texto
        for versao, esperado in (("2.1.99", ["AVISO"]), ("2.1.357", [])):
            self.falso.respostas[("claude", "--version")] = versao + " (Claude Code)"
            with mock.patch.dict(os.environ, {"PATH": p}):
                a = achar(doctor.clis(self.k, self.m), "clis", "claude antigo")
            self.assertEqual([i.nivel for i in a], esperado, versao)

    def test_gh_logado_pelo_codigo_de_saida(self):
        self.falso.respostas[("gh", "auth")] = (1, "")
        a = achar(doctor.clis(self.k, self.m), "clis", "gh login")
        self.assertEqual([i.nivel for i in a], ["AVISO"])
        self.assertIn("gh auth login", a[0].correcao)
        self.falso.respostas[("gh", "auth")] = (0, "Logged in")
        a = achar(doctor.clis(self.k, self.m), "clis", "gh login")
        self.assertEqual([i.nivel for i in a], ["OK"])

    def test_claude_login_usa_auth_status(self):
        self.falso.respostas[("claude", "auth")] = (0, '{"loggedIn": true, "email": "x@y"}')
        a = achar(doctor.clis(self.k, self.m), "clis", "claude login")
        self.assertEqual([i.nivel for i in a], ["OK"])
        self.assertNotIn("x@y", a[0].detalhe)
        self.falso.respostas[("claude", "auth")] = (0, '{"loggedIn": false}')
        a = achar(doctor.clis(self.k, self.m), "clis", "claude login")
        self.assertEqual([i.nivel for i in a], ["AVISO"])

    def test_copilot_sem_item_de_login(self):
        m = dict(self.m, ferramentas={"copilot"})
        with mock.patch.object(instalar, "copilot_exe", lambda: "/bin/copilot"):
            itens = doctor.clis(self.k, m)
        self.assertEqual(achar(itens, "clis", "copilot", "OK")[0].nome, "copilot")
        self.assertEqual(achar(itens, "clis", "copilot login"), [])

    def test_comando_que_estoura_o_tempo_e_falha(self):
        self.falso.respostas[("git", "--version")] = subprocess.TimeoutExpired("git", 15)
        a = achar(doctor.base(self.k, self.m), "base", "git")
        self.assertEqual([i.nivel for i in a], ["FALHA"])
        self.assertIn("nao respondeu em 15s", a[0].detalhe)

    def test_todo_comando_vai_com_limite_ambiente_e_sem_stdin(self):
        doctor.clis(self.k, self.m)
        self.assertTrue(self.falso.chamadas)
        for cmd, kw in self.falso.chamadas:
            self.assertLessEqual(kw["timeout"], 15, cmd)
            self.assertIs(kw["env"], instalar.AMBIENTE_SUB)
            self.assertEqual(kw["stdin"], subprocess.DEVNULL)
            self.assertEqual(kw["encoding"], "utf-8")

    def test_bash_do_wsl_no_windows_e_aviso(self):
        self.falso.respostas[("bash", "--version")] = "GNU bash 5\n"
        with mock.patch("doctor._windows", lambda: True), \
                mock.patch("doctor.shutil.which",
                           lambda n, path=None: "C:\\Windows\\System32\\bash.exe"
                           if n == "bash" else "/bin/" + n):
            a = achar(doctor.base(self.k, self.m), "base", "bash")
        self.assertEqual([i.nivel for i in a], ["AVISO"])
        self.assertIn("WSL", a[0].detalhe)

    def test_wsl_no_path_com_git_bash_instalado_e_ok(self):
        raiz = os.path.join(self.tmp, "Git")
        os.makedirs(os.path.join(raiz, "bin"))
        os.makedirs(os.path.join(raiz, "cmd"))
        git_bash = os.path.join(raiz, "bin", "bash.exe")
        open(git_bash, "w").close()
        self.falso.respostas[("bash", "--version")] = "GNU bash 5\n"
        caminhos = {"bash": "C:\\Windows\\System32\\bash.exe",
                    "git": os.path.join(raiz, "cmd", "git.exe")}
        with mock.patch("doctor._windows", lambda: True), \
                mock.patch.dict(os.environ, {"CLAUDE_CODE_GIT_BASH_PATH": ""}), \
                mock.patch("doctor.shutil.which",
                           lambda n, path=None: caminhos.get(n, "/bin/" + n)):
            a = achar(doctor.base(self.k, self.m), "base", "bash")
        self.assertEqual([i.nivel for i in a], ["OK"])
        self.assertIn(git_bash, a[0].detalhe)

    def test_bash_indicado_pela_variavel_do_claude_code_e_o_usado(self):
        indicado = os.path.join(self.tmp, "outro", "bash.exe")
        os.makedirs(os.path.dirname(indicado))
        open(indicado, "w").close()
        self.falso.respostas[("bash", "--version")] = "GNU bash 5\n"
        with mock.patch("doctor._windows", lambda: True), \
                mock.patch.dict(os.environ, {"CLAUDE_CODE_GIT_BASH_PATH": indicado}), \
                mock.patch("doctor.shutil.which",
                           lambda n, path=None: "C:\\Windows\\System32\\bash.exe"
                           if n == "bash" else "/bin/" + n):
            a = achar(doctor.base(self.k, self.m), "base", "bash")
        self.assertEqual([i.nivel for i in a], ["OK"])
        self.assertIn(indicado, a[0].detalhe)

    def test_node_antigo_com_playwright_e_falha(self):
        instalar.gravar(instalar.CLAUDE_JSON, json.dumps({"mcpServers": {"playwright": {}}}))
        self.falso.respostas[("node", "--version")] = "v16.20.0\n"
        a = achar(doctor.base(self.k, self.m), "base", "node")
        self.assertEqual([i.nivel for i in a], ["FALHA"])
        self.falso.respostas[("node", "--version")] = "v22.1.0\n"
        a = achar(doctor.base(self.k, self.m), "base", "node")
        self.assertEqual([i.nivel for i in a], ["OK"])

    def test_sem_playwright_nao_cobra_node(self):
        instalar.gravar(instalar.CLAUDE_JSON, json.dumps({"mcpServers": {}}))
        self.assertEqual(achar(doctor.base(self.k, self.m), "base", "node"), [])

    def test_mcp_registrados_e_versao_fixa(self):
        antigo = {"command": "npx", "args": ["@playwright/mcp@latest"]}
        instalar.gravar(instalar.CLAUDE_JSON, json.dumps({"mcpServers": {
            "playwright": antigo, "context7": {"url": "https://x"}}}))
        itens = doctor.mcp(self.k, self.m, False)
        self.assertEqual(achar(itens, "mcp", "claude/context7")[0].nivel, "OK")
        self.assertEqual(achar(itens, "mcp", "claude/playwright")[0].nivel, "AVISO")

    def test_mcp_ausente_e_aviso_como_o_playwright(self):
        instalar.gravar(instalar.CLAUDE_JSON, json.dumps({"mcpServers": {}}))
        with mock.patch.object(instalar, "markitdown_versao",
                               lambda: instalar.MARKITDOWN_MCP_VERSAO):
            itens = doctor.mcp(self.k, self.m, False)
        for nome in ("claude/context7", "claude/markitdown", "claude/playwright"):
            a = achar(itens, "mcp", nome)
            self.assertEqual([i.nivel for i in a], ["AVISO"], nome)
            self.assertIn("--aplicar", a[0].correcao)

    def _markitdown_registrado(self, ferr, comando):
        m = dict(self.m, ferramentas={ferr})
        if ferr == "codex":
            instalar.gravar(os.path.join(instalar.CODEX, "config.toml"),
                            '[mcp_servers.markitdown]\ncommand = %s\nargs = ["-m", "markitdown_mcp"]\n'
                            % json.dumps(comando))
        else:
            arquivo = {"claude": instalar.CLAUDE_JSON,
                       "cursor": os.path.join(instalar.CURSOR, "mcp.json"),
                       "copilot": os.path.join(instalar.COPILOT, "mcp-config.json")}[ferr]
            instalar.gravar(arquivo, json.dumps({"mcpServers": {"markitdown": {
                "command": comando, "args": ["-m", "markitdown_mcp"]}}}))
        with mock.patch.object(instalar, "markitdown_versao",
                               lambda: instalar.MARKITDOWN_MCP_VERSAO), \
                mock.patch.object(instalar, "python_do_mcp_markitdown",
                                  lambda: os.path.join(self.tmp, "venv", "python")):
            return achar(doctor.mcp(self.k, m, False), "mcp", ferr + "/markitdown")

    def test_markitdown_registrado_com_outro_python_e_aviso(self):
        ferramentas = ("claude", "cursor", "copilot") + (("codex",) if tomllib else ())
        for ferr in ferramentas:
            a = self._markitdown_registrado(ferr, os.path.join(self.tmp, "outro", "python"))
            self.assertEqual([i.nivel for i in a], ["AVISO"], ferr)
            self.assertIn(os.path.join(self.tmp, "venv", "python"), a[0].detalhe)
            self.assertIn("markitdown", a[0].correcao)
            self.assertIn("--aplicar", a[0].correcao)

    def test_markitdown_registrado_com_o_python_do_kit_e_ok(self):
        for ferr in ("claude", "cursor", "copilot") + (("codex",) if tomllib else ()):
            a = self._markitdown_registrado(ferr, os.path.join(self.tmp, "venv", "python"))
            self.assertEqual([i.nivel for i in a], ["OK"], ferr)

    def test_mcp_playwright_na_versao_do_kit_e_ok(self):
        spec = {"command": "npx", "args": ["@playwright/mcp@" + instalar.PLAYWRIGHT_VERSAO]}
        instalar.gravar(instalar.CLAUDE_JSON, json.dumps({"mcpServers": {
            "playwright": spec, "context7": {"url": "https://x"}}}))
        self.assertEqual(achar(doctor.mcp(self.k, self.m, False), "mcp",
                               "claude/playwright")[0].nivel, "OK")

    def test_markitdown_versao(self):
        instalar.gravar(instalar.CLAUDE_JSON, json.dumps({"mcpServers": {}}))
        with mock.patch.object(instalar, "markitdown_versao", lambda: "0.0.1a1"):
            a = achar(doctor.mcp(self.k, self.m, False), "mcp", "markitdown")
        self.assertIn("AVISO", [i.nivel for i in a])
        with mock.patch.object(instalar, "markitdown_versao",
                               lambda: instalar.MARKITDOWN_MCP_VERSAO):
            a = achar(doctor.mcp(self.k, self.m, False), "mcp", "markitdown versao")
        self.assertEqual([i.nivel for i in a], ["OK"])

    def test_rede_roda_testar_mcp_e_nao_vaza_pendencia(self):
        def testar():
            print("  ok     Context7: resolve-library-id achou o React")
            instalar.falha("MarkItDown falhou: boom")
            return False
        antes = list(instalar.PENDENCIAS)
        with mock.patch.object(instalar, "testar_mcp", testar):
            itens, saida = _mudo(doctor.mcp, self.k, self.m, True)
        self.assertEqual(saida, "")
        self.assertEqual(instalar.PENDENCIAS, antes)
        self.assertEqual(achar(itens, "mcp", "Context7")[0].nivel, "OK")
        self.assertEqual(achar(itens, "mcp", "MarkItDown", "FALHA")[0].nivel, "FALHA")

    def test_sem_rede_nao_roda_testar_mcp(self):
        chamado = []
        with mock.patch.object(instalar, "testar_mcp", lambda: chamado.append(1)):
            doctor.mcp(self.k, self.m, False)
        self.assertEqual(chamado, [])

    def test_grupo_que_quebra_vira_falha_e_rodar_nao_grava(self):
        self.estado()

        def quebrado(k, m):
            raise RuntimeError("boom")
        with mock.patch.object(doctor, "GRUPOS", doctor.GRUPOS + [("extra", quebrado, False)]):
            antes = list(instalar.PENDENCIAS)
            itens, saida = _mudo(doctor.rodar, self.k, self.m)
        self.assertEqual(saida, "")
        self.assertEqual(instalar.PENDENCIAS, antes)
        self.assertEqual(achar(itens, "extra")[0].nivel, "FALHA")
        self.assertTrue(achar(itens, "base"))

    def test_doctor_nao_altera_nenhum_mtime(self):
        _mudo(instalar.aplicar, self.m)
        instalar.gravar(instalar.CLAUDE_JSON, json.dumps({"mcpServers": {}}))

        def foto():
            fotos = {}
            for raiz in (instalar.CLAUDE, self.tmp):
                for pasta, _, arqs in os.walk(raiz):
                    for a in arqs:
                        p = os.path.join(pasta, a)
                        fotos[p] = os.stat(p).st_mtime_ns
            return fotos
        antes = foto()
        itens, _ = _mudo(doctor.rodar, self.k, self.m)
        self.assertEqual(foto(), antes)
        self.assertTrue(itens)


    def _lancador(self, python):
        instalar.gravar(instalar.LANCADOR, "\n".join(['set "PY=%s"', 'PY="%s"', ""]) % (python, python))

    def test_lancador_com_python_que_nao_existe_e_aviso(self):
        self._lancador(os.path.join(self.tmp, "sumiu", "python"))
        a = achar(doctor.base(self.k, self.m), "base", "python do lancador")
        self.assertEqual([i.nivel for i in a], ["AVISO"])
        self.assertIn("--aplicar", a[0].correcao)

    def test_python_do_lancador_e_o_que_roda(self):
        py = os.path.join(self.tmp, "pyfalso.exe")
        open(py, "w").close()
        self.falso.respostas[("pyfalso", "--version")] = "Python 3.12.1\n"
        self._lancador(py)
        a = achar(doctor.base(self.k, self.m), "base", "python do lancador")
        self.assertEqual([i.nivel for i in a], ["OK"])
        self.assertIn(py, [c[0][0] for c in self.falso.chamadas])
        self.assertNotIn(instalar.python_exe(), [c[0][0] for c in self.falso.chamadas])

    def test_python_velho_do_lancador_e_falha(self):
        py = os.path.join(self.tmp, "pyfalso.exe")
        open(py, "w").close()
        self.falso.respostas[("pyfalso", "--version")] = "Python 3.7.0\n"
        self._lancador(py)
        a = achar(doctor.base(self.k, self.m), "base", "python do lancador")
        self.assertEqual([i.nivel for i in a], ["FALHA"])

    def test_sem_lancador_no_windows_le_o_py_do_settings(self):
        py = os.path.join(self.tmp, "pyfalso.exe")
        open(py, "w").close()
        cmd = instalar.cmd_python("x/y.py").replace(instalar.python_exe().replace("\\", "/"),
                                                    py.replace("\\", "/"))
        instalar.gravar(instalar.SETTINGS, json.dumps({"hooks": {"Stop": [
            {"hooks": [{"type": "command", "command": cmd}]}]}}))
        self.falso.respostas[("pyfalso", "--version")] = "Python 3.11.0\n"
        with mock.patch("doctor._windows", lambda: True):
            a = achar(doctor.base(self.k, self.m), "base", "python dos hooks")
        self.assertEqual([i.nivel for i in a], ["OK"])
        self.assertIn(py.replace("\\", "/"), [c[0][0].replace("\\", "/")
                                              for c in self.falso.chamadas])

    def test_sem_lancador_nem_py_no_settings_e_aviso_no_windows(self):
        with mock.patch("doctor._windows", lambda: True):
            a = achar(doctor.base(self.k, self.m), "base", "python dos hooks")
        self.assertEqual([i.nivel for i in a], ["AVISO"])

    def test_markitdown_sonda_com_15s_inclusive_dentro_do_comparar(self):
        prazos = []

        def versao(timeout=60):
            prazos.append(timeout)
            return None
        original = versao
        instalar.markitdown_versao = versao
        self.estado()
        doctor.instalacao(self.k, self.m)
        doctor.mcp(self.k, self.m, False)
        self.assertTrue(prazos)
        self.assertEqual(set(prazos), {15})
        self.assertIs(instalar.markitdown_versao, original)

    def test_principal_doctor_nao_pergunta_nem_grava(self):
        def proibido(*a, **kw):
            raise AssertionError("o doctor perguntou")
        antes = sorted(os.listdir(self.tmp))
        with mock.patch.object(instalar, "sim", proibido),                 mock.patch.object(instalar, "perguntar_maquina", proibido),                 mock.patch.dict(os.environ, dict(os.environ)):
            r, saida = _mudo(instalar._principal, {"--doctor"})
        self.assertIn(r, (0, 1))
        self.assertIn("doctor:", saida)
        self.assertFalse(os.path.exists(instalar.MAQUINA))
        self.assertEqual(sorted(os.listdir(self.tmp)), antes)

    def test_principal_doctor_ignora_forcar(self):
        _mudo(instalar.aplicar, self.m)
        alvo = os.path.join(instalar.REGRAS_LOCAL, "REGRAS-CODIGO.md")
        instalar.gravar(alvo, instalar.ler(alvo) + "\neditado\n")
        with mock.patch.dict(os.environ, dict(os.environ)):
            _, saida = _mudo(instalar._principal, {"--doctor", "--forcar", "--sem-cofre"})
        self.assertIn("instalacao: editado na maquina", saida)

    def test_rede_sem_doctor_e_opcao_invalida(self):
        with mock.patch.object(sys, "argv", ["instalar.py", "--rede"]):
            with self.assertRaises(SystemExit) as c:
                _mudo(instalar.main)
        self.assertEqual(c.exception.code, 2)

    @unittest.skipIf(tomllib is None, "sem tomllib o parser de reserva aceita tudo")
    def test_codex_com_config_toml_invalido_e_falha(self):
        os.makedirs(instalar.CODEX)
        instalar.gravar(os.path.join(instalar.CODEX, "config.toml"), "isto = = nao e toml\n[")
        m = dict(self.m, ferramentas={"codex"})
        a = achar(doctor.mcp(self.k, m, False), "mcp", "codex")
        self.assertEqual([i.nivel for i in a], ["FALHA"])
        self.assertIn("TOML", a[0].detalhe)

    def test_comparar_silencioso_nao_imprime(self):
        _, saida = _mudo(instalar.comparar, self.m, False, silencioso=True)
        self.assertEqual(saida, "")
        _, saida = _mudo(instalar.comparar, self.m, False)
        self.assertNotEqual(saida, "")


def _foto_arvore(raiz):
    """mtime de cada arquivo e pasta: o doctor nao pode gravar fora da pasta temporaria."""
    fotos = {}
    for pasta, dirs, arqs in os.walk(raiz):
        for a in dirs + arqs:
            p = os.path.join(pasta, a)
            fotos[p] = os.stat(p).st_mtime_ns
    return fotos


class ComHooksInstalados:
    """Scripts reais do repo instalados na pasta da fixture, e um cofre com git."""

    def setUp(self):
        super().setUp()
        self.k = instalar
        origem = os.path.join(instalar.REPO, "claude", "hooks")
        sem_cache = shutil.ignore_patterns("__pycache__", "state")
        shutil.copytree(os.path.join(origem, "segundo-cerebro"), instalar.HOOKDIR, ignore=sem_cache)
        shutil.copytree(os.path.join(origem, "guarda"), instalar.GUARDADIR, ignore=sem_cache)
        instalar.gravar(instalar.LANCADOR, plataforma.texto_lancador(instalar.python_exe()))
        os.chmod(instalar.LANCADOR, 0o755)
        self.cofre = os.path.join(self.tmp, "cofre-real")
        _mudo(instalar.esqueleto_cofre, self.cofre, True)
        for chave, valor in (("user.name", "teste"), ("user.email", "teste@exemplo.invalid")):
            subprocess.check_call(["git", "-C", self.cofre, "config", chave, valor])
        instalar.gravar(instalar.CONFIG, json.dumps(dict(instalar.CONFIG_PADRAO, vault=self.cofre,
                                                         clientes={})))
        self.mh = {"sc": True, "cofre": self.cofre, "clientes": {}, "ferramentas": {"claude"},
                  "desligadas": set(), "forcar": False, "sim": False}
        _, settings = instalar.settings_mesclado(self.mh)
        instalar.gravar(instalar.SETTINGS, json.dumps(settings))


class HooksDoctor(ComHooksInstalados, base.EdicaoNaMaquina):
    """Hooks, guarda e cofre com os scripts reais."""

    def settings_com(self, script, corpo):
        instalar.gravar(os.path.join(instalar.HOOKDIR, script), corpo)
        instalar.gravar(instalar.SETTINGS, json.dumps({"hooks": {"Stop": [
            {"hooks": [{"type": "command", "command": instalar.cmd_hook(script)}]}]}}))

    def test_gravados_so_do_kit_com_payload_da_ferramenta(self):
        dados = json.loads(instalar.ler(instalar.SETTINGS))
        dados["hooks"]["Stop"].append({"hooks": [{"type": "command", "command": "echo terceiro"}]})
        instalar.gravar(instalar.SETTINGS, json.dumps(dados))
        gravados = doctor.hooks_gravados(self.k, self.mh)
        self.assertNotIn("echo terceiro", [g[2] for g in gravados])
        eventos = [g[1] for g in gravados]
        self.assertEqual(eventos.count("SessionStart"), instalar.PARTES_SESSION_START + 1)
        for evento in ("Stop", "PreCompact", "PostCompact", "PreToolUse"):
            self.assertIn(evento, eventos)
        stop_ = [g for g in gravados if g[1] == "Stop"][0]
        self.assertEqual(stop_[0], "claude")
        self.assertIn("session_id", stop_[3])
        self.assertIs(stop_[3]["stop_hook_active"], False)

    def test_hooks_reais_passam_partes_somam_o_inteiro_e_nada_e_gravado(self):
        antes = _foto_arvore(self.tmp)
        # com a suite inteira rodando (e antivirus) uma partida a frio passa dos 10 s do doctor
        with mock.patch.object(doctor, "LIMITE_HOOK", 60):
            itens = doctor.hooks(self.k, self.mh)
        self.assertEqual(_foto_arvore(self.tmp), antes)
        ruins = [i for i in itens if i.nivel != "OK"]
        self.assertEqual(ruins, [])
        self.assertEqual(len(achar(itens, "hooks", "session_start.py --parte")),
                         instalar.PARTES_SESSION_START)
        for nome in ("stop.py", "pre_compact.py", "post_compact.py", "reinjecao.py"):
            self.assertTrue(achar(itens, "hooks", nome, "OK"), nome)
        partes = achar(itens, "hooks", "partes", "OK")
        self.assertEqual(len(partes), 1)
        self.assertNotIn("(0 caracteres)", partes[0].detalhe)

    def test_partes_que_nao_somam_o_inteiro_e_falha(self):
        original = doctor.rodar_hook

        def trocado(comando, payload, cwd, env, **kw):
            rc, saida, t = original(comando, payload, cwd, env, **kw)
            if "--parte 1" in comando and saida:
                dados = json.loads(saida)
                dados["hookSpecificOutput"]["additionalContext"] += "sobra"
                saida = json.dumps(dados)
            return rc, saida, t
        with mock.patch.object(doctor, "rodar_hook", trocado):
            itens = doctor.hooks(self.k, self.mh)
        self.assertEqual(achar(itens, "hooks", "partes")[0].nivel, "FALHA")

    def test_hook_que_sai_1_e_falha_com_o_comando(self):
        self.settings_com("quebra.py", "import sys\nsys.stderr.write('quebrou\\n')\nsys.exit(1)\n")
        a = achar(doctor.hooks(self.k, self.mh), "hooks", "quebra.py")
        self.assertEqual([i.nivel for i in a], ["FALHA"])
        self.assertIn("codigo 1", a[0].detalhe)
        self.assertIn(instalar.cmd_hook("quebra.py"), a[0].detalhe)

    def test_hook_que_passa_do_limite_e_falha_por_tempo(self):
        self.settings_com("lento.py", "import time\ntime.sleep(60)\n")
        inicio = time.time()
        with mock.patch.object(doctor, "LIMITE_HOOK", 1):
            a = achar(doctor.hooks(self.k, self.mh), "hooks", "lento.py")
        self.assertLess(time.time() - inicio, 30)
        self.assertEqual([i.nivel for i in a], ["FALHA"])
        self.assertIn("1 s", a[0].detalhe)

    def test_hook_com_saida_que_nao_e_json_e_falha(self):
        self.settings_com("texto.py", "print('nao sou json')\n")
        a = achar(doctor.hooks(self.k, self.mh), "hooks", "texto.py")
        self.assertEqual([i.nivel for i in a], ["FALHA"])
        self.assertIn("JSON", a[0].detalhe)

    def test_hook_que_engole_excecao_e_falha_pelo_erro_log(self):
        self.settings_com("engole.py",
                          "import sys, os\nsys.path.insert(0, os.path.dirname(__file__))\n"
                          "from sc_common import registrar_erro\n"
                          "try:\n    1/0\nexcept Exception:\n    registrar_erro('engole.py')\n")
        a = achar(doctor.hooks(self.k, self.mh), "hooks", "engole.py")
        self.assertEqual([i.nivel for i in a], ["FALHA"])
        self.assertIn("erro.log", a[0].detalhe)

    def test_hook_fora_da_pasta_de_hooks_nao_roda(self):
        instalar.gravar(instalar.SETTINGS, json.dumps({"hooks": {"Stop": [{"hooks": [
            {"type": "command", "command": 'python "/outro/lugar/segundo-cerebro/stop.py"'}]}]}}))
        a = achar(doctor.hooks(self.k, self.mh), "hooks", "stop.py")
        self.assertEqual([i.nivel for i in a], ["AVISO"])

    def test_guarda_real_pergunta_na_migration_e_cala_no_git_status(self):
        antes = _foto_arvore(self.tmp)
        itens = doctor.guarda(self.k, self.mh)
        self.assertEqual(_foto_arvore(self.tmp), antes)
        self.assertEqual([i.nivel for i in itens], ["OK", "OK"])
        self.assertIn("dotnet ef database update", itens[0].nome)
        self.assertIn("git status", itens[1].nome)

    def test_guarda_que_nao_pergunta_e_falha(self):
        instalar.gravar(os.path.join(instalar.GUARDADIR, "guarda.py"), "pass\n")
        itens = doctor.guarda(self.k, self.mh)
        self.assertEqual(achar(itens, "guarda", "dotnet")[0].nivel, "FALHA")
        self.assertEqual(achar(itens, "guarda", "git status")[0].nivel, "OK")

    def test_guarda_desligada_nao_e_cobrada(self):
        m = dict(self.mh, desligadas={"guarda"})
        self.assertEqual(doctor.guarda(self.k, m), [])

    def _sem_email(self):
        vazio = os.path.join(self.tmp, "gitconfig-vazio")
        open(vazio, "w").close()
        subprocess.check_call(["git", "-C", self.cofre, "config", "--unset", "user.email"])
        return mock.patch.object(instalar, "AMBIENTE_SUB", dict(
            instalar.AMBIENTE_SUB, GIT_CONFIG_GLOBAL=vazio, GIT_CONFIG_NOSYSTEM="1"))

    def test_cofre_em_ordem_e_ok_sem_gravar(self):
        antes = _foto_arvore(self.tmp)
        itens = doctor.cofre(self.k, self.mh)
        self.assertEqual(_foto_arvore(self.tmp), antes)
        self.assertEqual([i for i in itens if i.nivel != "OK"], [])
        self.assertTrue(achar(itens, "cofre", "git", "OK"))
        self.assertTrue(achar(itens, "cofre", "user.email", "OK"))

    def test_cofre_sem_user_email_e_falha(self):
        with self._sem_email():
            a = achar(doctor.cofre(self.k, self.mh), "cofre", "user.email")
        self.assertEqual([i.nivel for i in a], ["FALHA"])
        self.assertIn("git -C", a[0].correcao)

    def test_cofre_que_nao_e_git_e_falha(self):
        shutil.rmtree(os.path.join(self.cofre, ".git"), onerror=doctor._liberar)
        a = achar(doctor.cofre(self.k, self.mh), "cofre", "git")
        self.assertEqual(a[0].nivel, "FALHA")

    def test_index_lock_velho_e_aviso_e_novo_nao(self):
        lock = os.path.join(self.cofre, ".git", "index.lock")
        open(lock, "w").close()
        self.assertEqual(achar(doctor.cofre(self.k, self.mh), "cofre", "index.lock", "AVISO"), [])
        velho = time.time() - 11 * 60
        os.utime(lock, (velho, velho))
        a = achar(doctor.cofre(self.k, self.mh), "cofre", "index.lock")
        self.assertEqual([i.nivel for i in a], ["AVISO"])

    def test_pasta_fora_das_categorias_e_aviso(self):
        os.makedirs(os.path.join(self.cofre, "Rascunhos"))
        os.makedirs(os.path.join(self.cofre, "_SISTEMA"))
        a = achar(doctor.cofre(self.k, self.mh), "cofre", "categorias")
        self.assertEqual([i.nivel for i in a], ["AVISO"])
        self.assertIn("Rascunhos", a[0].detalhe)
        self.assertNotIn("_SISTEMA", a[0].detalhe)
        self.assertNotIn(".git", a[0].detalhe)

    def test_sem_cofre_o_grupo_nao_aparece(self):
        m = dict(self.mh, sc=False, cofre=None)
        self.assertEqual(doctor.cofre(self.k, m), [])

    def test_outras_ferramentas_rodam_pelo_comando_gravado(self):
        os.makedirs(instalar.CODEX)
        os.makedirs(instalar.CURSOR)
        os.makedirs(instalar.COPILOT)
        m = dict(self.mh, ferramentas={"codex", "cursor", "copilot"})
        instalar.gravar(instalar.CODEX_HOOKS, instalar.codex_hooks_json(m))
        for destino, _, texto in instalar.hooks_cursor_copilot(m):
            instalar.gravar(destino, texto)
        gravados = doctor.hooks_gravados(self.k, m)
        self.assertEqual(sorted({g[0] for g in gravados}), ["codex", "copilot", "cursor"])
        antes = _foto_arvore(self.tmp)
        itens = doctor.hooks(self.k, m)
        self.assertEqual(_foto_arvore(self.tmp), antes)
        # o PreToolUse do Codex fica de fora como o do Claude; a guarda do Cursor (shell e
        # leitura) e o preToolUse do Copilot rodam
        self.assertEqual(len(itens), 9)
        self.assertEqual([i for i in itens if i.nivel != "OK"], [])

    def test_cofre_dentro_de_outro_repositorio_e_falha(self):
        fora = os.path.join(self.tmp, "fora")
        dentro = os.path.join(fora, "cofre")
        os.makedirs(dentro)
        subprocess.check_call(["git", "-C", fora, "init", "-q"])
        a = achar(doctor.cofre(self.k, dict(self.mh, cofre=dentro)), "cofre", "git")
        self.assertEqual([i.nivel for i in a], ["FALHA"])
        self.assertIn("dentro de outro repositorio", a[0].detalhe)
        self.assertIn("git init", a[0].correcao)

    def test_payload_chega_ao_script_pelo_wrapper_de_cada_ferramenta(self):
        os.makedirs(instalar.CODEX)
        os.makedirs(instalar.CURSOR)
        os.makedirs(instalar.COPILOT)
        m = dict(self.mh, ferramentas={"codex", "cursor", "copilot"})
        instalar.gravar(os.path.join(instalar.HOOKDIR, "fantasma.py"),
                        "import sys\nsys.exit(0 if sys.stdin.read().strip() else 1)\n")

        def trocar(texto):
            return re.sub(r"(codex|cursor|copilot)_(session_start|stop)\.py", "fantasma.py", texto)
        instalar.gravar(instalar.CODEX_HOOKS, trocar(instalar.codex_hooks_json(m)))
        for destino, _, texto in instalar.hooks_cursor_copilot(m):
            instalar.gravar(destino, trocar(texto))
        itens = achar(doctor.hooks(self.k, m), "hooks", "fantasma.py")
        self.assertEqual(sorted(i.nome.split()[0] for i in itens),
                         ["codex"] * 2 + ["copilot"] * 2 + ["cursor"] * 2)
        self.assertEqual([i for i in itens if i.nivel != "OK"], [])

    def test_texto_inteiro_roda_com_outra_sessao_que_as_partes(self):
        original = doctor.rodar_hook
        sessoes = []

        def espiao(comando, payload, cwd, env, **kw):
            if "session_start.py" in comando and payload.get("session_id", "").startswith("doctor-claude"):
                sessoes.append(("--parte" in comando, payload["session_id"]))
            return original(comando, payload, cwd, env, **kw)
        with mock.patch.object(doctor, "rodar_hook", espiao):
            doctor.hooks(self.k, self.mh)
        das_partes = {s for parte, s in sessoes if parte}
        do_inteiro = {s for parte, s in sessoes if not parte}
        self.assertEqual(len(do_inteiro), 1)
        self.assertTrue(das_partes)
        self.assertFalse(das_partes & do_inteiro)

    def _git_em_arquivo(self):
        destino = os.path.join(self.tmp, "gitdir-fora")
        shutil.move(os.path.join(self.cofre, ".git"), destino)
        instalar.gravar(os.path.join(self.cofre, ".git"), "gitdir: %s\n" % destino.replace("\\", "/"))
        return destino

    def test_cofre_com_git_em_arquivo_como_worktree_e_repositorio(self):
        self._git_em_arquivo()
        itens = doctor.cofre(self.k, self.mh)
        self.assertEqual([i.nivel for i in achar(itens, "cofre", "git")], ["OK"])
        self.assertEqual([i.nivel for i in achar(itens, "cofre", "index.lock")], ["OK"])

    def test_index_lock_velho_de_worktree_e_achado_na_pasta_do_git(self):
        lock = os.path.join(self._git_em_arquivo(), "index.lock")
        open(lock, "w").close()
        velho = time.time() - 11 * 60
        os.utime(lock, (velho, velho))
        self.assertEqual([i.nivel for i in achar(doctor.cofre(self.k, self.mh), "cofre", "index.lock")],
                         ["AVISO"])


class SincronizacaoDoctor(ComHooksInstalados, base.EdicaoNaMaquina):
    """Cofre ligado a um repositorio e a um espelho de verdade, em pasta temporaria."""

    def setUp(self):
        super().setUp()
        self.remoto = os.path.join(self.tmp, "remoto.git")
        self.espelho = os.path.join(self.tmp, "espelho.git").replace("\\", "/")
        for d in (self.remoto, self.espelho):
            subprocess.check_call(["git", "init", "-q", "--bare", "-b", "main", d])
        self.commit("primeira")
        self.git("remote", "add", "origin", self.remoto)
        self.git("push", "-q", "origin", "main")
        self.config(remoto_cofre=self.remoto)
        self.estado()

    def git(self, *args):
        return subprocess.run(["git", "-C", self.cofre] + list(args), check=True,
                              capture_output=True, text=True).stdout.strip()

    def commit(self, nome):
        instalar.gravar(os.path.join(self.cofre, "06 - APRENDIZADOS", nome + ".md"), "x\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", nome)

    def config(self, **chaves):
        cfg = dict(instalar.CONFIG_PADRAO, vault=self.cofre, clientes={}, **chaves)
        instalar.gravar(instalar.CONFIG, json.dumps(cfg))

    def estado(self, **chaves):
        base_ = {"ultimo_ok": time.strftime("%Y-%m-%d %H:%M:%S"), "motivo": "em-dia"}
        instalar.gravar(os.path.join(instalar.HOOKDIR, "state", "sincronizacao.json"),
                        json.dumps(dict(base_, **chaves)))

    def item(self, nome):
        achados = achar(doctor.cofre(self.k, self.mh), "cofre", nome)
        return achados[0] if achados else None

    def test_tudo_em_dia_e_ok_e_nao_grava(self):
        self.ligar_espelho()
        antes = _foto_arvore(self.tmp)
        itens = doctor.cofre(self.k, self.mh)
        self.assertEqual(_foto_arvore(self.tmp), antes)
        self.assertEqual([i for i in itens if i.nivel != "OK"], [])
        for nome in ("versao do git", "origin", "branch", "envio", "sincronizacao", "espelho"):
            self.assertTrue(achar(itens, "cofre", nome, "OK"), nome)

    def test_sem_as_chaves_nada_novo_aparece(self):
        self.config()
        nomes = {i.nome for i in doctor.cofre(self.k, self.mh)}
        self.assertEqual(nomes, {"git", "user.email", "index.lock", "categorias"})

    def test_git_antigo_e_falha(self):
        real = doctor._exec

        def velho(k, cmd, *a):
            if cmd == ["git", "--version"]:
                return doctor.Resultado(0, "git version 2.37.1.windows.1", False, None)
            return real(k, cmd, *a)
        with mock.patch.object(doctor, "_exec", velho):
            self.assertEqual(self.item("versao do git").nivel, "FALHA")

    def test_origin_ausente_ou_diferente_e_falha(self):
        self.git("remote", "set-url", "origin", os.path.join(self.tmp, "outro.git"))
        self.assertEqual(self.item("origin").nivel, "FALHA")
        self.git("remote", "remove", "origin")
        self.assertEqual(self.item("origin").nivel, "FALHA")
        self.assertIn("--aplicar", self.item("origin").correcao)

    def test_fora_da_main_e_aviso(self):
        self.git("switch", "-q", "-c", "outra")
        i = self.item("branch")
        self.assertEqual(i.nivel, "AVISO")
        self.assertIn("outra", i.detalhe)

    def test_commit_a_enviar_aparece_no_detalhe(self):
        self.commit("segunda")
        self.assertIn("1 a enviar", self.item("envio").detalhe)

    def test_nada_enviado_ainda_e_aviso(self):
        self.git("update-ref", "-d", "refs/remotes/origin/main")
        self.assertEqual(self.item("envio").nivel, "AVISO")

    def test_nunca_sincronizou_e_aviso(self):
        os.remove(os.path.join(instalar.HOOKDIR, "state", "sincronizacao.json"))
        self.assertEqual(self.item("sincronizacao").nivel, "AVISO")

    def test_pendencias_do_estado_viram_aviso_com_o_comando_instalado(self):
        self.estado(motivo="credencial", conflito=["a.md"], marcador=["m.md"],
                    credencial=[{"commit": "abc", "arquivo": "x.md", "linha": 1, "tipo": "JWT"}])
        avisos = achar(doctor.cofre(self.k, self.mh), "cofre", "sincronizacao", "AVISO")
        self.assertEqual([i.detalhe for i in avisos],
                         ["CONFLITO", "CREDENCIAL", "MARCADOR DE CONFLITO"])
        script = os.path.join(instalar.HOOKDIR, "sincronizar.py")
        self.assertIn('python "%s" --liberar abc' % script, avisos[1].correcao)

    def test_envio_preso_ao_app_e_dito_no_detalhe(self):
        arq = os.path.join(instalar.HOOKDIR, "state", "envio-disparo.json")
        instalar.gravar(arq, json.dumps({"breakaway": False, "quando": "x"}))
        self.assertIn("fechar o app", self.item("sincronizacao").detalhe)
        instalar.gravar(arq, json.dumps({"breakaway": True, "quando": "x"}))
        self.assertNotIn("fechar o app", self.item("sincronizacao").detalhe)

    def ligar_espelho(self):
        self.config(remoto_cofre=self.remoto, espelho_cofre=self.espelho)
        self.git("remote", "add", "backup", self.espelho)
        self.git("push", "-q", "backup", "refs/heads/*:refs/heads/*")
        instalar.gravar(os.path.join(self.cofre, ".git", "hooks", "post-commit"),
                        instalar.cofre_remoto.HOOK_ESPELHO)
        instalar.gravar(os.path.join(self.cofre, ".git", "hooks", "post-merge"),
                        instalar.cofre_remoto.HOOK_ESPELHO)

    def test_espelho_sem_hook_e_falha(self):
        self.ligar_espelho()
        os.remove(os.path.join(self.cofre, ".git", "hooks", "post-commit"))
        i = self.item("espelho")
        self.assertEqual(i.nivel, "FALHA")
        self.assertIn("--espelho-cofre", i.correcao)

    def test_espelho_fora_do_ar_e_aviso(self):
        self.ligar_espelho()
        shutil.rmtree(self.espelho, onerror=doctor._liberar)
        self.assertEqual(self.item("espelho").nivel, "AVISO")

    def test_espelho_atrasado_mostra_o_ultimo_erro(self):
        self.ligar_espelho()
        os.remove(os.path.join(self.cofre, ".git", "hooks", "post-commit"))
        self.commit("segunda")
        instalar.gravar(os.path.join(self.cofre, ".git", "hooks", "post-commit"),
                        instalar.cofre_remoto.HOOK_ESPELHO)
        instalar.gravar(os.path.join(self.cofre, ".git", "backup-erro.log"),
                        "2026-01-01 10:00:00 antigo\n2026-01-02 10:00:00 disco cheio\n")
        i = self.item("espelho")
        self.assertEqual(i.nivel, "AVISO")
        self.assertIn("1 commit", i.detalhe)
        self.assertIn("disco cheio", i.detalhe)
        self.assertNotIn("antigo", i.detalhe)

    def test_espelho_sem_uma_branch_nao_esta_em_dia(self):
        self.ligar_espelho()
        self.git("branch", "historico")
        i = self.item("espelho")
        self.assertEqual(i.nivel, "AVISO")
        self.assertIn("historico", i.detalhe)

    def test_tag_com_o_nome_da_branch_nao_atrasa_o_espelho(self):
        self.git("branch", "historico")
        self.ligar_espelho()
        self.git("tag", "historico")
        self.assertEqual(self.item("espelho").nivel, "OK")

    def test_espelho_com_outro_historico_nao_sugere_push(self):
        self.ligar_espelho()
        self.git("commit", "-q", "--amend", "-m", "outro historico")
        i = self.item("espelho")
        self.assertEqual(i.nivel, "AVISO")
        self.assertNotIn("push", i.correcao)

    def test_espelho_a_frente_do_cofre_e_aviso(self):
        self.commit("a mais")
        self.ligar_espelho()
        self.git("reset", "-q", "--hard", "HEAD~1")
        self.assertEqual(self.item("espelho").nivel, "AVISO")

    def test_merge_e_conferido_na_hora(self):
        self.estado(motivo="merge-pendente")
        self.assertEqual(self.item("sincronizacao").nivel, "OK")
        self.estado()
        instalar.gravar(os.path.join(self.cofre, ".git", "MERGE_HEAD"), self.git("rev-parse", "HEAD"))
        self.assertEqual(self.item("sincronizacao").detalhe, "PARADA")

    def test_rebase_parado_nao_manda_trocar_de_branch(self):
        os.makedirs(os.path.join(self.cofre, ".git", "rebase-merge"))
        instalar.gravar(os.path.join(self.cofre, ".git", "HEAD"), self.git("rev-parse", "HEAD"))
        self.assertIsNone(self.item("branch"))
        self.assertEqual(self.item("sincronizacao").detalhe, "PARADA")

    def test_sistema_ainda_versionado_e_aviso(self):
        instalar.gravar(os.path.join(self.cofre, "_SISTEMA", "x.md"), "x\n")
        self.git("add", "-f", "_SISTEMA/x.md")
        self.git("commit", "-q", "-m", "s")
        self.assertEqual(self.item("_SISTEMA").nivel, "AVISO")

    def test_sistema_editado_no_cofre_ja_aparece_como_editado_na_maquina(self):
        _mudo(instalar.aplicar, dict(self.mh, cfg=instalar.ler_json(instalar.CONFIG)))
        alvo = os.path.join(self.cofre, "_SISTEMA", "PROTOCOLO.md")
        instalar.gravar(alvo, instalar.ler(alvo) + "\neditado\n")
        a = achar(doctor.instalacao(self.k, self.mh), "instalacao", "editado")
        self.assertIn("cofre/_SISTEMA/PROTOCOLO.md", a[0].detalhe)

    def test_hooks_do_doctor_rodam_sem_sincronizar(self):
        self.config(remoto_cofre=self.remoto, espelho_cofre=self.espelho)
        with doctor._casa_temporaria(self.k, self.mh) as (casa, hooks, cwd, transcript, env):
            cfg = instalar.ler_json(os.path.join(hooks, "segundo-cerebro", "config.json"))
        self.assertNotIn("remoto_cofre", cfg)
        self.assertNotIn("espelho_cofre", cfg)


class EsforcoDoctor(base.EdicaoNaMaquina):
    def conferir(self, settings):
        instalar.gravar(instalar.SETTINGS, json.dumps(settings))
        return doctor.esforco(instalar, self.m)

    def test_effort_do_topo_sem_nivel_por_modelo_avisa_e_o_aplicar_resolve(self):
        settings = {"effortLevel": "high", "modelSettings": {
            "claude-opus-5-6": {"effortLevel": "high"},
            "claude-haiku-5-5": {"autoCompactWindow": "auto"}}}
        itens = self.conferir(settings)
        self.assertEqual([(i.nome, i.nivel) for i in itens], [("effortLevel ignorado", "AVISO")])
        self.assertIn("claude-haiku-5-5", itens[0].detalhe)
        self.assertNotIn("claude-opus-5-6", itens[0].detalhe)
        self.assertIn("--aplicar", itens[0].correcao)
        itens = self.conferir(instalar.settings_mesclado(self.m)[1])
        self.assertEqual([i.nivel for i in itens], ["OK"])
        self.assertIn("claude-opus-5-6 high", itens[0].detalhe)
        self.assertIn("claude-haiku-5-5 medium", itens[0].detalhe)

    def test_sem_effort_do_topo_nao_ha_o_que_avisar(self):
        for settings in ({}, {"modelSettings": "x"}, {"modelSettings": {"claude-opus-5-6": "x"}}):
            itens = self.conferir(settings)
            self.assertEqual([i.nivel for i in itens], ["OK"], settings)
            self.assertIn("claude-opus-5-6 padrao", itens[0].detalhe)

    def test_sem_claude_ou_json_invalido_fica_calado(self):
        instalar.gravar(instalar.SETTINGS, "{quebrado")
        self.assertEqual(doctor.esforco(instalar, self.m), [])
        self.assertEqual(doctor.esforco(instalar, dict(self.m, ferramentas={"codex"})), [])


class PermissoesDoctor(base.EdicaoNaMaquina):
    def setUp(self):
        super().setUp()
        self.pasta = os.path.realpath(self.tmp).replace("\\", "/")

    def conferir(self, *regras):
        instalar.gravar(instalar.SETTINGS, json.dumps({"permissions": {"allow": list(regras)}}))
        return doctor.permissoes(instalar, self.m)

    def leitura(self, caminho):
        if os.name == "nt":
            return "Read(//%s%s)" % (caminho[0].lower(), caminho[2:])
        return "Read(/%s)" % caminho

    def test_regras_boas_dao_um_ok(self):
        itens = self.conferir(self.leitura(self.pasta + "/**"), "Bash(dotnet build *)",
                              "Bash(git status)", "WebFetch(domain:exemplo.com)")
        self.assertEqual([(i.nivel, i.detalhe) for i in itens], [("OK", "4 conferidas")])

    def test_login_na_url_avisa_sem_mostrar_o_login(self):
        itens = self.conferir("Bash(ls)", "Bash(git clone http://fulano:segredo@exemplo.com/a.git)")
        self.assertEqual([(i.nome, i.nivel) for i in itens], [("login na URL", "AVISO")])
        self.assertIn(": 2", itens[0].detalhe)
        self.assertNotIn("fulano", repr(itens))
        self.assertNotIn("segredo", repr(itens))

    def test_caminho_que_sumiu_avisa(self):
        itens = self.conferir(self.leitura(self.pasta + "/**"),
                              self.leitura(self.pasta + "/nao-existe-xyz/**"))
        self.assertEqual([i.nome for i in itens], ["caminho que nao existe"])
        self.assertIn(": 2", itens[0].detalhe)

    @unittest.skipUnless(os.name == "nt", "letra de unidade so existe no Windows")
    def test_caminho_dentro_de_comando_do_windows(self):
        morto = (self.pasta + "/nao-existe-xyz/a b/x").replace("/", "\\\\")
        novo = (self.pasta + "/pasta nova").replace("/", "\\\\")
        itens = self.conferir('Bash(git -C "%s" status)' % morto, 'Bash(mkdir "%s")' % novo,
                              "Bash(git clone http://exemplo.com/a.git)")
        self.assertEqual([i.nome for i in itens], ["caminho que nao existe"])
        self.assertTrue(itens[0].detalhe.endswith(": 1"), itens[0].detalhe)

    def test_git_de_escrita_liberado_avisa(self):
        itens = self.conferir("Bash(git add *)", "Bash(git commit -m ' *)", "Bash(git commit:*)",
                              "Bash(git *)", "Bash(git log *)", "Bash(git add README.md)")
        self.assertEqual([i.nome for i in itens], ["git add/commit liberado"])
        self.assertTrue(itens[0].detalhe.endswith(": 1, 2, 3, 4"), itens[0].detalhe)

    def test_sem_settings_ou_json_invalido_nao_repete_o_aviso(self):
        if os.path.exists(instalar.SETTINGS):
            os.remove(instalar.SETTINGS)
        self.assertEqual(doctor.permissoes(instalar, self.m), [])
        instalar.gravar(instalar.SETTINGS, "{quebrado")
        self.assertEqual(doctor.permissoes(instalar, self.m), [])


class OpcoesDoctor(unittest.TestCase):
    def test_opcoes_novas_sao_validas(self):
        self.assertEqual(instalar.opcoes_invalidas({"--doctor", "--rede"}), [])


def tearDownModule():
    base.conferir_maquina()


if __name__ == "__main__":
    unittest.main()
