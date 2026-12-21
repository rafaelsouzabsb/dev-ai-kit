# -*- coding: utf-8 -*-
"""Robustez do instalador: leitura tolerante, pre-checagem e subprocess."""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_instalar as base  # noqa: E402

import doctor  # noqa: E402

instalar = base.instalar
session_start = base.session_start
plataforma = base.plataforma

try:
    import tomllib  # noqa: F401
except ImportError:
    tomllib = None


def _mudo(f, *a):
    saida = io.StringIO()
    sys.stdout, antigo = saida, sys.stdout
    try:
        return f(*a), saida.getvalue()
    finally:
        sys.stdout = antigo


def _mtimes(pasta):
    r = {}
    for raiz, _, arqs in os.walk(pasta):
        for a in arqs:
            p = os.path.join(raiz, a)
            r[p] = os.path.getmtime(p)
    return r


class _Base(base.EdicaoNaMaquina):
    def _bruto(self, caminho, texto):
        os.makedirs(os.path.dirname(caminho), exist_ok=True)
        with open(caminho, "wb") as f:
            f.write(texto.encode("utf-8"))


class LeituraTolerante(_Base):

    def test_settings_com_bom_aplica(self):
        self._bruto(instalar.SETTINGS, u"\ufeff{}")
        _mudo(instalar.aplicar, self.m)
        with open(instalar.SETTINGS, "rb") as f:
            bruto = f.read()
        self.assertFalse(bruto.startswith(b"\xef\xbb\xbf"))
        self.assertIn("attribution", json.loads(bruto.decode("utf-8")))

    def test_json_invalido_nao_grava_nada(self):
        self._bruto(instalar.SETTINGS, "{,}")
        antes = _mtimes(instalar.CLAUDE)
        r, saida = _mudo(instalar.aplicar, self.m)
        self.assertEqual(r, -1)
        self.assertEqual(_mtimes(instalar.CLAUDE), antes)
        self.assertFalse(os.path.exists(instalar.ESTADO))
        self.assertIn(instalar.SETTINGS, saida)

    def test_quadro_de_pendencias_cita_o_arquivo_e_o_erro(self):
        self._bruto(instalar.SETTINGS, "{,}")
        _mudo(instalar.aplicar, self.m)
        falhas = [x for t, x in instalar.PENDENCIAS if t == "falha"]
        self.assertEqual(len(falhas), 1)
        self.assertIn("config do usuario invalida", falhas[0])
        self.assertIn(instalar.SETTINGS, falhas[0])
        r, quadro = _mudo(instalar.quadro_pendencias)
        self.assertEqual(r, 1)
        self.assertIn(instalar.SETTINGS, quadro)

    def test_ler_json_ausente_devolve_padrao(self):
        p = os.path.join(self.tmp, "nao-existe.json")
        self.assertEqual(instalar.ler_json(p, {"a": 1}), {"a": 1})
        self.assertEqual(instalar.ler_json(p), {})

    def test_ler_json_invalido_cita_o_caminho(self):
        p = os.path.join(self.tmp, "ruim.json")
        self._bruto(p, "{,}")
        with self.assertRaises(ValueError) as c:
            instalar.ler_json(p)
        self.assertIn(p, str(c.exception))

    def test_gravar_nao_deixa_temporario(self):
        p = os.path.join(self.tmp, "x", "a.txt")
        instalar.gravar(p, "um\n")
        instalar.gravar(p, "dois\n")
        self.assertEqual(instalar.ler(p), "dois\n")
        self.assertEqual(os.listdir(os.path.dirname(p)), ["a.txt"])

    def test_gravar_por_symlink_escreve_no_alvo_e_mantem_o_link(self):
        alvo = os.path.join(self.tmp, "dotfiles", "settings.json")
        instalar.gravar(alvo, "um\n")
        link = os.path.join(self.tmp, "link", "settings.json")
        os.makedirs(os.path.dirname(link))
        try:
            os.symlink(alvo, link)
        except (OSError, NotImplementedError):
            self.skipTest("o SO nao deixa criar symlink")
        instalar.gravar(link, "dois\n")
        self.assertTrue(os.path.islink(link))
        self.assertEqual(instalar.ler(alvo), "dois\n")

    @unittest.skipIf(os.name == "nt", "o Windows nao guarda bits de permissao")
    def test_gravar_mantem_o_modo_do_arquivo(self):
        p = os.path.join(self.tmp, "x", "executar.sh")
        instalar.gravar(p, "um\n")
        os.chmod(p, 0o750)
        instalar.gravar(p, "dois\n")
        self.assertEqual(os.stat(p).st_mode & 0o777, 0o750)

    @unittest.skipUnless(tomllib, "sem tomllib (Python < 3.11)")
    def test_validar_configs_lista_toml_invalido(self):
        toml = os.path.join(instalar.CODEX, "config.toml")
        self._bruto(toml, "[x")
        erros = instalar.validar_configs(self.m)
        self.assertIn(toml, [c for c, _ in erros])

    def test_validar_configs_ausentes_nao_sao_erro(self):
        self.assertEqual(instalar.validar_configs(self.m), [])


class PermissaoDoCofre(_Base):
    def test_regras_cofre_windows_igual_a_antes(self):
        self.assertEqual(instalar.regras_cofre("D:/Cofres/notas"), [
            "Read(//d/Cofres/notas/**)", "Edit(//d/Cofres/notas/**)",
            "Read(D:/Cofres/notas/**)", "Edit(D:/Cofres/notas/**)"])

    def test_regras_cofre_posix_usa_caminho_absoluto(self):
        self.assertEqual(instalar.regras_cofre("/Users/x/cofre"), [
            "Read(//Users/x/cofre/**)", "Edit(//Users/x/cofre/**)"])

    def test_regra_quebrada_sai_e_as_do_usuario_ficam(self):
        cofre = "/Users/x/cofre"
        self._bruto(instalar.SETTINGS, json.dumps({"permissions": {"allow": [
            "Read(///sers/x/cofre/**)", "Edit(///sers/x/cofre/**)", "Bash(ls:*)"]}}))
        m = dict(self.m, sc=True, cofre=cofre)
        _, novo = instalar.settings_mesclado(m)
        allow = novo["permissions"]["allow"]
        self.assertNotIn("Read(///sers/x/cofre/**)", allow)
        self.assertNotIn("Edit(///sers/x/cofre/**)", allow)
        self.assertIn("Read(//Users/x/cofre/**)", allow)
        self.assertIn("Edit(//Users/x/cofre/**)", allow)
        self.assertIn("Bash(ls:*)", allow)


class McpSemClaudeJson(_Base):
    def setUp(self):
        super().setUp()
        instalar.CLAUDE_JSON = os.path.join(self.tmp, "nao-existe", ".claude.json")

    def test_playwright_pendente_sem_arquivo(self):
        self.assertTrue(instalar.tem(self.m, "claude"))
        self.assertTrue(instalar.playwright_pendente(self.m))

    def test_mcp_pendentes_incluem_playwright_e_context7(self):
        nomes = [n for n, _ in instalar.mcp_pendentes_claude(self.m)]
        self.assertIn("playwright", nomes)
        self.assertIn("context7", nomes)


class AgentsDoCodexComoEspelho(_Base):
    def setUp(self):
        super().setUp()
        self.m = dict(self.m, ferramentas={"claude", "codex"})

    def test_edicao_na_maquina_e_preservada(self):
        _mudo(instalar.aplicar, self.m)
        self.assertTrue(os.path.isfile(instalar.AGENTSMD))
        with open(instalar.AGENTSMD, "a", encoding="utf-8") as f:
            f.write("\nminha regra\n")
        _mudo(instalar.aplicar, self.m)
        self.assertIn("minha regra", instalar.ler(instalar.AGENTSMD))
        (_, _, conflitos, _), _ = _mudo(instalar.comparar, self.m, False)
        self.assertIn("codex/AGENTS.md", conflitos)

    def test_remover_tira_o_arquivo_com_assinatura_igual(self):
        _mudo(instalar.aplicar, self.m)
        self.addCleanup(setattr, instalar, "sim", instalar.sim)
        instalar.sim = lambda pergunta, padrao: True
        _mudo(instalar.remover, self.m)
        self.assertFalse(os.path.exists(instalar.AGENTSMD))


