# -*- coding: utf-8 -*-
"""Sincronizacao do cofre com o remoto git privado. Remoto e estacoes sao repositorios
em pasta temporaria: nada aqui toca o cofre real, o espelho nem a rede."""
import functools
import http.server
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
from unittest import mock

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOOKS = os.path.join(REPO, "claude", "hooks", "segundo-cerebro")
sys.path.insert(0, HOOKS)

import sc_common  # noqa: E402
import sincronizar  # noqa: E402
import stop  # noqa: E402
import codex_stop  # noqa: E402
import session_start  # noqa: E402

sys.path.insert(0, REPO)
import instalar  # noqa: E402
import cofre_remoto  # noqa: E402


def git(d, *args):
    r = subprocess.run(["git", "-C", d] + list(args), capture_output=True, encoding="utf-8",
                       errors="replace")
    if r.returncode:
        raise AssertionError("git %s: %s" % (" ".join(args), r.stderr))
    return r.stdout.strip()


def escrever(d, rel, texto):
    caminho = os.path.join(d, rel)
    if not os.path.isdir(os.path.dirname(caminho)):
        os.makedirs(os.path.dirname(caminho))
    with io.open(caminho, "w", encoding="utf-8", newline="\n") as f:
        f.write(texto)


def ler(d, rel):
    with io.open(os.path.join(d, rel), "rb") as f:
        return f.read()


def commit(d, rel, texto, msg="nota"):
    escrever(d, rel, texto)
    git(d, "add", "-A")
    git(d, "commit", "-q", "-m", msg)
    return git(d, "rev-parse", "HEAD")


