# -*- coding: utf-8 -*-
"""Hooks do Copilot com o comando dentro do JSON (maquina-restrita/hooks-sem-script.json), para maquina
em que a politica bloqueia o Python e arquivo de script."""
import io
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODELO = os.path.join(REPO, "maquina-restrita", "hooks-sem-script.json")
RESTRITO = "$ExecutionContext.SessionState.LanguageMode = 'ConstrainedLanguage'; "


def gravar(caminho, texto):
    pasta = os.path.dirname(caminho)
    if not os.path.isdir(pasta):
        os.makedirs(pasta)
    with io.open(caminho, "w", encoding="utf-8", newline="\n") as f:
        f.write(texto)


class Modelo(unittest.TestCase):
    def test_nao_chama_arquivo_de_script_nem_python(self):
        with io.open(MODELO, encoding="utf-8") as f:
            hooks = json.load(f)["hooks"]
        self.assertEqual({"sessionStart", "agentStop"}, set(hooks))
        for evento in hooks:
            comando = hooks[evento][0]["powershell"]
            self.assertIn("__COFRE__", comando)
            for proibido in (".ps1", ".py", ".cmd", "python", "\n"):
                self.assertNotIn(proibido, comando)


@unittest.skipUnless(os.name == "nt", "os comandos sao do Windows PowerShell")
class Execucao(unittest.TestCase):
    prefixo = ""

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.cofre = os.path.join(self.tmp, u"cofre ação")
        self.repo = os.path.join(self.tmp, "repo")
        self.temp = os.path.join(self.tmp, "temp")
        os.makedirs(self.temp)
        gravar(os.path.join(self.cofre, u"00 - ÍNDICES", u"ÍNDICE - DECISÕES.md"),
               u"# ÍNDICE\n\ntexto solto\n- [[Decisão única]]: usar vírgula (projetos: x)\n")
        gravar(os.path.join(self.repo, "a.txt"), u"um\n")
        self.git("init", "-q")
        self.git("config", "core.autocrlf", "false")
        self.git("add", ".")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "base")
        with io.open(MODELO, encoding="utf-8") as f:
            texto = f.read().replace("__COFRE__", self.cofre.replace("\\", "/"))
        self.hooks = json.loads(texto)["hooks"]

    def git(self, *args):
        subprocess.check_call(["git", "-C", self.repo] + list(args))

    def rodar(self, evento, sessao="s1"):
        r = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "AllSigned", "-Command",
             self.prefixo + self.hooks[evento][0]["powershell"]],
            input=json.dumps({"sessionId": sessao, "cwd": self.repo}).encode("utf-8"),
            cwd=self.repo, env=dict(os.environ, TEMP=self.temp),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60,
            # Console proprio, na pagina de codigo do Windows: o herdado pode ja estar em UTF-8 e
            # esconder acento corrompido.
            creationflags=subprocess.CREATE_NO_WINDOW)
        self.assertEqual(b"", r.stderr)
        self.assertEqual([], [b for b in bytearray(r.stdout) if b > 126])
        return json.loads(r.stdout.decode("utf-8"))

    def test_injeta_os_indices_com_acento(self):
        texto = self.rodar("sessionStart")["additionalContext"]
        self.assertIn(u"<segundo-cerebro>", texto)
        self.assertIn(u"## ÍNDICE - DECISÕES", texto)
        self.assertIn(u"[[Decisão única]]: usar vírgula", texto)
        self.assertNotIn("texto solto", texto)

    def test_cobra_trabalho_sem_registro_uma_vez(self):
        self.rodar("sessionStart")
        self.assertEqual({}, self.rodar("agentStop"))
        gravar(os.path.join(self.repo, "a.txt"), u"dois\n")
        cobranca = self.rodar("agentStop")
        self.assertEqual("block", cobranca["decision"])
        self.assertIn(self.cofre.replace("\\", "/"), cobranca["reason"])
        self.assertEqual({}, self.rodar("agentStop"))

    def test_nao_cobra_quando_uma_nota_mudou(self):
        self.rodar("sessionStart")
        time.sleep(0.1)
        gravar(os.path.join(self.repo, "a.txt"), u"dois\n")
        gravar(os.path.join(self.cofre, u"02 - DECISÕES", "Nota.md"), u"x\n")
        self.assertEqual({}, self.rodar("agentStop"))

    def test_alteracao_anterior_a_sessao_nao_e_cobrada(self):
        gravar(os.path.join(self.repo, "a.txt"), u"dois\n")
        self.rodar("sessionStart")
        self.assertEqual({}, self.rodar("agentStop"))


class ExecucaoRestrita(Execucao):
    """ConstrainedLanguage: o modo que o AppLocker e o WDAC impoem."""
    prefixo = RESTRITO


if __name__ == "__main__":
    unittest.main()