class Orfaos(_Base):
    def _instalar_velha(self, texto="velha\n"):
        _mudo(instalar.aplicar, self.m)
        alvo = os.path.join(instalar.CLAUDE, "skills", "velha", "SKILL.md")
        self._bruto(alvo, texto)
        est = instalar.ler_estado()
        est["instalados"]["claude/skills/velha/SKILL.md"] = instalar.assinatura("velha\n")
        self._bruto(instalar.ESTADO, json.dumps(est))
        return alvo

    def test_arquivo_que_saiu_do_repo_sai_com_backup(self):
        alvo = self._instalar_velha()
        _, saida = _mudo(instalar.aplicar, self.m)
        self.assertFalse(os.path.exists(alvo))
        self.assertFalse(os.path.isdir(os.path.dirname(alvo)))
        self.assertTrue(os.path.isdir(instalar.CLAUDE))
        self.assertTrue(os.path.isfile(
            os.path.join(instalar.BACKUP, "claude", "skills", "velha", "SKILL.md")))
        self.assertNotIn("claude/skills/velha/SKILL.md", instalar.ler_estado()["instalados"])

    def test_orfao_editado_fica_e_aparece(self):
        alvo = self._instalar_velha("velha\neditada\n")
        _, saida = _mudo(instalar.aplicar, self.m)
        self.assertTrue(os.path.isfile(alvo))
        self.assertIn("fora do repo, editado na maquina", saida)
        self.assertIn("claude/skills/velha/SKILL.md", instalar.ler_estado()["instalados"])

    def _orfao(self, rotulo, destino, texto="velha\n"):
        self._bruto(destino, texto)
        est = instalar.ler_estado()
        est.setdefault("instalados", {})[rotulo] = instalar.assinatura(texto)
        self._bruto(instalar.ESTADO, json.dumps(est))
        return est["instalados"]

    def test_ferramenta_nao_detectada_nao_decide(self):
        _mudo(instalar.aplicar, dict(self.m, ferramentas={"claude", "cursor"}))
        agente = os.path.join(instalar.CURSOR, "agents", "qa.md")
        self.assertTrue(os.path.isfile(agente))
        velho = os.path.join(instalar.CURSOR, "agents", "velho.md")
        self._orfao("cursor/agents/velho.md", velho)
        _mudo(instalar.aplicar, self.m)
        self.assertTrue(os.path.isfile(agente))
        self.assertIn("cursor/agents/qa.md", instalar.ler_estado()["instalados"])
        self.assertFalse(os.path.exists(velho))

    def test_cofre_desligado_nao_remove(self):
        rotulo = "claude/hooks/segundo-cerebro/hook_que_saiu.py"
        hook = os.path.join(instalar.HOOKDIR, "hook_que_saiu.py")
        instalados = self._orfao(rotulo, hook)
        self.assertEqual(instalar.orfaos(dict(self.m, sc=False), instalados), [])
        self.assertEqual(instalar.orfaos(dict(self.m, sc=True), instalados), [(rotulo, hook)])
        _mudo(instalar.aplicar, self.m)
        self.assertTrue(os.path.isfile(hook))

    def test_remover_tira_orfao_com_assinatura_igual(self):
        velha = os.path.join(instalar.CLAUDE, "skills", "velha", "SKILL.md")
        editada = os.path.join(instalar.CLAUDE, "skills", "editada", "SKILL.md")
        self._orfao("claude/skills/velha/SKILL.md", velha)
        self._orfao("claude/skills/editada/SKILL.md", editada)
        self._bruto(editada, "mexi\n")
        self.addCleanup(setattr, instalar, "sim", instalar.sim)
        instalar.sim = lambda pergunta, padrao: True
        _mudo(instalar.remover, self.m)
        self.assertFalse(os.path.exists(velha))
        self.assertTrue(os.path.isfile(editada))
        self.assertTrue(os.path.isfile(
            os.path.join(instalar.BACKUP, "claude", "skills", "velha", "SKILL.md")))

    def test_espelho_e_gerado_nao_sao_orfaos(self):
        for rotulo in ("codex/AGENTS.md", "codex/hooks.json", "copilot/copilot-instructions.md",
                       "cursor/hooks.json", "rotulo/desconhecido.md",
                       "claude/hooks/segundo-cerebro/" + os.path.basename(instalar.LANCADOR)):
            self.assertIsNone(instalar.origem_do_rotulo(rotulo), rotulo)


class SubprocessSeguro(unittest.TestCase):
    def test_run_decodifica_utf8(self):
        cmd = [sys.executable, "-c",
               "import sys; sys.stderr.buffer.write('Área'.encode()); sys.exit(1)"]
        r, saida = _mudo(instalar.run, cmd, "x")
        self.assertFalse(r)
        self.assertIn(u"Área", saida)

    def test_run_timeout_nao_levanta(self):
        r, _ = _mudo(instalar.run, [sys.executable, "-c", "import time; time.sleep(5)"], "x", 1)
        self.assertFalse(r)

    def test_run_de_comando_inexistente_vira_falha(self):
        self.addCleanup(lambda: instalar.PENDENCIAS.__delitem__(slice(None)))
        r, _ = _mudo(instalar.run, [os.path.join(tempfile.gettempdir(), "nao-existe-kit-x")], "x")
        self.assertFalse(r)
        self.assertEqual(instalar.PENDENCIAS[-1][0], "falha")
        self.assertIn("x", instalar.PENDENCIAS[-1][1])

    def test_ambiente_sem_prompt_do_git(self):
        self.assertEqual(instalar.AMBIENTE_SUB["GIT_TERMINAL_PROMPT"], "0")




class _Principal(_Base):
    """Roda o main de verdade, sem rede, sem PATH novo e sem tocar a maquina."""

    def setUp(self):
        super().setUp()
        nomes = ("testar_mcp", "atualizar_path", "sim", "PENDENCIAS", "confirmar", "perguntar_sn")
        self.guardado = {k: getattr(instalar, k) for k in nomes if hasattr(instalar, k)}
        instalar.testar_mcp = lambda: True
        self.doctor_chamadas = []
        self.doctor_itens = []
        self._rodar = doctor.rodar
        doctor.rodar = lambda k, m, rede=False: self.doctor_chamadas.append(rede) or list(self.doctor_itens)
        self.addCleanup(setattr, doctor, "rodar", self._rodar)
        instalar.atualizar_path = lambda: None
        instalar.sim = lambda pergunta, padrao: True
        instalar.perguntar_sn = lambda pergunta: False
        self.addCleanup(self._restaurar)
        self.argv = sys.argv

    def _restaurar(self):
        sys.argv = self.argv
        for k, v in self.guardado.items():
            setattr(instalar, k, v)

    def _main(self, *args):
        sys.argv = ["instalar.py", "--sem-cofre", "--ferramentas=claude"] + list(args)
        return _mudo(instalar.main)


class OpcoesEQuadro(_Principal):

    def test_aplicar_roda_o_doctor_uma_vez_e_falha_vira_pendencia(self):
        self.doctor_itens = [doctor.Item("mcp", "context7", "FALHA", "fora do ar", "rode de novo"),
                             doctor.Item("clis", "gh", "AVISO", "sem login", "gh auth login"),
                             doctor.Item("base", "python", "OK", None, None)]
        testes = []
        instalar.testar_mcp = lambda: testes.append(1) or True
        r, saida = self._main("--aplicar")
        self.assertEqual(r, 1)
        self.assertEqual(self.doctor_chamadas, [False])
        self.assertEqual(testes, [])
        self.assertIn("Pendencias", saida)
        self.assertIn(("falha", "mcp: context7 (fora do ar)\nrode de novo"), instalar.PENDENCIAS)
        self.assertIn(("aviso", "clis: gh (sem login)\ngh auth login"), instalar.PENDENCIAS)

    def test_aplicar_so_com_aviso_do_doctor_sai_com_0(self):
        self.doctor_itens = [doctor.Item("clis", "gh", "AVISO", "sem login", "gh auth login")]
        r, _ = self._main("--aplicar")
        self.assertEqual(r, 0)

    def test_rede_com_aplicar_liga_o_teste_de_rede_do_doctor(self):
        r, _ = self._main("--aplicar", "--rede")
        self.assertEqual(r, 0)
        self.assertEqual(self.doctor_chamadas, [True])

    def test_aplicar_que_falha_nao_roda_o_doctor(self):
        antigo = instalar.aplicar
        instalar.aplicar = lambda m, args=None: -1
        self.addCleanup(setattr, instalar, "aplicar", antigo)
        r, _ = self._main("--aplicar")
        self.assertEqual(r, 1)
        self.assertEqual(self.doctor_chamadas, [])

    def test_opcao_desconhecida_sai_com_2_e_lista_as_validas(self):
        sys.argv = ["instalar.py", "--aplicr"]
        erro = io.StringIO()
        sys.stderr, antigo = erro, sys.stderr
        try:
            with self.assertRaises(SystemExit) as c:
                instalar.main()
        finally:
            sys.stderr = antigo
        self.assertEqual(c.exception.code, 2)
        self.assertIn("--aplicr", erro.getvalue())
        self.assertIn("--aplicar", erro.getvalue())

    def test_toda_opcao_da_tabela_do_readme_e_aceita(self):
        import re
        texto = instalar.ler(os.path.join(instalar.REPO, "README.md"))
        tabela = texto[texto.index("## Comandos do instalador"):texto.index("## Atualizar uma máquina")]
        opcoes = set(re.findall(r"`(--[a-z-]+=?)", tabela))
        self.assertIn("--plugin-local", opcoes)
        self.assertEqual(instalar.opcoes_invalidas({o + "x" if o.endswith("=") else o
                                                    for o in opcoes}), [])

    def test_opcao_com_valor_valida_passa(self):
        for a in instalar.OPCOES_VALOR:
            self.assertTrue(a.endswith("="))
        self.assertIn("--ferramentas=", instalar.OPCOES_VALOR)
        self.assertIn("--aplicar", instalar.OPCOES)

    def test_falha_dentro_do_aplicar_mostra_quadro_e_sai_com_1(self):
        instalar.instalar_markitdown = lambda m, aplicar: instalar.falha("pacote x quebrou") or False
        r, saida = self._main("--aplicar")
        self.assertEqual(r, 1)
        self.assertIn("Pendencias", saida)
        self.assertEqual(saida.count("pacote x quebrou"), 2)

    def test_so_aviso_sai_com_0_e_mostra_o_quadro(self):
        instalar.instalar_markitdown = lambda m, aplicar: instalar.aviso("falta y") or False
        r, saida = self._main("--aplicar")
        self.assertEqual(r, 0)
        self.assertIn("Pendencias", saida)

    def test_sem_pendencia_nao_mostra_quadro(self):
        r, saida = self._main("--aplicar")
        self.assertEqual(r, 0)
        self.assertNotIn("Pendencias", saida)

    def test_pendencias_zeram_a_cada_main(self):
        _mudo(instalar.falha, "velha")
        r, saida = self._main("--aplicar")
        self.assertEqual(r, 0)
        self.assertNotIn("velha", saida)

    def test_quadro_devolve_1_so_com_falha(self):
        instalar.PENDENCIAS[:] = [("aviso", "a")]
        self.assertEqual(_mudo(instalar.quadro_pendencias)[0], 0)
        instalar.PENDENCIAS[:] = [("aviso", "a"), ("falha", "b")]
        self.assertEqual(_mudo(instalar.quadro_pendencias)[0], 1)