class Estacoes(unittest.TestCase):
    """Um remoto bare e duas estacoes, A e B, cada uma com o proprio state."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        estado = os.path.join(self.tmp, "state")
        p = mock.patch.object(sc_common, "STATE_DIR", estado)
        p.start()
        self.addCleanup(p.stop)
        self.bare = os.path.join(self.tmp, "remoto.git")
        subprocess.check_call(["git", "init", "-q", "--bare", "-b", "main", self.bare])
        self.a = self.estacao("a")
        self.b = self.estacao("b")

    def estacao(self, nome):
        d = os.path.join(self.tmp, nome)
        subprocess.check_call(["git", "init", "-q", "-b", "main", d])
        for k, v in (("user.name", "Teste"), ("user.email", "teste@exemplo.invalid"),
                     ("core.autocrlf", "false"), ("commit.gpgsign", "false")):
            git(d, "config", k, v)
        git(d, "remote", "add", "origin", self.bare)
        return d

    def base_comum(self):
        """A publica a primeira nota e B parte dela, como a segunda estacao faria."""
        commit(self.a, "01/inicial.md", "inicial\n")
        git(self.a, "push", "-q", "origin", "main")
        git(self.b, "fetch", "-q", "origin")
        git(self.b, "reset", "-q", "--hard", "origin/main")

    def remoto(self):
        return git(self.bare, "rev-parse", "refs/heads/main")

    def foto(self, d):
        return (git(d, "rev-parse", "HEAD"), git(d, "status", "--porcelain"),
                os.path.exists(os.path.join(d, ".git", "MERGE_HEAD")))


class Desligada(Estacoes):
    def test_desligada_nao_faz_nada(self):
        commit(self.a, "x.md", "x\n")
        with mock.patch.object(sincronizar, "rodar_com_prazo") as rodar:
            r = sincronizar.executar("--enviar", {"vault": self.a})
        rodar.assert_not_called()
        self.assertEqual(r["motivo"], "desligada")
        self.assertFalse(sincronizar.sincronizacao_ligada({"vault": self.a, "remoto_cofre": ""}))
        self.assertTrue(sincronizar.sincronizacao_ligada({"remoto_cofre": self.bare}))


class EnviarEPuxar(Estacoes):
    def test_remoto_vazio_primeiro_envio_leva_so_a_main(self):
        commit(self.a, "x.md", "x\n")
        git(self.a, "branch", "historico")
        r = sincronizar.enviar(self.a)
        self.assertTrue(r["ok"], r)
        self.assertEqual(self.remoto(), git(self.a, "rev-parse", "HEAD"))
        self.assertEqual(git(self.bare, "for-each-ref", "--format=%(refname)"), "refs/heads/main")

    def test_envia_commit_local(self):
        self.base_comum()
        c = commit(self.a, "02/nova.md", "nova\n")
        self.assertTrue(sincronizar.enviar(self.a)["ok"])
        self.assertEqual(self.remoto(), c)

    def test_em_dia_nao_envia_de_novo(self):
        self.base_comum()
        r = sincronizar.enviar(self.b)
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["motivo"], "em-dia")

    def test_traz_nota_da_outra_estacao(self):
        self.base_comum()
        commit(self.b, "02/da-b.md", "b\n")
        self.assertTrue(sincronizar.enviar(self.b)["ok"])
        r = sincronizar.puxar(self.a)
        self.assertTrue(r["ok"], r)
        self.assertEqual(ler(self.a, "02/da-b.md"), b"b\n")

    def test_notas_diferentes_mesclam(self):
        self.base_comum()
        commit(self.a, "02/da-a.md", "a\n")
        commit(self.b, "02/da-b.md", "b\n")
        self.assertTrue(sincronizar.enviar(self.a)["ok"])
        self.assertTrue(sincronizar.enviar(self.b)["ok"])
        self.assertTrue(sincronizar.puxar(self.a)["ok"])
        for d in (self.a, self.b):
            self.assertEqual(ler(d, "02/da-a.md"), b"a\n")
            self.assertEqual(ler(d, "02/da-b.md"), b"b\n")
        self.assertEqual(git(self.a, "rev-parse", "HEAD"), self.remoto())

    def test_conflito_nao_toca_o_disco(self):
        self.base_comum()
        commit(self.a, "01/inicial.md", "versao de a\n")
        commit(self.b, "01/inicial.md", "versao de b\n")
        self.assertTrue(sincronizar.enviar(self.b)["ok"])
        antes = self.foto(self.a)
        r = sincronizar.puxar(self.a)
        self.assertFalse(r["ok"])
        self.assertEqual(r["motivo"], "conflito")
        self.assertEqual(r["conflito"], ["01/inicial.md"])
        self.assertEqual(self.foto(self.a), antes)
        self.assertEqual(ler(self.a, "01/inicial.md"), b"versao de a\n")
        self.assertEqual(sincronizar.ler_estado()["conflito"], ["01/inicial.md"])
        # e o envio nao passa por cima do conflito
        r = sincronizar.enviar(self.a)
        self.assertEqual(r["motivo"], "conflito")
        self.assertNotEqual(self.remoto(), git(self.a, "rev-parse", "HEAD"))

    def test_conflito_resolvido_limpa_o_estado(self):
        self.test_conflito_nao_toca_o_disco()
        git(self.a, "merge", "-q", "-X", "ours", "--no-edit", "origin/main")
        self.assertTrue(sincronizar.enviar(self.a)["ok"])
        self.assertEqual(sincronizar.ler_estado()["conflito"], [])

    def test_arvore_suja_nao_e_tocada(self):
        self.base_comum()
        commit(self.b, "01/inicial.md", "mudou em b\n")
        self.assertTrue(sincronizar.enviar(self.b)["ok"])
        escrever(self.a, "01/inicial.md", "rascunho em a, sem commit\n")
        antes = self.foto(self.a)
        r = sincronizar.puxar(self.a)
        self.assertFalse(r["ok"])
        self.assertEqual(r["motivo"], "arvore-suja")
        self.assertEqual(self.foto(self.a), antes)
        self.assertEqual(ler(self.a, "01/inicial.md"), b"rascunho em a, sem commit\n")

    def test_historicos_sem_relacao_recusa(self):
        commit(self.a, "x.md", "a\n")
        self.assertTrue(sincronizar.enviar(self.a)["ok"])
        commit(self.b, "y.md", "b\n")
        antes = self.foto(self.b)
        r = sincronizar.enviar(self.b)
        self.assertEqual(r["motivo"], "historicos-sem-relacao")
        self.assertEqual(self.foto(self.b), antes)
        self.assertNotEqual(self.remoto(), git(self.b, "rev-parse", "HEAD"))

    def test_fora_da_main_nao_envia(self):
        self.base_comum()
        remoto = self.remoto()
        git(self.a, "switch", "-q", "-c", "historico")
        commit(self.a, "antigo.md", "passado\n")
        r = sincronizar.enviar(self.a)
        self.assertEqual(r["motivo"], "fora-da-main")
        self.assertEqual(self.remoto(), remoto)

    def test_push_rejeitado_tenta_de_novo(self):
        self.base_comum()
        commit(self.a, "02/da-a.md", "a\n")
        puxar = sincronizar._puxar
        vezes = []

        def puxar_e_b_envia(vault, prazo):
            r = puxar(vault, prazo)
            if not vezes:
                commit(self.b, "02/da-b.md", "b\n")
                git(self.b, "push", "-q", "origin", "main")
            vezes.append(1)
            return r
        with mock.patch.object(sincronizar, "_puxar", puxar_e_b_envia):
            r = sincronizar.enviar(self.a)
        self.assertTrue(r["ok"], r)
        self.assertEqual(len(vezes), 2)
        self.assertEqual(self.remoto(), git(self.a, "rev-parse", "HEAD"))
        self.assertEqual(ler(self.a, "02/da-b.md"), b"b\n")

    def test_estado_conta_a_frente_e_atras(self):
        self.base_comum()
        commit(self.a, "02/da-a.md", "a\n")
        sincronizar.puxar(self.a)
        e = sincronizar.ler_estado()
        self.assertEqual((e["a_frente"], e["atras"]), (1, 0))
        self.assertTrue(e["ultimo_ok"])


class Trava(Estacoes):
    def segurar(self, vault, segundos):
        pronto = threading.Event()

        def segura():
            sc_common.com_trava_do_cofre(vault, lambda: (pronto.set(), time.sleep(segundos)))
        t = threading.Thread(target=segura)
        t.start()
        pronto.wait(5)
        self.addCleanup(t.join)
        return t

    def test_so_uma_roda_por_vez(self):
        self.segurar(self.a, 1)
        rodou, _ = sc_common.com_trava_do_cofre(self.a, lambda: 1)
        self.assertFalse(rodou)

    def test_trava_velha_e_removida(self):
        caminho = sc_common.arquivo_trava(self.a)
        os.makedirs(os.path.dirname(caminho))
        escrever(os.path.dirname(caminho), os.path.basename(caminho), "123 0")
        velho = time.time() - sc_common.TRAVA_VELHA - 10
        os.utime(caminho, (velho, velho))
        self.assertEqual(sc_common.com_trava_do_cofre(self.a, lambda: 7), (True, 7))
        self.assertFalse(os.path.exists(caminho))

    def test_commit_espera_a_trava(self):
        escrever(self.a, "nota.md", "x\n")
        t = self.segurar(self.a, 0.5)
        self.assertTrue(stop.commit_cofre(self.a, {}, "sessao-1"))
        t.join()
        self.assertEqual(git(self.a, "status", "--porcelain"), "")

    def test_commit_pula_se_a_trava_nao_sai(self):
        escrever(self.a, "nota.md", "x\n")
        self.segurar(self.a, 2)
        with mock.patch.object(stop, "ESPERA_COMMIT", 0.3):
            self.assertFalse(stop.commit_cofre(self.a, {}, "sessao-1"))
        self.assertNotEqual(git(self.a, "status", "--porcelain"), "")

    def test_commit_pula_com_merge_head(self):
        commit(self.a, "x.md", "x\n")
        escrever(self.a, ".git/MERGE_HEAD", git(self.a, "rev-parse", "HEAD") + "\n")
        escrever(self.a, "nota.md", "<<<<<<< HEAD\n")
        self.assertFalse(stop.commit_cofre(self.a, {}, "sessao-1"))
        self.assertIn("nota.md", git(self.a, "status", "--porcelain"))

    def test_envio_espera_a_trava_do_inicio_de_sessao(self):
        self.base_comum()
        c = commit(self.a, "02/nova.md", "nova\n")
        self.segurar(self.a, 1)
        r = sincronizar.executar("--enviar", {"vault": self.a, "remoto_cofre": self.bare})
        self.assertTrue(r["ok"], r)
        self.assertEqual(self.remoto(), c)


class Credencial(Estacoes):
    # montados em tempo de execucao: nenhum segredo literal neste arquivo
    TOKEN = "gh" + "p_" + "A1b2C3d4" * 5
    PEM = "-----BEGIN " + "RSA PRIVATE KEY-----"

    def test_credencial_barra_o_envio_sem_guardar_o_valor(self):
        self.base_comum()
        remoto = self.remoto()
        c = commit(self.a, "02/vazou.md", "linha\nconfig: %s\n" % self.TOKEN)
        r = sincronizar.enviar(self.a)
        self.assertEqual(r["motivo"], "credencial")
        self.assertEqual(self.remoto(), remoto)
        achado = r["credencial"][0]
        self.assertEqual((achado["commit"], achado["arquivo"], achado["linha"]),
                         (c, "02/vazou.md", 2))
        self.assertEqual(achado["tipo"], "token do GitHub")
        with io.open(os.path.join(sc_common.STATE_DIR, "sincronizacao.json"),
                     encoding="utf-8") as f:
            self.assertNotIn(self.TOKEN[4:], f.read())
        self.assertNotIn(self.TOKEN[4:], json.dumps(r))

        sincronizar.executar("--liberar", {"vault": self.a, "remoto_cofre": self.bare}, c)
        commit(self.a, "02/limpa.md", "nada demais\n")
        self.assertTrue(sincronizar.enviar(self.a)["ok"])
        self.assertEqual(self.remoto(), git(self.a, "rev-parse", "HEAD"))

    def test_cada_tipo_e_reconhecido(self):
        casos = {
            "chave privada": self.PEM,
            "token do GitHub": self.TOKEN,
            "token do GitLab": "glp" + "at-" + "x1Y2z3W4" * 3,
            "chave da AWS": "AK" + "IA" + "ABCDEFGH12345678",
            "chave de API": "s" + "k-ant-" + "abc123XYZ" * 3,
            "JWT": "ey" + "J" + "a" * 12 + ".ey" + "J" + "b" * 12 + "." + "c" * 12,
            "URL com senha": "https://fulano:" + "Segr3do!x" + "@exemplo.invalid/repo",
            "senha com valor": "Password=" + "Abc12345xyz" + ";",
        }
        for tipo, texto in casos.items():
            self.assertEqual(sincronizar.tipo_de_credencial("antes " + texto), tipo, texto)

    def test_marcador_e_texto_comum_nao_sao_credencial(self):
        for texto in ("senha: <a do cofre de senhas>", "password: ${{ secrets.TOKEN }}",
                      "pwd = $SENHA_DO_BANCO", "senha: ***", "a senha: trocada ontem",
                      "postgres://app:${SENHA}@localhost/base",
                      "o certificado.pfx fica em usersecrets/abc/secrets.json",
                      "https://exemplo.invalid/caminho@versao", "senha = {{SENHA}}"):
            self.assertIsNone(sincronizar.tipo_de_credencial(texto), texto)


class Prazo(Estacoes):
    def test_remoto_que_nao_responde_estoura_o_prazo(self):
        commit(self.a, "x.md", "x\n")
        dorme = os.path.join(self.tmp, "dorme.py")
        escrever(self.tmp, "dorme.py", "import time\ntime.sleep(60)\n")
        git(self.a, "remote", "set-url", "origin", "ssh://exemplo.invalid/cofre.git")
        comando = '"%s" "%s"' % (sys.executable.replace("\\", "/"), dorme.replace("\\", "/"))
        inicio = time.time()
        with mock.patch.dict(os.environ, {"GIT_SSH_COMMAND": comando}):
            r = sincronizar.puxar(self.a, prazo=2)
        self.assertLess(time.time() - inicio, 5)
        self.assertFalse(r["ok"])
        self.assertEqual(r["motivo"], "sem-resposta")


class Revisao(Estacoes):
    """Achados da revisao do primeiro commit da tarefa 1."""

    def cfg(self, d):
        return {"vault": d, "remoto_cofre": self.bare}

    def test_varredura_que_falha_nao_envia(self):
        self.base_comum()
        remoto = self.remoto()
        commit(self.a, "02/nova.md", "nova\n")
        original = sincronizar._git

        def show_falha(vault, prazo, *args):
            if args and args[0] == "show":
                return None
            return original(vault, prazo, *args)
        with mock.patch.object(sincronizar, "_git", show_falha):
            r = sincronizar.enviar(self.a)
        self.assertEqual(r["motivo"], "erro-varredura")
        self.assertEqual(self.remoto(), remoto)

    def test_nome_com_espaco_e_acento_no_achado(self):
        self.base_comum()
        token = "gh" + "p_" + "Z9y8X7w6" * 5
        commit(self.a, "06 - APRENDIZADOS/Nota com espaço.md", "x %s\n" % token)
        r = sincronizar.enviar(self.a)
        self.assertEqual(r["credencial"][0]["arquivo"], "06 - APRENDIZADOS/Nota com espaço.md")

    def test_conflito_em_nome_com_aspas(self):
        self.base_comum()
        nome = 'notas/"citada".md'
        if os.name == "nt":
            nome = "notas/com espaço e acentuação.md"
        commit(self.a, nome, "base\n")
        git(self.a, "push", "-q", "origin", "main")
        git(self.b, "pull", "-q", "origin", "main")
        commit(self.a, nome, "a\n")
        commit(self.b, nome, "b\n")
        git(self.b, "push", "-q", "origin", "main")
        self.assertEqual(sincronizar.puxar(self.a)["conflito"], [nome])

    def test_segredo_escrito_na_resolucao_do_merge_e_achado(self):
        self.base_comum()
        commit(self.a, "01/inicial.md", "a\n")
        commit(self.b, "01/inicial.md", "b\n")
        git(self.b, "push", "-q", "origin", "main")
        git(self.a, "fetch", "-q", "origin")
        subprocess.run(["git", "-C", self.a, "merge", "-q", "origin/main"], capture_output=True)
        escrever(self.a, "01/inicial.md", "resolvido com DB_PASSWORD=" + "Xy7" + "segredo99\n")
        git(self.a, "commit", "-q", "-am", "merge")
        r = sincronizar.enviar(self.a)
        self.assertEqual(r["motivo"], "credencial")

    def test_recusa_que_nao_e_corrida_guarda_o_motivo(self):
        self.base_comum()
        commit(self.a, "02/nova.md", "nova\n")
        gancho = os.path.join(self.bare, "hooks", "pre-receive")
        escrever(os.path.dirname(gancho), "pre-receive", "#!/bin/sh\necho recusado-pelo-servidor >&2\nexit 1\n")
        os.chmod(gancho, 0o755)
        vezes = []
        original = sincronizar._puxar
        with mock.patch.object(sincronizar, "_puxar",
                               lambda v, p: (vezes.append(1), original(v, p))[1]):
            r = sincronizar.enviar(self.a)
        self.assertEqual(r["motivo"], "erro-push")
        self.assertIn("recusado-pelo-servidor", r["detalhe"])
        self.assertEqual(len(vezes), 1)

    def test_origin_diferente_do_configurado_nao_envia(self):
        self.base_comum()
        commit(self.a, "02/nova.md", "nova\n")
        outro = os.path.join(self.tmp, "outro.git")
        subprocess.check_call(["git", "init", "-q", "--bare", "-b", "main", outro])
        git(self.a, "remote", "set-url", "origin", outro)
        r = sincronizar.executar("--enviar", self.cfg(self.a))
        self.assertEqual(r["motivo"], "origin-diferente")
        self.assertEqual(git(outro, "for-each-ref"), "")

    def test_envio_commita_antes_o_que_ficou_sujo(self):
        self.base_comum()
        escrever(self.a, "02/sem-commit.md", "x\n")
        r = sincronizar.executar("--enviar", self.cfg(self.a))
        self.assertTrue(r["ok"], r)
        self.assertEqual(git(self.a, "status", "--porcelain"), "")
        self.assertEqual(self.remoto(), git(self.a, "rev-parse", "HEAD"))
        cfg = dict(self.cfg(self.b), commit_automatico=False)
        escrever(self.b, "02/da-b.md", "x\n")
        sincronizar.executar("--enviar", cfg)
        self.assertIn("da-b.md", git(self.b, "status", "--porcelain"))

    def test_commit_pula_com_index_lock(self):
        commit(self.a, "x.md", "x\n")
        escrever(self.a, ".git/index.lock", "")
        escrever(self.a, "nota.md", "y\n")
        self.assertFalse(stop.commit_cofre(self.a, {}, "s"))

    def test_tags_nao_sobem(self):
        self.base_comum()
        commit(self.a, "02/nova.md", "nova\n")
        git(self.a, "tag", "-a", "-m", "t", "marco")
        git(self.a, "config", "push.followTags", "true")
        self.assertTrue(sincronizar.enviar(self.a)["ok"])
        self.assertEqual(git(self.bare, "tag"), "")

    def test_liberar_inexistente(self):
        self.assertEqual(sincronizar.liberar(self.a, "naoexiste")["motivo"], "commit-inexistente")


class TravaRevisada(Estacoes):
    def test_erro_que_nao_e_ocupado_nao_prende_o_laco(self):
        os.makedirs(sc_common.arquivo_trava(self.a))  # uma pasta no lugar da trava
        inicio = time.time()
        self.assertEqual(sc_common.com_trava_do_cofre(self.a, lambda: 1, espera=1)[0], False)
        self.assertLess(time.time() - inicio, 3)

    def test_trava_velha_so_e_tomada_por_um(self):
        caminho = sc_common.arquivo_trava(self.a)
        os.makedirs(os.path.dirname(caminho))
        escrever(os.path.dirname(caminho), os.path.basename(caminho), "morto")
        velho = time.time() - sc_common.TRAVA_VELHA - 10
        os.utime(caminho, (velho, velho))
        dentro, maximo, rodaram = [0], [0], []
        lock = threading.Lock()

        def trabalho():
            with lock:
                dentro[0] += 1
                maximo[0] = max(maximo[0], dentro[0])
            time.sleep(0.3)
            with lock:
                dentro[0] -= 1
            rodaram.append(1)
        ts = [threading.Thread(target=sc_common.com_trava_do_cofre,
                               args=(self.a, trabalho), kwargs={"espera": 5}) for _ in range(4)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        self.assertEqual(maximo[0], 1)
        self.assertEqual(len(rodaram), 4)

    def trava_abandonada(self):
        caminho = sc_common.arquivo_trava(self.a)
        os.makedirs(os.path.dirname(caminho), exist_ok=True)
        with open(caminho, "w") as f:
            f.write("morto")
        os.utime(caminho, (1, 1))
        return caminho

    def test_quem_viu_a_trava_velha_nao_leva_a_nova_de_outro(self):
        # forca a corrida: outro tenta tomar logo depois de este ler a idade da trava
        caminho = self.trava_abandonada()
        real, tokens = os.path.getmtime, []

        def getmtime(alvo):
            idade = real(alvo)
            if alvo == caminho and not tokens:
                tokens.append(None)
                tokens[0] = sc_common.tomar_trava(self.a)
            return idade
        with mock.patch.object(sc_common.os.path, "getmtime", getmtime):
            tokens.append(sc_common.tomar_trava(self.a))
        self.assertEqual(len(tokens), 2)
        self.assertEqual(len([t for t in tokens if t]), 1, tokens)

    def test_quem_morreu_retirando_a_trava_velha_nao_a_prende(self):
        caminho = self.trava_abandonada()
        codigo = ("import os, sys; sys.path.insert(0, sys.argv[1]); import sc_common; "
                  "sc_common.os.remove = lambda c: os._exit(7); "
                  "sc_common._tomar_velha(sys.argv[2], 600)")
        r = subprocess.run([sys.executable, "-c", codigo, os.path.dirname(sc_common.__file__),
                            caminho], timeout=30)
        self.assertEqual(r.returncode, 7)
        self.assertTrue(sc_common.tomar_trava(self.a))

    def test_nao_apaga_trava_alheia(self):
        caminho = sc_common.arquivo_trava(self.a)

        def troca():
            os.remove(caminho)
            escrever(os.path.dirname(caminho), os.path.basename(caminho), "de outro")
        sc_common.com_trava_do_cofre(self.a, troca)
        self.assertTrue(os.path.exists(caminho))

    def test_renovar_mantem_a_trava_viva(self):
        caminho = sc_common.arquivo_trava(self.a)

        def envelhece_e_renova():
            velho = time.time() - sc_common.TRAVA_VELHA - 10
            os.utime(caminho, (velho, velho))
            sc_common.renovar_trava(self.a)
            return sc_common.com_trava_do_cofre(self.a, lambda: 1)[0]
        self.assertEqual(sc_common.com_trava_do_cofre(self.a, envelhece_e_renova), (True, False))


class DetectorRevisado(unittest.TestCase):
    def test_formatos_de_nota_de_dev(self):
        valor = "Abc" + "12345xyz"
        for texto in ('"Password": "%s"' % valor, '"ClientSecret": "%s"' % valor,
                      "DB_PASSWORD=%s" % valor, "**Senha:** %s" % valor,
                      "Senha: `%s`" % valor, "| Senha | %s |" % valor,
                      "AccountKey=" + "q1W2e3R4t5Y6u7I8o9P0" + "==",
                      "SharedAccessKey=" + "q1W2e3R4t5Y6u7I8o9P0",
                      "s" + "k_live_" + "a1B2c3D4e5F6g7H8i9J0",
                      "AI" + "za" + "SyA1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q"):
            self.assertIsNotNone(sincronizar.tipo_de_credencial(texto), texto)

    def test_chamada_e_nome_comum_nao_sao_senha(self):
        for texto in ("token = obterToken2()", "o token: renovado ontem",
                      "senha: trocada", "password = os.environ['SENHA']",
                      "secret: process.env.CLIENT_SECRET", "api_key: <da conta>",
                      "Senha | obrigatória |", "o tokenizer: rodou"):
            self.assertIsNone(sincronizar.tipo_de_credencial(texto), texto)


class AjustesDoGit(unittest.TestCase):
    """Tarefa 2: .gitattributes, .gitignore, driver do Obsidian e _SISTEMA fora do git."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        for alvo, valor in ((instalar, "HOOKDIR"), (sc_common, "STATE_DIR")):
            p = mock.patch.object(alvo, valor, os.path.join(self.tmp, "hooks", valor))
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(instalar, "PENDENCIAS", [])
        p.start()
        self.addCleanup(p.stop)
        self.cofre = os.path.join(self.tmp, "cofre")

    def esqueleto(self, aplicar=True):
        saida = io.StringIO()
        with mock.patch("sys.stdout", saida):
            self.feito = instalar.esqueleto_cofre(self.cofre, aplicar)
        return self.feito

    def test_trava_dos_hooks_faz_a_adocao_esperar(self):
        self.cofre_antigo()
        inicio = git(self.cofre, "rev-parse", "HEAD")
        with mock.patch.object(sc_common, "STATE_DIR", os.path.join(instalar.HOOKDIR, "state")):
            trava = sc_common.arquivo_trava(self.cofre)
        escrever(os.path.dirname(trava), os.path.basename(trava), "hook")
        with mock.patch.object(instalar, "ESPERA_ADOCAO", 0.3):
            self.esqueleto()
        self.assertEqual(git(self.cofre, "rev-parse", "HEAD"), inicio)
        self.assertNotIn("_SISTEMA fora do git", self.feito)
        self.assertTrue(any("usando o git do cofre" in t for _, t in instalar.PENDENCIAS))

    def test_sem_git_o_diff_nao_quebra(self):
        self.cofre_antigo()
        with mock.patch.object(instalar.subprocess, "run", side_effect=FileNotFoundError("git")):
            self.esqueleto(aplicar=False)
        with mock.patch.object(instalar.subprocess, "run",
                               side_effect=subprocess.TimeoutExpired("git", 1)):
            self.esqueleto(aplicar=False)

    def test_stage_alheio_nao_entra_no_commit_do_kit(self):
        self.cofre_antigo()
        inicio = git(self.cofre, "rev-parse", "HEAD")
        escrever(self.cofre, "02 - DECISÕES/minha.md", "em stage\n")
        git(self.cofre, "add", "--", "02 - DECISÕES/minha.md")
        self.esqueleto()
        self.assertEqual(git(self.cofre, "rev-parse", "HEAD"), inicio)
        self.assertTrue(any("stage" in t for _, t in instalar.PENDENCIAS))

    def test_commit_sem_identidade_mostra_o_motivo(self):
        self.cofre_antigo()
        for k in ("user.name", "user.email"):
            git(self.cofre, "config", "--unset", k)
        git(self.cofre, "config", "user.useConfigOnly", "true")
        vazio = os.path.join(self.tmp, "gitconfig-vazio")
        escrever(self.tmp, "gitconfig-vazio", "")
        ambiente = dict(instalar.AMBIENTE_SUB, GIT_CONFIG_GLOBAL=vazio, GIT_CONFIG_NOSYSTEM="1")
        with mock.patch.object(instalar, "AMBIENTE_SUB", ambiente):
            self.esqueleto()
        falhas = [t for n, t in instalar.PENDENCIAS if n == "falha"]
        self.assertTrue(falhas)
        self.assertIn("user.", falhas[0])

    def configurar_git(self, d):
        for k, v in (("user.name", "Teste"), ("user.email", "teste@exemplo.invalid"),
                     ("commit.gpgsign", "false")):
            git(d, "config", k, v)

    def cofre_antigo(self):
        """Como o desta maquina: git sem .gitattributes, _SISTEMA versionado, nota em CRLF."""
        os.makedirs(self.cofre)
        subprocess.check_call(["git", "init", "-q", "-b", "main", self.cofre])
        self.configurar_git(self.cofre)
        git(self.cofre, "config", "core.autocrlf", "false")
        self.esqueleto()
        os.remove(os.path.join(self.cofre, ".gitattributes"))
        escrever(self.cofre, ".gitignore", ".obsidian/workspace.json\n# comentario meu\n")
        escrever(self.cofre, "_SISTEMA/PROTOCOLO.md", "cofre em D:/algum/lugar\n")
        with io.open(os.path.join(self.cofre, "01 - PADRÕES", "Nota crlf.md"), "wb") as f:
            f.write(b"linha 1\r\nlinha 2\r\n")
        git(self.cofre, "config", "--unset", "merge.keep-local.driver")
        git(self.cofre, "add", "-A")
        git(self.cofre, "commit", "-q", "-m", "antigo")

    def test_cofre_novo_nasce_com_as_regras(self):
        self.esqueleto()
        attrs = ler(self.cofre, ".gitattributes").decode("utf-8")
        for linha in ("* text=auto eol=lf", "/00*/*.md merge=union", ".obsidian/*.json merge=keep-local"):
            self.assertIn(linha, attrs.splitlines())
        self.assertIn("_SISTEMA/", ler(self.cofre, ".gitignore").decode("utf-8").splitlines())
        self.assertEqual(git(self.cofre, "config", "merge.keep-local.driver"), "true")
        self.assertEqual(self.esqueleto(), [])

    def test_adocao_lista_no_diff_e_nao_mexe(self):
        self.cofre_antigo()
        antes = (git(self.cofre, "rev-parse", "HEAD"), ler(self.cofre, ".gitignore"))
        falta = self.esqueleto(aplicar=False)
        for item in (".gitattributes", ".gitignore", "driver keep-local",
                     "quebra de linha normalizada", "_SISTEMA fora do git"):
            self.assertIn(item, falta)
        self.assertEqual((git(self.cofre, "rev-parse", "HEAD"), ler(self.cofre, ".gitignore")), antes)
        self.assertFalse(os.path.exists(os.path.join(self.cofre, ".gitattributes")))

    def test_adocao_aplica_em_commits_proprios(self):
        self.cofre_antigo()
        inicio = git(self.cofre, "rev-parse", "HEAD")
        self.esqueleto()
        msgs = git(self.cofre, "log", "--format=%s", "%s..HEAD" % inicio).splitlines()
        self.assertEqual(len(msgs), 2, msgs)
        self.assertIn("_SISTEMA", msgs[0])
        self.assertIn("quebra de linha", msgs[1])
        self.assertEqual(git(self.cofre, "ls-files", "_SISTEMA"), "")
        self.assertTrue(os.path.isfile(os.path.join(self.cofre, "_SISTEMA", "PROTOCOLO.md")))
        self.assertNotIn("i/crlf", git(self.cofre, "ls-files", "--eol"))
        self.assertIn("# comentario meu", ler(self.cofre, ".gitignore").decode("utf-8"))
        self.assertEqual(git(self.cofre, "status", "--porcelain"), "")
        # a segunda aplicacao nao muda nada
        topo = git(self.cofre, "rev-parse", "HEAD")
        gi = ler(self.cofre, ".gitignore")
        self.assertEqual(self.esqueleto(), [])
        self.assertEqual((git(self.cofre, "rev-parse", "HEAD"), ler(self.cofre, ".gitignore")),
                         (topo, gi))

    def test_cofre_sujo_nao_renormaliza(self):
        self.cofre_antigo()
        escrever(self.cofre, "02 - DECISÕES/rascunho.md", "nao rastreado nao impede\n")
        with io.open(os.path.join(self.cofre, "01 - PADRÕES", "Nota crlf.md"), "ab") as f:
            f.write(b"linha sem commit\r\n")
        self.esqueleto()
        self.assertIn("i/crlf", git(self.cofre, "ls-files", "--eol"))
        status = git(self.cofre, "-c", "core.quotepath=false", "status", "--porcelain", "-uall")
        self.assertIn("Nota crlf.md", status)
        self.assertIn("rascunho.md", status)
        self.assertTrue(any("quebra de linha nao normalizada" in t for _, t in instalar.PENDENCIAS))
        self.assertNotIn("quebra de linha normalizada", self.feito)

    def duas_estacoes(self):
        self.esqueleto()
        self.configurar_git(self.cofre)
        git(self.cofre, "add", "-A")
        git(self.cofre, "commit", "-q", "-m", "base")
        outra = os.path.join(self.tmp, "outra")
        subprocess.check_call(["git", "clone", "-q", self.cofre, outra])
        self.configurar_git(outra)
        git(outra, "config", "merge.keep-local.driver", "true")
        return outra

    def test_indice_com_linha_nova_nos_dois_lados_mescla(self):
        outra = self.duas_estacoes()
        indice = u"00 - ÍNDICES/ÍNDICE - DECISÕES.md"
        for d, linha in ((self.cofre, "- [[Nota A]]: a\n"), (outra, "- [[Nota B]]: b\n")):
            with io.open(os.path.join(d, indice), "a", encoding="utf-8", newline="\n") as f:
                f.write(linha)
            git(d, "commit", "-q", "-am", "linha")
        git(self.cofre, "fetch", "-q", outra, "main:refs/remotes/origin/main")
        r = subprocess.run(["git", "-C", self.cofre, "merge-tree", "--write-tree", "HEAD",
                            "refs/remotes/origin/main"], capture_output=True)
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_config_do_obsidian_mantem_a_local(self):
        outra = self.duas_estacoes()
        for d, valor in ((self.cofre, "local"), (outra, "outra")):
            escrever(d, ".obsidian/app.json", '{"v": "%s"}\n' % valor)
            git(d, "add", "-A")
            git(d, "commit", "-q", "-m", "app")
        git(self.cofre, "fetch", "-q", outra, "main:refs/remotes/origin/main")
        git(self.cofre, "merge", "-q", "--no-edit", "refs/remotes/origin/main")
        self.assertEqual(ler(self.cofre, ".obsidian/app.json"), b'{"v": "local"}\n')


