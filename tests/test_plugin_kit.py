# -*- coding: utf-8 -*-
"""Plugin dev-ai-kit: origem, instalacao por ferramenta, settings do Claude e ligar/desligar.
Nenhum comando roda: o run do instalador e trocado por um que so anota."""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

import instalar  # noqa: E402
import plugin_kit  # noqa: E402

K = instalar
GITHUB = {"tipo": "github", "repo": "dono/dev-ai-kit", "ref": instalar.KIT_PLUGIN_REF}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        for nome, valor in (("CLAUDE", os.path.join(self.tmp, ".claude")),
                            ("CODEX", os.path.join(self.tmp, ".codex")),
                            ("COPILOT", os.path.join(self.tmp, ".copilot")),
                            ("BACKUP", os.path.join(self.tmp, "backup")),
                            ("CURSOR_APP", os.path.join(self.tmp, "Cursor", "logs")),
                            ("run", lambda cmd, rotulo: self.comandos.append(cmd) or True),
                            ("codex_exe", lambda: "codex"),
                            ("copilot_exe", lambda: "copilot")):
            patcher = mock.patch.object(instalar, nome, valor)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = mock.patch.object(shutil, "which",
                                    lambda nome, *a, **kw: "claude" if nome == "claude" else None)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.comandos = []
        self.m = {"ferramentas": {"claude", "codex", "copilot"}, "plugin_origem": dict(GITHUB)}

    def calado(self, f, *a, **kw):
        sys.stdout, antigo = io.StringIO(), sys.stdout
        try:
            return f(*a, **kw), sys.stdout.getvalue()
        finally:
            sys.stdout = antigo

    def gravar_json(self, caminho, dados):
        instalar.gravar(caminho, json.dumps(dados))

    def claude_instalado(self, versao, fonte):
        plugins = os.path.join(instalar.CLAUDE, "plugins")
        self.gravar_json(os.path.join(plugins, "installed_plugins.json"),
                         {"plugins": {plugin_kit.ID: [{"version": versao}]}})
        self.gravar_json(os.path.join(plugins, "known_marketplaces.json"),
                         {plugin_kit.MKT: {"source": fonte}})


class Origem(unittest.TestCase):
    def test_local_usa_o_clone(self):
        o = plugin_kit.origem(K, ["--aplicar", "--plugin-local"])
        self.assertEqual(o, {"tipo": "local", "caminho": instalar.REPO.replace("\\", "/")})

    def test_github_pelo_dono_do_remoto_na_tag_da_versao(self):
        with mock.patch.object(instalar, "dono_do_remoto", lambda: "dono"):
            self.assertEqual(plugin_kit.origem(K, ["--aplicar"]), GITHUB)

    def test_sem_remoto_nao_ha_plugin(self):
        with mock.patch.object(instalar, "dono_do_remoto", lambda: None):
            self.assertIsNone(plugin_kit.origem(K, ["--aplicar"]))


