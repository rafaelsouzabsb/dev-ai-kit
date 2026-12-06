# -*- coding: utf-8 -*-
"""Extras: skills de terceiros baixadas por commit fixo, sem copiar codigo para o repo."""
import io
import json
import os
import shutil
import sys
import tarfile
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_instalar as base  # noqa: E402

import extras  # noqa: E402

instalar = base.instalar
plataforma = base.plataforma

SHA = "fe3b143d813e0d9f0b22531e4e4c5f239745d643"
SKILL = "skills/productivity/grilling"


def _mudo(f, *a, **kw):
    saida = io.StringIO()
    sys.stdout, antigo = saida, sys.stdout
    try:
        return f(*a, **kw), saida.getvalue()
    finally:
        sys.stdout = antigo


def montar_tar(pasta, arquivos, prefixo="skills-%s/" % SHA, extra_membros=()):
    """tar.gz como o do codeload: tudo dentro de <repo>-<sha>/."""
    fd, caminho = tempfile.mkstemp(suffix=".tar.gz", dir=pasta)
    os.close(fd)
    with tarfile.open(caminho, "w:gz") as tar:
        for nome, conteudo in sorted(arquivos.items()):
            info = tarfile.TarInfo(prefixo + nome)
            info.size = len(conteudo)
            tar.addfile(info, io.BytesIO(conteudo))
        for info in extra_membros:
            tar.addfile(info, io.BytesIO(b"x" * info.size) if info.isfile() else None)
    return caminho


ARQUIVOS = {SKILL + "/SKILL.md": b"---\nname: grilling\n---\nperguntas\n",
            SKILL + "/ref/extra.md": b"mais\n",
            "skills/outra/SKILL.md": b"outra\n",
            "LICENSE": b"MIT License\n"}


class BaseExtras(base.EdicaoNaMaquina):
    def setUp(self):
        super().setUp()
        self.addCleanup(setattr, extras, "baixar", extras.baixar)
        self.addCleanup(setattr, instalar, "confirmar", instalar.confirmar)
        self.addCleanup(setattr, instalar, "perguntar_sn", instalar.perguntar_sn)
        self.baixados = []
        self.arquivos = dict(ARQUIVOS)

        def baixar(repo, commit):
            self.baixados.append((repo, commit))
            return montar_tar(self.tmp, self.arquivos)
        self.baixar = baixar
        extras.baixar = baixar
        self.extra = [e for e in extras.ler_manifesto(instalar) if e["id"] == "grilling"][0]
        self.m["ferramentas"] = {"claude", "codex"}
        self.m["sim"] = False
        self.dest_claude = os.path.join(instalar.CLAUDE, "skills", "grilling")
        self.dest_agents = os.path.join(instalar.AGENTS_SKILLS, "grilling")
        del instalar.PENDENCIAS[:]
        self.addCleanup(lambda: instalar.PENDENCIAS.__delitem__(slice(None)))

    def instalar(self):
        return _mudo(extras.instalar_skill, instalar, self.m, self.extra, True,
                     baixar=self.baixar)

    def aceitar(self):
        est = instalar.ler_estado()
        est.setdefault("extras", {})["grilling"] = {"aceito": True}
        instalar.gravar(instalar.ESTADO, json.dumps(est))