class DriverAusente(Estacoes):
    def test_sincronizar_configura_o_driver_que_falta(self):
        escrever(self.a, ".gitattributes", ".obsidian/*.json merge=keep-local\n")
        commit(self.a, ".obsidian/app.json", '{"v": 0}\n')
        git(self.a, "push", "-q", "origin", "main")
        git(self.b, "fetch", "-q", "origin")
        git(self.b, "reset", "-q", "--hard", "origin/main")
        commit(self.a, ".obsidian/app.json", '{"v": "a"}\n')
        commit(self.b, ".obsidian/app.json", '{"v": "b"}\n')
        git(self.b, "push", "-q", "origin", "main")
        r = sincronizar.puxar(self.a)
        self.assertTrue(r["ok"], r)
        self.assertEqual(ler(self.a, ".obsidian/app.json"), b'{"v": "a"}\n')
        self.assertEqual(git(self.a, "config", "merge.keep-local.driver"), "true")


class DisparoDoEnvio(Estacoes):
    """Tarefa 3: o fim de turno dispara o envio sem esperar por ele."""

    def falso(self, segundos):
        marca = os.path.join(self.tmp, "marca.txt")
        escrever(self.tmp, "falso.py", "import os, sys, time\ntime.sleep(%s)\n"
                 "with open(%r, 'w') as f:\n    f.write(' '.join(sys.argv[1:]))\n"
                 "os.replace(%r, %r)\n" % (segundos, marca + ".tmp", marca + ".tmp", marca))
        return os.path.join(self.tmp, "falso.py"), marca

    def test_disparo_nao_segura_quem_chamou(self):
        script, marca = self.falso(8)
        codigo = ("import sys; sys.path.insert(0, %r); import sc_common, stop; "
                  "sc_common.STATE_DIR = %r; stop.SCRIPT_ENVIO = %r; "
                  "print(stop.disparar_envio(%r, {'remoto_cofre': 'x'}))"
                  % (HOOKS, sc_common.STATE_DIR, script, self.a))
        inicio = time.time()
        # stdout em pipe, como o Claude Code chama o hook: herdar o pipe seguraria o pai
        r = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True,
                           timeout=30)
        self.assertLess(time.time() - inicio, 4)
        self.assertEqual(r.stdout.strip(), "True", r.stderr)
        for _ in range(150):
            if os.path.exists(marca):
                break
            time.sleep(0.1)
        with io.open(marca, encoding="utf-8") as f:
            self.assertEqual(f.read(), "--enviar")

    def test_desligado_nao_dispara(self):
        with mock.patch.object(stop.subprocess, "Popen") as popen:
            self.assertFalse(stop.disparar_envio(self.a, {}))
            self.assertFalse(stop.disparar_envio("", {"remoto_cofre": "x"}))
        popen.assert_not_called()

    @unittest.skipUnless(os.name == "nt", "o breakaway so existe no Windows")
    def test_breakaway_recusado_repete_sem_ele(self):
        with mock.patch.object(stop.subprocess, "Popen",
                               side_effect=[OSError("acesso negado"), mock.MagicMock()]) as popen:
            self.assertTrue(stop.disparar_envio(self.a, {"remoto_cofre": "x"}))
        primeira, segunda = (c.kwargs["creationflags"] for c in popen.call_args_list)
        self.assertTrue(primeira & 0x01000000)
        self.assertFalse(segunda & 0x01000000)
        self.assertTrue(segunda & 0x08000000)

    def test_avaliar_do_codex_dispara(self):
        cfg = {"vault": self.a, "remoto_cofre": self.bare, "registro_automatico": False}
        with mock.patch.object(codex_stop, "load_config", return_value=cfg), \
                mock.patch.object(codex_stop, "disparar_envio") as disparo, \
                mock.patch.object(codex_stop, "STATE_DIR", os.path.join(self.tmp, "cx")):
            codex_stop.avaliar("s1", self.a, False)
        disparo.assert_called_once_with(self.a, cfg)

    def test_stop_do_claude_dispara_depois_do_commit(self):
        cfg = {"vault": self.a, "remoto_cofre": self.bare}
        ordem = []
        entrada = json.dumps({"session_id": "s1", "stop_hook_active": True})
        with mock.patch.object(stop, "load_config", return_value=cfg), \
                mock.patch.object(stop, "read_stdin_json", return_value=json.loads(entrada)), \
                mock.patch.object(stop, "commit_cofre", lambda *a: ordem.append("commit")), \
                mock.patch.object(stop, "sincronizar_agents", lambda *a: None), \
                mock.patch.object(stop, "disparar_envio", lambda *a: ordem.append("envio")), \
                mock.patch.object(stop, "desligada", return_value=False):
            with self.assertRaises(SystemExit):
                stop.main()
        self.assertEqual(ordem, ["commit", "envio"])

    def test_nota_trazida_pelo_merge_nao_conta_como_registro(self):
        self.base_comum()
        antes = codex_stop.assinatura_cofre(self.a)
        commit(self.b, "02/da-b.md", "b\n")
        git(self.b, "push", "-q", "origin", "main")
        self.assertTrue(sincronizar.puxar(self.a)["ok"])
        depois = codex_stop.assinatura_cofre(self.a)
        self.assertNotEqual(antes, depois)
        self.assertEqual(codex_stop.descontar_sincronizacao(antes), depois)
        escrever(self.a, "02/registro.md", "nota da sessao\n")
        self.assertNotEqual(codex_stop.descontar_sincronizacao(antes),
                            codex_stop.assinatura_cofre(self.a))
        self.assertEqual(codex_stop.descontar_sincronizacao("outra"), "outra")