class Claude(Base):
    def test_sem_origem_nada_roda(self):
        self.m.pop("plugin_origem")
        self.assertFalse(self.calado(plugin_kit.instalar, K, self.m, True)[0])
        self.assertEqual(self.comandos, [])

    def test_ausente_e_pendente_e_instala_na_tag(self):
        pendente, saida = self.calado(plugin_kit.instalar_claude, K, self.m, False)
        self.assertTrue(pendente)
        self.assertIn("novo", saida)
        self.assertEqual(self.comandos, [])
        self.calado(plugin_kit.instalar_claude, K, self.m, True)
        self.assertEqual(self.comandos, [
            ["claude", "plugin", "marketplace", "add", "dono/dev-ai-kit#" + instalar.KIT_PLUGIN_REF],
            ["claude", "plugin", "install", plugin_kit.ID, "--scope", "user"]])

    def test_na_tag_nao_faz_nada(self):
        self.claude_instalado(instalar.KIT_PLUGIN_VERSAO, plugin_kit.fonte_claude(GITHUB))
        self.assertFalse(self.calado(plugin_kit.instalar_claude, K, self.m, True)[0])
        self.assertEqual(self.comandos, [])

    def test_versao_velha_na_mesma_origem_atualiza(self):
        self.claude_instalado("0.9.0", plugin_kit.fonte_claude(GITHUB))
        self.calado(plugin_kit.instalar_claude, K, self.m, True)
        self.assertEqual([c[2] for c in self.comandos], ["marketplace", "update"])

    def test_outra_origem_reinstala(self):
        # o cache do Claude e por versao: o update com a mesma versao manteria o conteudo do clone
        self.claude_instalado(instalar.KIT_PLUGIN_VERSAO,
                              plugin_kit.fonte_claude({"tipo": "local", "caminho": "D:/clone"}))
        self.calado(plugin_kit.instalar_claude, K, self.m, True)
        self.assertEqual([c[2] for c in self.comandos], ["marketplace", "uninstall", "install"])

    def test_instalacao_de_projeto_nao_confirma(self):
        plugins = os.path.join(instalar.CLAUDE, "plugins")
        self.gravar_json(os.path.join(plugins, "installed_plugins.json"), {"plugins": {
            plugin_kit.ID: [{"scope": "project", "version": instalar.KIT_PLUGIN_VERSAO}]}})
        self.assertIsNone(plugin_kit.confirmado(K, "claude"))

    def test_local_sempre_reinstala_do_clone(self):
        self.m["plugin_origem"] = {"tipo": "local", "caminho": "D:/clone"}
        self.claude_instalado(instalar.KIT_PLUGIN_VERSAO, plugin_kit.fonte_claude(self.m["plugin_origem"]))
        self.assertTrue(self.calado(plugin_kit.instalar_claude, K, self.m, False)[0])
        self.calado(plugin_kit.instalar_claude, K, self.m, True)
        self.assertEqual(self.comandos[0][-1], "D:/clone")
        self.assertEqual([c[2] for c in self.comandos], ["marketplace", "uninstall", "install"])


class Codex(Base):
    def setUp(self):
        super().setUp()
        os.makedirs(instalar.CODEX)
        self.cfg = os.path.join(instalar.CODEX, "config.toml")

    def cache(self, versao=None, pasta=None):
        # o Codex nomeia a pasta da copia pela versao do manifesto
        raiz = os.path.join(instalar.CODEX, "plugins", "cache", "dev-ai-kit", "dev-ai-kit",
                            pasta or instalar.KIT_PLUGIN_VERSAO)
        instalar.gravar(os.path.join(raiz, "plugin", "codex", "skills", "demanda", "SKILL.md"), "x")
        if versao:
            self.gravar_json(os.path.join(raiz, ".codex-plugin", "plugin.json"), {"version": versao})

    def toml(self, ref):
        instalar.gravar(self.cfg, (
            '[marketplaces.dev-ai-kit]\nsource_type = "git"\n'
            'source = "https://github.com/dono/dev-ai-kit.git"\nref = "%s"\n\n'
            '[plugins."dev-ai-kit@dev-ai-kit"]\nenabled = true\n' % ref))

    def test_ausente_adiciona_com_a_ref_sem_remover(self):
        self.calado(plugin_kit.instalar_codex, K, self.m, True)
        self.assertEqual(self.comandos, [
            ["codex", "plugin", "marketplace", "add", "dono/dev-ai-kit", "--ref",
             instalar.KIT_PLUGIN_REF],
            ["codex", "plugin", "add", plugin_kit.ID]])

    def test_outra_ref_remove_e_adiciona(self):
        self.toml("v0.9.0")
        self.calado(plugin_kit.instalar_codex, K, self.m, True)
        self.assertEqual(self.comandos[0], ["codex", "plugin", "marketplace", "remove", "dev-ai-kit"])

    def test_na_ref_nao_faz_nada(self):
        self.toml(instalar.KIT_PLUGIN_REF)
        self.cache(instalar.KIT_PLUGIN_VERSAO)
        self.assertFalse(self.calado(plugin_kit.instalar_codex, K, self.m, True)[0])
        self.assertEqual(self.comandos, [])
        self.assertEqual(plugin_kit.confirmado(K, "codex"), instalar.KIT_PLUGIN_VERSAO)

    def test_registrado_sem_a_skill_no_cache_nao_confirma_e_reinstala(self):
        # marketplace de diretorio sem commit: o Codex copia pelo git e o plugin fica vazio
        self.toml(instalar.KIT_PLUGIN_REF)
        self.assertIsNone(plugin_kit.confirmado(K, "codex"))
        self.assertTrue(self.calado(plugin_kit.instalar_codex, K, self.m, False)[0])
        self.cache()
        self.assertEqual(plugin_kit.confirmado(K, "codex"), instalar.KIT_PLUGIN_VERSAO)

    def test_copia_de_outra_versao_nao_deixa_em_dia(self):
        self.toml(instalar.KIT_PLUGIN_REF)
        self.cache(pasta="0.9.0")
        self.assertFalse(plugin_kit.em_dia(GITHUB, K, "codex"))
        self.cache(pasta=instalar.KIT_PLUGIN_VERSAO)
        self.assertTrue(plugin_kit.em_dia(GITHUB, K, "codex"))

    def test_sem_pasta_do_codex_nada_roda(self):
        os.rmdir(instalar.CODEX)
        self.assertFalse(self.calado(plugin_kit.instalar_codex, K, self.m, True)[0])
        self.assertEqual(self.comandos, [])

    def test_desligar_e_religar_mexe_so_na_secao_do_plugin(self):
        self.toml(instalar.KIT_PLUGIN_REF)
        with open(self.cfg, "a") as f:
            f.write('\n[plugins."superpowers@superpowers-dev"]\nenabled = true\n')
        m = dict(self.m, ferramentas={"codex"}, desligadas={"plugin"})
        self.assertTrue(self.calado(plugin_kit.ajustar, K, m, True)[0])
        texto = instalar.ler(self.cfg)
        self.assertIn('dev-ai-kit"]\nenabled = false', texto)
        self.assertIn('superpowers-dev"]\nenabled = true', texto)
        m["desligadas"] = set()
        self.assertFalse(self.calado(plugin_kit.ajustar, K, m, True)[0], "ligado sem religar")
        self.calado(plugin_kit.ajustar, K, m, True, religar=True)
        self.assertIn('dev-ai-kit"]\nenabled = true', instalar.ler(self.cfg))