class ConfigInvalidaNoMain(_Principal):

    def test_settings_invalido_na_simulacao_vira_falha(self):
        self._bruto(instalar.SETTINGS, "{,}")
        r, saida = self._main()
        self.assertEqual(r, 1)
        self.assertIn(instalar.SETTINGS, saida)
        self.assertIn("Pendencias", saida)

    def test_config_invalido_no_maquina_vira_falha(self):
        self._bruto(instalar.CONFIG, "{,}")
        sys.argv = ["instalar.py", "--ferramentas=claude"]
        r, saida = _mudo(instalar.main)
        self.assertEqual(r, 1)
        self.assertIn(instalar.CONFIG, saida)

    def test_settings_invalido_no_remover_vira_falha(self):
        self._bruto(instalar.SETTINGS, "{,}")
        r, saida = self._main("--remover")
        self.assertEqual(r, 1)
        self.assertIn(instalar.SETTINGS, saida)

    def test_ler_json_raiz_nao_objeto_levanta_com_caminho(self):
        p = os.path.join(self.tmp, "lista.json")
        self._bruto(p, "[]")
        with self.assertRaises(ValueError) as c:
            instalar.ler_json(p)
        self.assertIn(p, str(c.exception))


class VersoesBackupSelo(_Base):

    def _main(self, *args):
        argv = sys.argv
        sys.argv = ["instalar.py", "--sem-cofre", "--ferramentas=claude"] + list(args)
        try:
            return _mudo(instalar.main)
        finally:
            sys.argv = argv

    def test_playwright_fixo_nos_dois_lugares(self):
        self.assertEqual(instalar.PLAYWRIGHT_VERSAO, "0.0.86")
        self.assertEqual(instalar.PLAYWRIGHT["args"], ["@playwright/mcp@0.0.86"])
        self.assertEqual(instalar.PLAYWRIGHT_ADD[-1], "@playwright/mcp@0.0.86")

    def test_winget_com_sim_aceita_os_termos(self):
        flags = ["--accept-source-agreements", "--accept-package-agreements"]
        _, cmd = plataforma.instalacao("claude", plataforma.WINDOWS, achar=lambda n: n, sim=True)
        for f in flags:
            self.assertIn(f, cmd)
        _, cmd = plataforma.instalacao("claude", plataforma.WINDOWS, achar=lambda n: n)
        for f in flags:
            self.assertNotIn(f, cmd)

    def test_winget_do_obsidian_com_sim_aceita_os_termos(self):
        flags = ["--accept-source-agreements", "--accept-package-agreements"]
        self.addCleanup(setattr, shutil, "which", shutil.which)
        shutil.which = lambda n, *a, **kw: "C:/winget.exe" if n == "winget" else None
        _, cmd = plataforma.instalador_obsidian(plataforma.WINDOWS, sim=True)
        for f in flags:
            self.assertIn(f, cmd)
        _, cmd = plataforma.instalador_obsidian(plataforma.WINDOWS)
        for f in flags:
            self.assertNotIn(f, cmd)

    def test_obsidian_repassa_o_sim(self):
        pedidos = []
        for mod, nome, valor in (
                (plataforma, "instalador_obsidian",
                 lambda sistema=None, sim=False: pedidos.append(sim) or ("baixe", None)),
                (instalar, "obsidian_exe", lambda: None),
                (instalar, "cofre_registrado", lambda cofre: True)):
            self.addCleanup(setattr, mod, nome, getattr(mod, nome))
            setattr(mod, nome, valor)
        _mudo(instalar.obsidian, dict(self.m, cofre=self.tmp, sim=True), True)
        _mudo(instalar.obsidian, dict(self.m, cofre=self.tmp, sim=False), True)
        self.assertEqual(pedidos, [True, False])

    def test_original_guardado_na_primeira_vez_e_sobrevive_a_rotacao(self):
        self._bruto(instalar.SETTINGS, u'{"meu": 1}')
        _mudo(instalar.aplicar, self.m)
        copia = os.path.join(instalar.BACKUP_ORIGINAL, "settings.json")
        self.assertEqual(json.loads(instalar.ler(copia)), {"meu": 1})
        base_ = os.path.dirname(instalar.BACKUP)
        for i in range(11):
            os.makedirs(os.path.join(base_, "2020010%02d-000000" % i))
            instalar.limpar_antigos()
        self.assertTrue(os.path.isfile(copia))

    def test_original_nao_e_trocado_pelo_arquivo_ja_mexido(self):
        self._bruto(instalar.SETTINGS, u'{"meu": 1}')
        _mudo(instalar.aplicar, self.m)
        self._bruto(instalar.SETTINGS, u'{"meu": 2}')
        _mudo(instalar.aplicar, dict(self.m, forcar=True))
        copia = os.path.join(instalar.BACKUP_ORIGINAL, "settings.json")
        self.assertEqual(json.loads(instalar.ler(copia)), {"meu": 1})

    def test_selo_velho_avisa_na_simulacao(self):
        _mudo(instalar.aplicar, self.m)
        est = instalar.ler_estado()
        est["commit"] = "abc1234"
        instalar.gravar(instalar.ESTADO, json.dumps(est))
        r, saida = self._main()
        self.assertIn("Tudo em dia", saida)
        self.assertIn("selo do kit em abc1234; rode --aplicar para atualizar", saida)

    def test_selo_igual_nao_avisa(self):
        _mudo(instalar.aplicar, self.m)
        est = instalar.ler_estado()
        est["commit"] = instalar.commit_repo()
        instalar.gravar(instalar.ESTADO, json.dumps(est))
        r, saida = self._main()
        self.assertNotIn("selo do kit", saida)


class MarkItDownEmVenv(_Base):

    def setUp(self):
        super().setUp()
        self.orig_py310 = instalar.python310
        self.rodados = []
        for nome, valor in (("instalar_pacote", lambda cmd: self.rodados.append(cmd) or True),
                            ("python310", lambda: "/py/python3.12")):
            self.addCleanup(setattr, instalar, nome, getattr(instalar, nome))
            setattr(instalar, nome, valor)
        self.instalar_markitdown = self.orig["instalar_markitdown"]
        self.addCleanup(setattr, sys, "stdout", sys.stdout)
        self.saida = io.StringIO()
        sys.stdout = self.saida
        self.venv_py = os.path.join(instalar.VENV_MARKITDOWN,
                                    *(("Scripts", "python.exe") if os.name == "nt"
                                      else ("bin", "python")))

    def _criar_venv(self):
        os.makedirs(os.path.dirname(self.venv_py))
        open(self.venv_py, "w").close()

    def test_sem_venv_cria_e_instala_pelo_python_do_venv(self):
        self.instalar_markitdown({"ferramentas": [], "sim": True}, True)
        self.assertEqual(self.rodados[0], ["/py/python3.12", "-m", "venv",
                                           instalar.VENV_MARKITDOWN])
        self.assertEqual(self.rodados[1][:4], [self.venv_py, "-m", "pip", "install"])
        self.assertEqual(self.rodados[1][-len(instalar.MARKITDOWN_PACOTES):],
                         instalar.MARKITDOWN_PACOTES)

    def test_servidor_aponta_para_o_python_do_venv(self):
        instalar.markitdown_versao = lambda: instalar.MARKITDOWN_MCP_VERSAO
        self._criar_venv()
        self.assertEqual(instalar.mcp_servidores()["markitdown"]["command"], self.venv_py)
        instalar.gravar(instalar.CLAUDE_JSON, json.dumps({"mcpServers": {}}))
        cmd = dict(instalar.mcp_pendentes_claude({"ferramentas": ["claude"]}))["markitdown"]
        self.assertEqual(cmd[-3:], [self.venv_py, "-m", "markitdown_mcp"])

    def test_sem_venv_o_servidor_usa_o_python_dos_hooks(self):
        instalar.markitdown_versao = lambda: instalar.MARKITDOWN_MCP_VERSAO
        self.assertEqual(instalar.mcp_servidores()["markitdown"]["command"], instalar.python_exe())

    def test_versao_vem_do_venv_quando_existe(self):
        instalar.markitdown_versao = self.orig["markitdown_versao"]
        usados = []

        def falso(cmd, *a, **k):
            usados.append(cmd[0])
            return type("R", (), {"returncode": 0, "stdout": "9.9\n"})()
        self.addCleanup(setattr, instalar.subprocess, "run", instalar.subprocess.run)
        instalar.subprocess.run = falso
        self.assertEqual(instalar.markitdown_versao(), "9.9")
        self._criar_venv()
        instalar.markitdown_versao()
        self.assertEqual(usados, [instalar.python_exe(), self.venv_py])

    def test_sem_python_310_avisa_e_nao_registra(self):
        instalar.python310 = lambda: None
        antes = list(instalar.PENDENCIAS)
        self.addCleanup(lambda: instalar.PENDENCIAS.__setitem__(slice(None), antes))
        self.assertFalse(self.instalar_markitdown({"ferramentas": [], "sim": True}, True))
        self.assertEqual(self.rodados, [])
        self.assertEqual(instalar.PENDENCIAS[len(antes):][0][0], "aviso")
        self.assertIn("Python 3.10", instalar.PENDENCIAS[-1][1])
        self.assertNotIn("markitdown", instalar.mcp_servidores())

    def test_servidor_markitdown_existente_nao_e_tocado(self):
        instalar.markitdown_versao = lambda: instalar.MARKITDOWN_MCP_VERSAO
        self._criar_venv()
        instalar.gravar(instalar.CLAUDE_JSON, json.dumps(
            {"mcpServers": {"markitdown": {"command": "outro"}}}))
        nomes = [n for n, _ in instalar.mcp_pendentes_claude({"ferramentas": ["claude"]})]
        self.assertNotIn("markitdown", nomes)

    def test_python310_ignora_o_atalho_da_loja(self):
        def falso(cmd, *a, **k):
            if cmd[0] == "python3.11":
                return type("R", (), {"returncode": 0, "stdout": "3.11\n/ok/python3.11\n"})()
            return type("R", (), {"returncode": 9009, "stdout": ""})()
        for obj, nome, valor in ((instalar.subprocess, "run", falso),
                                 (instalar.shutil, "which", lambda n, *a, **k: "/x/" + n),
                                 (instalar, "python310", self.orig_py310)):
            self.addCleanup(setattr, obj, nome, getattr(obj, nome))
            setattr(obj, nome, valor)
        self.assertEqual(instalar.python310(), "/ok/python3.11")


