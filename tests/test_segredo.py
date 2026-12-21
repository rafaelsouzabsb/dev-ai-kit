# -*- coding: utf-8 -*-
"""Testes do segredo.py, so com valor falso e com a casa do usuario trocada por uma temporaria."""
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
PASTA_SCRIPT = os.path.join(REPO, "claude", "hooks", "segredo")
SCRIPT = os.path.join(PASTA_SCRIPT, "segredo.py")
sys.path.insert(0, PASTA_SCRIPT)

import segredo  # noqa: E402

VALOR = "valor-falso-Ç€-9f3a"
SO_WINDOWS = unittest.skipUnless(os.name == "nt", "a DPAPI so existe no Windows")
PASTA_REAL = segredo.PASTA
# mostra se a variavel chegou sem imprimir o valor
CONFERE = ("import os, sys; sys.exit(7 if os.environ.get('API_TOKEN') == %s else 8)" % ascii(VALOR))

# Roda dentro de um console proprio e escondido: digita como uma pessoa, roda o script de verdade
# e fotografa a tela.
CONSOLE = r'''
import ctypes, io, json, subprocess, sys
from ctypes import wintypes as w
k = ctypes.WinDLL("kernel32", use_last_error=True)
class Tecla(ctypes.Structure):
    _fields_ = [("baixo", w.BOOL), ("vezes", w.WORD), ("vk", w.WORD), ("scan", w.WORD),
                ("letra", w.WCHAR), ("estado", w.DWORD)]
class Evento(ctypes.Structure):
    _fields_ = [("tipo", w.WORD), ("tecla", Tecla)]
k.CreateFileW.restype = k.GetStdHandle.restype = w.HANDLE
def abrir(nome):
    return w.HANDLE(k.CreateFileW(nome, 0xC0000000, 3, None, 3, 0, None))
digitar, saida, comando = json.loads(sys.argv[1])
entrada, tela = abrir("CONIN$"), abrir("CONOUT$")
eventos = [Evento(1, Tecla(baixo, 1, 0, 0, c, 0)) for c in digitar for baixo in (1, 0)]
lista, n = (Evento * len(eventos))(*eventos), w.DWORD()
assert k.WriteConsoleInputW(entrada, lista, len(eventos), ctypes.byref(n)), ctypes.get_last_error()
codigo = subprocess.call(comando, stdin=open("CONIN$"), stdout=open("CONOUT$", "w"),
                         stderr=open("CONOUT$", "w"), timeout=30)
texto = ctypes.create_unicode_buffer(8001)
k.ReadConsoleOutputCharacterW(tela, texto, 8000, w._COORD(0, 0), ctypes.byref(n))
with io.open(saida, "w", encoding="utf-8") as f:
    json.dump([codigo, texto[:n.value]], f)
'''


def fotografia(pasta):
    if not os.path.isdir(pasta):
        return None
    return sorted((a, os.stat(os.path.join(pasta, a)).st_mtime_ns) for a in os.listdir(pasta))


def setUpModule():
    global _antes
    _antes = fotografia(PASTA_REAL)


def tearDownModule():
    assert fotografia(PASTA_REAL) == _antes, "o teste mexeu na pasta de segredos real"