class Copilot(Base):
    def instalado(self, versao, ref):
        self.gravar_json(os.path.join(plugin_kit.pasta_copilot(K), ".claude-plugin", "plugin.json"),
                         {"version": versao})
        self.gravar_json(os.path.join(instalar.COPILOT, "settings.json"), {
            "extraKnownMarketplaces": {plugin_kit.MKT: {"source": {
                "source": "github", "repo": "dono/dev-ai-kit", "ref": ref}}}})

    def test_ausente_adiciona_e_instala(self):
        self.calado(plugin_kit.instalar_copilot, K, self.m, True)
        self.assertEqual(self.comandos, [
            ["copilot", "plugin", "marketplace", "add", "dono/dev-ai-kit#" + instalar.KIT_PLUGIN_REF],
            ["copilot", "plugin", "install", plugin_kit.ID]])

    def test_na_tag_nao_faz_nada(self):
        self.instalado(instalar.KIT_PLUGIN_VERSAO, instalar.KIT_PLUGIN_REF)
        self.assertFalse(self.calado(plugin_kit.instalar_copilot, K, self.m, True)[0])
        self.assertEqual(self.comandos, [])

    def test_versao_velha_remove_antes(self):
        self.instalado("0.9.0", "v0.9.0")
        self.calado(plugin_kit.instalar_copilot, K, self.m, True)
        self.assertEqual(self.comandos[0], ["copilot", "plugin", "marketplace", "remove",
                                            "dev-ai-kit", "--force"])

    def test_marketplace_de_diretorio_e_lido_do_clone(self):
        # o Copilot nao copia plugin de diretorio ("Live Plugin"): a versao vem do clone
        clone = os.path.join(self.tmp, "clone")
        self.gravar_json(os.path.join(clone, ".claude-plugin", "plugin.json"), {"version": "1.2.3"})
        self.gravar_json(os.path.join(instalar.COPILOT, "settings.json"), {
            "extraKnownMarketplaces": {plugin_kit.MKT: {"source": {
                "source": "directory", "path": clone}}},
            "enabledPlugins": {plugin_kit.ID: True}})
        self.assertEqual(plugin_kit.confirmado(K, "copilot"), "1.2.3")

    def test_clone_local_ja_registrado_nao_reinstala(self):
        clone = os.path.join(self.tmp, "clone").replace("\\", "/")
        self.gravar_json(os.path.join(clone, ".claude-plugin", "plugin.json"), {"version": "1.2.3"})
        self.gravar_json(os.path.join(instalar.COPILOT, "settings.json"), {
            "extraKnownMarketplaces": {plugin_kit.MKT: {"source": {
                "source": "directory", "path": clone}}},
            "enabledPlugins": {plugin_kit.ID: True}})
        # letra do drive e barras diferentes nao contam como outro clone
        self.m["plugin_origem"] = {"tipo": "local", "caminho": clone.upper().replace("/", "\\")}
        self.assertFalse(self.calado(plugin_kit.instalar_copilot, K, self.m, True)[0])
        self.assertEqual(self.comandos, [])
        self.m["plugin_origem"] = {"tipo": "local", "caminho": "D:/outro"}
        self.calado(plugin_kit.instalar_copilot, K, self.m, True)
        self.assertEqual(self.comandos[-1], ["copilot", "plugin", "install", plugin_kit.ID])

    def test_diretorio_registrado_sem_plugin_nao_confirma(self):
        clone = os.path.join(self.tmp, "clone")
        self.gravar_json(os.path.join(clone, ".claude-plugin", "plugin.json"), {"version": "1.2.3"})
        self.gravar_json(os.path.join(instalar.COPILOT, "settings.json"), {
            "extraKnownMarketplaces": {plugin_kit.MKT: {"source": {
                "source": "directory", "path": clone}}}})
        self.assertIsNone(plugin_kit.confirmado(K, "copilot"))

    def test_sem_cli_avisa_e_nao_roda(self):
        with mock.patch.object(instalar, "copilot_exe", lambda: None):
            pendente, saida = self.calado(plugin_kit.instalar_copilot, K, self.m, True)
        self.assertFalse(pendente)
        self.assertIn("falta a CLI do Copilot", saida)
        self.assertEqual(self.comandos, [])