class ClienteSemPasta(_Base):

    def setUp(self):
        super().setUp()
        self.addCleanup(setattr, instalar, "perguntar_clientes", instalar.perguntar_clientes)

    def _maquina_json(self, clientes, **extra):
        instalar.gravar(instalar.MAQUINA, json.dumps(
            dict({"segundo_cerebro": True, "cofre": "D:/cofre", "clientes": clientes}, **extra)))

    def test_cliente_sem_pasta_pergunta_so_por_ele_e_mantem_os_outros(self):
        self._maquina_json({"a": ["D:/A"], "b": []})
        chamadas = []

        def falso(niveis=None, so_nomes=None):
            chamadas.append(so_nomes)
            return {n: ["D:/" + n.upper()] for n in so_nomes}
        instalar.perguntar_clientes = falso
        m = instalar._maquina([])
        self.assertEqual(chamadas, [["b"]])
        esperado = {"a": ["D:/A"], "b": ["D:/B"]}
        self.assertEqual(m["clientes"], esperado)
        salvo = json.loads(instalar.ler(instalar.MAQUINA))
        self.assertEqual(salvo["clientes"], esperado)
        self.assertNotIn("niveis", salvo)

    def test_cliente_com_pasta_nao_pergunta(self):
        self._maquina_json({"a": ["D:/A"]})
        instalar.perguntar_clientes = lambda *a, **k: self.fail("nao devia perguntar")
        self.assertEqual(instalar._maquina([])["clientes"], {"a": ["D:/A"]})