class Base(unittest.TestCase):
    def setUp(self):
        self.casa = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.casa, True)
        self.pasta = os.path.join(self.casa, ".dev-ai-setup", "segredos")
        trocas = [mock.patch.object(segredo, "PASTA", self.pasta),
                  mock.patch.object(segredo, "tem_terminal", lambda: True)]
        for troca in trocas:
            troca.start()
            self.addCleanup(troca.stop)

    def ambiente(self):
        return dict(os.environ, USERPROFILE=self.casa, HOME=self.casa, PYTHONIOENCODING="utf-8")

    def rodar(self, *args):
        """O script de verdade, num processo, como o agente roda. Devolve (codigo, saida+erro)."""
        p = subprocess.run([sys.executable, SCRIPT] + list(args), env=self.ambiente(),
                           stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, timeout=60)
        return p.returncode, p.stdout.decode("utf-8", "replace")

    def guardar(self, *args, **kw):
        """guardar com o valor digitado simulado. Devolve (codigo, saida)."""
        saida = io.StringIO()
        with mock.patch.object(segredo.getpass, "getpass", return_value=kw.get("valor", VALOR)), \
                mock.patch("builtins.input", return_value=kw.get("resposta", "s")), \
                mock.patch("sys.stdout", saida):
            codigo = segredo.main(["guardar"] + list(args))
        return codigo, saida.getvalue()

    def arquivo(self, nome="API_TOKEN"):
        with open(os.path.join(self.pasta, nome + ".json"), "rb") as f:
            return f.read()


@SO_WINDOWS
class Guardar(Base):
    def test_arquivo_nao_tem_o_texto_puro(self):
        codigo, saida = self.guardar("API_TOKEN")
        self.assertEqual(codigo, 0)
        self.assertNotIn(VALOR, saida)
        registro = json.loads(self.arquivo().decode("utf-8"))
        cifrado = segredo.base64.b64decode(registro["dado"])
        for bruto in (self.arquivo(), cifrado):
            for codificacao in ("utf-8", "utf-16-le"):
                self.assertNotIn(VALOR.encode(codificacao), bruto)
        self.assertNotIn(segredo.base64.b64encode(VALOR.encode("utf-8")), self.arquivo())
        self.assertEqual(segredo.decifrar(cifrado), VALOR, "controle: o arquivo tem o segredo")
        self.assertEqual(os.listdir(self.pasta), ["API_TOKEN.json"], "sobrou arquivo provisorio")

    def test_valor_no_comando_e_recusado_sem_ser_repetido(self):
        for args in (["guardar", "API_TOKEN", VALOR], ["guardar", "API_TOKEN=" + VALOR],
                     ["guardar", VALOR], ["guardar", "API_TOKEN", "--valor=" + VALOR], [VALOR],
                     ["usar", VALOR, "--", "cmd"], ["apagar", VALOR], ["listar", VALOR]):
            with self.subTest(args=args):
                codigo, saida = self.rodar(*args)
                self.assertEqual(codigo, 2, saida)
                self.assertNotIn(VALOR, saida)
                self.assertNotIn("9f3a", saida)
        self.assertFalse(os.path.exists(self.pasta))

    def test_sem_terminal_recusa(self):
        codigo, saida = self.rodar("guardar", "API_TOKEN")
        self.assertEqual(codigo, 2)
        self.assertIn("terminal interativo", saida)
        p = subprocess.run([sys.executable, SCRIPT, "guardar", "API_TOKEN"], env=self.ambiente(),
                           input=VALOR.encode("utf-8"), stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, timeout=60)
        self.assertEqual(p.returncode, 2, "valor pelo pipe tambem e recusado")
        self.assertFalse(os.path.exists(self.pasta))

    def test_nome_nao_escapa_da_pasta(self):
        for nome in ("../FORA", "..\\FORA", "C:\\FORA", "A/B", "A.B", "A:B", "", "api_token", "1A",
                     "CON", "COM1", "PATH", "A\n", "A B", "Á", "A" * 65):
            with self.subTest(nome=nome), self.assertRaises(segredo.Erro):
                self.guardar(nome)
        self.assertFalse(os.path.exists(self.pasta))

    def test_recusa_repositorio_git_e_onedrive(self):
        os.mkdir(os.path.join(self.casa, ".git"))
        with self.assertRaisesRegex(segredo.Erro, "repositorio git"):
            self.guardar("API_TOKEN")
        os.rmdir(os.path.join(self.casa, ".git"))
        with mock.patch.dict(os.environ, {"OneDrive": self.casa}), \
                self.assertRaisesRegex(segredo.Erro, "OneDrive"):
            self.guardar("API_TOKEN")
        pasta = os.path.join(self.casa, "OneDrive - Empresa", "segredos")
        with mock.patch.object(segredo, "PASTA", pasta), \
                self.assertRaisesRegex(segredo.Erro, "OneDrive"):
            self.guardar("API_TOKEN")
        self.assertFalse(os.path.exists(self.pasta))

    def test_valor_vazio_ou_com_controle_nao_grava(self):
        for valor in ("", "\x16", "a\nb", "x" * 40000):
            with self.subTest(valor=valor[:3]), self.assertRaises(segredo.Erro) as e:
                self.guardar("API_TOKEN", valor=valor)
            if valor:
                self.assertNotIn(valor, str(e.exception))
        self.assertFalse(os.path.exists(self.pasta))

    def test_troca_pede_confirmacao_e_mantem_producao(self):
        self.guardar("API_TOKEN", "--producao")
        antes = self.arquivo()
        self.assertEqual(self.guardar("API_TOKEN", resposta="")[0], 1)
        self.assertEqual(self.arquivo(), antes)
        _, saida = self.guardar("API_TOKEN", valor="outro-falso")
        self.assertIn("(producao)", saida)
        self.assertTrue(segredo.ler_registro("API_TOKEN")["producao"])
        self.assertEqual(segredo.decifrar(segredo.ler_registro("API_TOKEN")["dado"]), "outro-falso")

    def test_digitacao_oculta_num_console_de_verdade(self):
        saida = os.path.join(self.casa, "tela.json")
        si = subprocess.STARTUPINFO()
        si.dwFlags, si.wShowWindow = subprocess.STARTF_USESHOWWINDOW, 0
        pedido = json.dumps([VALOR + "\r", saida, [sys.executable, SCRIPT, "guardar", "API_TOKEN"]])
        subprocess.run([sys.executable, "-c", CONSOLE, pedido], env=self.ambiente(), timeout=60,
                       check=True, startupinfo=si, creationflags=subprocess.CREATE_NEW_CONSOLE)
        with io.open(saida, encoding="utf-8") as f:
            codigo, tela = json.load(f)
        self.assertEqual(codigo, 0, tela)
        self.assertIn("Guardado: API_TOKEN", tela, "controle: a tela foi lida")
        self.assertNotIn("falso", tela)
        self.assertNotIn("9f3a", tela)
        self.assertEqual(self.rodar("usar", "API_TOKEN", "--", sys.executable, "-c", CONFERE)[0], 7)