class Extras(BaseExtras):
    def test_manifesto_tem_as_skills_com_commit_fixo(self):
        ids = {e["id"]: e for e in extras.ler_manifesto(instalar)}
        for i in ("grilling", "grill-with-docs", "domain-modeling",
                  "thermo-nuclear-code-quality-review", "security-audit"):
            self.assertEqual(ids[i]["tipo"], "skill")
            self.assertEqual(len(ids[i]["commit"]), 40)
            self.assertEqual(ids[i]["licenca"], "MIT")
        self.assertEqual(ids["security-audit"]["commit"], "c1c8a8c1471069fb0e188eeaff69b8e8db6564a8")
        self.assertEqual(ids["security-audit"]["caminho"], "skills/security-audit")

    def test_destinos_conforme_ferramentas(self):
        self.assertEqual(extras.destinos_skill(instalar, self.m, "grilling"),
                         [self.dest_claude, self.dest_agents])
        self.m["ferramentas"] = {"cursor"}
        self.assertEqual(extras.destinos_skill(instalar, self.m, "grilling"), [self.dest_agents])

    def test_instala_nos_destinos_com_licenca_e_estado(self):
        pendente, _ = self.instalar()
        self.assertTrue(pendente)
        for d in (self.dest_claude, self.dest_agents):
            self.assertEqual(instalar.ler(os.path.join(d, "SKILL.md")), "---\nname: grilling\n---\nperguntas\n")
            self.assertTrue(os.path.isfile(os.path.join(d, "ref", "extra.md")))
            self.assertEqual(instalar.ler(os.path.join(d, "LICENSE")), "MIT License\n")
            self.assertFalse(os.path.exists(os.path.join(d, "outra")))
        est = instalar.ler_estado()["extras"]["grilling"]
        self.assertEqual(est["commit"], SHA)
        self.assertEqual(est["assinaturas"][self.dest_claude], extras.assinatura_pasta(self.dest_claude))
        self.assertEqual(self.baixados, [("mattpocock/skills", SHA)])

    def test_licenca_da_pasta_fica(self):
        self.arquivos[SKILL + "/LICENSE"] = b"licenca propria\n"
        self.instalar()
        self.assertEqual(instalar.ler(os.path.join(self.dest_claude, "LICENSE")), "licenca propria\n")

    def test_segundo_aplicar_nao_baixa_e_estado_sobrevive(self):
        self.aceitar()
        _mudo(instalar.aplicar, self.m)
        self.assertEqual(len(self.baixados), 1)
        self.assertTrue(os.path.isfile(os.path.join(self.dest_claude, "SKILL.md")))
        _mudo(instalar.aplicar, self.m)
        self.assertEqual(len(self.baixados), 1)
        est = instalar.ler_estado()
        self.assertTrue(est["extras"]["grilling"]["aceito"])
        self.assertEqual(est["extras"]["grilling"]["commit"], SHA)
        self.assertNotIn("skills/grilling", " ".join(est["instalados"]))
        self.assertEqual(instalar.orfaos(self.m, est["instalados"]), [])

    def test_nao_aceito_nao_instala(self):
        _mudo(instalar.aplicar, self.m)
        self.assertEqual(self.baixados, [])
        self.assertFalse(os.path.exists(self.dest_claude))

    def test_simulacao_lista_sem_baixar(self):
        pendente, saida = _mudo(extras.instalar_skill, instalar, self.m, self.extra, False,
                                baixar=self.baixar)
        self.assertTrue(pendente)
        self.assertIn("grilling", saida)
        self.assertEqual(self.baixados, [])
        self.assertFalse(os.path.exists(self.dest_claude))

    def test_pasta_editada_nao_e_sobrescrita_sem_forcar(self):
        self.instalar()
        alvo = os.path.join(self.dest_claude, "SKILL.md")
        with open(alvo, "ab") as f:
            f.write(b"editado na maquina\n")
        est = instalar.ler_estado()
        est["extras"]["grilling"]["commit"] = "0" * 40
        instalar.gravar(instalar.ESTADO, json.dumps(est))
        _, saida = self.instalar()
        self.assertIn("EDITADO NA MAQUINA", saida)
        self.assertIn("editado na maquina", instalar.ler(alvo))
        self.m["forcar"] = True
        self.instalar()
        self.assertNotIn("editado na maquina", instalar.ler(alvo))

    def test_commit_novo_atualiza_sem_edicao(self):
        self.instalar()
        est = instalar.ler_estado()
        est["extras"]["grilling"]["commit"] = "0" * 40
        instalar.gravar(instalar.ESTADO, json.dumps(est))
        self.arquivos[SKILL + "/SKILL.md"] = b"versao nova\n"
        self.instalar()
        self.assertEqual(len(self.baixados), 2)
        self.assertEqual(instalar.ler(os.path.join(self.dest_claude, "SKILL.md")), "versao nova\n")

    def _pasta_feita_a_mao(self, destino):
        os.makedirs(destino)
        with open(os.path.join(destino, "SKILL.md"), "wb") as f:
            f.write(b"copia feita a mao\n")

    def test_adocao_sim_troca_com_backup(self):
        self.m["ferramentas"] = {"claude"}
        self._pasta_feita_a_mao(self.dest_claude)
        perguntas = []
        instalar.perguntar_sn = lambda p: perguntas.append(p) or True
        _, saida = self.instalar()
        self.assertEqual(len(perguntas), 1)
        self.assertIn("fe3b143", perguntas[0])
        self.assertIn(self.dest_claude, perguntas[0])
        self.assertEqual(instalar.ler(os.path.join(self.dest_claude, "SKILL.md")),
                         "---\nname: grilling\n---\nperguntas\n")
        copias = [os.path.join(r, a) for r, _, arqs in os.walk(instalar.BACKUP) for a in arqs]
        self.assertTrue(any(instalar.ler(c) == "copia feita a mao\n" for c in copias))
        self.assertIn(self.dest_claude, instalar.ler_estado()["extras"]["grilling"]["assinaturas"])

    def test_adocao_nao_fica_e_nao_pergunta_de_novo(self):
        self.m["ferramentas"] = {"claude"}
        self._pasta_feita_a_mao(self.dest_claude)
        perguntas = []
        instalar.perguntar_sn = lambda p: perguntas.append(p) or False
        self.instalar()
        self.instalar()
        self.assertEqual(len(perguntas), 1)
        self.assertEqual(instalar.ler(os.path.join(self.dest_claude, "SKILL.md")), "copia feita a mao\n")
        est = instalar.ler_estado()["extras"]["grilling"]
        self.assertEqual(est["adotado"], {self.dest_claude: False})
        self.assertNotIn(self.dest_claude, est.get("assinaturas", {}))

    def test_adocao_sem_terminal_nao_grava_recusa_e_pergunta_de_novo(self):
        self.m["ferramentas"] = {"claude"}
        self._pasta_feita_a_mao(self.dest_claude)
        perguntas = []
        instalar.perguntar_sn = lambda p: perguntas.append(p) and None
        self.instalar()
        self.instalar()
        self.assertEqual(len(perguntas), 2)
        self.assertEqual(instalar.ler(os.path.join(self.dest_claude, "SKILL.md")), "copia feita a mao\n")
        est = instalar.ler_estado().get("extras", {}).get("grilling", {})
        self.assertNotIn(self.dest_claude, est.get("adotado", {}))
        self.assertNotIn("commit", est)
        self.assertTrue(any(t == "aviso" and "sem terminal" in x and self.dest_claude in x
                            for t, x in instalar.PENDENCIAS))

    def test_adocao_com_forcar_troca_sem_perguntar(self):
        self.m["ferramentas"] = {"claude"}
        self.m["forcar"] = True
        self._pasta_feita_a_mao(self.dest_claude)
        self.instalar()
        self.assertEqual(instalar.ler(os.path.join(self.dest_claude, "SKILL.md")),
                         "---\nname: grilling\n---\nperguntas\n")

    def test_membro_com_ponto_ponto_recusa_e_nada_grava(self):
        self.arquivos["../fora"] = b"fora\n"
        tar = montar_tar(self.tmp, self.arquivos)
        with self.assertRaises(ValueError):
            extras.extrair_pasta(tar, SKILL, os.path.join(self.tmp, "x"))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "x")))
        self.instalar()
        self.assertFalse(os.path.exists(self.dest_claude))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "fora")))
        self.assertTrue(any(t == "falha" and "grilling" in x for t, x in instalar.PENDENCIAS))

    def test_link_e_absoluto_recusam(self):
        link = tarfile.TarInfo("skills-%s/%s/atalho" % (SHA, SKILL))
        link.type = tarfile.SYMTYPE
        link.linkname = "/etc/passwd"
        tar = montar_tar(self.tmp, ARQUIVOS, extra_membros=[link])
        with self.assertRaises(ValueError):
            extras.extrair_pasta(tar, SKILL, os.path.join(self.tmp, "x"))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "x")))
        absoluto = montar_tar(self.tmp, {"/etc/x": b"x"}, prefixo="")
        with self.assertRaises(ValueError):
            extras.extrair_pasta(absoluto, "", os.path.join(self.tmp, "y"))

    def _recusa(self, nomes):
        arquivos = {SKILL + "/SKILL.md": b"ok\n"}
        arquivos.update({SKILL + "/" + n: b"x" for n in nomes})
        tar = montar_tar(self.tmp, arquivos)
        destino = os.path.join(self.tmp, "x")
        with self.assertRaises(ValueError, msg=nomes):
            extras.extrair_pasta(tar, SKILL, destino)
        self.assertFalse(os.path.exists(destino), nomes)

    def test_drive_e_dois_pontos_recusam(self):
        self._recusa(["C:/fuga.md"])
        self._recusa(["SKILL.md:ads"])

    def test_nomes_reservados_do_windows_recusam(self):
        for nome in ("CON", "con.md", "sub/NUL.txt", "PRN", "AUX.x", "COM1", "lpt9.md"):
            self._recusa([nome])

    def test_ponto_ou_espaco_no_fim_recusam(self):
        self._recusa(["arquivo."])
        self._recusa(["pasta /x.md"])

    def test_duplicado_por_maiuscula_recusa(self):
        self._recusa(["Ref.md", "ref.md"])

    def _mover_que_falha(self, na_chamada):
        chamadas = []
        real = extras.mover

        def mover(a, b):
            chamadas.append((a, b))
            if len(chamadas) == na_chamada:
                raise OSError("arquivo aberto")
            return real(a, b)
        self.addCleanup(setattr, extras, "mover", real)
        extras.mover = mover

    def _mover_negado(self, vezes):
        """Antivirus segurando um arquivo da pasta: o rename da acesso negado `vezes` vezes."""
        chamadas = []
        real = extras.mover

        def mover(a, b):
            chamadas.append((a, b))
            if len(chamadas) <= vezes:
                raise PermissionError(13, "Acesso negado")
            return real(a, b)
        self.addCleanup(setattr, extras, "mover", real)
        self.addCleanup(setattr, extras, "ESPERA_RENAME", extras.ESPERA_RENAME)
        extras.mover = mover
        extras.ESPERA_RENAME = (5, 0)
        return chamadas

    def test_acesso_negado_passageiro_no_rename_espera_e_instala(self):
        self._mover_negado(3)
        self.instalar()
        for d in (self.dest_claude, self.dest_agents):
            self.assertEqual(instalar.ler(os.path.join(d, "SKILL.md")),
                             "---\nname: grilling\n---\nperguntas\n")
        self.assertEqual(instalar.PENDENCIAS, [])
        self.assertEqual(instalar.ler_estado()["extras"]["grilling"]["commit"], SHA)

    def test_acesso_negado_que_nao_passa_vira_falha(self):
        self.m["ferramentas"] = {"claude"}
        chamadas = self._mover_negado(99)
        self.instalar()
        self.assertEqual(len(chamadas), 5)
        self.assertFalse(os.path.exists(self.dest_claude))
        self.assertTrue(any(t == "falha" and "grilling" in x for t, x in instalar.PENDENCIAS))

    def test_troca_que_falha_mantem_a_versao_anterior(self):
        self.m["ferramentas"] = {"claude"}
        self.instalar()
        est = instalar.ler_estado()
        est["extras"]["grilling"]["commit"] = "0" * 40
        instalar.gravar(instalar.ESTADO, json.dumps(est))
        self.arquivos[SKILL + "/SKILL.md"] = b"versao nova\n"
        self._mover_que_falha(2)
        self.instalar()
        self.assertEqual(instalar.ler(os.path.join(self.dest_claude, "SKILL.md")),
                         "---\nname: grilling\n---\nperguntas\n")
        self.assertEqual(os.listdir(os.path.dirname(self.dest_claude)), ["grilling"])
        self.assertEqual([a for a in os.listdir(instalar.CLAUDE) if a.startswith(".dev-ai")], [])
        self.assertTrue(any(t == "falha" and "grilling" in x for t, x in instalar.PENDENCIAS))
        self.assertEqual(instalar.ler_estado()["extras"]["grilling"]["commit"], "0" * 40)

    def test_assinatura_do_primeiro_destino_fica_se_o_segundo_falha(self):
        self._mover_que_falha(2)
        self.instalar()
        est = instalar.ler_estado()["extras"]["grilling"]
        self.assertEqual(est["assinaturas"],
                         {self.dest_claude: extras.assinatura_pasta(self.dest_claude)})
        self.assertFalse(os.path.exists(self.dest_agents))
        self.assertTrue(any(t == "falha" for t, _ in instalar.PENDENCIAS))

    def test_editado_vai_para_as_pendencias(self):
        self.instalar()
        with open(os.path.join(self.dest_claude, "SKILL.md"), "ab") as f:
            f.write(b"editado\n")
        self.instalar()
        self.assertTrue(any(t == "aviso" and "EDITADO NA MAQUINA" in x
                            for t, x in instalar.PENDENCIAS))

    def test_link_fora_da_pasta_e_ignorado(self):
        link = tarfile.TarInfo("skills-%s/AGENTS.md" % SHA)
        link.type = tarfile.SYMTYPE
        link.linkname = "CLAUDE.md"
        tar = montar_tar(self.tmp, ARQUIVOS, extra_membros=[link])
        destino = os.path.join(self.tmp, "x")
        self.assertEqual(sorted(extras.extrair_pasta(tar, SKILL, destino)),
                         ["SKILL.md", "ref/extra.md"])

    def test_raiz_extrai_o_repo_inteiro(self):
        tar = montar_tar(self.tmp, {"SKILL.md": b"raiz\n", "LICENSE": b"MIT\n"},
                         prefixo="security-audit-skill-abc/")
        destino = os.path.join(self.tmp, "raiz")
        arqs = extras.extrair_pasta(tar, "", destino)
        self.assertEqual(sorted(arqs), ["LICENSE", "SKILL.md"])
        self.assertEqual(instalar.ler(os.path.join(destino, "SKILL.md")), "raiz\n")

    def test_caminho_ausente_vira_falha(self):
        del self.arquivos[SKILL + "/SKILL.md"]
        del self.arquivos[SKILL + "/ref/extra.md"]
        self.instalar()
        self.assertFalse(os.path.exists(self.dest_claude))
        falhas = [x for t, x in instalar.PENDENCIAS if t == "falha"]
        self.assertTrue(any("pasta %s nao existe no commit %s" % (SKILL, SHA[:7]) in x
                            for x in falhas), falhas)

    def test_erro_de_rede_vira_falha_com_url(self):
        def sem_rede(repo, commit):
            raise OSError("sem rede")
        _mudo(extras.instalar_skill, instalar, self.m, self.extra, True, baixar=sem_rede)
        falhas = [x for t, x in instalar.PENDENCIAS if t == "falha"]
        self.assertTrue(any("grilling" in x and "codeload.github.com/mattpocock/skills" in x
                            for x in falhas), falhas)

    def test_remover_tira_o_que_bate_e_deixa_o_editado(self):
        self.instalar()
        with open(os.path.join(self.dest_agents, "SKILL.md"), "ab") as f:
            f.write(b"editado\n")
        self.addCleanup(setattr, instalar, "sim", instalar.sim)
        instalar.sim = lambda pergunta, padrao: True
        _mudo(instalar.remover, self.m)
        self.assertFalse(os.path.exists(self.dest_claude))
        self.assertTrue(os.path.isfile(os.path.join(self.dest_agents, "SKILL.md")))
        copias = [os.path.join(r, a) for r, _, arqs in os.walk(instalar.BACKUP) for a in arqs]
        self.assertTrue(any(c.endswith("SKILL.md") for c in copias))

    def test_status_lista_extras(self):
        self.aceitar()
        self.instalar()
        self.addCleanup(setattr, instalar, "superpowers_versao", instalar.superpowers_versao)
        self.addCleanup(setattr, instalar, "superpowers_codex_estado", instalar.superpowers_codex_estado)
        instalar.superpowers_versao = lambda: None
        instalar.superpowers_codex_estado = lambda: (None, None)
        _, saida = _mudo(instalar.status, self.m)
        self.assertIn("grilling fe3b143", saida)


