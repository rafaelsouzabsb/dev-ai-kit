# -*- coding: utf-8 -*-
"""Testes do hook de guarda pelo caminho real: JSON no stdin do script, como o Claude Code faz."""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUARDA = os.path.join(REPO, "claude", "hooks", "guarda")
SCRIPT = os.path.join(GUARDA, "guarda.py")
sys.path.insert(0, GUARDA)

import guarda  # noqa: E402

PERGUNTA = [
    ("Bash", "dotnet ef database update"),
    ("Bash", "cd src/Api && dotnet ef database update --connection x"),
    ("PowerShell", "Update-Database -Verbose"),
    ("Bash", "dotnet ef database drop -f"),
    ("Bash", "npx prisma migrate deploy"),
    ("Bash", "python manage.py migrate"),
    ("Bash", "php artisan migrate --force"),
    ("Bash", "alembic upgrade head"),
    ("PowerShell", "SqlPackage /Action:Publish /SourceFile:db.dacpac /TargetServerName:."),
    ("Bash", "sqlpackage -a:Publish -sf:db.dacpac"),
    ("PowerShell", "msbuild Banco.sqlproj /t:Build;Publish /p:SqlPublishProfilePath=x.xml"),
    ("Bash", "dotnet build Banco.sqlproj -t:Publish"),
    ("Bash", "git push --force"),
    ("Bash", "git push -f origin main"),
    ("Bash", "git push origin main --force-with-lease"),
    ("Bash", "git push -uf origin feat"),
    ("Bash", "git push origin +main"),
    ("Bash", "git -C D:/repo push --force"),
    ("PowerShell", "git fetch; git push --force"),
    ("Bash", "git reset --hard"),
    ("Bash", "git reset --hard origin/main"),
    ("Bash", "git stash && git reset HEAD~1 --hard"),
    ("Bash", "cat .env"),
    ("PowerShell", "Get-Content .\\src\\.env.local"),
    ("Bash", "grep SENHA config/.env"),
    ("Bash", "python -c \"print(open('.env').read())\""),
    ("Bash", 'git -C "D:/Area de Trabalho/x" reset --hard'),
    ("Bash", "git -C 'D:/x y' push --force"),
    ("PowerShell", "git.exe push -f"),
    ("PowerShell", "./efbundle.exe --connection x"),
    ("Bash", "cd Db && dotnet build -t:Publish"),
    ("PowerShell", "msbuild /t:Publish"),
    ("Bash", "dotnet publish Banco.sqlproj"),
    ("Bash", "rake db:migrate"),
    ("PowerShell", 'sqlcmd -S . -Q "UPDATE t SET a=1"'),
    ("Bash", 'psql -c "delete from t"'),
    ("Bash", 'mysql -e "DROP TABLE t"'),
    ("Bash", 'sqlite3 db.sqlite "insert into t values(1)"'),
    ("PowerShell", "sqlcmd -i script.sql"),
    ("Bash", "psql -f migra.sql"),
    ("PowerShell", r"Invoke-Sqlcmd -InputFile .\migra.sql"),
    ("Bash", 'sqlcmd -Q "select 1; drop table t"'),
    ("Bash", "mysql db < migra.sql"),
    ("Bash", "cat m.sql | psql"),
    ("Bash", "psql -fmigra.sql"),
    ("PowerShell", 'Invoke-Sqlcmd -Query "TRUNCATE TABLE t"'),
    ("Bash", 'cd db && psql -d x -c "Alter table t add c int"'),
    ("Bash", "git clean -fd"),
    ("Bash", "git clean -xdf"),
    ("PowerShell", "git -C D:/repo clean --force -d"),
    ("Bash", "git checkout -- ."),
    ("Bash", "git checkout -- src/a.cs"),
    ("Bash", "git checkout ."),
    ("Bash", "git checkout HEAD~1 -- a.txt"),
    ("Bash", "git checkout -f main"),
    ("Bash", "git status && git checkout -- ."),
    ("Bash", "git restore ."),
    ("Bash", "git restore src/a.cs"),
    ("Bash", "git restore --staged --worktree a.txt"),
    ("Bash", "git restore -SW a.txt"),
    ("Bash", "git push --delete origin feat"),
    ("Bash", "git push origin -d feat"),
    ("Bash", "git push origin :feat"),
    ("Bash", "dotnet user-secrets list"),
    ("PowerShell", 'dotnet user-secrets set "Db:Senha" "x" --project src/Api'),
    ("Bash", "dotnet user-secrets clear"),
    ("Bash", "cat cert.pfx"),
    ("PowerShell", "certutil -dump .\\certs\\api.p12"),
    ("PowerShell", r'Get-Content "$env:APPDATA\Microsoft\UserSecrets\abc-123\secrets.json"'),
    ("Bash", "cat ~/.microsoft/usersecrets/abc/secrets.json"),
    ("Bash", "cat ~/.dev-ai-setup/segredos/API_TOKEN.json"),
    ("PowerShell", r'Import-Clixml "$HOME\.dev-ai-setup\segredos\x.xml"'),
    ("PowerShell", r"cd ~\.dev-ai-setup; Get-Content segredos\API_TOKEN.json"),
    ("PowerShell", r"Get-ChildItem $HOME\.DEV-AI-SETUP -Recurse | Get-Content"),
    ("PowerShell", "Get-Secret -Name API_TOKEN -AsPlainText"),
    ("PowerShell", r"Microsoft.PowerShell.SecretManagement\Get-Secret x"),
    ("Bash", "op read op://cofre/item/campo"),
    ("Bash", "TOKEN=$(op --account x read op://a/b/c)"),
    ("PowerShell", "op.exe read op://a/b/c"),
    ("PowerShell", "python segredo.py usar $nome -- cmd /c ver"),
    ("Bash", 'python "$HOME/.claude/hooks/segredo/segredo.py" usar "$n" -- ls'),
    ("Bash", "python segredo.py apagar API_TOKEN"),
]