class RevisaoDaTarefa3(Estacoes):
    def cfg(self, d):
        return {"vault": d, "remoto_cofre": self.bare}

    def test_rede_fica_fora_da_trava(self):
        self.base_comum()
        commit(self.a, "02/nova.md", "nova\n")
        original = sincronizar._git
        livre = []

        def fetch_lento(vault, prazo, *args):
            if args and args[0] in ("fetch", "push"):
                rodou, _ = sc_common.com_trava_do_cofre(vault, lambda: None)
                livre.append(rodou)
            return original(vault, prazo, *args)
        with mock.patch.object(sincronizar, "_git", fetch_lento):
            self.assertTrue(sincronizar.enviar(self.a)["ok"])
        self.assertEqual(livre, [True, True])

    def test_terceiro_envio_nao_entra_na_fila(self):
        for nome in ("envio", "fila"):
            caminho = sc_common.arquivo_trava(self.a, nome)
            escrever(os.path.dirname(caminho), os.path.basename(caminho), "outro")
        inicio = time.time()
        r = sincronizar.executar("--enviar", self.cfg(self.a))
        self.assertEqual(r["motivo"], "na-fila")
        self.assertLess(time.time() - inicio, 2)

    def test_envio_na_fila_roda_quando_o_primeiro_sai(self):
        self.base_comum()
        c = commit(self.a, "02/nova.md", "nova\n")
        caminho = sc_common.arquivo_trava(self.a, "envio")
        escrever(os.path.dirname(caminho), os.path.basename(caminho), "outro")
        t = threading.Timer(1, os.remove, (caminho,))
        t.start()
        self.addCleanup(t.join)
        r = sincronizar.executar("--enviar", self.cfg(self.a))
        self.assertTrue(r["ok"], r)
        self.assertEqual(self.remoto(), c)
        self.assertFalse(os.path.exists(sc_common.arquivo_trava(self.a, "fila")))

    def test_merge_antes_do_desconto_nao_perde_a_cobranca(self):
        """O envio disparado traz nota da outra estacao antes de o fim de turno descontar."""
        self.base_comum()
        trabalho = os.path.join(self.tmp, "trabalho")
        subprocess.check_call(["git", "init", "-q", "-b", "main", trabalho])
        git(trabalho, "config", "user.name", "t")
        git(trabalho, "config", "user.email", "t@exemplo.invalid")
        commit(trabalho, "x.txt", "1\n")
        cfg = self.cfg(self.a)
        cfg["registro_automatico"] = True
        estado = os.path.join(self.tmp, "cx")
        with mock.patch.object(codex_stop, "load_config", return_value=cfg), \
                mock.patch.object(codex_stop, "STATE_DIR", estado), \
                mock.patch.object(codex_stop, "desligada", return_value=False), \
                mock.patch.object(codex_stop, "sincronizar_agents", lambda *a: None), \
                mock.patch.object(codex_stop, "disparar_envio",
                                  lambda v, c: sincronizar.puxar(v)):
            self.assertIsNone(codex_stop.avaliar("s1", trabalho, False))
            commit(self.b, "02/da-b.md", "b\n")
            git(self.b, "push", "-q", "origin", "main")
            escrever(trabalho, "x.txt", "trabalho novo\n")
            self.assertIsNotNone(codex_stop.avaliar("s1", trabalho, False))

    def test_cursor_e_copilot_passam_pelo_avaliar(self):
        import cursor_stop
        import copilot_stop
        for modulo in (cursor_stop, copilot_stop):
            with mock.patch.object(codex_stop, "avaliar", return_value=None) as avaliar, \
                    mock.patch.object(modulo, "read_stdin_json", return_value={}), \
                    mock.patch.object(modulo, "emit"):
                try:
                    modulo.main()
                except SystemExit:
                    pass
            self.assertTrue(avaliar.called, modulo.__name__)

    def test_disparo_registra_o_breakaway(self):
        with mock.patch.object(stop.subprocess, "Popen") as popen:
            self.assertTrue(stop.disparar_envio(self.a, {"remoto_cofre": "x"}))
        if os.name != "nt":
            # Sem Job do Windows: a sessao nova ja solta o envio do host.
            self.assertTrue(popen.call_args[1]["start_new_session"])
            return
        with io.open(os.path.join(sc_common.STATE_DIR, "envio-disparo.json"),
                     encoding="utf-8") as f:
            self.assertIn("breakaway", json.load(f))


INDICE = "00 - ÍNDICES/ÍNDICE - PADRÕES.md"
NOTA_GLOBAL = "---\nescopo: global\ncliente: [todos]\n---\n# nota\n"