class EscolhaDosExtras(BaseExtras):
    def setUp(self):
        super().setUp()
        self.perguntas = []
        self.respostas = {}

        def perguntar_sn(pergunta):
            self.perguntas.append((pergunta, False))
            return any(i in pergunta and r for i, r in self.respostas.items())
        instalar.perguntar_sn = perguntar_sn
        self.ids = [e["id"] for e in extras.ler_manifesto(instalar)
                    if e["tipo"] in extras.TIPOS and e["tipo"] != "tarefa"]

    def aceitos(self):
        est = instalar.ler_estado().get("extras", {})
        return sorted(i for i, e in est.items() if e.get("aceito"))

    def test_primeira_vez_pergunta_um_por_extra_com_padrao_nao(self):
        escolhidos, _ = _mudo(extras.escolhidos, instalar, self.m, set())
        self.assertEqual(escolhidos, [])
        self.assertEqual(len(self.perguntas), len(self.ids))
        self.assertTrue(any("MIT" in p and "grilling" in p for p, _ in self.perguntas))
        est = instalar.ler_estado()["extras"]
        self.assertEqual({i: est[i]["aceito"] for i in self.ids}, {i: False for i in self.ids})

    def test_sem_terminal_nao_grava_recusa_e_proxima_vez_pergunta(self):
        gravado = instalar.perguntar_sn
        instalar.perguntar_sn = lambda pergunta: None
        escolhidos, _ = _mudo(extras.escolhidos, instalar, self.m, set())
        instalar.perguntar_sn = gravado
        self.assertEqual(escolhidos, [])
        self.assertNotIn("extras", instalar.ler_estado())
        self.assertTrue(any(t == "aviso" and "extras nao escolhidos" in x
                            for t, x in instalar.PENDENCIAS))
        self.respostas["grilling"] = True
        escolhidos, _ = _mudo(extras.escolhidos, instalar, self.m, set())
        self.assertEqual([e["id"] for e in escolhidos], ["grilling"])
        self.assertEqual(len(self.perguntas), len(self.ids))

    def test_dry_run_avisa_extras_nao_escolhidos(self):
        self.assertEqual(sorted(extras.sem_escolha(instalar, self.m)), sorted(self.ids))
        self.aceitar()
        self.assertNotIn("grilling", extras.sem_escolha(instalar, self.m))

    def test_sim_nao_alcanca_os_extras(self):
        self.m["sim"] = True
        escolhidos, _ = _mudo(extras.escolhidos, instalar, self.m, {"--sim"})
        self.assertEqual(escolhidos, [])
        self.assertTrue(all(sim is False for _, sim in self.perguntas))

    def test_resposta_sim_grava_e_nao_pergunta_de_novo(self):
        self.respostas["grilling"] = True
        escolhidos, _ = _mudo(extras.escolhidos, instalar, self.m, set())
        self.assertEqual([e["id"] for e in escolhidos], ["grilling"])
        self.perguntas.clear()
        escolhidos, _ = _mudo(extras.escolhidos, instalar, self.m, set())
        self.assertEqual(self.perguntas, [])
        self.assertEqual([e["id"] for e in escolhidos], ["grilling"])

    def test_extras_liga_so_os_listados_sem_perguntar(self):
        escolhidos, _ = _mudo(extras.escolhidos, instalar, self.m, {"--extras=grilling"})
        self.assertEqual([e["id"] for e in escolhidos], ["grilling"])
        self.assertEqual(self.perguntas, [])
        self.assertEqual(self.aceitos(), ["grilling"])

    def test_sem_extras_grava_nao_para_todos(self):
        self.aceitar()
        escolhidos, _ = _mudo(extras.escolhidos, instalar, self.m, {"--sem-extras"})
        self.assertEqual(escolhidos, [])
        self.assertEqual(self.perguntas, [])
        self.assertEqual(self.aceitos(), [])
        self.assertEqual(set(instalar.ler_estado()["extras"]), set(self.ids))

    def test_id_desconhecido_lista_os_validos(self):
        erro = extras.validar_flags(instalar, {"--extras=grilling,nao-existe"})
        self.assertIn("nao-existe", erro)
        self.assertIn("grill-with-docs", erro)
        self.assertIsNone(extras.validar_flags(instalar, {"--extras=grilling"}))
        self.assertTrue(extras.validar_flags(instalar, {"--extras=a", "--sem-extras"}))

    def test_flags_no_main_saem_com_2(self):
        self.addCleanup(setattr, sys, "argv", sys.argv)
        sys.argv = ["instalar.py", "--extras=nao-existe"]
        with self.assertRaises(SystemExit) as c:
            _mudo(instalar.main)
        self.assertEqual(c.exception.code, 2)
        self.assertEqual(instalar.opcoes_invalidas({"--extras=a,b", "--sem-extras"}), [])

    def test_desligar_aceita_id_de_extra_e_tira_das_pastas_com_backup(self):
        self.aceitar()
        self.instalar()
        r, _ = _mudo(instalar.alternar_pecas, self.m, False, "grilling")
        self.assertEqual(r, 0)
        self.assertFalse(os.path.exists(self.dest_claude))
        self.assertFalse(os.path.exists(self.dest_agents))
        copias = [os.path.join(r, a) for r, _, arqs in os.walk(instalar.BACKUP) for a in arqs]
        self.assertTrue(any(c.endswith("SKILL.md") for c in copias))
        self.assertIn("grilling", instalar.ler_desligadas())
        self.baixados.clear()
        _mudo(extras.instalar_extras, instalar, self.m, True)
        self.assertEqual(self.baixados, [])
        self.assertFalse(os.path.exists(self.dest_claude))

    def test_desligar_deixa_o_editado_com_aviso(self):
        self.aceitar()
        self.instalar()
        with open(os.path.join(self.dest_agents, "SKILL.md"), "ab") as f:
            f.write(b"editado\n")
        _mudo(instalar.alternar_pecas, self.m, False, "grilling")
        self.assertFalse(os.path.exists(self.dest_claude))
        self.assertTrue(os.path.isfile(os.path.join(self.dest_agents, "SKILL.md")))
        self.assertTrue(any(t == "aviso" and "grilling" in x for t, x in instalar.PENDENCIAS))

    def test_ligar_reinstala(self):
        self.aceitar()
        self.instalar()
        _mudo(instalar.alternar_pecas, self.m, False, "grilling")
        _mudo(instalar.alternar_pecas, self.m, True, "grilling")
        self.assertTrue(os.path.isfile(os.path.join(self.dest_claude, "SKILL.md")))
        self.assertNotIn("grilling", instalar.ler_desligadas())

    def test_peca_desconhecida_continua_recusada(self):
        r, _ = _mudo(instalar.alternar_pecas, self.m, False, "nao-existe")
        self.assertEqual(r, 1)

    def test_status_mostra_instalado_e_desligado(self):
        self.addCleanup(setattr, instalar, "superpowers_versao", instalar.superpowers_versao)
        self.addCleanup(setattr, instalar, "superpowers_codex_estado", instalar.superpowers_codex_estado)
        instalar.superpowers_versao = lambda: None
        instalar.superpowers_codex_estado = lambda: (None, None)
        self.aceitar()
        self.instalar()
        _, saida = _mudo(instalar.status, self.m)
        self.assertIn("grilling fe3b143 (instalado)", saida)
        _mudo(instalar.alternar_pecas, self.m, False, "grilling")
        _, saida = _mudo(instalar.status, self.m)
        self.assertIn("grilling fe3b143 (desligado)", saida)

    def test_tipo_desconhecido_no_manifesto_nao_quebra(self):
        manifesto = extras.ler_manifesto(instalar) + [
            {"id": "futuro", "tipo": "agenda-x", "descricao": "x", "licenca": "MIT"}]
        self.addCleanup(setattr, extras, "ler_manifesto", extras.ler_manifesto)
        extras.ler_manifesto = lambda k: manifesto
        self.respostas["futuro"] = True
        _mudo(extras.escolhidos, instalar, self.m, set())
        self.assertFalse(any("futuro" in p for p, _ in self.perguntas))
        self.aceitar()
        self.instalar()
        _mudo(instalar.status, self.m)
        import doctor
        doctor.extras(instalar, self.m)