class SettingsDoClaude(Base):
    def setUp(self):
        super().setUp()
        patcher = mock.patch.object(instalar, "SETTINGS", os.path.join(instalar.CLAUDE, "settings.json"))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.m.update(sc=False, desligadas=set())
        self.claude_instalado(instalar.KIT_PLUGIN_VERSAO, plugin_kit.fonte_claude(GITHUB))

    def test_tag_que_o_claude_nao_registrou_fica_fora(self):
        # tag ainda nao publicada no settings.json vira erro em toda sessao
        self.claude_instalado(instalar.KIT_PLUGIN_VERSAO, dict(plugin_kit.fonte_claude(GITHUB),
                                                               ref="v0.9.0"))
        _, novo = instalar.settings_mesclado(self.m)
        self.assertNotIn(plugin_kit.MKT, novo["extraKnownMarketplaces"])

    def test_marketplace_com_a_ref_e_plugin_ligado(self):
        _, novo = instalar.settings_mesclado(self.m)
        self.assertEqual(novo["extraKnownMarketplaces"][plugin_kit.MKT],
                         {"source": plugin_kit.fonte_claude(GITHUB)})
        self.assertTrue(novo["enabledPlugins"][plugin_kit.ID])

    def test_peca_desligada_desliga_o_plugin(self):
        self.m["desligadas"] = {"plugin"}
        self.assertFalse(instalar.settings_mesclado(self.m)[1]["enabledPlugins"][plugin_kit.ID])

    def test_sem_origem_nao_mexe_no_marketplace(self):
        self.m.pop("plugin_origem")
        self.gravar_json(instalar.SETTINGS, {"extraKnownMarketplaces": {plugin_kit.MKT: {"x": 1}}})
        _, novo = instalar.settings_mesclado(self.m)
        self.assertEqual(novo["extraKnownMarketplaces"][plugin_kit.MKT], {"x": 1})
        self.assertNotIn(plugin_kit.ID, novo["enabledPlugins"])