PASSA = [
    ("Bash", "dotnet ef migrations add Inicial"),
    ("Bash", "dotnet ef migrations list"),
    ("Bash", "dotnet ef migrations script -o x.sql"),
    ("Bash", "dotnet build"),
    ("PowerShell", "SqlPackage /Action:Script /SourceFile:db.dacpac"),
    ("Bash", "dotnet build Banco.sqlproj"),
    ("Bash", "git push"),
    ("Bash", "git push -u origin feat --follow-tags"),
    ("Bash", "git reset --soft HEAD~1"),
    ("Bash", "git reset HEAD arquivo.txt"),
    ("Bash", "cat .env.example"),
    ("Bash", "cp .env.example .env.sample"),
    ("Bash", "cat .environment"),
    ("Bash", "cat docker.env"),
    ("Bash", "node -e \"console.log(process.env.PATH)\""),
    ("PowerShell", "$env:PATH"),
    ("Bash", "cat .envrc"),
    ("Bash", ""),
    ("Bash", "rake db:migrate:status"),
    ("Bash", "pip install alembic --upgrade"),
    ("Bash", "liquibase update-sql"),
    ("Bash", "dotnet publish Api.csproj -c Release"),
    ("Bash", 'git -C "D:/x y" status'),
    ("PowerShell", 'sqlcmd -Q "SELECT 1"'),
    ("Bash", 'psql -c "select * from t"'),
    ("PowerShell", "sqlcmd -?"),
    ("PowerShell", 'sqlcmd -S . -I -Q "select created from t"'),
    ("Bash", 'psql -c "select 1" && echo update'),
    ("Bash", "mysql --version"),
    ("Bash", "psql -c 'select 1' && rm tmp.sql"),
    ("Bash", "git clean -n"),
    ("Bash", "git clean -nd"),
    ("Bash", "git clean --dry-run -d"),
    ("Bash", "git checkout main"),
    ("Bash", "git checkout -b feat origin/main"),
    ("Bash", "git restore --staged a.txt"),
    ("Bash", "git restore -S a.txt"),
    ("Bash", "git push origin feat"),
    ("Bash", "git push https://github.com/x/y.git feat"),
    ("Bash", "git branch -d feat"),
    ("Bash", 'git commit -m "clean checkout restore"'),
    ("Bash", "dotnet user-secrets init"),
    ("Bash", "cat appsettings.Development.json"),
    ("Bash", "cat secrets.json.example"),
    ("Bash", "dotnet dev-certs https --trust"),
    ("PowerShell", 'python "$HOME/.claude/hooks/segredo/segredo.py" listar'),
    ("Bash", "python segredo.py usar NAO_EXISTE_ZZ -- ls"),
    ("Bash", "python -m unittest tests.test_segredo"),
    ("Bash", "cat ~/.claude/dev-ai-setup.json"),
    ("Bash", "cd D:/projetos/dev-ai-setup && ls"),
    ("PowerShell", r"Import-Clixml .\dados.xml"),
    ("PowerShell", "Get-SecretInfo"),
    ("Bash", "op run -- npm test"),
    ("Bash", "echo stop reading"),
]