class DoctorExtras(BaseExtras):
    def grupo(self):
        import doctor
        return doctor.extras(instalar, self.m)

    def test_grupo_registrado(self):
        import doctor
        self.assertIn("extras", [g[0] for g in doctor.GRUPOS])

    def test_em_dia_e_ok(self):
        self.aceitar()
        self.instalar()
        itens = self.grupo()
        self.assertTrue(itens and all(i.nivel == "OK" for i in itens), itens)

    def test_ausente_e_falha_com_correcao(self):
        self.aceitar()
        self.instalar()
        shutil.rmtree(self.dest_agents)
        falhas = [i for i in self.grupo() if i.nivel == "FALHA"]
        self.assertEqual(len(falhas), 1)
        self.assertIn("instalar.py --aplicar", falhas[0].correcao)

    def test_commit_diferente_do_manifesto_e_aviso(self):
        self.aceitar()
        self.instalar()
        est = instalar.ler_estado()
        est["extras"]["grilling"]["commit"] = "0" * 40
        instalar.gravar(instalar.ESTADO, json.dumps(est))
        itens = self.grupo()
        self.assertTrue(any(i.nivel == "AVISO" for i in itens))
        self.assertFalse(any(i.nivel == "FALHA" for i in itens))

    def test_editado_e_aviso(self):
        self.aceitar()
        self.instalar()
        with open(os.path.join(self.dest_claude, "SKILL.md"), "ab") as f:
            f.write(b"editado\n")
        self.assertTrue(any(i.nivel == "AVISO" for i in self.grupo()))

    def test_nao_aceito_e_desligado_nao_entram(self):
        self.assertFalse(any(i.nivel != "OK" for i in self.grupo()))
        self.aceitar()
        self.m["desligadas"] = {"grilling"}
        self.assertFalse(any(i.nivel != "OK" for i in self.grupo()))


CANDIDATOS_REAIS = extras.candidatos_node


class RodaFalso:
    def __init__(self, stdout="", returncode=0):
        self.stdout, self.returncode, self.stderr = stdout, returncode, ""