@SO_WINDOWS
class Usar(Base):
    def setUp(self):
        Base.setUp(self)
        self.guardar("API_TOKEN")

    def test_valor_chega_so_ao_filho_e_o_codigo_volta(self):
        self.assertNotIn("API_TOKEN", os.environ)
        codigo, saida = self.rodar("usar", "API_TOKEN", "--", sys.executable, "-c", CONFERE)
        self.assertEqual((codigo, saida), (7, ""))
        self.assertNotIn("API_TOKEN", os.environ)
        self.assertEqual(subprocess.call([sys.executable, "-c", CONFERE]), 8,
                         "controle: sem o script a variavel nao existe")

    def test_codigos_de_saida(self):
        for dado, esperado in (("0", 0), ("3", 3), ("-1", 0xFFFFFFFF),
                               ("-1073741510", 0xC000013A)):
            with self.subTest(codigo=dado):
                self.assertEqual(self.rodar("usar", "API_TOKEN", "--", sys.executable, "-c",
                                            "import sys; sys.exit(%s)" % dado)[0], esperado)

    def test_argumentos_do_filho_passam_intactos(self):
        args = ["--", "-x", "com espaco", 'com "aspas"', "a&b"]
        _, saida = self.rodar("usar", "API_TOKEN", "--", sys.executable, "-c",
                              "import sys, json; print(json.dumps(sys.argv[1:]))", *args)
        self.assertEqual(json.loads(saida), args)

    def test_acha_cmd_pelo_path(self):
        with open(os.path.join(self.casa, "ferramenta.cmd"), "w") as f:
            f.write("@exit /b 5\n")
        with mock.patch.dict(os.environ, {"PATH": self.casa + os.pathsep + os.environ["PATH"]}):
            self.assertEqual(self.rodar("usar", "API_TOKEN", "--", "ferramenta")[0], 5)

    def test_erros_nao_mostram_o_valor(self):
        casos = [(["usar", "API_TOKEN", "--", "comando-que-nao-existe"], 127),
                 (["usar", "API_TOKEN"], 2), (["usar", "API_TOKEN", "cmd", "/c", "exit"], 2),
                 (["usar", "API_TOKEN", "--"], 2), (["usar", "OUTRO", "--", "cmd"], 1)]
        for args, esperado in casos:
            with self.subTest(args=args):
                codigo, saida = self.rodar(*args)
                self.assertEqual(codigo, esperado, saida)
                self.assertNotIn(VALOR, saida)
                self.assertNotIn("Traceback", saida)

    def test_arquivo_danificado_ou_de_outro_usuario(self):
        caminho = os.path.join(self.pasta, "API_TOKEN.json")
        registro = json.loads(self.arquivo().decode("utf-8"))
        # bytes que a DPAPI desta conta nao abre, como os cifrados por outro usuario
        registro["dado"] = segredo.base64.b64encode(b"x" * 200).decode("ascii")
        with open(caminho, "w") as f:
            json.dump(registro, f)
        codigo, saida = self.rodar("usar", "API_TOKEN", "--", "cmd", "/c", "exit 0")
        self.assertEqual(codigo, 1)
        self.assertIn("sandbox", saida)
        with open(caminho, "w") as f:
            f.write("{quebrado")
        codigo, saida = self.rodar("usar", "API_TOKEN", "--", "cmd", "/c", "exit 0")
        self.assertEqual(codigo, 1)
        self.assertIn("danificado", saida)
        self.assertIn("(danificado)", self.rodar("listar")[1])


