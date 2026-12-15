# -*- coding: utf-8 -*-
"""O executor dos testes de comportamento do /demanda, sem chamar o claude: casos, leitura do
stream-json, comando montado e projeto ficticio."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tests", "comportamento"))

import rodar  # noqa: E402


def evento(tipo, **campos):
    return json.dumps(dict(type=tipo, **campos))


def texto(t):
    return evento("assistant", message={"content": [{"type": "text", "text": t}]})


class Casos(unittest.TestCase):
    def test_casos_do_repositorio_sao_validos(self):
        casos = rodar.carregar_casos()
        self.assertGreaterEqual(len(casos), 6)
        cobertas = {a for c in casos for a in c["aceitos"]}
        self.assertEqual(cobertas, set(rodar.CLASSES))

    def test_recusa_aceito_fora_das_classes(self):
        pasta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, pasta, True)
        caminho = os.path.join(pasta, "casos.json")
        with open(caminho, "w", encoding="utf-8") as f:
            json.dump([{"id": "x", "entrada": "algo", "aceitos": ["Media"]}], f)
        with self.assertRaises(ValueError):
            rodar.carregar_casos(caminho)

    def test_recusa_id_repetido(self):
        pasta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, pasta, True)
        caminho = os.path.join(pasta, "casos.json")
        caso = {"id": "x", "entrada": "algo", "aceitos": ["Grande"]}
        with open(caminho, "w", encoding="utf-8") as f:
            json.dump([caso, caso], f)
        with self.assertRaises(ValueError):
            rodar.carregar_casos(caminho)


class LerStream(unittest.TestCase):
    def test_vale_a_ultima_linha_marcada_sem_acento_nem_crase(self):
        linhas = [evento("system", subtype="init", slash_commands=["dev-ai-kit:demanda"]),
                  texto("Pequena? Nao: %s Pequena" % rodar.MARCA),
                  texto("Reavaliando.\n**CLASSIFICAÇÃO:** `media`."),
                  evento("result", subtype="success", is_error=False, total_cost_usd=0.12)]
        lido = rodar.ler_stream(linhas)
        self.assertEqual(lido["classe"], "Média")
        self.assertEqual(lido["custo"], 0.12)
        self.assertIsNone(lido["erro"])
        self.assertTrue(lido["skill"])

    def test_skill_fora_do_init_e_init_ausente(self):
        sem = rodar.ler_stream([evento("system", subtype="init", slash_commands=["compact"])])
        self.assertIs(sem["skill"], False)
        self.assertIsNone(rodar.ler_stream([texto("oi")])["skill"])

    def test_classe_solta_no_texto_nao_conta(self):
        self.assertIsNone(rodar.ler_stream([texto("**Grande:** desenho em aberto.")])["classe"])

    def test_classe_desconhecida_e_linha_quebrada_sao_ignoradas(self):
        linhas = ["{quebrado", "aviso solto", texto("%s Enorme" % rodar.MARCA)]
        self.assertIsNone(rodar.ler_stream(linhas)["classe"])

    def test_resultado_com_erro(self):
        linhas = [evento("result", subtype="error_max_turns", is_error=True)]
        self.assertEqual(rodar.ler_stream(linhas)["erro"], "error_max_turns")


class RodarCaso(unittest.TestCase):
    """rodar_caso com o claude trocado: o ok exige classe aceita, skill no init e rodada sem
    falha, e uma rodada que quebra vira linha do relatorio."""
    CASO = {"id": "x", "entrada": "algo", "aceitos": ["Pequena"]}

    def rodar(self, saida, falha=None):
        pasta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, pasta, True)
        with mock.patch.object(rodar, "preparar_projeto", lambda destino: os.makedirs(destino)), \
                mock.patch.object(rodar, "executar", lambda cmd, cwd, t: (saida, "", falha)):
            return rodar.rodar_caso(self.CASO, None, "claude", pasta, 1, 5)

    def stream(self, comandos, classe="Pequena"):
        return "\n".join([evento("system", subtype="init", slash_commands=comandos),
                          texto("%s %s" % (rodar.MARCA, classe)),
                          evento("result", subtype="success", is_error=False)])

    def test_classe_aceita_com_skill_carregada(self):
        self.assertTrue(self.rodar(self.stream(["dev-ai-kit:demanda"]))["ok"])

    def test_skill_ausente_reprova_mesmo_com_classe_certa(self):
        r = self.rodar(self.stream([]))
        self.assertFalse(r["ok"])
        self.assertIn("fora do init", r["falha"])

    def test_tempo_esgotado_reprova_mesmo_com_classe_certa(self):
        r = self.rodar(self.stream(["dev-ai-kit:demanda"]), falha="tempo esgotado (5s)")
        self.assertFalse(r["ok"])

    def test_excecao_vira_falha_da_rodada(self):
        def quebra(destino):
            raise OSError("sem disco")
        pasta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, pasta, True)
        with mock.patch.object(rodar, "preparar_projeto", quebra):
            r = rodar.rodar_caso(self.CASO, None, "claude", pasta, 1, 5)
        self.assertFalse(r["ok"])
        self.assertIn("sem disco", r["falha"])
        self.assertIn("segundos", r)


@unittest.skipUnless(sys.executable, "sem python")
class Executar(unittest.TestCase):
    def test_tempo_esgotado_mata_e_devolve(self):
        cmd = [sys.executable, "-c", "import time; print('x', flush=True); time.sleep(60)"]
        inicio = time.time()
        _, _, falha = rodar.executar(cmd, None, 2)
        self.assertIn("tempo esgotado", falha)
        self.assertLess(time.time() - inicio, 30)

    def test_codigo_de_saida(self):
        cmd = [sys.executable, "-c", "import sys; print('ok'); sys.exit(3)"]
        saida, _, falha = rodar.executar(cmd, None, 30)
        self.assertEqual(saida.strip(), "ok")
        self.assertEqual(falha, "saiu com 3")


class Comando(unittest.TestCase):
    def test_so_leitura_com_o_plugin_do_repositorio_e_sem_hooks_do_usuario(self):
        cmd = rodar.comando("trocar o texto", modelo="sonnet", claude="claude")
        self.assertEqual(cmd[cmd.index("-p") + 1], "/dev-ai-kit:demanda trocar o texto")
        self.assertEqual(cmd[cmd.index("--plugin-dir") + 1], rodar.REPO)
        self.assertEqual(cmd[cmd.index("--setting-sources") + 1], "project")
        ferramentas = cmd[cmd.index("--tools") + 1].split(",")
        self.assertEqual(sorted(ferramentas), ["Glob", "Grep", "Read"])
        self.assertEqual(cmd[cmd.index("--model") + 1], "sonnet")
        self.assertNotIn("--model", rodar.comando("x"))

    def test_plugin_do_repositorio_tem_a_skill_chamada(self):
        with open(os.path.join(REPO, ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
            manifesto = json.load(f)
        nome, skill = rodar.COMANDO.lstrip("/").split(":")
        self.assertEqual(manifesto["name"], nome)
        self.assertTrue(os.path.isfile(os.path.join(REPO, manifesto["skills"], skill, "SKILL.md")))


@unittest.skipUnless(shutil.which("git"), "sem git")
class Projeto(unittest.TestCase):
    def test_copia_vira_repositorio_limpo(self):
        pasta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, pasta, True)
        destino = os.path.join(pasta, "pedidos")
        rodar.preparar_projeto(destino)
        status = subprocess.run(["git", "-C", destino, "status", "--porcelain"],
                                capture_output=True, text=True, check=True).stdout
        self.assertEqual(status, "")
        self.assertTrue(os.path.isfile(os.path.join(destino, "api", "pedidos.py")))

    def test_projeto_ficticio_fica_fora_do_discover(self):
        for raiz, _, arquivos in os.walk(rodar.PROJETO):
            self.assertNotIn("__init__.py", arquivos, raiz)
            self.assertFalse([a for a in arquivos if a.startswith("test")], raiz)


if __name__ == "__main__":
    unittest.main()