class Rea(BaseExtras):
    FAIXA = "^22.23.4 || ^24.22.1 || >=26.12.1"

    def setUp(self):
        super().setUp()
        for obj, nome in ((extras, "_rodar"), (extras, "candidatos_node"), (instalar, "run"),
                          (shutil, "which")):
            self.addCleanup(setattr, obj, nome, getattr(obj, nome))
        self.m["ferramentas"] = {"claude"}
        self.extra = [e for e in extras.ler_manifesto(instalar) if e["id"] == "rea"][0]
        exe = "node.exe" if os.name == "nt" else "node"
        self.n22 = os.path.join(self.tmp, "n22", exe)
        self.n24 = os.path.join(self.tmp, "n24", exe)
        self.versoes = {self.n22: "v22.13.1", self.n24: "v24.22.2"}
        self.nodes = [self.n22, self.n24]
        self.raiz = os.path.join(self.tmp, "global", "node_modules")
        self.pacote = os.path.join(self.raiz, "rea-agents")
        self.chamadas, self.runs = [], []
        self.run_ok = True
        self.claude = "/bin/claude"
        shutil.which = lambda nome, *a, **kw: self.claude if nome == "claude" else None
        extras.candidatos_node = lambda: list(self.nodes)

        def rodar(cmd, timeout=60, env=None):
            self.chamadas.append(list(cmd))
            if cmd[-1] == "--version":
                return RodaFalso(self.versoes[cmd[0]] + "\n")
            if cmd[1:] == ["root", "-g"]:
                return RodaFalso(self.raiz + "\n")
            return None
        extras._rodar = rodar

        def run(cmd, rotulo, timeout=600, env=None):
            self.runs.append((list(cmd), env))
            if not self.run_ok:
                instalar.falha("%s falhou" % rotulo)
                return False
            if "install" in cmd:
                self.fazer_pacote("6.8.0")
            return True
        instalar.run = run

    def fazer_pacote(self, versao):
        skill = os.path.join(self.pacote, "skills", "reverse-engineer-anything")
        os.makedirs(skill, exist_ok=True)
        os.makedirs(os.path.join(self.pacote, "scripts"), exist_ok=True)
        instalar.gravar(os.path.join(self.pacote, "package.json"), json.dumps(
            {"name": "rea-agents", "version": versao,
             "bin": {"rea": "scripts/rea.mjs", "rea-agents": "scripts/rea.mjs"}}))
        instalar.gravar(os.path.join(skill, "SKILL.md"), "skill rea\n")
        instalar.gravar(os.path.join(self.pacote, "LICENSE"), "MIT rea\n")

    def aceitar_rea(self):
        est = instalar.ler_estado()
        est.setdefault("extras", {})["rea"] = {"aceito": True}
        instalar.gravar(instalar.ESTADO, json.dumps(est))

    def rea(self, aplicar=True):
        return _mudo(extras.instalar_rea, instalar, self.m, self.extra, aplicar)

    def adds(self):
        return [c for c, _ in self.runs if "mcp" in c and "add" in c]

    def skill_claude(self):
        return os.path.join(instalar.CLAUDE, "skills", "reverse-engineer-anything")

    def test_manifesto(self):
        e = self.extra
        self.assertEqual((e["tipo"], e["pacote"], e["versao"], e["node"], e["licenca"]),
                         ("rea", "rea-agents", "6.8.0", self.FAIXA, "MIT"))
        self.assertNotIn("familias", e)

    def test_faixas(self):
        casos = [("v22.13.1", False), ("v22.23.3", False), ("v22.23.4", True),
                 ("v22.30.0", True), ("v23.0.0", False), ("v24.22.0", False),
                 ("v24.22.2", True), ("v25.1.0", False), ("v26.12.0", False),
                 ("v26.12.1", True), ("v27.0.0", True)]
        for versao, esperado in casos:
            self.versoes[self.n22] = versao
            self.assertEqual(extras.node_compativel(self.FAIXA, [self.n22]) is not None,
                             esperado, versao)
        self.versoes[self.n22] = "v1.5.0"
        self.assertIsNone(extras.node_compativel("^1.2.3 <1.4.0", [self.n22]))
        self.assertEqual(extras.node_compativel(">=1.0.0 <2", [self.n22]), self.n22)

    def test_escolhe_o_node_que_satisfaz(self):
        self.assertEqual(extras.node_compativel(self.FAIXA), self.n24)
        self.assertEqual(extras.node_compativel(self.FAIXA, [self.n24, self.n22]), self.n24)

    def test_so_node_incompativel_da_none(self):
        self.nodes = [self.n22]
        self.assertIsNone(extras.node_compativel(self.FAIXA))

    def test_candidatos_do_path_e_do_nvm(self):
        from unittest import mock
        base = os.path.join(self.tmp, "casa")
        if os.name == "nt":
            exes = [os.path.join(base, "nvm", v, "node.exe") for v in ("v22.13.1", "v24.22.2")]
            ambiente = {"APPDATA": base}
        else:
            exes = [os.path.join(base, ".nvm", "versions", "node", v, "bin", "node")
                    for v in ("v22.13.1", "v24.22.2")]
            ambiente = {}
        for exe in exes:
            os.makedirs(os.path.dirname(exe))
            open(exe, "w").close()
        shutil.which = lambda nome, *a, **kw: "/x/node" if nome == "node" else None
        with mock.patch.dict(os.environ, ambiente), \
                mock.patch("os.path.expanduser", lambda p: p.replace("~", base)):
            cands = CANDIDATOS_REAIS()
        self.assertEqual(cands[0], "/x/node")
        self.assertEqual(sorted(cands[1:]), sorted(exes))

    def test_sem_node_compativel_avisa_e_nao_instala(self):
        self.nodes = [self.n22]
        pendente, _ = self.rea()
        self.assertFalse(pendente)
        self.assertEqual(self.runs, [])
        self.assertTrue(any(t == "aviso" and "REA precisa de Node" in x and self.FAIXA in x
                            for t, x in instalar.PENDENCIAS))

    def test_sem_claude_na_maquina_nao_faz_nada(self):
        self.m["ferramentas"] = {"codex"}
        pendente, _ = self.rea()
        self.assertFalse(pendente)
        self.assertEqual((self.runs, self.chamadas), ([], []))

    def test_instala_com_o_npm_ao_lado_do_node_escolhido(self):
        pendente, _ = self.rea()
        self.assertTrue(pendente)
        npm, env = self.runs[0]
        pasta = os.path.dirname(self.n24)
        self.assertEqual(os.path.dirname(npm[0]), pasta)
        self.assertEqual(os.path.splitext(os.path.basename(npm[0]))[0], "npm")
        self.assertEqual(npm[1:], ["install", "-g", "rea-agents@6.8.0"])
        self.assertTrue(env["PATH"].startswith(pasta + os.pathsep))

    def test_registra_o_mcp_com_o_node_e_a_entrada_do_pacote(self):
        self.rea()
        self.assertEqual(self.adds(), [[self.claude, "mcp", "add", "--scope", "user", "rea", "--",
                                        self.n24, os.path.join(self.pacote, "scripts", "rea.mjs"),
                                        "mcp"]])

    def test_mcp_rea_existente_nao_registra(self):
        instalar.gravar(instalar.CLAUDE_JSON, json.dumps({"mcpServers": {"rea": {"command": "x"}}}))
        self.rea()
        self.assertEqual(self.adds(), [])

    def test_pacote_na_versao_nao_reinstala(self):
        self.fazer_pacote("6.8.0")
        self.rea()
        self.assertFalse(any("install" in c for c, _ in self.runs))
        self.assertEqual(len(self.adds()), 1)

    def test_pacote_em_outra_versao_reinstala(self):
        self.fazer_pacote("6.7.0")
        self.rea()
        self.assertTrue(any("install" in c for c, _ in self.runs))

    def test_copia_a_skill_com_licenca_e_assinatura(self):
        self.rea()
        self.assertEqual(instalar.ler(os.path.join(self.skill_claude(), "SKILL.md")), "skill rea\n")
        self.assertEqual(instalar.ler(os.path.join(self.skill_claude(), "LICENSE")), "MIT rea\n")
        est = instalar.ler_estado()["extras"]["rea"]
        self.assertEqual(est["versao"], "6.8.0")
        self.assertEqual(est["assinaturas"][self.skill_claude()],
                         extras.assinatura_pasta(self.skill_claude()))
        self.assertFalse(os.path.exists(os.path.join(instalar.AGENTS_SKILLS,
                                                     "reverse-engineer-anything")))

    def test_segundo_aplicar_nao_muda_nada(self):
        self.rea()
        self.runs.clear()
        instalar.gravar(instalar.CLAUDE_JSON, json.dumps({"mcpServers": {"rea": {}}}))
        pendente, _ = self.rea()
        self.assertFalse(pendente)
        self.assertEqual(self.runs, [])

    def test_skill_que_ja_existe_pergunta_e_recusa_deixa_como_esta(self):
        os.makedirs(self.skill_claude())
        instalar.gravar(os.path.join(self.skill_claude(), "SKILL.md"), "minha\n")
        instalar.perguntar_sn = lambda pergunta: False
        self.rea()
        self.assertEqual(instalar.ler(os.path.join(self.skill_claude(), "SKILL.md")), "minha\n")
        self.assertIs(instalar.ler_estado()["extras"]["rea"]["adotado"][self.skill_claude()], False)

    def test_skill_que_ja_existe_aceita_troca_e_faz_backup(self):
        os.makedirs(self.skill_claude())
        instalar.gravar(os.path.join(self.skill_claude(), "SKILL.md"), "minha\n")
        instalar.perguntar_sn = lambda pergunta: True
        self.rea()
        self.assertEqual(instalar.ler(os.path.join(self.skill_claude(), "SKILL.md")), "skill rea\n")
        self.assertTrue(os.path.isdir(os.path.join(instalar.BACKUP, "extras", "rea", "claude")))

    def test_dry_run_so_conta(self):
        pendente, saida = self.rea(aplicar=False)
        self.assertTrue(pendente)
        self.assertIn("rea", saida)
        self.assertEqual(self.runs, [])
        self.assertFalse(os.path.exists(self.pacote))

    def test_pacote_sem_bin_vira_falha_e_nao_registra(self):
        self.fazer_pacote("6.8.0")
        dados = json.loads(instalar.ler(os.path.join(self.pacote, "package.json")))
        del dados["bin"]
        instalar.gravar(os.path.join(self.pacote, "package.json"), json.dumps(dados))
        self.rea()
        self.assertEqual(self.adds(), [])
        self.assertTrue(any(t == "falha" and "sem bin" in x for t, x in instalar.PENDENCIAS))

    def test_falha_do_npm_nao_registra_nem_copia(self):
        self.run_ok = False
        pendente, _ = self.rea()
        self.assertFalse(pendente)
        self.assertEqual(self.adds(), [])
        self.assertFalse(os.path.isdir(self.skill_claude()))
        self.assertNotIn("versao", instalar.ler_estado().get("extras", {}).get("rea", {}))

    def test_sem_claude_no_path_avisa_com_o_comando(self):
        self.claude = None
        self.rea()
        self.assertEqual(self.adds(), [])
        self.assertTrue(any(t == "aviso" and "claude mcp add" in x for t, x in instalar.PENDENCIAS))

    def test_instalar_extras_so_com_rea_aceito(self):
        _mudo(extras.instalar_extras, instalar, self.m, True)
        self.assertEqual(self.runs, [])
        self.aceitar_rea()
        _mudo(extras.instalar_extras, instalar, self.m, True)
        self.assertTrue(any("install" in c for c, _ in self.runs))

    def test_status_do_rea(self):
        self.aceitar_rea()
        self.assertIn("rea 6.8.0 (pendente)", extras.linhas_status(instalar, self.m))
        _mudo(extras.instalar_extras, instalar, self.m, True)
        self.assertIn("rea 6.8.0 (instalado)", extras.linhas_status(instalar, self.m))
        self.m["desligadas"] = {"rea"}
        self.assertIn("rea 6.8.0 (desligado)", extras.linhas_status(instalar, self.m))

    def test_escolha_como_os_outros(self):
        escolhidos, _ = _mudo(extras.escolhidos, instalar, self.m, {"--extras=rea"})
        self.assertEqual([e["id"] for e in escolhidos], ["rea"])
        self.assertIsNone(extras.validar_flags(instalar, ["--extras=rea"]))

    def test_religar_reinstala(self):
        self.aceitar_rea()
        _mudo(extras.instalar_extras, instalar, self.m, True)
        _mudo(extras.tirar_extra, instalar, "rea")
        self.assertFalse(os.path.isdir(self.skill_claude()))
        _mudo(extras.religar_extra, instalar, self.m, "rea")
        self.assertTrue(os.path.isdir(self.skill_claude()))

    def test_remover_tira_a_skill(self):
        self.aceitar_rea()
        _mudo(extras.instalar_extras, instalar, self.m, True)
        _mudo(extras.remover_extras, instalar)
        self.assertFalse(os.path.isdir(self.skill_claude()))