class Doctor(Base):
    def setUp(self):
        super().setUp()
        import doctor
        self.doctor = doctor
        patcher = mock.patch.object(instalar, "ESTADO", os.path.join(instalar.CLAUDE, "estado.json"))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.m.update(ferramentas={"claude"}, desligadas=set())

    def niveis(self):
        return [(i.nome, i.nivel) for i in self.doctor.plugin(K, self.m)]

    def test_sem_origem_vale_a_copia_solta(self):
        self.m.pop("plugin_origem")
        self.assertEqual(self.niveis(), [("dev-ai-kit", "OK")])

    def test_ausente_e_falha_com_aplicar(self):
        itens = self.doctor.plugin(K, self.m)
        self.assertEqual([(i.nome, i.nivel) for i in itens], [("claude", "FALHA")])
        self.assertIn("--aplicar", itens[0].correcao)

    def test_na_tag_e_ok(self):
        self.claude_instalado(instalar.KIT_PLUGIN_VERSAO, plugin_kit.fonte_claude(GITHUB))
        self.assertEqual(self.niveis(), [("claude", "OK")])

    def test_clone_local_basta_estar_instalado(self):
        self.m["plugin_origem"] = {"tipo": "local", "caminho": "D:/clone"}
        self.claude_instalado("0.0.1", plugin_kit.fonte_claude(self.m["plugin_origem"]))
        self.assertEqual(self.niveis(), [("claude", "OK")])

    def test_copia_solta_editada_ao_lado_do_plugin_e_aviso(self):
        self.claude_instalado(instalar.KIT_PLUGIN_VERSAO, plugin_kit.fonte_claude(GITHUB))
        instalar.gravar(os.path.join(instalar.CLAUDE, "skills", "demanda", "SKILL.md"), "editada")
        instalar.gravar(instalar.ESTADO, json.dumps(
            {"instalados": {"claude/skills/demanda/SKILL.md": "x"}}))
        itens = self.doctor.plugin(K, self.m)
        self.assertIn("editada", [i for i in itens if i.nome == "copia solta"][0].detalhe)

    def test_copia_intacta_ao_lado_do_plugin_pede_aplicar(self):
        self.claude_instalado(instalar.KIT_PLUGIN_VERSAO, plugin_kit.fonte_claude(GITHUB))
        instalar.gravar(os.path.join(instalar.CLAUDE, "skills", "demanda", "SKILL.md"), "intacta")
        instalar.gravar(instalar.ESTADO, json.dumps({"instalados": {
            "claude/skills/demanda/SKILL.md": instalar.assinatura("intacta")}}))
        item = [i for i in self.doctor.plugin(K, self.m) if i.nome == "copia solta"][0]
        self.assertIn("ainda nao tirada", item.detalhe)
        self.assertIn("--aplicar", item.correcao)