class _HookStop(unittest.TestCase):
    """Roda o stop.py de uma copia dos hooks, com HOME trocado."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = os.path.join(self.tmp, "home")
        os.makedirs(self.home)
        self.h = os.path.join(self.tmp, "h")
        shutil.copytree(base.HOOKS, self.h, ignore=shutil.ignore_patterns("__pycache__", "state"))
        self.cofre = os.path.join(self.tmp, "cofre")
        os.makedirs(os.path.join(self.cofre, "_SISTEMA"))
        self._cfg()

    def _cfg(self, **extra):
        cfg = dict({"vault": self.cofre, "clientes": {}, "sincronizar_agents": False}, **extra)
        with io.open(os.path.join(self.h, "config.json"), "w", encoding="utf-8") as f:
            json.dump(cfg, f)

    def _git_init(self, identidade=True):
        self.git = ["git", "-C", self.cofre, "-c", "user.name=t", "-c", "user.email=t@t"]
        subprocess.run(self.git + ["init", "-q"], check=True)
        if identidade:
            for k, v in (("user.name", "t"), ("user.email", "t@t")):
                subprocess.run(["git", "-C", self.cofre, "config", k, v], check=True)
        with io.open(os.path.join(self.cofre, "a.md"), "w", encoding="utf-8") as f:
            f.write(u"a\n")
        subprocess.run(self.git + ["add", "-A"], check=True)
        subprocess.run(self.git + ["commit", "-qm", "i"], check=True)

    def _transcript(self, acoes):
        trans = os.path.join(self.tmp, "t.jsonl")
        with io.open(trans, "w", encoding="utf-8") as f:
            for nome, entrada in acoes:
                f.write(json.dumps({"message": {"content": [{"type": "tool_use",
                        "name": nome, "input": entrada}]}}) + "\n")
        return trans

    def _stop(self, sid):
        env = dict(os.environ, HOME=self.home, USERPROFILE=self.home,
                   GIT_CONFIG_GLOBAL=os.path.join(self.tmp, "sem-gitconfig"),
                   GIT_CONFIG_NOSYSTEM="1")
        entrada = json.dumps({"session_id": sid, "transcript_path": self.trans,
                              "stop_hook_active": False}).encode("utf-8")
        out = subprocess.run([sys.executable, os.path.join(self.h, "stop.py")], input=entrada,
                             capture_output=True, env=env).stdout.decode("utf-8")
        return json.loads(out) if out.strip() else {}

    def _trabalho(self, n=3):
        return [("Edit", {"file_path": "D:/proj/x%d.py" % i}) for i in range(n)]


class CobrancaPorSessao(_HookStop):

    def test_edicao_do_proprio_hook_no_repo_conta_como_trabalho(self):
        self.trans = self._transcript(
            [("Edit", {"file_path": "D:/repo/claude/hooks/segundo-cerebro/stop.py"})] * 3)
        self.assertEqual(self._stop("s").get("decision"), "block")

    def test_texto_com_segundo_cerebro_nao_e_registro(self):
        self.trans = self._transcript(self._trabalho() + [
            ("Edit", {"file_path": "D:/proj/README.md",
                      "new_string": u"o segundo c\u00e9rebro guarda notas"})])
        self.assertEqual(self._stop("s").get("decision"), "block")

    def test_bash_que_escreve_no_cofre_conta_como_registro(self):
        cmd = 'cat > "%s/06 - APRENDIZADOS/x.md" <<FIM\nnota\nFIM' % self.cofre.replace("\\", "/")
        self.trans = self._transcript(self._trabalho() + [("Bash", {"command": cmd})])
        self.assertEqual(self._stop("s"), {})

    def test_arquivo_fora_do_cofre_nao_conta_como_registro(self):
        self.trans = self._transcript(self._trabalho() + [
            ("Edit", {"file_path": "C:/Users/x/.claude/CLAUDE.md"})])
        self.assertEqual(self._stop("s").get("decision"), "block")

    def test_commit_de_outra_sessao_nao_silencia_quem_nao_registrou(self):
        self._git_init()
        with io.open(os.path.join(self.cofre, "outra.md"), "w", encoding="utf-8") as f:
            f.write(u"escrita pela sessao B\n")
        self.trans = self._transcript(self._trabalho())
        self.assertEqual(self._stop("A").get("decision"), "block")
        log = subprocess.run(self.git + ["log", "--oneline"], capture_output=True).stdout
        self.assertEqual(len(log.strip().splitlines()), 2, "o commit continua acontecendo")

    def test_falha_do_commit_vai_para_o_erro_log(self):
        self._git_init(identidade=False)
        subprocess.run(["git", "-C", self.cofre, "config", "user.useConfigOnly", "true"], check=True)
        with io.open(os.path.join(self.cofre, "nova.md"), "w", encoding="utf-8") as f:
            f.write(u"x\n")
        self.trans = self._transcript(self._trabalho())
        self._stop("s")
        log = os.path.join(self.h, "state", "erro.log")
        self.assertTrue(os.path.isfile(log))
        with io.open(log, encoding="utf-8") as f:
            self.assertIn("stop.py", f.read())


class EspelhoDoCopilot(_HookStop):

    def setUp(self):
        super(EspelhoDoCopilot, self).setUp()
        self._cfg(sincronizar_agents=True)
        self.texto = u"# regras\nlinha com acento: c\u00e9rebro\n"
        with io.open(os.path.join(self.cofre, "_SISTEMA", "AGENTS-CODEX.md"), "w",
                     encoding="utf-8", newline="\n") as f:
            f.write(self.texto)
        self.trans = self._transcript([])
        self.cop = os.path.join(self.home, ".copilot")
        self.geral = os.path.join(self.cop, "copilot-instructions.md")
        self.vsc = os.path.join(self.cop, "instructions", "dev-ai-setup.instructions.md")

    def _grava(self, caminho, texto):
        os.makedirs(os.path.dirname(caminho), exist_ok=True)
        with io.open(caminho, "w", encoding="utf-8", newline="\n") as f:
            f.write(texto)

    def _le(self, caminho):
        with io.open(caminho, encoding="utf-8", newline="") as f:
            return f.read()

    def test_atualiza_os_dois_arquivos_existentes(self):
        self._grava(self.geral, u"velho\n")
        self._grava(self.vsc, u"velho\n")
        self._stop("s")
        self.assertEqual(self._le(self.geral), self.texto)
        self.assertEqual(self._le(self.vsc), '---\napplyTo: "**"\n---\n\n' + self.texto)

    def test_destino_inexistente_nao_e_criado(self):
        os.makedirs(self.cop)
        self._stop("s")
        self.assertFalse(os.path.exists(self.geral))
        self.assertFalse(os.path.exists(self.vsc))

    def test_cabecalho_igual_ao_do_instalador(self):
        m = dict(base.SEM_COFRE, ferramentas={"copilot"})
        antigo = instalar.COPILOT
        instalar.COPILOT = self.cop
        try:
            itens = {os.path.basename(d): t for _, d, _, t in instalar.espelhos(m)}
        finally:
            instalar.COPILOT = antigo
        vsc = itens["dev-ai-setup.instructions.md"]
        self.assertTrue(vsc.startswith('---\napplyTo: "**"\n---\n\n'))
        self.assertEqual(vsc, '---\napplyTo: "**"\n---\n\n' + itens["copilot-instructions.md"])


class TextosDoProtocolo(unittest.TestCase):

    def test_contexto_pede_versao_n_a(self):
        with io.open(os.path.join(base.HOOKS, "session_start.py"), encoding="utf-8") as f:
            fonte = f.read()
        self.assertIn('versao: ">=8.0" | "15.x" | "n/a"', fonte)
        self.assertNotIn('"15.x" | ""', fonte)
        self.assertIn('arquitetura: api-spa | mvc-monolito | n/a', fonte)
        self.assertNotIn('mvc-monolito | ""', fonte)

    def test_agents_codex_condiciona_a_leitura_dos_indices(self):
        with io.open(os.path.join(instalar.REPO, "cofre", "_SISTEMA", "AGENTS-CODEX.md"),
                     encoding="utf-8") as f:
            texto = f.read()
        self.assertIn(u"só se o bloco `<segundo-cerebro>` não estiver no contexto", texto)


class OrcamentoDosIndices(unittest.TestCase):

    def _linhas(self, rot, n, tam):
        return [u"- %-14s [[%s %03d]] — %s" % (rot, rot, i, u"r" * tam) for i in range(n)]

    def _titulos(self, rot, n):
        return [u"- %s [[%s %03d]]" % (rot, rot, i) for i in range(n)]

    def _cat(self, nome, rot, n, tam):
        return (nome, self._linhas(rot, n, tam), self._titulos(rot, n))

    def _notas(self, cofre, titulos):
        pasta = os.path.join(cofre, "01 - NOTAS")
        os.makedirs(pasta, exist_ok=True)
        for t in titulos:
            with io.open(os.path.join(pasta, t + ".md"), "w", encoding="utf-8") as f:
                f.write(u"corpo")

    def _isolar(self, cfg):
        """Sem tocar no cache de notas do hook nem na configuracao real."""
        for nome, valor in (("load_config", lambda: cfg), ("carrega_cache", lambda: {}),
                            ("salva_cache", lambda novo: None)):
            self.addCleanup(setattr, session_start, nome, getattr(session_start, nome))
            setattr(session_start, nome, valor)

    def test_preferencias_e_decisoes_entram_inteiras_e_aprendizados_nao_some(self):
        cats = [self._cat(u"ÍNDICE - PREFERÊNCIAS", "[global]", 20, 100),
                self._cat(u"ÍNDICE - DECISÕES", "[global]", 20, 100),
                self._cat(u"ÍNDICE - PADRÕES", "[c]", 100, 100),
                self._cat(u"ÍNDICE - APRENDIZADOS", "[c]", 400, 100)]
        texto, reduzidas = session_start.encaixar(cats, 30000)
        self.assertLessEqual(len(texto), 30000)
        for nome, linhas, _ in cats[:2]:
            for linha in linhas:
                self.assertIn(linha, texto)
        for completa, titulo in zip(cats[3][1], cats[3][2]):
            self.assertTrue(completa in texto or titulo in texto, titulo)
        self.assertIn(cats[3][2][-1], texto)
        self.assertEqual(sorted(reduzidas), [u"ÍNDICE - APRENDIZADOS", u"ÍNDICE - PADRÕES"])

    def test_nenhuma_linha_sai_cortada(self):
        cats = [self._cat(u"ÍNDICE - PADRÕES", "[c]", 100, 100),
                self._cat(u"ÍNDICE - APRENDIZADOS", "[c]", 400, 100)]
        for orc in (3000, 9000, 20000, 40000):
            texto, _ = session_start.encaixar(cats, orc)
            validas = set(cats[0][1] + cats[0][2] + cats[1][1] + cats[1][2])
            for linha in texto.splitlines():
                if linha.startswith(u"- "):
                    self.assertIn(linha, validas)

    def test_sem_espaco_nem_para_titulos_corta_em_fim_de_linha_com_aviso(self):
        cats = [self._cat(u"ÍNDICE - APRENDIZADOS", "[c]", 400, 100)]
        texto, reduzidas = session_start.encaixar(cats, 2000)
        self.assertLessEqual(len(texto), 2000)
        self.assertEqual(reduzidas, [u"ÍNDICE - APRENDIZADOS (titulos omitidos)"])
        self.assertIn(u"omitidos", texto)
        for linha in texto.splitlines():
            if linha.startswith(u"- "):
                self.assertIn(linha, cats[0][2])

    def test_sobra_de_categoria_pequena_volta_para_as_outras(self):
        cats = [self._cat(u"ÍNDICE - STACK", "[c]", 3, 50),
                self._cat(u"ÍNDICE - PADRÕES", "[c]", 100, 100)]
        texto, reduzidas = session_start.encaixar(cats, 12000)
        for linha in cats[0][1]:
            self.assertIn(linha, texto)
        completas = sum(1 for l in cats[1][1] if l in texto)
        self.assertGreater(completas, 50)
        self.assertEqual(reduzidas, [u"ÍNDICE - PADRÕES"])

    def test_orcamento_padrao_deriva_das_partes(self):
        cab = len(session_start.CABECALHO_PARTE % (session_start.PARTES, session_start.PARTES)) + 1
        esperado = session_start.PARTES * (session_start.TAMANHO_PARTE - cab) - session_start.MARGEM_QUEBRA
        self.assertEqual(session_start.orcamento_indices({}), esperado)
        self.assertEqual(session_start.orcamento_indices({"max_chars_indices": 24000}), esperado)
        self.assertEqual(session_start.orcamento_indices({"max_chars_indices": 15000}), 15000)

    def test_vitrine_encolhe_antes_dos_indices(self):
        bloco = u"x" * 5000
        corte = session_start.CORTE_ROSTER
        self.assertEqual(session_start.vitrine(bloco, 4000, 9000), bloco[:4000 - len(corte)] + corte)
        self.assertEqual(len(session_start.vitrine(bloco, 4000, 2500)), 2500)
        self.assertEqual(len(session_start.vitrine(bloco, 4000, -300)), session_start.PISO_ROSTER)
        self.assertEqual(len(session_start.vitrine(bloco, 600, -300)), 600)
        self.assertEqual(session_start.vitrine(u"curto", 4000, -300), u"curto")

    def test_contexto_com_cofre_grande_cabe_nas_partes(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        cofre = os.path.join(tmp, "cofre")
        idx = os.path.join(cofre, u"00 - ÍNDICES")
        os.makedirs(idx)
        for nome, n in ((u"ÍNDICE - PREFERÊNCIAS", 20), (u"ÍNDICE - DECISÕES", 20),
                        (u"ÍNDICE - PADRÕES", 150), (u"ÍNDICE - APRENDIZADOS", 300)):
            linhas = [u"- [[%s %03d]] — %s" % (nome[9:], i, u"resumo " * 30) for i in range(n)]
            with io.open(os.path.join(idx, nome + ".md"), "w", encoding="utf-8") as f:
                f.write(u"\n".join(linhas) + u"\n")
            self._notas(cofre, [u"%s %03d" % (nome[9:], i) for i in range(n)])
        cfg = dict(instalar.CONFIG_PADRAO, vault=cofre, clientes={"pessoal": [tmp]})
        cfg.pop("max_chars_indices", None)
        self._isolar(cfg)
        texto = session_start.contexto({"cwd": tmp})
        partes = session_start.dividir(texto)
        self.assertLessEqual(len(partes), session_start.PARTES)
        self.assertNotIn(u"caracteres cortados", partes[-1])
        self.assertIn(u"ÍNDICE - APRENDIZADOS", texto)
        self.assertIn(u"APRENDIZADOS 299]]", texto)
        for i in range(20):
            for cat in (u"PREFERÊNCIAS", u"DECISÕES"):
                self.assertIn(u"[[%s %03d]] — resumo resumo" % (cat, i), texto)
        self.assertIn(u"indices reduzidos", texto)

    def test_orfas_nao_somem_com_cofre_grande(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        cofre = os.path.join(tmp, "cofre")
        idx = os.path.join(cofre, u"00 - ÍNDICES")
        os.makedirs(idx)
        for nome, n in ((u"ÍNDICE - PREFERÊNCIAS", 20), (u"ÍNDICE - DECISÕES", 20),
                        (u"ÍNDICE - PADRÕES", 150), (u"ÍNDICE - APRENDIZADOS", 300)):
            linhas = [u"- [[%s %03d]] — %s" % (nome[9:], i, u"resumo " * 30) for i in range(n)]
            with io.open(os.path.join(idx, nome + ".md"), "w", encoding="utf-8") as f:
                f.write(u"\n".join(linhas) + u"\n")
            self._notas(cofre, [u"%s %03d" % (nome[9:], i) for i in range(n)])
        orfas = [u"Nota orfa numero %02d com titulo razoavelmente longo" % i for i in range(30)]
        self._notas(cofre, orfas)
        cfg = dict(instalar.CONFIG_PADRAO, vault=cofre, clientes={"pessoal": [tmp]})
        self._isolar(cfg)
        texto = session_start.contexto({"cwd": tmp})
        partes = session_start.dividir(texto)
        self.assertLessEqual(len(partes), session_start.PARTES)
        for p in partes:
            self.assertLessEqual(len(p), session_start.TAMANHO_PARTE)
        self.assertNotIn(u"caracteres cortados", partes[-1])
        for t in orfas:
            self.assertIn(u"[[%s]]" % t, texto)

    def test_integridade_conta_linhas_acima_do_teto_por_indice(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        cofre = os.path.join(tmp, "cofre")
        idx = os.path.join(cofre, u"00 - ÍNDICES")
        os.makedirs(idx)
        longa = u"- [[Nota %d]] — " + u"x" * 200
        for nome in (u"ÍNDICE - PADRÕES", u"ÍNDICE - STACK"):
            with io.open(os.path.join(idx, nome + ".md"), "w", encoding="utf-8") as f:
                f.write(u"\n".join(longa % i for i in range(3)) + u"\n- [[Curta]] — ok\n")
        self._notas(cofre, [u"Nota %d" % i for i in range(3)] + [u"Curta"])
        cfg = dict(instalar.CONFIG_PADRAO, vault=cofre, clientes={"pessoal": [tmp]})
        self._isolar(cfg)
        texto = session_start.contexto({"cwd": tmp})
        self.assertIn(u"ÍNDICE - STACK (3), ÍNDICE - PADRÕES (3)", texto)
        self.assertEqual(texto.count(u"LINHA ACIMA DE 120"), 1)

    def _contexto_com_indices(self, indices, notas):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        cofre = os.path.join(tmp, "cofre")
        idx = os.path.join(cofre, u"00 - ÍNDICES")
        os.makedirs(idx)
        for nome, texto in indices.items():
            with io.open(os.path.join(idx, nome + ".md"), "w", encoding="utf-8") as f:
                f.write(texto)
        self._notas(cofre, notas)
        self._isolar(dict(instalar.CONFIG_PADRAO, vault=cofre, clientes={"pessoal": [tmp]}))
        return session_start.contexto({"cwd": tmp})

    def test_nota_repetida_no_mesmo_indice_vira_aviso(self):
        """O merge=union guarda as duas versoes da linha editada nas duas estacoes."""
        texto = self._contexto_com_indices(
            {u"ÍNDICE - PADRÕES": u"- [[Dupla]] — versão de cá\n- [[Única]] — ok\n"
                                  u"- [[Dupla|apelido]] — versão de lá\n",
             u"ÍNDICE - STACK": u"- [[Nos dois]] — ok\n",
             u"ÍNDICE - DECISÕES": u"- [[Nos dois]] — ok\n"},
            [u"Dupla", u"Única", u"Nos dois"])
        self.assertIn(u"NOTA REPETIDA NO MESMO INDICE", texto)
        aviso = texto.split(u"NOTA REPETIDA NO MESMO INDICE")[1]
        self.assertIn(u"  - ÍNDICE - PADRÕES: [[Dupla]]\n", aviso)
        self.assertNotIn(u"Única", aviso)
        self.assertNotIn(u"Nos dois", aviso)

    def test_chave_repetida_no_frontmatter_do_indice_vira_aviso(self):
        texto = self._contexto_com_indices(
            {u"ÍNDICE - PADRÕES": u"---\ntipo: indice\natualizado: 2026-12-20\n"
                                  u"atualizado: 2026-12-21\n---\n\n- [[Nota]] — ok\n",
             u"ÍNDICE - STACK": u"---\ntipo: indice\n---\n\ntipo: solto\ntipo: no corpo\n"},
            [u"Nota"])
        self.assertIn(u"  - ÍNDICE - PADRÕES: atualizado\n", texto)
        self.assertNotIn(u"  - ÍNDICE - STACK:", texto)

    def test_muitas_repetidas_nao_tomam_o_contexto(self):
        nomes = [u"Nota repetida numero %03d" % i for i in range(100)]
        linhas = u"".join(u"- [[%s]] — ok\n" % n for n in nomes)
        texto = self._contexto_com_indices({u"ÍNDICE - PADRÕES": linhas + linhas}, nomes)
        aviso = texto.split(u"NOTA REPETIDA NO MESMO INDICE")[1]
        self.assertEqual(aviso.count(u"  - ÍNDICE - PADRÕES: [["), 20)
        self.assertIn(u"mais 80", aviso)

    def test_indice_sem_repeticao_nao_avisa(self):
        texto = self._contexto_com_indices(
            {u"ÍNDICE - PADRÕES": u"---\ntipo: indice\natualizado: 2026-12-20\n---\n"
                                  u"- [[Nota]] — cita a [[Nota]] de novo\n"}, [u"Nota"])
        self.assertNotIn(u"REPETIDA", texto)
        self.assertNotIn(u"INTEGRIDADE DO COFRE", texto)


class RanqueamentoPorStack(unittest.TestCase):

    _isolar = OrcamentoDosIndices._isolar

    def _cofre(self, notas):
        """notas: (titulo, stack ou None, resumo). Devolve (tmp, cofre)."""
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        cofre = os.path.join(tmp, "cofre")
        idx = os.path.join(cofre, u"00 - ÍNDICES")
        pasta = os.path.join(cofre, "06 - APRENDIZADOS")
        os.makedirs(idx)
        os.makedirs(pasta)
        linhas = []
        for titulo, stack, resumo in notas:
            fm = u"---\nescopo: global\ncliente: [todos]\n"
            if stack is not None:
                fm += u"stack: [%s]\n" % u", ".join(stack)
            with io.open(os.path.join(pasta, titulo + ".md"), "w", encoding="utf-8") as f:
                f.write(fm + u"---\ncorpo\n")
            linhas.append(u"- [[%s]] — %s" % (titulo, resumo))
        with io.open(os.path.join(idx, u"ÍNDICE - APRENDIZADOS.md"), "w", encoding="utf-8") as f:
            f.write(u"\n".join(linhas) + u"\n")
        return tmp, cofre

    def _repo(self, tmp, *arquivos):
        repo = os.path.join(tmp, "repo")
        for a in arquivos:
            caminho = os.path.join(repo, a)
            os.makedirs(os.path.dirname(caminho), exist_ok=True)
            io.open(caminho, "w").close()
        return repo

    def test_detecta_stack_pelos_marcadores_e_ignora_pastas_pesadas(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        repo = self._repo(tmp, "src/Api/Api.csproj", "front/angular.json",
                          "node_modules/x/setup.py")
        self.assertEqual(session_start.stack_do_repositorio(repo),
                         {"dotnet", "sql", "angular", "node"})

    def test_afinidade(self):
        nota = lambda *s: {"stack": list(s)}
        repo = {"dotnet", "sql"}
        self.assertEqual(session_start.afinidade(nota("efcore"), repo), 0)
        self.assertEqual(session_start.afinidade(nota("angular"), repo), 2)
        self.assertEqual(session_start.afinidade(nota(), repo), 1)
        self.assertEqual(session_start.afinidade(nota("angular", "qualquer"), repo), 1)
        self.assertEqual(session_start.afinidade(nota("termo-novo"), repo), 1)
        self.assertEqual(session_start.afinidade(nota("angular"), set()), 1)

    def test_mesma_stack_primeiro_e_outra_stack_so_com_titulo(self):
        tmp, cofre = self._cofre([
            (u"Nota angular", ["angular"], u"resumo do angular"),
            (u"Nota neutra", None, u"resumo neutro"),
            (u"Nota dotnet", ["dotnet"], u"resumo do dotnet")])
        repo = self._repo(tmp, "App.csproj")
        cfg = dict(instalar.CONFIG_PADRAO, vault=cofre, clientes={"pessoal": [tmp]})
        self._isolar(cfg)
        texto = session_start.contexto({"cwd": repo})
        self.assertIn(u"Stack do repositorio: dotnet, sql", texto)
        self.assertNotIn(u"resumo do angular", texto)
        self.assertIn(u"[[Nota angular]]", texto)
        self.assertLess(texto.index(u"resumo do dotnet"), texto.index(u"resumo neutro"))

    def test_teto_de_linha_mede_so_o_resumo(self):
        titulo = u"Titulo comprido " * 6
        tmp, cofre = self._cofre([(titulo.strip(), None, u"r" * 100)])
        cfg = dict(instalar.CONFIG_PADRAO, vault=cofre, clientes={"pessoal": [tmp]})
        self._isolar(cfg)
        texto = session_start.contexto({"cwd": tmp})
        self.assertIn(u"r" * 100, texto)
        self.assertNotIn(u"LINHA ACIMA DE", texto)


class MaxCharsIndicesNoAplicar(_Base):

    def _aplicar(self, cfg):
        os.makedirs(instalar.HOOKDIR, exist_ok=True)
        instalar.gravar(instalar.CONFIG, json.dumps(cfg))
        m = dict(self.m, sc=True, cofre=os.path.join(self.tmp, "cofre"), cfg=cfg)
        _mudo(instalar.aplicar, m)
        return json.loads(instalar.ler(instalar.CONFIG))

    def test_padrao_nao_grava_a_chave(self):
        self.assertNotIn("max_chars_indices", instalar.CONFIG_PADRAO)

    def test_valor_antigo_24000_e_removido(self):
        cfg = dict(instalar.CONFIG_PADRAO, vault="x", max_chars_indices=24000)
        self.assertNotIn("max_chars_indices", self._aplicar(cfg))

    def test_valor_customizado_fica(self):
        cfg = dict(instalar.CONFIG_PADRAO, vault="x", max_chars_indices=15000)
        self.assertEqual(self._aplicar(cfg)["max_chars_indices"], 15000)


class AvisoDaCuradoria(unittest.TestCase):
    """Relatorio novo da curadoria mensal aparece uma vez no contexto da sessao."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.state = os.path.join(self.tmp, "state")
        os.makedirs(self.state)

    def relatorio(self, data, avisos=(1, 2, 0)):
        with io.open(os.path.join(self.state, "curadoria-%s.md" % data), "w",
                     encoding="utf-8") as f:
            f.write(u"# Curadoria do cofre (%s)\n\n10 notas lidas.\n\n" % data)
            for titulo, n in zip((u"Versão defasada", u"Link sem nota de destino",
                                  u"Nota fora dos índices"), avisos):
                f.write(u"## %s (%d)\n" % (titulo, n))
                f.write(u"".join(u"- item\n" for _ in range(n)) or u"Nada.\n")
                f.write(u"\n")

    def visto(self):
        with io.open(os.path.join(self.state, "curadoria-visto.txt"), encoding="utf-8") as f:
            return f.read().strip()

    def avisar_e_marcar(self):
        texto = session_start.aviso_curadoria(self.state)
        session_start.marcar_curadoria_vista(texto, self.state)
        return texto

    def test_relatorio_novo_vira_uma_linha_e_so_le_o_visto(self):
        self.relatorio("2026-12-01", (2, 1, 0))
        caminho = os.path.join(self.state, "curadoria-2026-12-01.md")
        self.assertEqual(session_start.aviso_curadoria(self.state),
                         u"curadoria de 2026-12-01: 3 avisos, em %s" % caminho.replace("\\", "/"))
        self.assertFalse(os.path.isfile(os.path.join(self.state, "curadoria-visto.txt")))

    def test_marcar_grava_a_data_do_aviso_no_texto(self):
        self.relatorio("2026-12-01")
        self.avisar_e_marcar()
        self.assertEqual(self.visto(), "2026-12-01")

    def test_marcar_sem_aviso_no_texto_nao_grava(self):
        session_start.marcar_curadoria_vista(u"so o protocolo", self.state)
        self.assertFalse(os.path.isfile(os.path.join(self.state, "curadoria-visto.txt")))

    def test_segunda_chamada_nao_repete(self):
        self.relatorio("2026-12-01")
        self.avisar_e_marcar()
        self.assertEqual(session_start.aviso_curadoria(self.state), u"")

    def test_relatorio_mais_novo_avisa_de_novo_so_o_mais_novo(self):
        self.relatorio("2026-11-01")
        self.relatorio("2026-12-01", (1, 0, 0))
        self.assertIn(u"curadoria de 2026-12-01: 1 avisos", self.avisar_e_marcar())
        self.relatorio("2027-01-01", (0, 0, 0))
        self.assertIn(u"curadoria de 2027-01-01: 0 avisos", self.avisar_e_marcar())

    def test_relatorio_mais_antigo_que_o_visto_nao_avisa(self):
        self.relatorio("2026-11-01")
        with io.open(os.path.join(self.state, "curadoria-visto.txt"), "w", encoding="utf-8") as f:
            f.write(u"2026-12-01\n")
        self.assertEqual(session_start.aviso_curadoria(self.state), u"")

    def test_sem_relatorio_ou_sem_pasta(self):
        self.assertEqual(session_start.aviso_curadoria(self.state), u"")
        self.assertEqual(session_start.aviso_curadoria(os.path.join(self.tmp, "nao-existe")), u"")

    def test_visto_ilegivel_conta_como_ausente(self):
        self.relatorio("2026-12-01")
        with io.open(os.path.join(self.state, "curadoria-visto.txt"), "w", encoding="utf-8") as f:
            f.write(u"lixo")
        self.assertIn(u"curadoria de 2026-12-01", session_start.aviso_curadoria(self.state))

    def _contexto(self, desligado=False):
        cofre = os.path.join(self.tmp, "cofre")
        idx = os.path.join(cofre, u"00 - ÍNDICES")
        os.makedirs(idx, exist_ok=True)
        with io.open(os.path.join(idx, u"ÍNDICE - PADRÕES.md"), "w", encoding="utf-8") as f:
            f.write(u"- [[Nota um]] — resumo\n")
        cfg = dict(instalar.CONFIG_PADRAO, vault=cofre, clientes={"pessoal": [self.tmp]})
        for nome, valor in (("load_config", lambda: cfg), ("carrega_cache", lambda: {}),
                            ("salva_cache", lambda novo: None), ("STATE_DIR", self.state),
                            ("desligada", lambda peca: desligado),
                            ("orcamento_indices", lambda c: 100000),
                            ("encaixar", self.encaixar)):
            self.addCleanup(setattr, session_start, nome, getattr(session_start, nome))
            setattr(session_start, nome, valor)
        return session_start.contexto({"cwd": self.tmp})

    orcamentos = ()

    def encaixar(self, cats, orcamento):
        self.orcamentos += (orcamento,)
        return u"", []

    def test_aparece_no_contexto_entre_o_protocolo_e_os_indices(self):
        self.relatorio("2026-12-01", (3, 0, 0))
        texto = self._contexto()
        self.assertEqual(texto.count(u"curadoria de 2026-12-01: 3 avisos"), 1)
        self.assertGreater(texto.index(u"curadoria de"), len(session_start.PROTOCOLO.split(u"{")[0]))
        self.assertLess(texto.index(u"curadoria de"), texto.index(u"===== INDICES"))

    def test_com_o_segundo_cerebro_desligado_nao_aparece_nem_marca_visto(self):
        self.relatorio("2026-12-01")
        self.assertNotIn(u"curadoria de", self._contexto(desligado=True))
        self.assertFalse(os.path.isfile(os.path.join(self.state, "curadoria-visto.txt")))

    def test_partes_paralelas_sem_cache_comum_veem_o_mesmo_texto(self):
        self.relatorio("2026-12-01")
        primeira = self._contexto()
        segunda = self._contexto()
        self.assertEqual(primeira, segunda)
        self.assertIn(u"curadoria de 2026-12-01", segunda)

    def test_quem_grava_o_texto_da_sessao_marca_o_visto(self):
        self.relatorio("2026-12-01")
        for nome, valor in (("STATE_DIR", self.state), ("desligada", lambda peca: False),
                            ("contexto", lambda data: u"protocolo\ncuradoria de 2026-12-01: "
                                                      u"3 avisos, em x\n")):
            self.addCleanup(setattr, session_start, nome, getattr(session_start, nome))
            setattr(session_start, nome, valor)
        session_start._contexto_da_sessao({"session_id": "s1"})
        self.assertTrue(os.path.isfile(os.path.join(self.state, "ss-s1.txt")))
        self.assertEqual(self.visto(), "2026-12-01")
        session_start._contexto_da_sessao({"session_id": "s1"})
        self.assertEqual(self.visto(), "2026-12-01")

    def test_copilot_e_cursor_rodam_uma_vez_e_marcam_o_visto(self):
        import codex_stop
        import copilot_session_start
        import cursor_session_start
        texto = u"protocolo\ncuradoria de 2026-12-01: 3 avisos, em x\n"
        for mod, nome, valor in ((session_start, "STATE_DIR", self.state),
                                 (session_start, "contexto", lambda data: texto),
                                 (codex_stop, "base", lambda *a: None),
                                 (copilot_session_start, "read_stdin_json", lambda: {}),
                                 (copilot_session_start, "emit", lambda saida: None),
                                 (cursor_session_start, "regras", lambda: u"")):
            self.addCleanup(setattr, mod, nome, getattr(mod, nome))
            setattr(mod, nome, valor)
        copilot_session_start.main()
        self.assertEqual(self.visto(), "2026-12-01")
        os.remove(os.path.join(self.state, "curadoria-visto.txt"))
        cursor_session_start.texto_da_pasta(self.tmp)
        self.assertEqual(self.visto(), "2026-12-01")

    def test_o_tamanho_do_aviso_sai_do_orcamento_dos_indices(self):
        sem = self._contexto()
        self.relatorio("2026-12-01")
        com = self._contexto()
        self.assertEqual(self.orcamentos[0] - self.orcamentos[1], len(com) - len(sem))
        self.assertGreater(len(com), len(sem))