class DoctorRea(Rea):
    def grupo(self):
        import doctor
        return [i for i in doctor.extras(instalar, self.m) if i.nome.startswith("rea")]

    def instalado(self):
        self.aceitar_rea()
        _mudo(extras.instalar_extras, instalar, self.m, True)
        instalar.gravar(instalar.CLAUDE_JSON, json.dumps({"mcpServers": {"rea": {}}}))

    def test_em_dia_tudo_ok(self):
        self.instalado()
        itens = self.grupo()
        self.assertTrue(len(itens) >= 4 and all(i.nivel == "OK" for i in itens), itens)

    def test_sem_node_compativel_e_falha(self):
        self.instalado()
        self.nodes = [self.n22]
        self.assertTrue(any(i.nivel == "FALHA" and "node" in i.nome for i in self.grupo()))

    def test_pacote_em_outra_versao_e_aviso(self):
        self.instalado()
        self.fazer_pacote("6.7.0")
        self.assertTrue(any(i.nivel == "AVISO" and "pacote" in i.nome for i in self.grupo()))

    def test_mcp_ausente_e_falha(self):
        self.instalado()
        instalar.gravar(instalar.CLAUDE_JSON, json.dumps({"mcpServers": {}}))
        self.assertTrue(any(i.nivel == "FALHA" and "mcp" in i.nome for i in self.grupo()))

    def test_skill_ausente_e_falha(self):
        self.instalado()
        shutil.rmtree(self.skill_claude())
        self.assertTrue(any(i.nivel == "FALHA" and "skill" in i.nome for i in self.grupo()))

    def test_nao_aceito_nao_entra(self):
        self.assertEqual(self.grupo(), [])


class Resposta:
    def __init__(self, codigo=0, saida=""):
        self.returncode, self.stdout, self.stderr = codigo, saida, ""