@unittest.skipUnless(shutil.which("git"), "sem git")
class Cursor(Base):
    """Clone nativo em ~/.cursor/plugins/local, so sem o plugin do Claude."""

    def setUp(self):
        super().setUp()
        patcher = mock.patch.object(instalar, "CURSOR", os.path.join(self.tmp, ".cursor"))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.m = {"ferramentas": {"cursor"}, "plugin_origem": dict(GITHUB), "desligadas": set()}
        self.pasta = plugin_kit.pasta_cursor(K)

    def clone(self, versao, url):
        """Um clone falso: so o .git com o origin e o manifesto do Cursor."""
        os.makedirs(self.pasta)
        subprocess.run(["git", "init", "-q", self.pasta], check=True)
        subprocess.run(["git", "-C", self.pasta, "remote", "add", "origin", url], check=True)
        self.gravar_json(os.path.join(self.pasta, ".cursor-plugin", "plugin.json"),
                         {"version": versao})

    def test_sem_claude_clona_a_tag_do_github(self):
        pendente, saida = self.calado(plugin_kit.instalar, K, self.m, False)
        self.assertTrue(pendente)
        self.assertIn("Cursor", saida)
        self.assertEqual(self.comandos, [])
        self.calado(plugin_kit.instalar, K, self.m, True)
        self.assertEqual(self.comandos, [[
            "git", "clone", "-q", "--depth", "1", "--branch", instalar.KIT_PLUGIN_REF,
            "https://github.com/dono/dev-ai-kit.git", self.pasta]])

    def test_na_tag_nao_faz_nada(self):
        self.clone(instalar.KIT_PLUGIN_VERSAO, "https://github.com/dono/dev-ai-kit.git")
        self.assertFalse(self.calado(plugin_kit.instalar, K, self.m, True)[0])
        self.assertEqual(self.comandos, [])

    def test_versao_velha_busca_a_tag_no_mesmo_clone(self):
        self.clone("0.0.1", "https://github.com/dono/dev-ai-kit.git")
        self.calado(plugin_kit.instalar, K, self.m, True)
        self.assertEqual([c[3:] for c in self.comandos], [
            ["remote", "set-url", "origin", "https://github.com/dono/dev-ai-kit.git"],
            ["fetch", "-q", "--force", "--depth", "1", "origin", "tag", instalar.KIT_PLUGIN_REF],
            ["checkout", "-q", instalar.KIT_PLUGIN_REF]])

    def test_clone_local_vem_do_head_sem_depth(self):
        self.m["plugin_origem"] = {"tipo": "local", "caminho": "D:/clone"}
        with mock.patch.object(plugin_kit, "nao_commitado", lambda k: False):
            self.calado(plugin_kit.instalar, K, self.m, True)
        self.assertEqual(self.comandos, [["git", "clone", "-q", "D:/clone", self.pasta]])

    def test_com_o_plugin_do_claude_o_clone_sai_para_o_backup(self):
        self.m["ferramentas"] = {"cursor", "claude"}
        self.log_cursor("20261216T100000", ("10:00:00.000", True))
        self.claude_instalado(instalar.KIT_PLUGIN_VERSAO, plugin_kit.fonte_claude(GITHUB))
        self.clone(instalar.KIT_PLUGIN_VERSAO, "https://github.com/dono/dev-ai-kit.git")
        with mock.patch.object(plugin_kit, "instalar_claude", lambda k, m, a: False):
            self.calado(plugin_kit.instalar, K, self.m, True)
        self.assertFalse(os.path.isdir(self.pasta))
        self.assertTrue(os.path.isdir(os.path.join(instalar.BACKUP, "cursor-dev-ai-kit", ".git")))
        self.assertEqual(self.comandos, [])

    def log_cursor(self, sessao, *cargas):
        """Um log do Cursor com uma linha de carga de plugins por (hora, claude=true/false)."""
        linhas = "".join("2026-12-16 %s [info] [x] [info] loadAllPlugins completed in 1ms"
                         " (claude=%s, userLocal=true, total=2 plugins)\n"
                         % (hora, "true" if claude else "false") for hora, claude in cargas)
        instalar.gravar(os.path.join(instalar.CURSOR_APP, "logs", sessao, "window1", "agent.log"), linhas)

    def test_importacao_vem_da_ultima_carga_da_ultima_sessao_com_carga(self):
        self.assertIsNone(plugin_kit.importacao_cursor(K))
        self.log_cursor("20261215T100000", ("10:00:00.000", False))
        self.log_cursor("20261216T100000", ("10:00:00.000", True), ("10:05:00.000", False))
        self.assertFalse(plugin_kit.importacao_cursor(K))
        self.log_cursor("20261216T110000", ("11:00:00.000", True))
        self.assertTrue(plugin_kit.importacao_cursor(K))
        # sessao sem carga ainda (o Cursor abrindo) nao apaga o que a anterior disse
        os.makedirs(os.path.join(instalar.CURSOR_APP, "logs", "20261216T120000"))
        self.assertTrue(plugin_kit.importacao_cursor(K))

    def test_com_a_importacao_desligada_clona_mesmo_com_o_plugin_do_claude(self):
        self.m["ferramentas"] = {"cursor", "claude"}
        self.claude_instalado(instalar.KIT_PLUGIN_VERSAO, plugin_kit.fonte_claude(GITHUB))
        self.log_cursor("20261216T100000", ("10:00:00.000", False))
        self.assertTrue(self.calado(plugin_kit.instalar_cursor, K, self.m, False)[0])
        with mock.patch.object(plugin_kit, "instalar_claude", lambda k, m, a: False):
            self.calado(plugin_kit.instalar, K, self.m, True)
        self.assertEqual(self.comandos[0][:2], ["git", "clone"])
        # o clone nativo passa a entregar o qa do Cursor, mesmo com o Claude na maquina
        self.clone(instalar.KIT_PLUGIN_VERSAO, "https://github.com/dono/dev-ai-kit.git")
        self.assertIn("cursor/agents/qa.md", instalar.substituidos_pelo_plugin(self.m))

    def test_sem_log_o_clone_que_existe_fica_e_e_atualizado(self):
        self.m["ferramentas"] = {"cursor", "claude"}
        self.claude_instalado(instalar.KIT_PLUGIN_VERSAO, plugin_kit.fonte_claude(GITHUB))
        self.clone("0.0.1", "https://github.com/dono/dev-ai-kit.git")
        with mock.patch.object(plugin_kit, "instalar_claude", lambda k, m, a: False):
            self.calado(plugin_kit.instalar, K, self.m, True)
        self.assertTrue(os.path.isdir(self.pasta))
        self.assertIn(["checkout", "-q", instalar.KIT_PLUGIN_REF], [c[3:] for c in self.comandos])

    def test_importacao_ligada_tira_o_qa_solto_e_nao_religa_o_clone(self):
        self.m["ferramentas"] = {"cursor", "claude"}
        self.claude_instalado(instalar.KIT_PLUGIN_VERSAO, plugin_kit.fonte_claude(GITHUB))
        self.assertNotIn("cursor/agents/qa.md", instalar.substituidos_pelo_plugin(self.m))
        self.log_cursor("20261216T100000", ("10:00:00.000", True))
        self.assertIn("cursor/agents/qa.md", instalar.substituidos_pelo_plugin(self.m))
        guardado = plugin_kit.pasta_cursor_desligada(K)
        os.makedirs(os.path.join(guardado, ".git"))
        self.calado(plugin_kit.ajustar, K, self.m, True, True)
        self.assertTrue(os.path.isdir(guardado))
        self.assertFalse(os.path.isdir(self.pasta))

    def test_janela_de_agentes_vence_o_banco_que_vence_o_log(self):
        import sqlite3
        self.log_cursor("20261216T100000", ("10:00:00.000", True))
        self.assertTrue(plugin_kit.importacao_cursor(K))
        banco = os.path.join(instalar.CURSOR_APP, "User", "globalStorage", "state.vscdb")
        os.makedirs(os.path.dirname(banco))
        con = sqlite3.connect(banco)
        con.execute("create table ItemTable (key text unique on conflict replace, value blob)")
        con.execute("insert into ItemTable values ('cursor/thirdPartyExtensibilityEnabled', 'false')")
        con.commit()
        con.close()
        self.assertFalse(plugin_kit.importacao_cursor(K))
        self.assertFalse(plugin_kit.importacao_cursor_divergente(K))
        self.gravar_json(os.path.join(instalar.CURSOR_APP, "molten", "run-modes.json"),
                         {"mode": "smart_auto", "thirdPartyExtensibility": True,
                          "glassSeen": {"thirdPartyExtensibility": False}})
        self.assertTrue(plugin_kit.importacao_cursor(K))
        self.gravar_json(os.path.join(instalar.CURSOR_APP, "molten", "run-modes.json"),
                         {"thirdPartyExtensibility": False})
        con = sqlite3.connect(banco)
        con.execute("insert into ItemTable values ('cursor/thirdPartyExtensibilityEnabled', 'true')")
        con.commit()
        con.close()
        self.assertFalse(plugin_kit.importacao_cursor(K))
        self.assertTrue(plugin_kit.importacao_cursor_divergente(K))

    def test_varias_janelas_vale_a_hora_e_nao_a_ordem_dos_arquivos(self):
        base = os.path.join(instalar.CURSOR_APP, "logs", "20261216T100000")
        linha = ("2026-12-16 %s [info] [x] [info] loadAllPlugins completed in 1ms (claude=%s)\n")
        instalar.gravar(os.path.join(base, "window1_wb0", "a.log"), linha % ("10:09:00.000", "false"))
        instalar.gravar(os.path.join(base, "window1_wb1", "a.log"), linha % ("10:01:00.000", "true"))
        self.assertFalse(plugin_kit.importacao_cursor(K))

    def test_pasta_que_nao_e_clone_fica(self):
        os.makedirs(self.pasta)
        _, saida = self.calado(plugin_kit.instalar, K, self.m, True)
        self.assertIn("nao e um clone", saida)
        self.assertEqual(self.comandos, [])

    def test_desligar_guarda_o_clone_sem_devolver_as_copias_e_religar_traz_de_volta(self):
        self.clone(instalar.KIT_PLUGIN_VERSAO, "https://github.com/dono/dev-ai-kit.git")
        self.m["desligadas"] = {plugin_kit.PECA}
        self.assertFalse(self.calado(plugin_kit.instalar, K, self.m, True)[0])
        self.assertTrue(self.calado(plugin_kit.ajustar, K, self.m, False)[0])
        self.assertTrue(os.path.isdir(self.pasta))
        self.calado(plugin_kit.ajustar, K, self.m, True)
        self.assertFalse(os.path.isdir(self.pasta))
        guardado = plugin_kit.pasta_cursor_desligada(K)
        self.assertTrue(os.path.isdir(os.path.join(guardado, ".git")))
        self.assertNotIn("plugins", os.path.relpath(guardado, instalar.CURSOR))
        # desligado continua confirmado: as copias soltas nao voltam
        self.assertIn("cursor/agents/qa.md", instalar.substituidos_pelo_plugin(self.m))
        self.m["desligadas"] = set()
        self.calado(plugin_kit.ajustar, K, self.m, True, religar=True)
        self.assertTrue(os.path.isdir(os.path.join(self.pasta, ".git")))
        self.assertFalse(os.path.isdir(guardado))

    def test_mover_que_falha_avisa_sem_derrubar(self):
        self.clone(instalar.KIT_PLUGIN_VERSAO, "https://github.com/dono/dev-ai-kit.git")
        def falha(*a, **kw):
            raise PermissionError("arquivo em uso")
        with mock.patch.object(shutil, "move", falha):
            pendente, saida = self.calado(plugin_kit.tirar_cursor, K, True, "teste")
        self.assertTrue(pendente)
        self.assertIn("feche o Cursor", saida)
        self.assertTrue(os.path.isdir(self.pasta))

    def test_clone_sem_o_manifesto_do_cursor_nao_confirma(self):
        self.clone(instalar.KIT_PLUGIN_VERSAO, "https://github.com/dono/dev-ai-kit.git")
        os.remove(os.path.join(self.pasta, ".cursor-plugin", "plugin.json"))
        self.gravar_json(os.path.join(self.pasta, ".claude-plugin", "plugin.json"),
                         {"version": instalar.KIT_PLUGIN_VERSAO})
        self.assertIsNone(plugin_kit.confirmado(K, "cursor"))
        self.assertEqual(instalar.substituidos_pelo_plugin(self.m), ())

    def test_insteadof_do_ssh_nao_tira_o_clone_de_dia(self):
        self.clone(instalar.KIT_PLUGIN_VERSAO, "https://github.com/dono/dev-ai-kit.git")
        subprocess.run(["git", "-C", self.pasta, "config", "url.git@github.com:.insteadOf",
                        "https://github.com/"], check=True)
        self.assertTrue(plugin_kit.em_dia(self.m["plugin_origem"], K, "cursor"))

    def test_previa_com_claude_nao_anuncia_clone_no_cursor(self):
        self.m["ferramentas"] = {"cursor", "claude"}
        pendente, saida = self.calado(plugin_kit.instalar_cursor, K, self.m, False)
        self.assertFalse(pendente)
        self.assertEqual(saida, "")

    def test_nativo_substitui_o_qa_e_a_demanda_soltos(self):
        self.clone(instalar.KIT_PLUGIN_VERSAO, "https://github.com/dono/dev-ai-kit.git")
        self.assertEqual(set(instalar.substituidos_pelo_plugin(self.m)),
                         {"cursor/agents/qa.md", "agentes/skills/demanda/"})

    def test_sem_nativo_nem_claude_as_copias_ficam(self):
        self.assertEqual(instalar.substituidos_pelo_plugin(self.m), ())

    def test_doctor(self):
        import doctor
        patcher = mock.patch.object(instalar, "ESTADO", os.path.join(self.tmp, "estado.json"))
        patcher.start()
        self.addCleanup(patcher.stop)
        niveis = lambda: [(i.nome, i.nivel) for i in doctor.plugin(K, self.m)]
        self.assertEqual(niveis(), [("cursor", "FALHA")])
        self.clone(instalar.KIT_PLUGIN_VERSAO, "https://github.com/dono/dev-ai-kit.git")
        self.assertEqual(niveis(), [("cursor", "OK")])
        # com o plugin no Claude e a importacao ligada, o clone que sobrou e duplicata
        self.m["ferramentas"] = {"cursor", "claude"}
        self.claude_instalado(instalar.KIT_PLUGIN_VERSAO, plugin_kit.fonte_claude(GITHUB))
        self.assertIn(("cursor", "OK"), niveis())
        self.log_cursor("20261216T090000", ("09:00:00.000", True))
        self.assertIn(("cursor", "AVISO"), niveis())
        # sem o clone, importar do Claude tambem e aviso: o kit quer a importacao desligada
        shutil.rmtree(self.pasta)
        itens = [i for i in doctor.plugin(K, self.m) if i.nome == "cursor"]
        self.assertEqual([i.nivel for i in itens], ["AVISO"])
        self.assertIn("Third-Party Imports", itens[0].correcao)
        # desligada, o clone volta a ser o esperado
        self.log_cursor("20261216T100000", ("10:00:00.000", False))
        self.assertIn(("cursor", "FALHA"), niveis())


if __name__ == "__main__":
    unittest.main()