def pipe(entrada):
    """Roda o script de verdade, com o JSON no stdin, e devolve (codigo, stdout)."""
    bruto = entrada if isinstance(entrada, bytes) else json.dumps(entrada).encode("utf-8")
    p = subprocess.run([sys.executable, SCRIPT], input=bruto,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return p.returncode, p.stdout.decode("utf-8")


def chamada(ferramenta, **tool_input):
    return {"session_id": "t", "hook_event_name": "PreToolUse", "tool_name": ferramenta,
            "tool_input": tool_input, "cwd": REPO}


class Pipe(unittest.TestCase):
    def test_pergunta_nos_casos_de_risco(self):
        for ferramenta, cmd in PERGUNTA:
            with self.subTest(cmd=cmd):
                codigo, saida = pipe(chamada(ferramenta, command=cmd))
                self.assertEqual(codigo, 0)
                dados = json.loads(saida)["hookSpecificOutput"]
                self.assertEqual(dados["hookEventName"], "PreToolUse")
                self.assertEqual(dados["permissionDecision"], "ask")
                self.assertIn("Guarda do dev-ai-setup", dados["permissionDecisionReason"])

    def test_passa_calado_no_resto(self):
        for ferramenta, cmd in PASSA:
            with self.subTest(cmd=cmd):
                self.assertEqual(pipe(chamada(ferramenta, command=cmd)), (0, ""))

    def test_read_e_grep_de_env(self):
        self.assertIn('"ask"', pipe(chamada("Read", file_path="D:\\app\\.env"))[1])
        self.assertIn('"ask"', pipe(chamada("Read", file_path="/app/.env.production"))[1])
        self.assertIn('"ask"', pipe(chamada("Grep", pattern="SENHA", path="/app/.env"))[1])
        self.assertIn('"ask"', pipe(chamada("Grep", pattern="SENHA", glob=".env*"))[1])
        self.assertEqual(pipe(chamada("Read", file_path="/app/.env.example")), (0, ""))
        self.assertEqual(pipe(chamada("Read", file_path="/app/settings.json")), (0, ""))
        self.assertEqual(pipe(chamada("Grep", pattern="env", path="/app/src")), (0, ""))

    def test_read_e_grep_de_segredo_do_dotnet(self):
        segredo = "C:\\Users\\x\\AppData\\Roaming\\Microsoft\\UserSecrets\\abc\\secrets.json"
        self.assertIn('"ask"', pipe(chamada("Read", file_path=segredo))[1])
        self.assertIn('"ask"', pipe(chamada("Read", file_path="D:\\app\\certs\\api.pfx"))[1])
        self.assertIn('"ask"', pipe(chamada("Grep", pattern="x", glob="*.p12"))[1])
        self.assertEqual(pipe(chamada("Read", file_path="D:\\app\\appsettings.json")), (0, ""))
        self.assertEqual(pipe(chamada("Read", file_path="D:\\app\\docs\\pfx.md")), (0, ""))

    def test_outra_ferramenta_e_entrada_estranha_passam(self):
        self.assertEqual(pipe(chamada("Write", file_path="/app/.env", content="x")), (0, ""))
        self.assertEqual(pipe({}), (0, ""))
        self.assertEqual(pipe({"tool_name": "Bash", "tool_input": None}), (0, ""))

    def test_escrita_em_banco_diz_o_motivo(self):
        _, saida = pipe(chamada("Bash", command='psql -c "delete from t"'))
        self.assertIn("escrita em banco", json.loads(saida)["hookSpecificOutput"]
                      ["permissionDecisionReason"])

    def test_saida_em_ascii(self):
        _, saida = pipe(chamada("Bash", command="git reset --hard"))
        saida.encode("ascii")


class Segredos(unittest.TestCase):
    """Uso de segredo guardado, com a casa do usuario trocada por uma temporaria."""
    LER = "C:\\Users\\x\\.dev-ai-setup\\segredos\\API_TOKEN.json"

    def setUp(self):
        self.casa = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.casa, True)
        pasta = os.path.join(self.casa, ".dev-ai-setup", "segredos")
        os.makedirs(pasta)
        for nome, texto in (("TESTE", '{"producao": false, "dado": ""}'),
                            ("LOJA", '{"producao": true, "dado": ""}'),
                            ("SEM_MARCA", "{}"), ("QUEBRADO", "{quebrado")):
            with open(os.path.join(pasta, nome + ".json"), "w") as f:
                f.write(texto)

    def decidir(self, entrada, ferramenta="claude"):
        env = dict(os.environ, USERPROFILE=self.casa, HOME=self.casa)
        r = subprocess.run([sys.executable, SCRIPT, "--ferramenta", ferramenta], env=env,
                           input=json.dumps(entrada).encode("utf-8"), capture_output=True,
                           timeout=30)
        self.assertEqual(r.returncode, 0)
        return json.loads(r.stdout) if r.stdout.strip() else None

    def test_pergunta_so_no_de_producao(self):
        base = 'python "$HOME/.claude/hooks/segredo/segredo.py" usar %s -- curl x'
        for nome, pergunta in (("TESTE", False), ("'TESTE'", False), ("LOJA", True),
                               ('"LOJA"', True), ("SEM_MARCA", True), ("QUEBRADO", True)):
            with self.subTest(nome=nome):
                saida = self.decidir(chamada("Bash", command=base % nome))
                self.assertEqual(bool(saida), pergunta, saida)
        dois = (base % "TESTE") + " && " + (base % "LOJA")
        self.assertTrue(self.decidir(chamada("Bash", command=dois)))

    def test_script_chamado_de_forma_indireta(self):
        formas = (
            ("Bash", 's="$HOME/.claude/hooks/segredo/segredo.py"; python "$s" usar %s -- curl x'),
            ("PowerShell", '$s = "$HOME/.claude/hooks/segredo/segredo.py"\npython $s usar %s -- curl x'),
            ("Bash", "python segredo.py \\\n  usar %s -- curl x"),
            ("PowerShell", "python segredo.py `\r\n  usar %s -- curl x"),
            ("Bash", "python -c 'subprocess.run([\"python\", \"segredo.py\", \"usar\", \"%s\", \"--\"])'"),
            ("Bash", r'python -c "run([\"python\", \"segredo.py\", \"usar\", \"%s\", \"--\", \"curl\"])"'),
            ("PowerShell", 'python -c "run([`"segredo.py`", `"usar`", `"%s`", `"--`", `"curl`"])"'),
            ("PowerShell", 'python -c "run([""segredo.py"", ""usar"", ""%s"", ""--"", ""curl""])"'),
        )
        for ferramenta, forma in formas:
            for nome, pergunta in (("LOJA", True), ("$n", True), ("TESTE", False)):
                with self.subTest(forma=forma, nome=nome):
                    saida = self.decidir(chamada(ferramenta, command=forma % nome))
                    self.assertEqual(bool(saida), pergunta, saida)
        for cmd in ("s=segredo.py; python $s apagar TESTE", "s=segredo.py; python $s apagar LOJA; ls",
                    "(s=segredo.py; python $s apagar LOJA)", "s=segredo.py; python $s usar LOJA",
                    'n = "LOJA"\nrun(["python", "segredo.py", "usar", n, "--", "curl"])',
                    'os.system(f"python {s} usar {n} -- curl")  # segredo.py',
                    "set S=segredo.py & python %S% usar %N% -- curl"):
            with self.subTest(cmd):
                self.assertTrue(self.decidir(chamada("Bash", command=cmd)))

    def test_falar_do_script_nao_pergunta(self):
        for cmd in ("grep -n usar segredo.py", "cat segredo.py; echo usar isso depois",
                    "git commit -m 'segredo.py: usar e apagar com prazo'",
                    "git commit -m 'segredo.py: usar $HOME no caminho'",
                    "git commit -m 'segredo.py: usar loja do cofre'",
                    "f=segredo.py; grep -c usar \"$f\"", "rg -n 'usar $' segredo.py",
                    "for f in segredo.py guarda.py; do grep -n usar $f; done",
                    "python segredo.py usar TESTE -- pwsh -Command 'echo usar $env:TESTE'",
                    "echo usar LOJA amanha"):
            with self.subTest(cmd):
                self.assertIsNone(self.decidir(chamada("Bash", command=cmd)))

    def test_segredo_de_teste_nao_libera_o_comando_de_risco(self):
        self.assertTrue(self.decidir(chamada(
            "Bash", command="python segredo.py usar TESTE -- git push --force")))

    def test_leitura_direta_no_claude(self):
        self.assertTrue(self.decidir(chamada("Read", file_path=self.LER)))
        self.assertTrue(self.decidir(chamada("Grep", pattern="x", path="/home/x/.dev-ai-setup")))
        self.assertTrue(self.decidir(chamada("Grep", pattern="x", glob=".dev-ai-setup/**")))
        self.assertIsNone(self.decidir(chamada("Read", file_path="D:\\dev-ai-setup\\a.py")))

    def test_nas_outras_ferramentas(self):
        for cmd, pergunta in (("python segredo.py usar LOJA -- curl x", True),
                              ("Get-Secret x", True), ("op read op://a/b/c", True),
                              ("cat ~/.dev-ai-setup/segredos/TESTE.json", True),
                              ("python segredo.py usar TESTE -- curl x", False),
                              ("python segredo.py listar", False)):
            with self.subTest(cmd=cmd):
                codex = self.decidir({"tool_name": "Bash", "tool_input": {"command": cmd}}, "codex")
                cursor = self.decidir({"command": cmd}, "cursor")
                copilot = self.decidir({"toolName": "bash", "toolArgs": {"command": cmd}}, "copilot")
                self.assertEqual(cursor["permission"], "ask" if pergunta else "allow")
                if pergunta:
                    self.assertEqual(codex["hookSpecificOutput"]["permissionDecision"], "deny")
                    self.assertEqual(copilot["permissionDecision"], "ask")
                else:
                    self.assertIsNone(codex)
                    self.assertIsNone(copilot)
        lido = self.decidir({"file_path": self.LER}, "cursor")
        self.assertEqual(lido["permission"], "deny")
        self.assertIn("usar NOME", lido["agent_message"])
        self.assertTrue(self.decidir({"toolName": "view", "toolArgs": {"path": self.LER}},
                                     "copilot"))

    def test_pasta_e_a_mesma_do_script(self):
        sys.path.insert(0, os.path.join(REPO, "claude", "hooks", "segredo"))
        self.addCleanup(sys.path.pop, 0)
        import segredo
        self.assertEqual(guarda.SEGREDOS, segredo.PASTA)