class Tarefa(base.EdicaoNaMaquina):
    """Tarefa agendada: o agendador do sistema e simulado, nada real e criado."""
    SISTEMA = "windows"
    test_edicao_local_vira_conflito = None

    def setUp(self):
        super().setUp()
        for obj, nome in ((extras, "_rodar"), (instalar, "run"), (instalar, "perguntar_sn"),
                          (extras.plataforma, "atual")):
            self.addCleanup(setattr, obj, nome, getattr(obj, nome))
        self.agendadas, self.crontab, self.comandos, self.tr = set(), "", [], ""
        extras._rodar = self.consultar
        instalar.run = self.executar
        extras.plataforma.atual = lambda: self.SISTEMA
        self.m = dict(base.COM_UM, forcar=False, sim=False)
        self.extra = [e for e in extras.ler_manifesto(instalar) if e["id"] == "curadoria"][0]
        del instalar.PENDENCIAS[:]
        self.addCleanup(lambda: instalar.PENDENCIAS.__delitem__(slice(None)))

    def consultar(self, cmd, timeout=60, env=None):
        self.comandos.append(cmd)
        if cmd[0] == "schtasks":
            if cmd[3] not in self.agendadas:
                return Resposta(1)
            if "/XML" in cmd:
                comando, _, args = self.tr.partition('" ')
                return Resposta(0, "<Exec><Command>" + comando + chr(34) + "</Command><Arguments>"
                                + args + "</Arguments></Exec>")
            return Resposta(0)
        if cmd[0] == "launchctl":
            return Resposta(0, "".join("-\t0\t%s\n" % n for n in self.agendadas))
        return Resposta(0 if self.crontab else 1, self.crontab)

    def executar(self, cmd, rotulo, timeout=600, env=None):
        self.comandos.append(cmd)
        if cmd[:2] == ["schtasks", "/Create"]:
            self.agendadas.add(cmd[cmd.index("/TN") + 1])
            self.tr = cmd[cmd.index("/TR") + 1]
        elif cmd[:2] == ["schtasks", "/Delete"]:
            self.agendadas.discard(cmd[cmd.index("/TN") + 1])
        elif cmd[:2] == ["launchctl", "load"]:
            self.agendadas.add("dev-ai-setup.curadoria")
        elif cmd[:2] == ["launchctl", "unload"]:
            self.agendadas.discard("dev-ai-setup.curadoria")
        elif cmd[0] == "crontab":
            with open(cmd[1], encoding="utf-8") as f:
                self.crontab = f.read()
        return True

    def aceitar(self):
        est = instalar.ler_estado()
        est.setdefault("extras", {})["curadoria"] = {"aceito": True}
        instalar.gravar(instalar.ESTADO, json.dumps(est))

    def instalar(self, aplicar=True):
        return _mudo(extras.instalar_tarefa, instalar, self.m, self.extra, aplicar)

    def criacoes(self):
        return [c for c in self.comandos if c[:2] == ["schtasks", "/Create"]]


class TarefaWindows(Tarefa):
    def test_argv_do_schtasks(self):
        lanc = os.path.join("C:\\kit", "executar.cmd")
        self.assertEqual(
            plataforma.agendar_mensal("curadoria", [lanc, "curadoria.py"], 1, "09:00",
                                      sistema="windows"),
            [["schtasks", "/Create", "/SC", "MONTHLY", "/D", "1", "/ST", "09:00", "/TN",
              "dev-ai-setup-curadoria", "/TR", '"%s" curadoria.py' % lanc, "/F"]])

    def test_desagendar_e_consulta(self):
        self.assertEqual(plataforma.desagendar("curadoria", "windows"),
                         [["schtasks", "/Delete", "/TN", "dev-ai-setup-curadoria", "/F"]])
        self.assertEqual(plataforma.consultar_agendada("curadoria", "windows"),
                         ["schtasks", "/Query", "/TN", "dev-ai-setup-curadoria"])

    def test_agenda_com_o_lancador_e_o_script(self):
        self.assertTrue(self.instalar()[0])
        (cmd,) = self.criacoes()
        self.assertEqual(cmd[cmd.index("/TR") + 1], '"%s" curadoria.py' % instalar.LANCADOR)
        self.assertEqual(instalar.ler_estado()["extras"]["curadoria"]["agenda"], "dia 1 09:00")

    def test_segunda_vez_nao_cria_de_novo(self):
        self.instalar()
        self.assertFalse(self.instalar()[0])
        self.assertEqual(len(self.criacoes()), 1)

    def test_dry_run_so_conta(self):
        self.assertTrue(self.instalar(False)[0])
        self.assertEqual(self.criacoes(), [])

    def test_sem_cofre_nem_e_oferecido(self):
        self.m = dict(base.SEM_COFRE, forcar=False, sim=False)
        perguntas = []
        instalar.perguntar_sn = lambda p: perguntas.append(p) or False
        _mudo(extras.escolhidos, instalar, self.m, set())
        self.assertFalse(any("curadoria" in p for p in perguntas))
        self.assertNotIn("curadoria", extras.sem_escolha(instalar, self.m))
        self.aceitar()
        self.assertFalse(self.instalar()[0])
        self.assertEqual(self.criacoes(), [])

    def test_com_cofre_e_perguntado_e_o_sim_nao_alcanca(self):
        perguntas = []
        instalar.perguntar_sn = lambda p: perguntas.append(p) or False
        self.m["sim"] = True
        _mudo(extras.escolhidos, instalar, self.m, {"--sim"})
        self.assertTrue(any("curadoria" in p for p in perguntas))
        self.assertFalse(instalar.ler_estado()["extras"]["curadoria"]["aceito"])

    def test_tarefa_do_app_avisa_e_nao_e_tocada(self):
        antiga = os.path.join(instalar.CLAUDE, "scheduled-tasks", "curadoria-mensal-cofre")
        os.makedirs(antiga)
        instalar.gravar(os.path.join(antiga, "SKILL.md"), "tarefa do app\n")
        self.instalar()
        avisos = [x for t, x in instalar.PENDENCIAS
                  if t == "aviso" and "curadoria-mensal-cofre" in x]
        self.assertEqual(len(avisos), 1)
        self.assertIn("apague", avisos[0])
        self.assertEqual(instalar.ler(os.path.join(antiga, "SKILL.md")), "tarefa do app\n")

    def test_sem_tarefa_do_app_nao_avisa(self):
        self.instalar()
        self.assertEqual(instalar.PENDENCIAS, [])

    def test_status(self):
        self.aceitar()
        self.assertIn("curadoria dia 1 09:00 (pendente)", extras.linhas_status(instalar, self.m))
        self.instalar()
        self.assertIn("curadoria dia 1 09:00 (instalado)", extras.linhas_status(instalar, self.m))

    def test_status_sem_cofre_nao_lista(self):
        self.aceitar()
        self.m = dict(base.SEM_COFRE, forcar=False)
        self.assertEqual(extras.linhas_status(instalar, self.m), ["nenhum"])

    def test_remover_tira_do_agendador(self):
        self.instalar()
        _mudo(extras.remover_extras, instalar)
        self.assertEqual(self.agendadas, set())

    def test_remover_sem_ter_instalado_nao_roda_delete(self):
        self.aceitar()
        _mudo(extras.remover_extras, instalar)
        self.assertFalse([c for c in self.comandos if c[:2] == ["schtasks", "/Delete"]])

    def test_desligar_e_ligar(self):
        self.aceitar()
        self.instalar()
        _mudo(extras.tirar_extra, instalar, "curadoria")
        self.assertEqual(self.agendadas, set())
        _mudo(extras.religar_extra, instalar, self.m, "curadoria")
        self.assertEqual(self.agendadas, {"dev-ai-setup-curadoria"})

    def test_lancador_do_windows_so_com_claude_precisa_da_tarefa(self):
        self.m["ferramentas"] = {"claude"}
        self.assertFalse(extras.usa_lancador(instalar, self.m))
        self.aceitar()
        self.assertTrue(extras.usa_lancador(instalar, self.m))
        self.m["desligadas"] = {"curadoria"}
        self.assertFalse(extras.usa_lancador(instalar, self.m))