class ContextoUmaVezPorSessao(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.chamadas = []
        self.saidas = []
        for nome, valor in (("STATE_DIR", self.tmp), ("CACHE", os.path.join(self.tmp, "c.json")),
                            ("contexto", self._contexto), ("emit", self.saidas.append),
                            ("read_stdin_json", lambda: {"session_id": "abc-1"})):
            self.addCleanup(setattr, session_start, nome, getattr(session_start, nome))
            setattr(session_start, nome, valor)

    def _contexto(self, data):
        self.chamadas.append(data)
        return (u"l" * 99 + chr(10)) * 250

    def _main(self, parte):
        antigo = sys.argv
        sys.argv = ["session_start.py", "--parte", str(parte)]
        try:
            session_start.main()
        finally:
            sys.argv = antigo

    def _arquivo(self):
        return os.path.join(self.tmp, "ss-abc-1.txt")

    def test_parte_1_grava_o_texto_da_sessao(self):
        self._main(1)
        self.assertTrue(os.path.isfile(self._arquivo()))
        self.assertEqual(os.listdir(self.tmp), ["ss-abc-1.txt"])

    def test_parte_2_usa_o_arquivo_novo_sem_recalcular(self):
        self._main(1)
        self._main(2)
        self.assertEqual(len(self.chamadas), 1)

    def test_arquivo_com_mais_de_60s_e_ignorado(self):
        self._main(1)
        velho = time.time() - 120
        os.utime(self._arquivo(), (velho, velho))
        self._main(2)
        self.assertEqual(len(self.chamadas), 2)

    def test_quem_grava_apaga_ss_com_mais_de_um_dia(self):
        velho = os.path.join(self.tmp, "ss-velho.txt")
        recente = os.path.join(self.tmp, "ss-recente.txt")
        outro = os.path.join(self.tmp, "curadoria-visto.txt")
        for p, idade in ((velho, 2 * 86400), (recente, 3600), (outro, 9 * 86400)):
            with open(p, "w") as f:
                f.write("x")
            os.utime(p, (time.time() - idade, time.time() - idade))
        self._main(1)
        self.assertEqual(sorted(os.listdir(self.tmp)),
                         ["curadoria-visto.txt", "ss-abc-1.txt", "ss-recente.txt"])

    def test_sem_session_id_sempre_calcula_e_nao_grava(self):
        session_start.read_stdin_json = lambda: {}
        self._main(1)
        self._main(2)
        self.assertEqual(len(self.chamadas), 2)
        self.assertEqual(os.listdir(self.tmp), [])

    def test_session_id_e_saneado_no_nome_do_arquivo(self):
        session_start.read_stdin_json = lambda: {"session_id": "../x y"}
        self._main(1)
        self.assertEqual(os.listdir(self.tmp), ["ss-xy.txt"])

    def test_contexto_none_nao_emite_nem_grava(self):
        session_start.contexto = lambda data: None
        with self.assertRaises(SystemExit):
            self._main(1)
        self.assertEqual(self.saidas, [])
        self.assertEqual(os.listdir(self.tmp), [])

    def test_cache_de_frontmatter_nao_deixa_temporario(self):
        session_start.salva_cache({"a": 1})
        self.assertEqual(os.listdir(self.tmp), ["c.json"])
        self.assertEqual(session_start.carrega_cache(), {"a": 1})

    def test_cache_corrompido_vale_como_vazio(self):
        with open(session_start.CACHE, "w") as f:
            f.write("{nao e json")
        self.assertEqual(session_start.carrega_cache(), {})


class LimpezaDoState(_Base):

    def _arq(self, nome, dias):
        st = os.path.join(instalar.HOOKDIR, "state")
        os.makedirs(st, exist_ok=True)
        p = os.path.join(st, nome)
        with open(p, "w") as f:
            f.write("x")
        t = time.time() - dias * 86400
        os.utime(p, (t, t))
        return p

    def test_apaga_ss_e_compact_velhos_e_poda_curadoria(self):
        velho_ss = self._arq("ss-a.txt", 40)
        novo_ss = self._arq("ss-b.txt", 1)
        velho_cp = self._arq("compact-a.json", 40)
        cur = [self._arq("curadoria-2026-01-%02d.md" % i, 1) for i in range(1, 16)]
        instalar.limpar_antigos()
        self.assertFalse(os.path.exists(velho_ss))
        self.assertFalse(os.path.exists(velho_cp))
        self.assertTrue(os.path.exists(novo_ss))
        self.assertEqual([os.path.exists(p) for p in cur], [False] * 3 + [True] * 12)

    def test_nao_toca_state_resumos(self):
        st = os.path.join(instalar.HOOKDIR, "state", "resumos")
        os.makedirs(st)
        p = os.path.join(st, "ss-x.txt")
        with open(p, "w") as f:
            f.write("x")
        t = time.time() - 90 * 86400
        os.utime(p, (t, t))
        instalar.limpar_antigos()
        self.assertTrue(os.path.exists(p))


class ExtrasQueQuebram(_Base):

    def test_excecao_nos_extras_vira_falha_e_o_resto_do_aplicar_roda(self):
        import extras
        chamados = []

        def quebra(k, m, aplicar):
            raise RuntimeError("pane x")
        self.addCleanup(setattr, extras, "instalar_extras", extras.instalar_extras)
        extras.instalar_extras = quebra
        instalar.mcp_codex = lambda m, aplicar: chamados.append("codex") or False
        instalar.instalar_mcp_claude = lambda m, aplicar: chamados.append("claude") or False
        self.addCleanup(lambda: instalar.PENDENCIAS.__delitem__(slice(None)))
        r, _ = _mudo(instalar.aplicar, self.m)
        self.assertGreaterEqual(r, 0)
        self.assertEqual(chamados, ["codex", "claude"])
        self.assertTrue(any(t == "falha" and "extras" in x and "pane x" in x
                            for t, x in instalar.PENDENCIAS))


class PrimeiroAplicarInterrompido(_Principal):

    def test_estado_so_com_extras_segue_para_o_maquina_json(self):
        instalar.gravar(instalar.ESTADO, json.dumps({"extras": {"grilling": {"aceito": False}}}))
        instalar.gravar(instalar.MAQUINA, json.dumps(
            {"segundo_cerebro": True, "cofre": self.tmp + "/cofre", "clientes": {"p": ["/p"]}}))
        self.assertTrue(instalar._maquina([])["sc"])

    def test_estado_com_a_chave_continua_valendo(self):
        instalar.gravar(instalar.ESTADO, json.dumps({"segundo_cerebro": False}))
        instalar.gravar(instalar.MAQUINA, json.dumps({"segundo_cerebro": True, "cofre": "/c"}))
        self.assertFalse(instalar._maquina([])["sc"])
        self.assertFalse(instalar.maquina_somente_leitura([])["sc"])

    def test_config_invalida_nao_pergunta_extra_nem_cria_o_estado(self):
        perguntas = []
        instalar.perguntar_sn = lambda pergunta: perguntas.append(pergunta) or True
        self._bruto(instalar.SETTINGS, "{,}")
        r, _ = self._main("--aplicar")
        self.assertEqual(r, 1)
        self.assertEqual(perguntas, [])
        self.assertFalse(os.path.exists(instalar.ESTADO))

    def test_config_valida_ainda_pergunta_os_extras(self):
        perguntas = []
        instalar.perguntar_sn = lambda pergunta: perguntas.append(pergunta) or False
        r, _ = self._main("--aplicar")
        self.assertEqual(r, 0)
        self.assertTrue(perguntas)
        self.assertIn("extras", instalar.ler_estado())


class RedeDeSegurancaDosTestes(unittest.TestCase):

    def test_claude_json_compara_so_os_mcpServers(self):
        p = os.path.join(tempfile.mkdtemp(), ".claude.json")
        self.addCleanup(shutil.rmtree, os.path.dirname(p), True)
        instalar.gravar(p, json.dumps({"mcpServers": {"a": 1}, "numStartups": 1}))
        antes = base.foto_de(p)
        instalar.gravar(p, json.dumps({"mcpServers": {"a": 1}, "numStartups": 2}))
        os.utime(p, (time.time() + 50, time.time() + 50))
        self.assertEqual(base.foto_de(p), antes)
        instalar.gravar(p, json.dumps({"mcpServers": {"a": 2}, "numStartups": 2}))
        self.assertNotEqual(base.foto_de(p), antes)

    def test_outros_arquivos_seguem_pelo_mtime(self):
        p = os.path.join(tempfile.mkdtemp(), "settings.json")
        self.addCleanup(shutil.rmtree, os.path.dirname(p), True)
        self.assertIsNone(base.foto_de(p))
        instalar.gravar(p, "{}")
        antes = base.foto_de(p)
        os.utime(p, (time.time() + 50, time.time() + 50))
        self.assertNotEqual(base.foto_de(p), antes)

    def test_cada_modulo_que_usa_a_base_confere_a_maquina(self):
        import importlib
        for nome in ("test_robustez", "test_doctor", "test_extras"):
            mod = sys.modules.get(nome) or importlib.import_module(nome)
            self.assertTrue(callable(getattr(mod, "tearDownModule", None)), nome)

    def test_fixture_comeca_e_termina_sem_pendencias(self):
        instalar.PENDENCIAS.append(("aviso", "sobra de outro teste"))
        self.addCleanup(lambda: instalar.PENDENCIAS.__delitem__(slice(None)))

        class Caso(base.EdicaoNaMaquina):
            def runTest(self):
                pass
        caso = Caso()
        caso.setUp()
        try:
            self.assertEqual(instalar.PENDENCIAS, [])
            instalar.PENDENCIAS.append(("falha", "deixada pelo caso"))
        finally:
            caso.tearDown()
            caso.doCleanups()
        self.assertEqual(instalar.PENDENCIAS, [])


def tearDownModule():
    base.conferir_maquina()


if __name__ == "__main__":
    unittest.main()