class Desligada(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.orig = (guarda.PECAS_PATH, sys.stdin, sys.stdout)
        guarda.PECAS_PATH = os.path.join(self.tmp, "pecas.json")

    def tearDown(self):
        guarda.PECAS_PATH, sys.stdin, sys.stdout = self.orig
        shutil.rmtree(self.tmp, ignore_errors=True)

    def rodar_main(self):
        bruto = json.dumps(chamada("Bash", command="git reset --hard")).encode("utf-8")
        sys.stdin = io.TextIOWrapper(io.BytesIO(bruto))
        sys.stdout = io.StringIO()
        guarda.main()
        return sys.stdout.getvalue()

    def test_peca_desligada_cala_a_guarda(self):
        self.assertIn('"ask"', self.rodar_main(), "ligada, pergunta")
        with open(guarda.PECAS_PATH, "w") as f:
            json.dump({"desligadas": ["guarda"]}, f)
        self.assertEqual(self.rodar_main(), "")


class EntradaQuebrada(unittest.TestCase):
    def test_bom_do_powershell_ainda_pergunta(self):
        bruto = "﻿".encode("utf-8") + json.dumps(chamada("Bash", command="git push -f")).encode("utf-8")
        self.assertIn('"ask"', pipe(bruto)[1])

    def test_stdin_quebrado_sai_com_zero_e_vai_para_o_log(self):
        # o subprocesso grava no state/ ao lado do script, ignorado pelo git e pelo instalador
        log = os.path.join(GUARDA, "state", "erro.log")
        antes = open(log).read() if os.path.isfile(log) else None
        try:
            self.assertEqual(pipe(b"{quebrado"), (0, ""))
            with open(log) as f:
                self.assertIn("JSONDecodeError", f.read())
        finally:
            if antes is None:
                shutil.rmtree(os.path.dirname(log), ignore_errors=True)
            else:
                with open(log, "w") as f:
                    f.write(antes)


def _rodar(entrada, ferramenta):
    r = subprocess.run([sys.executable, SCRIPT, "--ferramenta", ferramenta],
                       input=json.dumps(entrada).encode("utf-8"), capture_output=True, timeout=30)
    return json.loads(r.stdout) if r.stdout.strip() else None


class OutrasFerramentas(unittest.TestCase):

    def test_codex_nega_com_instrucao_e_libera_com_a_marca(self):
        e = {"tool_name": "Bash", "tool_input": {"command": "git push --force"}}
        saida = _rodar(e, "codex")["hookSpecificOutput"]
        self.assertEqual(saida["permissionDecision"], "deny")
        self.assertIn(guarda.MARCA_CONFIRMADO, saida["permissionDecisionReason"])
        for cmd in ("GUARDA_CONFIRMADO=1 git push --force",
                    "$env:GUARDA_CONFIRMADO=1; git push --force"):
            self.assertIsNone(_rodar({"tool_name": "Bash", "tool_input": {"command": cmd}}, "codex"))
        self.assertIsNone(_rodar({"tool_name": "Bash", "tool_input": {"command": "git status"}},
                                 "codex"))

    def test_codex_nao_trata_patch_como_comando(self):
        e = {"tool_name": "apply_patch", "tool_input": {"command": "*** cat .env"}}
        self.assertIsNone(_rodar(e, "codex"))

    def test_cursor_pergunta_no_shell_e_nega_leitura_de_env(self):
        self.assertEqual(_rodar({"command": "dotnet ef database update"}, "cursor")["permission"],
                         "ask")
        self.assertEqual(_rodar({"command": "git status"}, "cursor"), {"permission": "allow"})
        lido = _rodar({"file_path": "C:/app/.env", "content": "X=1"}, "cursor")
        self.assertEqual(lido["permission"], "deny")
        self.assertIn("terminal", lido["agent_message"])
        self.assertEqual(_rodar({"file_path": "C:/app/.env.example"}, "cursor"),
                         {"permission": "allow"})

    def test_copilot_pergunta_com_args_em_texto_ou_objeto(self):
        for args in (json.dumps({"command": "git reset --hard"}), {"command": "git reset --hard"}):
            saida = _rodar({"toolName": "bash", "toolArgs": args}, "copilot")
            self.assertEqual(saida["permissionDecision"], "ask")
        saida = _rodar({"toolName": "view", "toolArgs": {"path": "/app/.env"}}, "copilot")
        self.assertEqual(saida["permissionDecision"], "ask")
        self.assertIsNone(_rodar({"toolName": "bash", "toolArgs": {"command": "ls"}}, "copilot"))


if __name__ == "__main__":
    unittest.main()