class OrdemNoAplicar(Tarefa):
    def test_lancador_e_script_existem_quando_a_tarefa_e_agendada(self):
        self.m["ferramentas"] = {"claude"}
        cfg = dict(instalar.CONFIG_PADRAO, vault=os.path.join(self.tmp, "cofre"))
        self.m.update(cofre=os.path.join(self.tmp, "cofre"), cfg=cfg, clientes={})
        self.aceitar()
        vistos = []
        criar = instalar.run

        def run(cmd, rotulo, timeout=600, env=None):
            if cmd[:2] == ["schtasks", "/Create"]:
                vistos.append((os.path.isfile(instalar.LANCADOR),
                               os.path.isfile(os.path.join(instalar.HOOKDIR, "curadoria.py"))))
            return criar(cmd, rotulo, timeout, env)
        instalar.run = run
        _mudo(instalar.aplicar, self.m)
        self.assertEqual(vistos, [(True, True)])


class TarefaMac(Tarefa):
    SISTEMA = "mac"

    def test_plist(self):
        plano = plataforma.agendar_mensal("curadoria", ["/k/executar.sh", "curadoria.py"], 1,
                                          "09:00", sistema="mac", agentes="/h/LaunchAgents")
        self.assertEqual(plano["arquivo"],
                         os.path.join("/h/LaunchAgents", "dev-ai-setup.curadoria.plist"))
        texto = plano["texto"]
        for trecho in ("<string>dev-ai-setup.curadoria</string>",
                       "<string>/k/executar.sh</string>", "<string>curadoria.py</string>",
                       "<key>Day</key>\n    <integer>1</integer>",
                       "<key>Hour</key>\n    <integer>9</integer>",
                       "<key>Minute</key>\n    <integer>0</integer>"):
            self.assertIn(trecho, texto)
        self.assertEqual(plano["comandos"], [["launchctl", "load", "-w", plano["arquivo"]]])

    def test_instala_grava_o_plist_carrega_e_remove(self):
        self.instalar()
        plist = os.path.join(instalar.LAUNCHAGENTS, "dev-ai-setup.curadoria.plist")
        self.assertIn(instalar.LANCADOR, instalar.ler(plist))
        self.assertEqual([c[:3] for c in self.comandos if c[:2] == ["launchctl", "load"]],
                         [["launchctl", "load", "-w"]])
        self.assertFalse(self.instalar()[0])
        _mudo(extras.remover_extras, instalar)
        self.assertFalse(os.path.isfile(plist))
        self.assertEqual(self.agendadas, set())


class TarefaLinux(Tarefa):
    SISTEMA = "linux"
    MARCA = "# dev-ai-setup:curadoria"

    def setUp(self):
        super().setUp()
        self.addCleanup(setattr, shutil, "which", shutil.which)
        shutil.which = lambda nome, *a, **kw: "/usr/bin/crontab" if nome == "crontab" else None

    def test_linha_do_crontab(self):
        plano = plataforma.agendar_mensal("curadoria", ["/k/executar.sh", "curadoria.py"], 1,
                                          "09:00", sistema="linux")
        self.assertEqual(plano["linha"], "0 9 1 * * /k/executar.sh curadoria.py " + self.MARCA)
        self.assertEqual(plano["marca"], self.MARCA)

    def test_acrescenta_uma_vez_e_preserva_o_resto(self):
        self.crontab = "30 2 * * * /bin/backup\n"
        self.instalar()
        self.assertEqual(self.crontab.count(self.MARCA), 1)
        self.assertIn("30 2 * * * /bin/backup", self.crontab)
        self.assertFalse(self.instalar()[0])
        self.assertEqual(self.crontab.count(self.MARCA), 1)

    def test_sem_o_comando_crontab_avisa_e_pula(self):
        self.addCleanup(setattr, shutil, "which", shutil.which)
        shutil.which = lambda nome, *a, **kw: None
        self.assertFalse(self.instalar()[0])
        self.assertEqual([c for c in self.comandos if c[0] == "crontab" and len(c) == 2
                          and c[1] != "-l"], [])
        self.assertTrue(any(t == "aviso" and "crontab" in x for t, x in instalar.PENDENCIAS))

    def test_sem_crontab_cria_com_a_linha(self):
        self.instalar()
        self.assertEqual(self.crontab.count(self.MARCA), 1)

    def test_funcoes_do_crontab_nao_duplicam(self):
        linha = "0 9 1 * * /k/executar.sh curadoria.py " + self.MARCA
        uma = plataforma.crontab_com("x\n", linha, self.MARCA)
        duas = plataforma.crontab_com(uma, linha, self.MARCA)
        self.assertEqual(uma, duas)
        self.assertEqual(plataforma.crontab_sem(duas, self.MARCA), "x\n")

    def test_remover_tira_so_a_linha_do_kit(self):
        self.crontab = "30 2 * * * /bin/backup\n"
        self.instalar()
        _mudo(extras.remover_extras, instalar)
        self.assertEqual(self.crontab, "30 2 * * * /bin/backup\n")


class DoctorTarefa(Tarefa):
    def grupo(self):
        import doctor
        return [i for i in doctor.extras(instalar, self.m) if i.nome.startswith("curadoria")]

    def test_aceita_e_ausente_no_agendador_e_falha(self):
        self.aceitar()
        (item,) = self.grupo()
        self.assertEqual(item.nivel, "FALHA")

    def lancador(self):
        instalar.gravar(instalar.LANCADOR, "@echo off"+chr(10))

    def test_presente_e_ok(self):
        self.aceitar()
        self.lancador()
        self.instalar()
        (item,) = self.grupo()
        self.assertEqual(item.nivel, "OK")

    def test_lancador_em_outro_caminho_e_aviso(self):
        self.aceitar()
        self.lancador()
        self.instalar()
        instalar.LANCADOR = os.path.join(self.tmp, "outro", "executar.cmd")
        self.lancador()
        (item,) = self.grupo()
        self.assertEqual(item.nivel, "AVISO")
        self.assertIn("--desligar=curadoria e depois --ligar=curadoria", item.correcao)

    def test_lancador_ausente_e_aviso(self):
        self.aceitar()
        self.instalar()
        (item,) = self.grupo()
        self.assertEqual(item.nivel, "AVISO")

    def test_so_le_do_agendador(self):
        self.aceitar()
        self.lancador()
        self.instalar()
        del self.comandos[:]
        self.grupo()
        self.assertTrue(self.comandos)
        self.assertTrue(all(c[:2] == ["schtasks", "/Query"] for c in self.comandos))

    def test_nao_aceita_nao_entra(self):
        self.assertEqual(self.grupo(), [])

    def test_sem_cofre_nao_entra(self):
        self.aceitar()
        self.m = dict(base.SEM_COFRE, forcar=False)
        self.assertEqual(self.grupo(), [])


@unittest.skipUnless(os.environ.get("DEV_AI_SETUP_REDE") == "1",
                     "rede: rode com DEV_AI_SETUP_REDE=1")
class ExtrasDeVerdade(unittest.TestCase):
    def test_cada_skill_existe_no_commit_fixado(self):
        import shutil
        tmp = tempfile.mkdtemp()
        tars = {}
        try:
            for e in extras.ler_manifesto(instalar):
                if e["tipo"] != "skill":
                    continue
                chave = (e["repo"], e["commit"])
                if chave not in tars:
                    tars[chave] = extras.baixar(*chave)
                destino = os.path.join(tmp, e["nome"])
                extras.extrair_pasta(tars[chave], e["caminho"], destino)
                extras.copiar_licenca(tars[chave], destino)
                self.assertTrue(os.path.isfile(os.path.join(destino, "SKILL.md")), e["id"])
                self.assertTrue(any(os.path.isfile(os.path.join(destino, n))
                                    for n in extras.LICENCAS), e["id"])
        finally:
            for t in tars.values():
                os.remove(t)
            shutil.rmtree(tmp, ignore_errors=True)


def tearDownModule():
    base.conferir_maquina()


if __name__ == "__main__":
    unittest.main()