@SO_WINDOWS
class ListarEApagar(Base):
    def test_listar_mostra_so_nomes(self):
        self.assertEqual(self.rodar("listar"), (0, "Nenhum segredo guardado.\r\n"))
        self.guardar("API_TOKEN")
        self.guardar("LOJA_TOKEN", "--producao")
        codigo, saida = self.rodar("listar")
        self.assertEqual((codigo, saida.split("\r\n")),
                         (0, ["API_TOKEN", "LOJA_TOKEN (producao)", ""]))

    def test_apagar(self):
        self.guardar("API_TOKEN")
        self.assertEqual(self.rodar("apagar", "API_TOKEN")[0], 0)
        self.assertEqual(os.listdir(self.pasta), [])
        self.assertEqual(self.rodar("apagar", "API_TOKEN")[0], 1)


class ForaDoWindows(Base):
    def test_avisa_e_nao_grava(self):
        for args in (["guardar", "API_TOKEN"], ["usar", "API_TOKEN", "--", "ls"], ["listar"],
                     ["apagar", "API_TOKEN"]):
            with self.subTest(args=args):
                if os.name == "nt":
                    with mock.patch.object(segredo.os, "name", "posix"), \
                            self.assertRaisesRegex(segredo.Erro, "so funciona no Windows"):
                        segredo.main(args)
                else:
                    codigo, saida = self.rodar(*args)
                    self.assertEqual(codigo, 2)
                    self.assertIn("so funciona no Windows", saida)
        self.assertFalse(os.path.exists(self.pasta))


class SemAcaoQueMostra(unittest.TestCase):
    def test_acoes(self):
        self.assertEqual(sorted(segredo.ACOES), ["apagar", "guardar", "listar", "usar"])


if __name__ == "__main__":
    unittest.main()
