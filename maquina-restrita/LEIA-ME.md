# Máquina restrita: passo a passo

Para máquina de cliente com Windows em que a política bloqueia o Python e a execução de scripts, e
o Copilot é a única IA liberada. Nada aqui usa Python, Obsidian ou script. Se a máquina aceita
script PowerShell, use antes o [`guia/copilot-sem-python.md`](../guia/copilot-sem-python.md).

**Baixe o repositório inteiro**, não só esta pasta: o roteiro copia regras e modelos de `cofre/`,
`agentes/` e `copilot/`.

| Arquivo | Para quê |
|---|---|
| `LEIA-ME.md` | este passo a passo |
| [`ATUALIZAR.md`](ATUALIZAR.md) | atualizar a máquina que já tem o kit e um cofre, sem perder notas |
| [`INSTALACAO-MANUAL.md`](INSTALACAO-MANUAL.md) | instalar o kit sem script, pelo Copilot ou à mão |
| [`ESTUDO-MAQUINA.md`](ESTUDO-MAQUINA.md) | diagnosticar a máquina, ajustar e medir o ganho do segundo cérebro |
| [`comandos.txt`](comandos.txt) | os comandos da instalação, para copiar no Bloco de Notas |
| [`testar-rede-proxy.txt`](testar-rede-proxy.txt) | teste de rede pelo proxy do Windows |
| [`testar-rede.txt`](testar-rede.txt) | o mesmo teste sem proxy |
| [`hooks-sem-script.json`](hooks-sem-script.json) | os hooks do segundo cérebro, com o comando dentro do JSON |

**Por onde começar**

- **Kit ainda não instalado:** faça os passos 1 e 2, siga o `INSTALACAO-MANUAL.md` e volte ao passo 5.
- **Kit ou cofre já instalado:** não exclua nada. Faça os passos 1 a 3 e siga o [`ATUALIZAR.md`](ATUALIZAR.md)
  no lugar dos passos 4 e 5.

**Não consegue copiar de outro computador para esta máquina?** Se ela abre o GitHub, abra este
arquivo no navegador dela e copie os prompts de lá.

Rode os comandos de terminal na pasta raiz do repositório. Nos exemplos, troque
`D:/segundo-cerebro` pelo caminho do seu cofre.

## 1. Atualizar o kit

```powershell
git pull
```

Sem git, baixe o zip da `main` do repositório e extraia numa **pasta nova**: por cima da antiga
sobrariam arquivos que mudaram de lugar. Confira se chegou (deve responder `True`):

```powershell
Test-Path .\maquina-restrita\LEIA-ME.md
```

## 2. Preparar o VS Code

Crie as pastas que o Copilot vai usar:

```powershell
New-Item -ItemType Directory -Force "$env:USERPROFILE\estudo-copilot", "$env:USERPROFILE\.copilot", "$env:USERPROFILE\.agents"
```

Abra a pasta do repositório no VS Code e, em **File > Add Folder to Workspace...**, adicione:

- `%USERPROFILE%\.copilot`
- `%USERPROFILE%\.agents`
- `%USERPROFILE%\estudo-copilot`
- a pasta do cofre

Salve em **File > Save Workspace As...**, fora do repositório.

## 3. Fase 1: diagnóstico

No Chat, em modo **Agent**, envie:

```text
Siga o arquivo maquina-restrita/ESTUDO-MAQUINA.md do workspace, só a Fase 1. Pare no fim dela.
COFRE = D:/segundo-cerebro
Já confirmado como bloqueado: Python, Obsidian e Context7.
```

- Leia cada comando antes de aprovar.
- O Teste 6 é seu: ver no VS Code se há modo Agent e se a seção de MCP aparece.
- O resultado fica em `estudo-copilot\diagnostico.md`.

## 4. Fase 2: ajuste

```text
Siga a Fase 2 do maquina-restrita/ESTUDO-MAQUINA.md, usando o diagnostico.md. Mostre o antes e o depois de cada arquivo e espere o meu sim.
```

O ajuste mais importante é o dos hooks sem script (Passo 3a do `INSTALACAO-MANUAL.md`).

## 5. Testar os hooks

Feche **todas** as janelas do VS Code, abra de novo e, numa conversa nova, envie:

```text
Sem abrir arquivo nem usar ferramenta: o bloco <segundo-cerebro> está no seu contexto? Quais índices ele lista?
```

- **Citou os seis índices:** funcionou.
- **Não citou:** veja o erro no painel **Output**. Se a organização desligou os hooks, não contorne:
  apague `%USERPROFILE%\.copilot\hooks\segundo-cerebro.json` e fique só com as instruções.

**Pode parar aqui.** A máquina já está ajustada; a Fase 3 só mede o ganho.

## 6. Fase 3: medição (opcional)

Precisa da CLI do Copilot; o diagnóstico mostra se ela existe. São 30 execuções: veja o custo no
início da Fase 3 e confira a sua cota.

1. Peça a montagem:

   ```text
   Siga só o item 3.1 da Fase 3 do maquina-restrita/ESTUDO-MAQUINA.md. Não execute as tarefas.
   ```

2. Digite os três comandos `git` que ele pedir.
3. No item **3.2**, cole no PowerShell a linha do **ensaio** e, em seguida, a linha que executa.
4. Se der certo, cole a linha da **medição completa** e, de novo, a que executa.
5. Cole a linha do item **3.3**, que monta a tabela, e resolva os casos marcados `LER`.
6. Compare com a tabela de decisão do item **3.4**.

## O que levar para fora da máquina

Só a tabela do `diagnostico.md` e a do `resultado.csv`, e só se as regras do cliente permitirem.
Tire antes usuário, nome da máquina e endereço de proxy.