class InicioDeSessao(Estacoes):
    """Tarefa 4: a sessao puxa antes de ler os indices e avisa o que ficou parado."""

    def setUp(self):
        super().setUp()
        escrever(self.a, INDICE, "# ÍNDICE - PADRÕES\n- [[Nota local]] — já estava aqui\n")
        escrever(self.a, "01 - PADRÕES/Nota local.md", NOTA_GLOBAL)
        self.base_comum()
        # Copia dos hooks: cada processo usa o config.json e o state da copia.
        self.hooks = os.path.join(self.tmp, "inst", "hooks", "segundo-cerebro")
        shutil.copytree(HOOKS, self.hooks, ignore=shutil.ignore_patterns("state", "__pycache__"))
        self.cfg = {"vault": self.a, "remoto_cofre": self.bare, "clientes": {},
                    "max_chars_indices": 15000}
        self.gravar_cfg()
        self.trabalho = os.path.join(self.tmp, "trabalho")
        os.makedirs(self.trabalho)

    def gravar_cfg(self):
        escrever(self.hooks, "config.json", json.dumps(self.cfg))

    def b_envia_nota(self, nome="Nota da outra"):
        escrever(self.b, "01 - PADRÕES/%s.md" % nome, NOTA_GLOBAL)
        with io.open(os.path.join(self.b, INDICE), "a", encoding="utf-8", newline="\n") as f:
            f.write("- [[%s]] — veio da outra estação\n" % nome)
        git(self.b, "add", "-A")
        git(self.b, "commit", "-q", "-m", "nota")
        git(self.b, "push", "-q", "origin", "main")

    def iniciar(self, script="session_start.py", args=(), entrada=None, env=None):
        dados = {"session_id": "s1", "cwd": self.trabalho}
        dados.update(entrada or {})
        ambiente = dict(os.environ)
        ambiente.update(env or {})
        p = subprocess.Popen([sys.executable, os.path.join(self.hooks, script)] + list(args),
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, env=ambiente)
        p.stdin.write(json.dumps(dados).encode("utf-8"))
        p.stdin.close()
        return p

    def saida(self, p):
        texto = p.stdout.read().decode("utf-8")
        p.wait(30)
        p.stdout.close()
        p.stderr.close()
        if not texto:
            return ""
        d = json.loads(texto)
        d = d.get("hookSpecificOutput", d)
        return d.get("additionalContext") or d.get("additional_context") or ""

    def test_sessao_ve_nota_da_outra_estacao(self):
        self.b_envia_nota()
        self.assertIn("[[Nota da outra]]", self.saida(self.iniciar()))

    def test_as_quatro_ferramentas_puxam(self):
        for i, (script, entrada) in enumerate((
                ("codex_session_start.py", {}), ("copilot_session_start.py", {}),
                ("cursor_session_start.py", {"workspace_roots": [self.trabalho]}))):
            nome = "Nota %d" % i
            self.b_envia_nota(nome)
            for f in os.listdir(os.path.join(self.hooks, "state")) if i else []:
                if f.startswith("puxado-"):
                    os.remove(os.path.join(self.hooks, "state", f))
            self.assertIn("[[%s]]" % nome,
                          self.saida(self.iniciar(script, entrada=dict(entrada, session_id=script))))

    def test_partes_puxam_uma_vez_e_todas_veem_a_nota(self):
        self.b_envia_nota()
        rastro = os.path.join(self.tmp, "rastro")
        os.makedirs(rastro)
        partes = [self.iniciar(args=("--parte", str(k)), env={"GIT_TRACE2_EVENT": rastro})
                  for k in (1, 2, 3, 4)]
        saidas = [self.saida(p) for p in partes]
        inteiro = self.saida(self.iniciar())
        self.assertEqual([x for x in saidas if x], session_start.dividir(inteiro))
        self.assertEqual("".join(saidas).count("[[Nota da outra]]"), 1)
        fetches = 0
        for nome in os.listdir(rastro):
            with io.open(os.path.join(rastro, nome), encoding="utf-8") as f:
                fetches += sum('"event":"cmd_name"' in l and '"name":"fetch"' in l for l in f)
        self.assertEqual(fetches, 1)

    def test_remoto_que_nao_responde_nao_segura_a_sessao(self):
        self.cfg["remoto_cofre"] = "ssh://exemplo.invalid/cofre.git"
        self.gravar_cfg()
        git(self.a, "remote", "set-url", "origin", self.cfg["remoto_cofre"])
        escrever(self.tmp, "dorme.py", "import time\ntime.sleep(60)\n")
        ssh = '"%s" "%s"' % (sys.executable.replace("\\", "/"),
                             os.path.join(self.tmp, "dorme.py").replace("\\", "/"))
        inicio = time.time()
        partes = [self.iniciar(args=("--parte", str(k)), env={"GIT_SSH_COMMAND": ssh})
                  for k in (1, 2, 3, 4)]
        texto = "".join(self.saida(p) for p in partes)
        self.assertLess(time.time() - inicio, 12)
        self.assertIn("[[Nota local]]", texto)

    def test_base_do_codex_vem_depois_do_pull(self):
        self.b_envia_nota()
        self.saida(self.iniciar("codex_session_start.py"))
        self.assertEqual(git(self.a, "rev-parse", "HEAD"), self.remoto())
        with io.open(os.path.join(self.hooks, "state", "codex-s1.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["cofre"], codex_stop.assinatura_cofre(self.a))

    def test_sem_config_sai_em_silencio(self):
        os.remove(os.path.join(self.hooks, "config.json"))
        self.assertEqual(self.saida(self.iniciar()), "")
        self.assertFalse(os.path.exists(os.path.join(self.hooks, "state", "erro.log")))

    def test_desligada_nao_puxa(self):
        with mock.patch.object(sincronizar, "_git") as g:
            sincronizar.puxar_uma_vez({"vault": self.a})
            with mock.patch.object(sincronizar, "desligada", return_value=True):
                sincronizar.puxar_uma_vez(self.cfg)
        g.assert_not_called()

    def test_puxar_de_novo_depois_da_validade(self):
        sincronizar.puxar_uma_vez(self.cfg)
        self.b_envia_nota()
        antes = git(self.a, "rev-parse", "HEAD")
        sincronizar.puxar_uma_vez(self.cfg)
        self.assertEqual(git(self.a, "rev-parse", "HEAD"), antes)
        velho = time.time() - sincronizar.VALIDADE_PUXADO - 5
        os.utime(sincronizar._arquivo_puxado(self.a), (velho, velho))
        sincronizar.puxar_uma_vez(self.cfg)
        self.assertNotEqual(git(self.a, "rev-parse", "HEAD"), antes)

    def test_trava_abandonada_do_puxar_nao_atrasa_por_dez_minutos(self):
        caminho = sc_common.arquivo_trava(self.a, "puxar")
        escrever(os.path.dirname(caminho), os.path.basename(caminho), "morto")
        velho = time.time() - 60
        os.utime(caminho, (velho, velho))
        self.b_envia_nota()
        inicio = time.time()
        sincronizar.puxar_uma_vez(self.cfg)
        self.assertLess(time.time() - inicio, 5)
        self.assertEqual(git(self.a, "rev-parse", "HEAD"), self.remoto())

    def test_puxar_nao_apaga_a_credencial_barrada(self):
        commit(self.a, "05/x.md", "token: " + "glpat-" + "a1B2c3D4e5F6g7H8i9J0k\n")
        self.assertEqual(sincronizar.enviar(self.a)["motivo"], "credencial")
        self.assertTrue(sincronizar.puxar(self.a)["ok"])
        self.assertTrue(sincronizar.ler_estado()["credencial"])

    def test_estado_guarda_desde_quando_ha_commit_parado(self):
        self.assertTrue(sincronizar.puxar(self.a)["ok"])
        self.assertIsNone(sincronizar.ler_estado()["parado_desde"])
        escrever(self.a, "02/velha.md", "v\n")
        git(self.a, "add", "-A")
        with mock.patch.dict(os.environ, {"GIT_COMMITTER_DATE": "2026-01-02T03:04:05",
                                          "GIT_AUTHOR_DATE": "2026-01-02T03:04:05"}):
            git(self.a, "commit", "-q", "-m", "velha")
        commit(self.a, "02/nova.md", "n\n")
        self.assertTrue(sincronizar.puxar(self.a)["ok"])
        self.assertEqual(sincronizar.ler_estado()["parado_desde"][:10], "2026-01-02")
        self.assertTrue(sincronizar.enviar(self.a)["ok"])
        self.assertIsNone(sincronizar.ler_estado()["parado_desde"])

    def test_gravacoes_do_estado_ao_mesmo_tempo_nao_se_perdem(self):
        def soma(i):
            def muda(e):
                e["liberados"].append("c%d" % i)
                time.sleep(0.02)
            sincronizar._mudar_estado(self.a, muda)
        ts = [threading.Thread(target=soma, args=(i,)) for i in range(8)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        self.assertEqual(len(sincronizar.ler_estado()["liberados"]), 8)

    def test_sessao_mostra_o_conflito(self):
        self.b_envia_nota()
        commit(self.a, "01/inicial.md", "lado a\n")
        git(self.b, "pull", "-q", "origin", "main")
        commit(self.b, "01/inicial.md", "lado b\n")
        git(self.b, "push", "-q", "origin", "main")
        texto = self.saida(self.iniciar())
        self.assertIn("SINCRONIZACAO DO COFRE", texto)
        self.assertIn("01/inicial.md", texto)

    def test_linha_editada_nas_duas_estacoes_vira_aviso_de_repetida(self):
        commit(self.a, ".gitattributes", "\n".join(instalar.GITATTRIBUTES) + "\n")
        git(self.a, "push", "-q", "origin", "main")
        git(self.b, "pull", "-q", "origin", "main")
        for d, resumo in ((self.a, "resumo de A"), (self.b, "resumo de B")):
            commit(d, INDICE, "# ÍNDICE - PADRÕES\n- [[Nota local]] — %s\n" % resumo)
        git(self.b, "push", "-q", "origin", "main")
        texto = self.saida(self.iniciar())
        self.assertIn("resumo de A", texto)
        self.assertIn("resumo de B", texto)
        self.assertIn("  - ÍNDICE - PADRÕES: [[Nota local]]", texto)
        self.assertNotIn("SINCRONIZACAO DO COFRE", texto)

    def test_cofre_sem_sincronizacao_nao_mostra_aviso_antigo(self):
        self.cfg.pop("remoto_cofre")
        self.gravar_cfg()
        escrever(self.hooks, "state/sincronizacao.json", json.dumps({"conflito": ["x.md"]}))
        self.assertNotIn("SINCRONIZACAO DO COFRE", self.saida(self.iniciar()))


class RevisaoDaTarefa4(Estacoes):
    def setUp(self):
        super().setUp()
        self.base_comum()
        self.cfg = {"vault": self.a, "remoto_cofre": self.bare}

    def conflito(self):
        commit(self.a, "01/inicial.md", "lado a\n")
        commit(self.b, "01/inicial.md", "lado b\n")
        git(self.b, "push", "-q", "origin", "main")
        self.assertEqual(sincronizar.puxar(self.a)["motivo"], "conflito")

    def aviso(self, dias=0):
        return sincronizar.aviso_sincronizacao(sincronizar.ler_estado(), self.a,
                                               agora=time.time() + dias * 86400)

    def comandos(self, texto):
        return re.findall(r"git [^`\n]+", texto)

    def test_todo_comando_git_do_aviso_diz_a_pasta_do_cofre(self):
        base = {"conflito": ["a.md"], "credencial": [{"commit": "abc", "arquivo": "x", "linha": 1,
                                                     "tipo": "JWT"}]}
        for motivo in ["conflito"] + list(sincronizar.PRECISA_DE_ALGUEM):
            texto = sincronizar.aviso_sincronizacao(dict(base, motivo=motivo), self.a)
            for c in self.comandos(texto):
                self.assertTrue(c.startswith("git -C '%s' " % self.a), (motivo, c))

    def test_comandos_do_aviso_resolvem_o_conflito(self):
        self.conflito()
        comandos = self.comandos(self.aviso())
        outro = tempfile.mkdtemp()  # o agente roda da pasta do projeto, nao do cofre
        self.addCleanup(shutil.rmtree, outro, True)
        codigos = []
        for c in comandos:
            if " add " in c:
                escrever(self.a, "01/inicial.md", "escolhido\n")
            c = c.replace("<arquivo>", "01/inicial.md")
            r = subprocess.run(shlex.split(c), cwd=outro, capture_output=True, encoding="utf-8")
            codigos.append(r.returncode)
            if "--diff-filter=U" in c:
                self.assertEqual(r.stdout.strip(), "01/inicial.md")
        self.assertEqual([c.split("' ")[1].replace("-c core.quotepath=false ", "").split()[0]
                          for c in comandos], ["merge", "diff", "add", "commit", "diff"])
        self.assertEqual(codigos, [1, 0, 0, 0, 0])
        self.assertTrue(sincronizar.enviar(self.a)["ok"])
        self.assertEqual(self.aviso(), "")

    def test_lista_de_conflitos_do_aviso_mostra_o_acento(self):
        for d, texto in ((self.b, "b\n"), (self.a, "a\n")):
            commit(d, "02/Decisão.md", texto)
        git(self.b, "push", "-q", "origin", "main")
        sincronizar.puxar(self.a)
        subprocess.run(["git", "-C", self.a, "merge", "origin/main"], capture_output=True)
        c = [c for c in self.comandos(self.aviso()) if "--diff-filter=U" in c][0]
        r = subprocess.run(shlex.split(c), capture_output=True, encoding="utf-8")
        self.assertEqual(r.stdout.strip(), "02/Decisão.md")

    def test_credencial_nao_deixa_marcador_velho_no_aviso(self):
        sincronizar._registrar(self.a, sincronizar._res(False, "marcador", marcador=["m.md"]), True)
        sincronizar._registrar(self.a, sincronizar._res(
            False, "credencial", credencial=[{"commit": "x"}]), True)
        self.assertEqual(sincronizar.ler_estado()["marcador"], [])

    def test_merge_comecado_pede_para_terminar(self):
        self.conflito()
        subprocess.run(["git", "-C", self.a, "merge", "origin/main"], capture_output=True)
        self.assertEqual(sincronizar.puxar(self.a)["motivo"], "merge-pendente")
        texto = self.aviso()
        self.assertIn("commit --no-edit", texto)
        self.assertIn("Nao use --abort", texto)
        self.assertNotIn("merge origin/main", texto)

    def test_rebase_parado_nao_recebe_commit_automatico(self):
        self.conflito()
        subprocess.run(["git", "-C", self.a, "rebase", "origin/main"], capture_output=True)
        antes = self.foto(self.a)
        self.assertFalse(stop._commit(self.a, "s"))
        self.assertEqual(self.foto(self.a), antes)
        self.assertEqual(sincronizar.puxar(self.a)["motivo"], "rebase-pendente")
        self.assertIn("Nao use --abort", self.aviso())
        escrever(self.a, "01/inicial.md", "escolhido\n")
        for c in self.comandos(self.aviso()):
            subprocess.run(shlex.split(c.replace("<arquivo>", "01/inicial.md")), check=True,
                           capture_output=True, timeout=30, stdin=subprocess.DEVNULL)
        self.assertEqual(sincronizar.puxar(self.a)["motivo"], "em-dia")
        self.assertEqual(ler(self.a, "01/inicial.md"), b"escolhido\n")

    def test_rebase_parado_nao_manda_voltar_para_a_main(self):
        self.conflito()
        subprocess.run(["git", "-C", self.a, "rebase", "origin/main"], capture_output=True)
        sincronizar.puxar(self.a)
        self.assertNotIn("switch main", self.aviso())

    def test_nota_que_nao_consegue_ser_commitada_avisa_depois_de_um_dia(self):
        escrever(self.a, "02/presa.md", "x\n")
        escrever(self.a, ".git/index.lock", "")
        sincronizar.executar("--enviar", self.cfg)
        self.assertEqual(self.aviso(), "")
        sincronizar.executar("--enviar", self.cfg)
        self.assertIn("index.lock", self.aviso(dias=2))
        os.remove(os.path.join(self.a, ".git", "index.lock"))
        self.assertTrue(sincronizar.executar("--enviar", self.cfg)["ok"])
        self.assertEqual(self.aviso(dias=2), "")

    TOKEN = "ghp_" + "a1B2" * 10

    def test_configuracao_do_git_nao_cega_a_varredura(self):
        escrever(self.a, ".git/converte.sh", "#!/bin/sh\necho nada\n")
        for chave, valor in (("diff.noprefix", "true"), ("diff.mnemonicPrefix", "true"),
                             ("diff.x.textconv", "sh .git/converte.sh")):
            git(self.a, "config", chave, valor)
        escrever(self.a, ".git/info/attributes", "*.md diff=x\n")
        commit(self.a, "02/com token.md", self.TOKEN + "\n")
        r = sincronizar.enviar(self.a)
        self.assertEqual((r["motivo"], r["credencial"][0]["arquivo"]), ("credencial", "02/com token.md"))
        sincronizar.liberar(self.a, "HEAD")
        commit(self.a, "02/quebrada.md", "<<<<<<< HEAD\na\n=======\nb\n>>>>>>> origin/main\n")
        self.assertEqual(sincronizar.enviar(self.a)["marcador"], ["02/quebrada.md"])

    def test_separador_estranho_no_meio_da_linha_nao_esconde_a_credencial(self):
        for i, c in enumerate("\u2028\x0c\x85\x0b\r"):
            with self.subTest(repr(c)):
                sha = commit(self.a, "02/n%d.md" % i, "antes" + c + " " + self.TOKEN + "\n")
                achados = [a["commit"] for a in sincronizar.credenciais_pendentes(self.a)]
                self.assertIn(sha, achados)

    def commit_bytes(self, rel, dados):
        escrever(self.a, rel, "")
        with io.open(os.path.join(self.a, rel), "wb") as f:
            f.write(dados)
        git(self.a, "add", "-A")
        git(self.a, "commit", "-q", "-m", "bytes")

    def test_arquivo_que_o_git_trata_como_binario_tambem_e_varrido(self):
        texto = "nota\nconfig: %s\n" % self.TOKEN
        casos = {"utf16.md": texto.encode("utf-16"), "utf16be.md": texto.encode("utf-16-be"),
                 "misto.md": b"em utf-8\n" + texto.encode("utf-16-le"),
                 "utf32.md": texto.encode("utf-32"),
                 "campo.bin": b"nome\x00\x00" + self.TOKEN.encode("utf-16-le"),
                 "dados.bin": b"\x00\x01nome\x00" + self.TOKEN.encode() + b"\x00fim"}
        escrever(self.a, ".git/info/attributes", "marcado.md -diff\n")
        casos["marcado.md"] = texto.encode("utf-8")
        for nome, dados in casos.items():
            with self.subTest(nome):
                self.commit_bytes(nome, dados)
                r = sincronizar.enviar(self.a)
                self.assertEqual(r["motivo"], "credencial")
                self.assertEqual([(a["arquivo"], a["tipo"]) for a in r["credencial"]],
                                 [(nome, "token do GitHub")])
                sincronizar.liberar(self.a, "HEAD")

    def test_anexo_binario_comum_sobe(self):
        self.commit_bytes("anexo.png", b"\x89PNG\r\n\x1a\n\x00" + bytes(range(256)) * 400)
        self.assertEqual(sincronizar.enviar(self.a)["motivo"], "enviado")

    def test_marcador_de_conflito_em_utf16_nao_sobe(self):
        texto = "<<<<<<< HEAD\na\n=======\nb\n>>>>>>> origin/main\n"
        for cod in ("utf-16", "utf-16-le", "utf-8-sig"):
            with self.subTest(cod):
                self.commit_bytes("02/quebrada.md", texto.encode(cod))
                self.assertEqual(sincronizar.enviar(self.a)["marcador"], ["02/quebrada.md"])

    def test_varredura_sem_memoria_fica_registrada(self):
        commit(self.a, "02/nova.md", "nova\n")
        with mock.patch.object(sincronizar, "_ler_adicionadas", side_effect=MemoryError):
            self.assertEqual(sincronizar.enviar(self.a)["motivo"], "erro-varredura")
        self.assertEqual(sincronizar.ler_estado()["ultimo_erro"]["motivo"], "erro-varredura")

    def test_commit_feito_durante_a_varredura_nao_sobe_sem_exame(self):
        for alvo in ("credenciais_pendentes", "arquivos_com_marcador"):
            with self.subTest(alvo):
                varrido = commit(self.a, "02/%s.md" % alvo, "limpa\n")
                real = getattr(sincronizar, alvo)

                def varre_e_alguem_commita(*args):
                    r = real(*args)
                    commit(self.a, "02/vazou.md", "%s %s\n" % (alvo, self.TOKEN))
                    return r
                with mock.patch.object(sincronizar, alvo, varre_e_alguem_commita):
                    self.assertEqual(sincronizar.enviar(self.a)["motivo"], "enviado")
                self.assertEqual(self.remoto(), varrido)
                r = sincronizar.enviar(self.a)
                self.assertEqual((r["motivo"], self.remoto()), ("credencial", varrido))
                git(self.a, "reset", "-q", "--hard", varrido)

    def test_diff_que_nao_da_para_ler_impede_o_envio(self):
        with self.assertRaises(sincronizar.VarreduraFalhou):
            list(sincronizar._ler_adicionadas("diff --git x x\n+++ x\n@@ -0,0 +1 @@\n+a\n"))

    def test_autostash_da_maquina_nao_poe_marcador_no_disco(self):
        git(self.a, "config", "merge.autoStash", "true")
        commit(self.b, "01/inicial.md", "de b\n")
        git(self.b, "push", "-q", "origin", "main")
        escrever(self.a, "01/inicial.md", "editada sem commit\n")
        self.assertFalse(sincronizar.puxar(self.a)["ok"])
        self.assertEqual(ler(self.a, "01/inicial.md"), b"editada sem commit\n")

    def test_nota_nova_e_commitada_mesmo_com_o_status_escondendo(self):
        git(self.a, "config", "status.showUntrackedFiles", "no")
        escrever(self.a, "02/nova.md", "x\n")
        self.assertTrue(sincronizar.executar("--enviar", self.cfg)["ok"])
        self.assertEqual(git(self.bare, "show", "main:02/nova.md"), "x")

    def test_merge_ff_da_maquina_nao_impede_nem_cria_merge_a_toa(self):
        for i, valor in enumerate(("only", "false")):
            git(self.a, "config", "merge.ff", valor)
            commit(self.b, "02/b%d.md" % i, "b\n")
            git(self.b, "push", "-q", "origin", "main")
            if valor == "only":
                commit(self.a, "02/a.md", "a\n")
            self.assertTrue(sincronizar.enviar(self.a)["ok"], valor)
            if valor == "false":
                self.assertEqual(git(self.a, "rev-parse", "HEAD"), git(self.b, "rev-parse", "HEAD"))
            git(self.b, "pull", "-q", "--ff-only", "origin", "main")

    def test_envio_que_estourou_o_prazo_tenta_de_novo_com_prazo_longo(self):
        commit(self.a, "02/anexo.md", "x\n")
        real, prazos = sincronizar._git, []

        def lento(vault, prazo, *args):
            if args[0] == "push":
                prazos.append(prazo)
                if prazo < sincronizar.PRAZO_PRIMEIRO_ENVIO:
                    return None
            return real(vault, prazo, *args)
        with mock.patch.object(sincronizar, "_git", lento):
            self.assertEqual(sincronizar.enviar(self.a)["motivo"], "sem-resposta")
            self.assertTrue(sincronizar.enviar(self.a)["ok"])

    def test_envio_longo_nao_perde_a_trava(self):
        velho = time.time() - 2 * sc_common.TRAVA_VELHA

        def demora():
            os.utime(sc_common.arquivo_trava(self.a, "envio"), (velho, velho))
            time.sleep(0.5)
            return sc_common.tomar_trava(self.a, "envio")
        with mock.patch.object(sincronizar, "RENOVAR_A_CADA", 0.1):
            self.assertIsNone(sincronizar._um_envio_por_vez(self.a, demora))
        self.assertFalse(os.path.exists(sc_common.arquivo_trava(self.a, "envio")))

    def test_so_o_primeiro_envio_tem_prazo_longo(self):
        real, prazos = sincronizar._git, []

        def anota(vault, prazo, *args):
            if args[0] == "push":
                prazos.append(prazo)
            return real(vault, prazo, *args)
        git(self.bare, "update-ref", "-d", "refs/heads/main")
        git(self.a, "update-ref", "-d", "refs/remotes/origin/main")
        with mock.patch.object(sincronizar, "_git", anota):
            self.assertTrue(sincronizar.enviar(self.a)["ok"])
            commit(self.a, "02/nova.md", "x\n")
            self.assertTrue(sincronizar.enviar(self.a)["ok"])
        self.assertEqual(prazos, [sincronizar.PRAZO_PRIMEIRO_ENVIO, sincronizar.PRAZO_ENVIAR])

    def test_envio_a_mao_diz_o_que_aconteceu(self):
        with mock.patch.object(sincronizar, "load_config", return_value=self.cfg), \
                mock.patch("sys.stdout", io.StringIO()) as saida:
            sincronizar.main(["--enviar"])
        self.assertEqual(saida.getvalue(), "em-dia\n")

    def test_marcador_de_conflito_nao_sobe(self):
        antes = self.remoto()
        texto = "<<<<<<< HEAD\na\n=======\nb\n>>>>>>> origin/main\n"
        commit(self.a, "02/quebrada.md", texto)
        self.assertEqual(sincronizar.enviar(self.a)["motivo"], "marcador")
        self.assertEqual(self.remoto(), antes)
        self.assertTrue(sincronizar.puxar(self.a)["ok"])
        self.assertIn("02/quebrada.md", self.aviso())
        commit(self.a, "02/quebrada.md", "a e b\n")
        self.assertTrue(sincronizar.enviar(self.a)["ok"])
        self.assertEqual(self.aviso(), "")

    def test_merge_parado_avisa_mesmo_sem_rede(self):
        self.conflito()
        subprocess.run(["git", "-C", self.a, "merge", "origin/main"], capture_output=True)
        git(self.a, "remote", "set-url", "origin", os.path.join(self.tmp, "nao-existe"))
        self.assertEqual(sincronizar.puxar(self.a)["motivo"], "merge-pendente")

    def test_commit_feito_a_mao_encerra_o_aviso_de_nota_parada(self):
        escrever(self.a, "02/presa.md", "x\n")
        escrever(self.a, ".git/index.lock", "")
        sincronizar.executar("--enviar", self.cfg)
        self.assertTrue(sincronizar.ler_estado()["sujo_desde"])
        os.remove(os.path.join(self.a, ".git", "index.lock"))
        sincronizar.puxar(self.a)
        self.assertTrue(sincronizar.ler_estado()["sujo_desde"])
        git(self.a, "add", "-A")
        git(self.a, "commit", "-q", "-m", "a mao")
        sincronizar.puxar(self.a)
        self.assertIsNone(sincronizar.ler_estado()["sujo_desde"])

    def test_commit_automatico_desligado_encerra_o_aviso_de_nota_parada(self):
        escrever(self.a, "02/presa.md", "x\n")
        sincronizar._registrar(self.a, sincronizar._res(True, "em-dia"), True, sujo=True)
        sincronizar.executar("--enviar", dict(self.cfg, commit_automatico=False))
        self.assertIsNone(sincronizar.ler_estado()["sujo_desde"])

    def test_push_recusado_depois_da_varredura_limpa_a_credencial(self):
        r = sincronizar._res(False, "credencial", credencial=[{"commit": "x"}])
        sincronizar._registrar(self.a, r, True)
        sincronizar._registrar(self.a, sincronizar._res(False, "erro-push"), True)
        self.assertEqual(sincronizar.ler_estado()["credencial"], [])

    def test_remoto_vazio_conta_o_atraso_desde_a_falha_e_nao_desde_o_historico(self):
        git(self.bare, "update-ref", "-d", "refs/heads/main")
        git(self.a, "update-ref", "-d", "refs/remotes/origin/main")
        with mock.patch.dict(os.environ, {"GIT_COMMITTER_DATE": "2026-01-02T03:04:05"}):
            commit(self.a, "02/antiga.md", "x\n")
        self.assertTrue(sincronizar.puxar(self.a)["ok"])
        self.assertEqual(self.aviso(), "")
        sincronizar._registrar(self.a, sincronizar._res(False, "erro-push", detalhe="403"), True)
        sincronizar.puxar(self.a)
        self.assertEqual(self.aviso(), "")
        self.assertIn("403", self.aviso(dias=2))

    def test_nome_com_aspa_tipografica(self):
        self.assertEqual(sincronizar._aspas("d’água.md"), '"d’água.md"')
        self.assertEqual(sincronizar._aspas("a $b.md"), "'a $b.md'")

    def test_puxa_uma_vez_por_processo_mesmo_sem_marcador(self):
        with mock.patch.object(session_start, "load_config", return_value=self.cfg), \
                mock.patch.object(session_start, "_JA_PUXOU", False), \
                mock.patch.object(sincronizar, "puxar_uma_vez") as puxar:
            session_start.puxar_cofre()
            session_start.puxar_cofre()
        self.assertEqual(puxar.call_count, 1)

    def test_envio_que_da_certo_limpa_a_falha_antiga(self):
        sincronizar._registrar(self.a, sincronizar._res(False, "erro-push", detalhe="velha"), True)
        self.assertTrue(sincronizar.enviar(self.a)["ok"])
        self.assertIsNone(sincronizar.ler_estado()["ultimo_erro"])

    def test_credencial_depois_do_conflito_resolvido_limpa_o_conflito(self):
        self.conflito()
        r = sincronizar._res(False, "credencial", credencial=[{"commit": "x"}])
        sincronizar._registrar(self.a, r, True)
        self.assertEqual(sincronizar.ler_estado()["conflito"], [])

    def test_estado_aberto_por_um_leitor_nao_perde_a_gravacao(self):
        real = os.replace
        falhas = [PermissionError(5, "em uso"), PermissionError(5, "em uso")]

        def replace(a, b):
            if falhas:
                raise falhas.pop()
            real(a, b)
        with mock.patch.object(sincronizar.os, "replace", replace):
            sincronizar._mudar_estado(self.a, lambda e: e.update(motivo="gravado"))
        self.assertEqual(sincronizar.ler_estado()["motivo"], "gravado")

    def test_atraso_de_fim_de_semana_sem_falha_nao_avisa(self):
        commit(self.a, "02/sexta.md", "s\n")
        self.assertTrue(sincronizar.puxar(self.a)["ok"])
        self.assertEqual(self.aviso(dias=2.5), "")
        self.assertIn("ENVIO ATRASADO", self.aviso(dias=4))
        sincronizar._registrar(self.a, sincronizar._res(False, "erro-push", detalhe="403"), True)
        sincronizar.puxar(self.a)
        self.assertIn("403", self.aviso(dias=2.5))


class AvisoDeSincronizacao(unittest.TestCase):
    AGORA = time.mktime((2026, 12, 21, 12, 0, 0, 0, 0, -1))

    def aviso(self, **estado):
        base = {"ultimo_ok": "2026-12-21 11:00:00", "motivo": "em-dia", "conflito": [],
                "credencial": [], "parado_desde": None, "ultimo_erro": None}
        base.update(estado)
        return sincronizar.aviso_sincronizacao(base, "D:/cofre", agora=self.AGORA)

    def test_em_dia_nao_avisa(self):
        self.assertEqual(self.aviso(), "")
        self.assertEqual(self.aviso(parado_desde="2026-12-21 09:00:00"), "")

    def test_estado_vazio_nao_avisa(self):
        self.assertEqual(self.aviso(ultimo_ok=None, motivo=None), "")

    def test_conflito(self):
        t = self.aviso(motivo="conflito", conflito=["01/a b.md"])
        self.assertIn("diff main origin/main -- '01/a b.md'", t)
        self.assertIn("usuario", t)

    def test_credencial(self):
        t = self.aviso(credencial=[{"commit": "abc123", "arquivo": "x.md", "linha": 3,
                                    "tipo": "JWT"}])
        self.assertIn("--liberar abc123", t)
        self.assertIn("x.md:3", t)

    def test_fora_da_main(self):
        self.assertIn("main", self.aviso(motivo="fora-da-main"))

    def test_um_dia_sem_conseguir(self):
        erro = {"quando": "2026-12-21 11:59:00", "motivo": "erro-fetch", "detalhe": "sem rota"}
        self.assertEqual(self.aviso(motivo="erro-fetch", ultimo_erro=erro), "")
        t = self.aviso(motivo="erro-fetch", ultimo_ok="2026-12-19 10:00:00", ultimo_erro=erro)
        self.assertIn("2026-12-19", t)
        self.assertIn("sem rota", t)

    def test_nunca_sincronizou(self):
        erro = {"quando": "2026-12-21 11:59:00", "motivo": "erro-fetch", "detalhe": ""}
        self.assertTrue(self.aviso(motivo="erro-fetch", ultimo_ok=None, ultimo_erro=erro))

    def test_puxa_bem_mas_nao_envia_ha_dias(self):
        t = self.aviso(parado_desde="2026-12-18 10:00:00", a_frente=4)
        self.assertIn("2026-12-18", t)

    def test_conflito_com_muitos_arquivos_nao_enche_o_contexto(self):
        t = self.aviso(motivo="conflito", conflito=["n%d.md" % i for i in range(200)])
        self.assertLess(len(t), 2500)
        self.assertIn("195", t)


class RemotoDoCofre(Estacoes):
    """Tarefa 6: --remoto-cofre e --espelho-cofre no instalador."""

    def setUp(self):
        super().setUp()
        self.casa = os.path.join(self.tmp, "casa")
        for nome, valor in (("HOOKDIR", os.path.join(self.casa, "hooks")),
                            ("CONFIG", os.path.join(self.casa, "hooks", "config.json")),
                            ("MAQUINA", os.path.join(self.casa, "maquina.json")),
                            ("BACKUP", os.path.join(self.casa, "backup"))):
            p = mock.patch.object(instalar, nome, valor)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(instalar, "PENDENCIAS", [])
        p.start()
        self.addCleanup(p.stop)
        p = mock.patch.dict(os.environ, {
            "GIT_AUTHOR_NAME": "Teste", "GIT_AUTHOR_EMAIL": "teste@exemplo.invalid",
            "GIT_COMMITTER_NAME": "Teste", "GIT_COMMITTER_EMAIL": "teste@exemplo.invalid"})
        p.start()
        self.addCleanup(p.stop)
        p = mock.patch.object(cofre_remoto, "_identidade", return_value=True)
        self.identidade = p.start()
        self.addCleanup(p.stop)
        self.novo = os.path.join(self.tmp, "novo")

    def aplicar(self, cofre, *args):
        """O trecho do --aplicar que cuida do cofre, na mesma ordem dele."""
        m = {"sc": True, "cofre": cofre, "clientes": {}, "cfg": None}
        if os.path.isfile(instalar.CONFIG):
            m["cfg"] = instalar.ler_json(instalar.CONFIG)
        with mock.patch("sys.stdout", io.StringIO()) as saida:
            instalar.aplicar_cofre(m, set(args))
        self.impresso = saida.getvalue()
        return instalar.ler_json(instalar.CONFIG)

    def pendencias(self):
        return "\n".join(str(p) for p in instalar.PENDENCIAS)

    def publicar_cofre_de_a(self):
        with mock.patch("sys.stdout", io.StringIO()):
            instalar.esqueleto_cofre(self.a, True)
        escrever(self.a, "01 - PADRÕES/Nota de A.md", NOTA_GLOBAL)
        commit(self.a, "00 - ÍNDICES/ÍNDICE - PADRÕES.md", "- [[Nota de A]] — a\n")
        git(self.a, "push", "-q", "origin", "main")

    def test_remoto_vazio_liga_e_o_primeiro_envio_leva_so_a_main(self):
        commit(self.a, "01 - PADRÕES/x.md", "x\n")
        git(self.a, "branch", "historico")
        git(self.a, "remote", "remove", "origin")
        cfg = self.aplicar(self.a, "--remoto-cofre=" + self.bare)
        self.assertEqual(self.pendencias(), "")
        self.assertEqual(cfg["remoto_cofre"], self.bare)
        self.assertEqual(git(self.a, "remote", "get-url", "origin"), self.bare)
        self.assertTrue(sincronizar.executar("--enviar", cfg)["ok"])
        self.assertEqual(git(self.bare, "for-each-ref", "--format=%(refname)"), "refs/heads/main")

    def test_segunda_estacao_sem_nada_recebe_o_cofre(self):
        self.publicar_cofre_de_a()
        cfg = self.aplicar(self.novo, "--remoto-cofre=" + self.bare)
        self.assertEqual(self.pendencias(), "")
        self.assertTrue(os.path.isfile(os.path.join(self.novo, "01 - PADRÕES", "Nota de A.md")))
        self.assertEqual(git(self.novo, "rev-parse", "HEAD"), self.remoto())
        self.assertEqual(git(self.novo, "config", "merge.keep-local.driver"), "true")
        self.assertEqual(git(self.novo, "status", "--porcelain"), "")
        self.assertTrue(sincronizar.executar("--enviar", cfg)["ok"])
        self.assertEqual(git(self.novo, "rev-list", "--max-parents=0", "--count", "HEAD"), "1")

    def test_segunda_estacao_com_esqueleto_ja_commitado(self):
        self.publicar_cofre_de_a()
        self.aplicar(self.novo)
        escrever(self.novo, "_SISTEMA/PROTOCOLO.md", "local\n")
        self.assertTrue(stop._commit(self.novo, "s"))
        cfg = self.aplicar(self.novo, "--remoto-cofre=" + self.bare)
        self.assertEqual(self.pendencias(), "")
        self.assertEqual(git(self.novo, "rev-parse", "HEAD"), self.remoto())
        self.assertIn("Nota de A", ler(self.novo, "00 - ÍNDICES/ÍNDICE - PADRÕES.md").decode("utf-8"))
        self.assertEqual(ler(self.novo, "_SISTEMA/PROTOCOLO.md"), b"local\n")
        self.assertTrue(os.path.isdir(os.path.join(instalar.BACKUP, "cofre")))
        stop._commit(self.novo, "s")
        self.assertTrue(sincronizar.executar("--enviar", cfg)["ok"])

    def esqueleto_commitado(self):
        self.publicar_cofre_de_a()
        self.aplicar(self.novo)
        self.assertTrue(stop._commit(self.novo, "s"))
        return git(self.novo, "rev-parse", "HEAD")

    def test_recebimento_pela_metade_nao_liga_e_a_nova_tentativa_completa(self):
        cabeca = self.esqueleto_commitado()
        real = instalar._git_cofre

        def pela_metade(cofre, *args):
            if args[0] != "checkout":
                return real(cofre, *args)
            # O git para no arquivo preso, mas ja moveu a main e gravou parte dos arquivos.
            real(cofre, "checkout", "refs/remotes/origin/main", "--", "01 - PADRÕES/Nota de A.md")
            real(cofre, "update-ref", "refs/heads/main", "refs/remotes/origin/main")
            return 1, "", "unable to unlink"
        with mock.patch.object(instalar, "_git_cofre", pela_metade):
            cfg = self.aplicar(self.novo, "--remoto-cofre=" + self.bare)
        self.assertNotIn("remoto_cofre", cfg)
        self.assertEqual(git(self.novo, "rev-parse", "HEAD"), cabeca)
        stop._commit(self.novo, "o fim de turno commita o que ficou")
        del instalar.PENDENCIAS[:]
        cfg = self.aplicar(self.novo, "--remoto-cofre=" + self.bare)
        self.assertEqual(self.pendencias(), "")
        self.assertEqual(git(self.novo, "rev-parse", "HEAD"), self.remoto())
        self.assertIn("Nota de A", ler(self.novo, "00 - ÍNDICES/ÍNDICE - PADRÕES.md").decode("utf-8"))

    @unittest.skipUnless(os.name == "nt", "so o Windows prende arquivo aberto")
    def test_indice_aberto_em_outro_programa_nao_vira_perda(self):
        cabeca = self.esqueleto_commitado()
        with open(os.path.join(self.novo, "00 - ÍNDICES", "ÍNDICE - PADRÕES.md")):
            cfg = self.aplicar(self.novo, "--remoto-cofre=" + self.bare)
            self.assertNotIn("remoto_cofre", cfg)
            self.assertEqual(git(self.novo, "rev-parse", "HEAD"), cabeca)
        cfg = self.aplicar(self.novo, "--remoto-cofre=" + self.bare)
        self.assertEqual(cfg["remoto_cofre"], self.bare)
        self.assertEqual(git(self.novo, "status", "--porcelain"), "")

    def test_sistema_versionado_so_aqui_continua_no_disco_e_na_copia(self):
        self.esqueleto_commitado()
        escrever(self.novo, "_SISTEMA/minha regra.md", "minha\n")
        git(self.novo, "add", "-f", "_SISTEMA/minha regra.md")
        git(self.novo, "commit", "-q", "-m", "s")
        cfg = self.aplicar(self.novo, "--remoto-cofre=" + self.bare)
        self.assertEqual(cfg["remoto_cofre"], self.bare)
        self.assertEqual(ler(self.novo, "_SISTEMA/minha regra.md"), b"minha\n")
        self.assertEqual(ler(instalar.BACKUP, "cofre/_SISTEMA/minha regra.md"), b"minha\n")

    def test_recusa_diz_o_arquivo_e_a_saida_sugerida_funciona(self):
        self.publicar_cofre_de_a()
        self.aplicar(self.novo)
        escrever(self.novo, "01 - PADRÕES/.DS_Store", "x")
        escrever(self.novo, "00 - ÍNDICES/ÍNDICE - PADRÕES.md", "- [[Minha]] — m\n")
        self.assertNotIn("remoto_cofre", self.aplicar(self.novo, "--remoto-cofre=" + self.bare))
        self.assertIn("ÍNDICE - PADRÕES.md", self.pendencias())
        os.remove(os.path.join(self.novo, "00 - ÍNDICES", "ÍNDICE - PADRÕES.md"))
        self.assertIn("remoto_cofre", self.aplicar(self.novo, "--remoto-cofre=" + self.bare))

    def test_nota_commitada_enquanto_espera_a_trava_impede_a_troca(self):
        self.esqueleto_commitado()
        real = instalar.sob_trava

        def demora(cofre, func):
            commit(self.novo, "01 - PADRÕES/Chegou agora.md", "minha\n")
            return real(cofre, func)
        with mock.patch.object(instalar, "sob_trava", demora):
            cfg = self.aplicar(self.novo, "--remoto-cofre=" + self.bare)
        self.assertNotIn("remoto_cofre", cfg)
        self.assertIn("Chegou agora.md", self.pendencias())
        self.assertEqual(ler(self.novo, "01 - PADRÕES/Chegou agora.md"), b"minha\n")

    def test_arquivo_que_nao_abre_impede_a_troca_sem_derrubar(self):
        self.esqueleto_commitado()
        with mock.patch.object(cofre_remoto, "open", create=True, side_effect=PermissionError):
            cfg = self.aplicar(self.novo, "--remoto-cofre=" + self.bare)
        self.assertNotIn("remoto_cofre", cfg)
        self.assertIn("Impede a troca", self.pendencias())

    def test_copia_que_falha_nao_troca_nada(self):
        cabeca = self.esqueleto_commitado()
        with mock.patch.object(cofre_remoto.shutil, "copytree", side_effect=shutil.Error([("a", "b", "preso")])):
            cfg = self.aplicar(self.novo, "--remoto-cofre=" + self.bare)
        self.assertNotIn("remoto_cofre", cfg)
        self.assertIn("preso", self.pendencias())
        self.assertEqual(git(self.novo, "rev-parse", "HEAD"), cabeca)

    def test_so_e_privado_o_que_foi_conferido(self):
        def resposta(codigo):
            return urllib.error.HTTPError("u", codigo, "x", {}, io.BytesIO())
        with mock.patch.object(cofre_remoto.urllib.request, "urlopen") as abrir:
            for codigo, esperado in ((401, False), (403, False), (404, False), (407, None),
                                     (429, None), (503, None)):
                abrir.side_effect = lambda *a, c=codigo, **k: (_ for _ in ()).throw(resposta(c))
                self.assertIs(cofre_remoto._leitura_anonima("https://exemplo.invalid/c.git"),
                              esperado, codigo)
            abrir.side_effect = lambda *a, **k: (_ for _ in ()).throw(resposta(404))
            for url in ("ssh://git@ssh.github.com:443/eu/c.git", "github.com:eu/c.git",
                        "git@github.com:eu/c.git", self.bare):
                self.assertIs(cofre_remoto._leitura_anonima(url), False, url)
            self.assertEqual(abrir.call_args[0][0].split("/info")[0], "https://github.com/eu/c.git")
            cofre_remoto._leitura_anonima("git@github.com:12345/notas.git")
            self.assertEqual(abrir.call_args[0][0].split("/info")[0],
                             "https://github.com/12345/notas.git")
            for url in ("git@git.exemplo.invalid:eu/c.git", "meu-alias:eu/c.git"):
                self.assertIsNone(cofre_remoto._leitura_anonima(url), url)

    def test_os_dois_lados_com_notas_recusa_sem_tocar_em_nada(self):
        self.publicar_cofre_de_a()
        for rel in ("01 - PADRÕES/Minha.md", "Solta na raiz.md"):
            d = os.path.join(self.tmp, "c" + str(len(rel)))
            subprocess.check_call(["git", "init", "-q", "-b", "main", d])
            commit(d, rel, "minha\n")
            cabeca = git(d, "rev-parse", "HEAD")
            cfg = self.aplicar(d, "--remoto-cofre=" + self.bare)
            self.assertNotIn("remoto_cofre", cfg)
            self.assertIn("nao tem commit em comum", self.pendencias())
            git(d, "merge-base", "--is-ancestor", cabeca, "HEAD")
            self.assertEqual(ler(d, rel), b"minha\n")
            self.assertEqual(git(d, "remote"), "")

    def test_nota_sem_commit_tambem_recusa(self):
        self.publicar_cofre_de_a()
        escrever(self.novo, "01 - PADRÕES/Minha.md", "minha\n")
        cfg = self.aplicar(self.novo, "--remoto-cofre=" + self.bare)
        self.assertNotIn("remoto_cofre", cfg)
        self.assertEqual(ler(self.novo, "01 - PADRÕES/Minha.md"), b"minha\n")

    def test_mesmo_historico_liga(self):
        self.base_comum()
        cfg = self.aplicar(self.b, "--remoto-cofre=" + self.bare)
        self.assertEqual(self.pendencias(), "")
        self.assertEqual(cfg["remoto_cofre"], self.bare)

    def test_url_com_credencial_e_recusada_antes_de_tudo(self):
        for url in ("https://eu:segredo@exemplo.invalid/c.git", "https://ghx@exemplo.invalid/c.git",
                    "ssh://eu:segredo@exemplo.invalid/c.git", "--upload-pack=x", "ext::sh -c x"):
            self.assertTrue(cofre_remoto.erro_nas_opcoes({"--remoto-cofre=" + url}), url)
            self.assertNotIn("segredo", cofre_remoto.erro_nas_opcoes({"--remoto-cofre=" + url}))
        for url in ("https://github.com/eu/c.git", "git@github.com:eu/c.git",
                    "ssh://git@exemplo.invalid/c.git", "", self.bare):
            self.assertIsNone(cofre_remoto.erro_nas_opcoes({"--remoto-cofre=" + url}), url)

    def test_remoto_inacessivel_nao_liga(self):
        commit(self.a, "01 - PADRÕES/x.md", "x\n")
        git(self.a, "remote", "remove", "origin")
        cfg = self.aplicar(self.a, "--remoto-cofre=" + os.path.join(self.tmp, "nao-existe.git"))
        self.assertNotIn("remoto_cofre", cfg)
        self.assertIn("nao respondeu", self.pendencias())

    def test_repositorio_publico_e_recusado(self):
        self.base_comum()
        git(self.a, "remote", "remove", "origin")
        git(self.bare, "update-server-info")
        servidor = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(
            ServidorMudo, directory=self.tmp))
        threading.Thread(target=servidor.serve_forever, daemon=True).start()
        self.addCleanup(servidor.server_close)
        self.addCleanup(servidor.shutdown)
        cfg = self.aplicar(self.a, "--remoto-cofre=http://127.0.0.1:%d/remoto.git"
                           % servidor.server_address[1])
        self.assertNotIn("remoto_cofre", cfg)
        self.assertIn("publico", self.pendencias())
        self.assertEqual(git(self.a, "remote"), "")

    def test_sem_identidade_no_git_recusa(self):
        self.identidade.return_value = False
        commit(self.a, "01 - PADRÕES/x.md", "x\n")
        cfg = self.aplicar(self.a, "--remoto-cofre=" + self.bare)
        self.assertNotIn("remoto_cofre", cfg)
        self.assertIn("user.email", self.pendencias())

    def test_origin_de_outra_coisa_nao_e_trocado(self):
        commit(self.a, "01 - PADRÕES/x.md", "x\n")
        git(self.a, "remote", "set-url", "origin", "https://exemplo.invalid/outro.git")
        cfg = self.aplicar(self.a, "--remoto-cofre=" + self.bare)
        self.assertNotIn("remoto_cofre", cfg)
        self.assertEqual(git(self.a, "remote", "get-url", "origin"),
                         "https://exemplo.invalid/outro.git")

    def test_trocar_o_remoto_do_kit_esquece_as_refs_do_antigo(self):
        self.base_comum()
        self.aplicar(self.a, "--remoto-cofre=" + self.bare)
        outro = os.path.join(self.tmp, "outro.git")
        subprocess.check_call(["git", "init", "-q", "--bare", "-b", "main", outro])
        cfg = self.aplicar(self.a, "--remoto-cofre=" + outro)
        self.assertEqual(self.pendencias(), "")
        self.assertEqual(git(self.a, "for-each-ref", "refs/remotes/origin"), "")
        self.assertTrue(sincronizar.executar("--enviar", cfg)["ok"])
        self.assertTrue(git(outro, "rev-parse", "main"))

    def test_segunda_aplicacao_nao_muda_nada_nem_usa_a_rede(self):
        self.base_comum()
        espelho = os.path.join(self.tmp, "espelho.git")
        self.aplicar(self.a, "--remoto-cofre=" + self.bare, "--espelho-cofre=" + espelho)
        antes = (self.foto(self.a), ler(self.casa, "hooks/config.json"),
                 ler(self.a, ".git/hooks/post-commit"), ler(self.a, ".git/config"))
        with mock.patch.object(cofre_remoto, "_rede", side_effect=AssertionError("rede")):
            self.aplicar(self.a)
        self.assertEqual(antes, (self.foto(self.a), ler(self.casa, "hooks/config.json"),
                                 ler(self.a, ".git/hooks/post-commit"), ler(self.a, ".git/config")))
        self.assertEqual(self.pendencias(), "")

    def test_valor_vazio_desliga_sem_apagar_o_origin(self):
        self.base_comum()
        self.aplicar(self.a, "--remoto-cofre=" + self.bare)
        cfg = self.aplicar(self.a, "--remoto-cofre=")
        self.assertFalse(sincronizar.sincronizacao_ligada(cfg))
        self.assertEqual(git(self.a, "remote", "get-url", "origin"), self.bare)

    def test_maquina_json_preenchido_vale_na_primeira_vez(self):
        self.publicar_cofre_de_a()
        escrever(self.casa, "maquina.json", json.dumps({"remoto_cofre": self.bare}))
        self.assertEqual(self.aplicar(self.novo)["remoto_cofre"], self.bare)

    def esperar_espelho(self, espelho, sha):
        for _ in range(100):
            r = subprocess.run(["git", "-C", espelho, "rev-parse", "main"], capture_output=True,
                               text=True)
            if r.stdout.strip() == sha:
                return
            time.sleep(0.1)
        self.fail("o espelho nao recebeu o commit")

    def test_espelho_novo_recebe_o_que_ha_e_cada_commit(self):
        commit(self.a, "01 - PADRÕES/x.md", "x\n")
        espelho = os.path.join(self.tmp, "disco 2", "espelho.git")
        cfg = self.aplicar(self.a, "--espelho-cofre=" + espelho)
        self.assertEqual(self.pendencias(), "")
        self.assertEqual(cfg["espelho_cofre"], espelho.replace("\\", "/"))
        self.assertNotIn("remoto_cofre", cfg)
        self.assertEqual(git(espelho, "rev-parse", "main"), git(self.a, "rev-parse", "HEAD"))
        self.esperar_espelho(espelho, commit(self.a, "01 - PADRÕES/y.md", "y\n"))
        self.assertFalse(os.path.exists(os.path.join(self.a, ".git", "backup-erro.log")))

    def test_espelho_recebe_tambem_o_que_chega_da_outra_estacao(self):
        self.base_comum()
        espelho = os.path.join(self.tmp, "espelho.git")
        cfg = self.aplicar(self.a, "--remoto-cofre=" + self.bare, "--espelho-cofre=" + espelho)
        for so_puxa in (True, False):
            sha = commit(self.b, "02/de b %s.md" % so_puxa, "b\n")
            git(self.b, "push", "-q", "origin", "main")
            if not so_puxa:
                self.esperar_espelho(espelho, commit(self.a, "02/de a.md", "a\n"))
            self.assertTrue(sincronizar.executar("--puxar", cfg)["ok"])
            git(self.a, "merge-base", "--is-ancestor", sha, "HEAD")
            self.esperar_espelho(espelho, git(self.a, "rev-parse", "HEAD"))

    def test_post_merge_de_outra_coisa_fica_e_o_kit_avisa(self):
        commit(self.a, "01 - PADRÕES/x.md", "x\n")
        escrever(self.a, ".git/hooks/post-merge", "#!/bin/sh\necho meu\n")
        cfg = self.aplicar(self.a, "--espelho-cofre=" + os.path.join(self.tmp, "e.git"))
        self.assertTrue(cfg["espelho_cofre"])
        self.assertEqual(ler(self.a, ".git/hooks/post-merge"), b"#!/bin/sh\necho meu\n")
        self.assertIn("post-merge", self.pendencias())

    def test_duas_estacoes_ligadas_antes_do_primeiro_envio(self):
        git(self.a, "remote", "remove", "origin")
        commit(self.a, "01 - PADRÕES/x.md", "x\n")
        cfg_a = self.aplicar(self.a, "--remoto-cofre=" + self.bare)
        os.remove(instalar.CONFIG)
        self.aplicar(self.novo, "--remoto-cofre=" + self.bare)
        self.assertTrue(stop._commit(self.novo, "s"))
        self.assertTrue(sincronizar.executar("--enviar", cfg_a)["ok"])
        cfg = dict(instalar.ler_json(instalar.CONFIG), vault=self.novo)
        self.assertEqual(sincronizar.executar("--enviar", cfg)["motivo"], "historicos-sem-relacao")
        self.aplicar(self.novo, "--remoto-cofre=" + self.bare)
        self.assertEqual(self.pendencias(), "")
        self.assertTrue(sincronizar.executar("--enviar", cfg)["ok"])

    def test_receber_com_espelho_antigo_avisa(self):
        self.esqueleto_commitado()
        self.aplicar(self.novo, "--espelho-cofre=" + os.path.join(self.tmp, "e.git"))
        self.assertTrue(self.aplicar(self.novo, "--remoto-cofre=" + self.bare)["remoto_cofre"])
        self.assertIn("pasta vazia", self.pendencias())

    def test_cofre_em_pasta_que_ainda_nao_existe(self):
        self.publicar_cofre_de_a()
        fundo = os.path.join(self.tmp, "Dev", "AI", "cofre")
        self.assertIn("remoto_cofre", self.aplicar(fundo, "--remoto-cofre=" + self.bare))
        self.assertTrue(os.path.isfile(os.path.join(fundo, "01 - PADRÕES", "Nota de A.md")))

    def test_git_antigo_nao_liga(self):
        commit(self.a, "01 - PADRÕES/x.md", "x\n")
        with mock.patch.object(cofre_remoto, "versao_do_git", return_value=(2, 37)):
            self.assertNotIn("remoto_cofre", self.aplicar(self.a, "--remoto-cofre=" + self.bare))
        self.assertIn("2.38", self.pendencias())

    def test_adocao_respeita_as_regras_da_pessoa(self):
        escrever(self.a, ".gitattributes", "*.csv -text\n")
        with open(os.path.join(self.a, "dados.csv"), "wb") as f:
            f.write(b"a\r\nb\r\n")
        git(self.a, "add", "-A")
        git(self.a, "commit", "-q", "-m", "x")
        with mock.patch("sys.stdout", io.StringIO()):
            instalar.ajustes_git_cofre(self.a, True)
        self.assertEqual(git(self.a, "check-attr", "text", "dados.csv"), "dados.csv: text: unset")
        self.assertIn("i/crlf", git(self.a, "ls-files", "--eol", "dados.csv"))
        self.assertEqual(instalar.ajustes_git_cofre(self.a, False), [])

    def test_espelho_e_hook_feitos_a_mao_sao_adotados(self):
        commit(self.a, "01 - PADRÕES/x.md", "x\n")
        espelho = os.path.join(self.tmp, "mao.git")
        subprocess.check_call(["git", "init", "-q", "--bare", "-b", "main", espelho])
        git(self.a, "remote", "add", "backup", espelho.replace("\\", "/"))
        git(self.a, "push", "-q", "backup", "--all")
        feito_a_mao = "#!/bin/sh\n(git push -q backup --all) >/dev/null 2>&1 &\n"
        escrever(self.a, ".git/hooks/post-commit", feito_a_mao)
        cfg = self.aplicar(self.a, "--espelho-cofre=" + espelho)
        self.assertEqual(self.pendencias(), "")
        self.assertTrue(cfg["espelho_cofre"])
        self.assertEqual(ler(self.a, ".git/hooks/post-commit"), feito_a_mao.encode())
        self.assertEqual(git(self.a, "remote").split(), ["backup", "origin"])

    def test_primeira_copia_do_espelho_insiste_se_o_hook_estiver_enviando(self):
        commit(self.a, "01 - PADRÕES/x.md", "x\n")
        real, falhas = instalar._git_cofre, []

        def ocupado(cofre, *args):
            if args[0] == "push" and not falhas:
                falhas.append(1)
                return 1, "", "cannot lock ref 'refs/heads/main'"
            return real(cofre, *args)
        with mock.patch.object(instalar, "_git_cofre", ocupado):
            cfg = self.aplicar(self.a, "--espelho-cofre=" + os.path.join(self.tmp, "e.git"))
        self.assertEqual((len(falhas), self.pendencias()), (1, ""))
        self.assertTrue(cfg["espelho_cofre"])

    def test_hook_fora_de_utf8_nao_derruba(self):
        commit(self.a, "01 - PADRÕES/x.md", "x\n")
        with open(os.path.join(self.a, ".git", "hooks", "post-commit"), "wb") as f:
            f.write("#!/bin/sh\n# cópia\ngit push -q backup --all\n".encode("cp1252"))
        self.assertTrue(self.aplicar(
            self.a, "--espelho-cofre=" + os.path.join(self.tmp, "e.git"))["espelho_cofre"])

    def test_espelho_relativo_no_maquina_json_e_recusado(self):
        commit(self.a, "01 - PADRÕES/x.md", "x\n")
        escrever(self.casa, "maquina.json", json.dumps({"espelho_cofre": "relativa.git"}))
        self.assertNotIn("espelho_cofre", self.aplicar(self.a))
        self.assertIn("caminho completo", self.pendencias())
        self.assertFalse(os.path.exists("relativa.git"))

    def test_hook_de_outra_coisa_nao_e_sobrescrito(self):
        commit(self.a, "01 - PADRÕES/x.md", "x\n")
        escrever(self.a, ".git/hooks/post-commit", "#!/bin/sh\necho meu\n")
        cfg = self.aplicar(self.a, "--espelho-cofre=" + os.path.join(self.tmp, "e.git"))
        self.assertNotIn("espelho_cofre", cfg)
        self.assertEqual(ler(self.a, ".git/hooks/post-commit"), b"#!/bin/sh\necho meu\n")
        self.assertIn("post-commit", self.pendencias())

    def test_pasta_do_espelho_ocupada_ou_dentro_do_cofre_e_recusada(self):
        commit(self.a, "01 - PADRÕES/x.md", "x\n")
        escrever(self.tmp, "cheia/arquivo.txt", "x")
        for pasta in (os.path.join(self.tmp, "cheia"), os.path.join(self.a, "espelho.git")):
            self.assertNotIn("espelho_cofre", self.aplicar(self.a, "--espelho-cofre=" + pasta))
        self.assertEqual(os.listdir(os.path.join(self.tmp, "cheia")), ["arquivo.txt"])
        self.assertTrue(cofre_remoto.erro_nas_opcoes({"--espelho-cofre=relativa"}))

    def principal(self, *args):
        with mock.patch.object(sys, "argv", ["instalar.py"] + list(args)), \
                mock.patch("sys.stdout", io.StringIO()), \
                mock.patch("sys.stderr", io.StringIO()) as erro:
            try:
                codigo = instalar.main()
            except SystemExit as e:
                codigo = e.code
        return codigo, erro.getvalue()

    def test_entrada_do_instalador_recusa_antes_de_comecar(self):
        with mock.patch.object(instalar, "_principal") as principal:
            codigo, erro = self.principal("--remoto-cofre=https://eu:segredo@exemplo.invalid/c.git")
            self.assertEqual(codigo, 2)
            self.assertNotIn("segredo", erro)
            principal.assert_not_called()
            principal.return_value = 0
            self.assertEqual(self.principal("--remoto-cofre=" + self.bare)[0], 0)
            principal.assert_called_once_with({"--remoto-cofre=" + self.bare})

    def test_sem_segundo_cerebro_as_opcoes_sao_recusadas(self):
        m = {"sc": False, "cofre": None, "clientes": {}, "cfg": None, "ferramentas": set()}
        with mock.patch.object(instalar, "maquina", return_value=m), \
                mock.patch.object(instalar, "aplicar") as aplicar, \
                mock.patch.object(instalar, "atualizar_path"), \
                mock.patch.object(instalar.plugin_kit, "origem", return_value=None):
            self.assertEqual(self.principal("--aplicar", "--espelho-cofre=" + self.tmp)[0], 1)
        aplicar.assert_not_called()

    def test_previa_mostra_sem_gravar(self):
        commit(self.a, "01 - PADRÕES/x.md", "x\n")
        antes = ler(self.a, ".git/config")
        m = {"sc": True, "cofre": self.a, "clientes": {}, "cfg": {"vault": self.a}}
        itens = cofre_remoto.previa(instalar, m, {"--remoto-cofre=" + self.bare,
                                                 "--espelho-cofre=" + self.tmp + "/e.git"})
        self.assertEqual(len(itens), 2)
        self.assertEqual(ler(self.a, ".git/config"), antes)
        self.assertEqual(cofre_remoto.previa(instalar, m, set()), [])


class ServidorMudo(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


if __name__ == "__main__":
    unittest.main()
