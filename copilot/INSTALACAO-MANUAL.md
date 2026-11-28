# Instalação manual no Copilot, sem script

Roteiro para máquina de cliente em que a política bloqueia o Python **e** a execução
de scripts PowerShell, de modo que nem o `instalar.py` nem o `instalar-copilot.ps1`
rodam. Aqui nada é script: os arquivos são criados pelo próprio Copilot (modo Agent do
VS Code) ou à mão, pelo Explorer e pelo VS Code.

O resultado é o mesmo do `instalar-copilot.ps1`, menos o que depende de programa que a
política bloqueia (ver a análise).

- **Parte 1** é para você: análise do que dá e do que não dá para instalar, e os
  testes que confirmam.
- **Parte 2** prepara o VS Code para o Copilot poder gravar os arquivos.
- **Parte 3** é para o Copilot executar, passo a passo.
- **Parte 4** é a alternativa à mão, sem o agente.

---

## Parte 1. Análise prévia

### Por que o script falhou e o que isso não bloqueia

A `ExecutionPolicy` (e o AppLocker, quando há) barram **arquivos de script**: `.ps1`,
`.py`. Ela não barra:

- comando digitado no terminal, um por vez;
- arquivo criado ou editado pelo VS Code ou pelo Copilot;
- arquivo de texto e JSON lido pelo Copilot, que é tudo o que o kit instala para ele.

Então quase todo o kit entra. O que fica de fora é o que **executa** algo.

### Peça por peça

| Peça | O que é | Depende de | Nesta máquina |
|---|---|---|---|
| Regras de trabalho e de código | `~/.copilot/copilot-instructions.md` (CLI) e `~/.copilot/instructions/dev-ai-setup.instructions.md` (VS Code) | só arquivo | **Sim** |
| Segundo cérebro: cofre e `_SISTEMA` | pastas, índices, protocolo e modelos | só arquivo | **Sim**, cofre novo e vazio |
| Segundo cérebro: leitura no início e registro no fim | as regras mandam o agente ler os índices e registrar | só arquivo | **Sim, por instrução.** Depende de o agente obedecer; nada cobra |
| Hooks do segundo cérebro (`sessionStart`, `agentStop`) | injetam os índices e cobram o registro | Python, ou script PowerShell | **Não.** Os dois estão bloqueados |
| `/demanda` | skill de triagem de tamanho da demanda | só arquivo | **Sim** |
| Agente `qa` | valida a entrega no navegador | Playwright MCP, que precisa de Node (`npx`) | **Só com Node.** Sem ele, não instale o agente: ele não teria navegador |
| Playwright MCP | navegador para o agente | Node (`npx`) e a política de MCP da organização | **Teste 3 e 6** |
| Context7 MCP | documentação de biblioteca pela internet | acesso a `mcp.context7.com` e a política de MCP | **Teste 5 e 6.** Envia as perguntas para um serviço externo: confira se a política do cliente permite |
| MarkItDown MCP | converte documento em Markdown | Python | **Não** |
| Commit sem atribuição | `includeCoAuthoredBy: false` e `git.addAICoAuthor: off` | só configuração | **Sim** |
| Superpowers | skills de processo | CLI do Copilot (`copilot plugin install`) | **Só com a CLI.** O `copilot` que o VS Code põe no PATH é um atalho e não serve |
| Versionamento do cofre | `git init` no cofre | git | **Só com git** |
| Obsidian | visualizar o cofre | instalação de programa | Opcional. As notas são Markdown e abrem no VS Code |

### Testes

Rode no terminal do VS Code, **digitando um comando por vez** (comando digitado não é
script). Anote as respostas: elas decidem o que entra na Parte 3.

**Teste 1.** Modo de linguagem do PowerShell. `FullLanguage` é o normal;
`ConstrainedLanguage` indica AppLocker ou WDAC, e aí só a Parte 3 (pelo agente) ou a
Parte 4 (à mão) funcionam.

```powershell
$ExecutionContext.SessionState.LanguageMode
```

**Teste 2.** Política de script. Valor em `MachinePolicy` ou `UserPolicy` vem de GPO e
vence o `-ExecutionPolicy Bypass`.

```powershell
Get-ExecutionPolicy -List
```

**Teste 3.** Programas disponíveis. `npx` decide o Playwright e o `qa`; `git`, o
versionamento do cofre; `copilot` fora da pasta `copilot-shim`, o Superpowers.

```powershell
Get-Command node, npx, git, copilot -All -ErrorAction SilentlyContinue | Select-Object Name, Source
```

**Teste 4.** Escrita na pasta do usuário, onde o Copilot lê a configuração:

```powershell
New-Item -ItemType Directory -Force "$env:USERPROFILE\.copilot\instructions"
```

**Teste 5.** Acesso ao Context7. `TcpTestSucceeded : True` indica que a rede deixa
passar; proxy corporativo pode ainda barrar depois.

```powershell
Test-NetConnection mcp.context7.com -Port 443
```

**Teste 6.** Política do Copilot na organização, pelo VS Code:

1. No Chat, o seletor de modo mostra **Agent**? Sem ele, a Parte 3 não roda: vá para a
   Parte 4.
2. No modo Agent, o ícone de ferramentas (**Configure Tools**) mostra a seção de MCP?
   Sem ela, a organização desligou MCP: Playwright, Context7 e o `qa` ficam de fora.
3. Em **Settings**, procure `chat.mcp` e `chat.agent`. Configuração com o aviso
   "managed by your organization" não pode ser mudada por você.

### Resultado esperado mais provável

Com Python e scripts bloqueados, o normal é sobrar: regras, cofre com `_SISTEMA`,
`/demanda`, commit sem atribuição e, se houver Node e MCP liberado, Playwright, `qa` e
Context7. Ficam de fora: hooks, MarkItDown e, sem a CLI, o Superpowers.

---

## Parte 2. Preparar o VS Code

O Copilot em modo Agent edita com segurança o que está **dentro do workspace**. Por isso,
monte um workspace com as pastas de destino:

1. Abra o clone do `dev-ai-setup` no VS Code e atualize com `git pull`.
2. Crie as pastas de destino, se faltarem (Explorer do Windows ou o comando do Teste 4):
   - `%USERPROFILE%\.copilot`
   - `%USERPROFILE%\.agents`
   - a pasta do cofre (exemplo: `D:\segundo-cerebro`)
3. **File > Add Folder to Workspace...** e adicione as três.
4. **File > Save Workspace As...** e salve fora do repositório (exemplo:
   `%USERPROFILE%\dev-ai-setup.code-workspace`).

---

## Parte 3. Roteiro para o Copilot (modo Agent)

Abra o Chat em modo **Agent** e envie, trocando os valores entre `< >`:

```text
Siga a "Parte 3" do arquivo copilot/INSTALACAO-MANUAL.md do workspace.
COFRE = <D:/segundo-cerebro>
CLIENTES = <nome-do-cliente>
Resultado dos testes da Parte 1: npx <sim|não>, git <sim|não>, CLI do copilot <sim|não>, MCP liberado <sim|não>, Context7 liberado <sim|não>.
Não rode script (.ps1, .py). Crie e edite os arquivos com as suas ferramentas de edição.
```

### Instruções para o agente

Você vai instalar o kit `dev-ai-setup` para o GitHub Copilot nesta máquina, sem
executar script. As regras abaixo valem para todos os passos.

**Regras**

- Não execute arquivo `.ps1`, `.py`, `.cmd` nem `.sh`: a política da máquina bloqueia.
  Crie e edite arquivos com as ferramentas de edição. Comando de terminal só onde este
  roteiro pede, um por vez.
- Grave em UTF-8 sem BOM, com quebra de linha LF, preservando acentos.
- Antes de gravar um arquivo que já existe, mostre a diferença e peça confirmação. Nos
  JSON, **mescle**: acrescente só as chaves deste roteiro e preserve todo o resto.
- O cofre desta máquina nasce vazio. Não crie nota nem traga conteúdo de outro lugar.
- No fim, liste o que foi criado, o que foi mesclado e o que foi pulado, com o motivo.

**Valores dos marcadores.** Nos arquivos `.md` copiados, troque cada marcador pelo valor
abaixo, montado a partir de `COFRE` e `CLIENTES`. Exemplo com `COFRE = D:/segundo-cerebro`
e `CLIENTES = cliente-a, cliente-b`:

| Marcador | Valor | Exemplo |
|---|---|---|
| `{{COFRE}}` | COFRE com `/` | `D:/segundo-cerebro` |
| `{{COFRE_WIN}}` | COFRE com `\` | `D:\segundo-cerebro` |
| `{{REGRAS}}` | COFRE + `/_SISTEMA` | `D:/segundo-cerebro/_SISTEMA` |
| `{{REGRAS_WIN}}` | COFRE + `\_SISTEMA` | `D:\segundo-cerebro\_SISTEMA` |
| `{{CLIENTES}}` | clientes separados por ` \| ` | `cliente-a \| cliente-b` |
| `{{CLIENTES_CURTO}}` | clientes separados por `\|`, sem espaço | `cliente-a\|cliente-b` |

Depois de trocar, procure `{{` no arquivo gravado: não pode sobrar nenhum.

**Passo 1. `_SISTEMA` do cofre.** Copie cada arquivo de `cofre/_SISTEMA/` do repositório
para `<COFRE>/_SISTEMA/`, mantendo as subpastas (`TEMPLATES/`), com os marcadores
trocados.

**Passo 2. Esqueleto do cofre.** Só o que faltar; nunca sobrescreva índice existente.

1. Crie as pastas, na raiz do cofre:
   `00 - ÍNDICES`, `01 - PADRÕES`, `02 - DECISÕES`, `03 - PREFERÊNCIAS`,
   `04 - PROJETOS`, `05 - STACK`, `06 - APRENDIZADOS`.
2. Em `00 - ÍNDICES/`, crie um índice por categoria de `01` a `06`, chamado
   `ÍNDICE - <NOME>.md` (`ÍNDICE - PADRÕES.md`, `ÍNDICE - DECISÕES.md`, ...), com este
   conteúdo, trocando `<PASTA>`, `<NOME>` e `<DESCRIÇÃO>`:

   ```markdown
   ---
   tipo: indice
   categoria: <PASTA>
   ---

   # ÍNDICE: <NOME>

   <DESCRIÇÃO>

   > Uma linha por nota: `- [[Nota]]: resumo (projetos: x)`
   > Se a nota já existe, **atualize a linha**, não crie outra.

   ## Notas

   _(vazio)_

   ---
   ← [[ÍNDICE MESTRE]]
   ```

   | `<PASTA>` | `<NOME>` | `<DESCRIÇÃO>` |
   |---|---|---|
   | `01 - PADRÕES` | `PADRÕES` | Padrões técnicos que funcionaram, ou que foram rejeitados |
   | `02 - DECISÕES` | `DECISÕES` | Decisões tomadas e o raciocínio por trás |
   | `03 - PREFERÊNCIAS` | `PREFERÊNCIAS` | Estilo, ferramentas, forma de trabalhar |
   | `04 - PROJETOS` | `PROJETOS` | Uma nota por projeto, que é o índice daquele projeto |
   | `05 - STACK` | `STACK` | Tecnologias e versões usadas em cada projeto |
   | `06 - APRENDIZADOS` | `APRENDIZADOS` | Lições transversais, úteis em projetos futuros |

3. Crie `00 - ÍNDICES/ÍNDICE MESTRE.md`:

   ```markdown
   ---
   tipo: indice
   ---

   # 🧠 ÍNDICE MESTRE

   > Memória de longo prazo, alimentada automaticamente por Claude Code e Codex.
   > Este arquivo guarda ponteiros, nunca conteúdo.

   | Categoria | Índice |
   |---|---|
   | Padrões | [[ÍNDICE - PADRÕES]] |
   | Decisões | [[ÍNDICE - DECISÕES]] |
   | Preferências | [[ÍNDICE - PREFERÊNCIAS]] |
   | Projetos | [[ÍNDICE - PROJETOS]] |
   | Stack | [[ÍNDICE - STACK]] |
   | Aprendizados | [[ÍNDICE - APRENDIZADOS]] |


   Protocolo completo: [[PROTOCOLO]]
   ```

4. Crie `<COFRE>/.gitignore` com três linhas: `.obsidian/workspace.json`,
   `.obsidian/workspace-mobile.json` e `.trash/`.
5. **Só com git:** peça ao usuário para digitar, um por vez, no terminal, na pasta do
   cofre: `git init -b main`, `git config core.autocrlf false` e
   `git config core.quotepath false`. Sem git, pule e avise.

**Passo 3. Instruções do Copilot.** Leia `cofre/_SISTEMA/AGENTS-CODEX.md` do repositório e
troque os marcadores. Grave o resultado em dois lugares:

- `~/.copilot/copilot-instructions.md`, igual;
- `~/.copilot/instructions/dev-ai-setup.instructions.md`, com estas linhas antes do
  texto:

  ```markdown
  ---
  applyTo: "**"
  ---

  ```

Os blocos entre `<!-- segundo-cerebro:inicio -->` e `<!-- segundo-cerebro:fim -->` ficam.
Eles mandam ler os índices no início e registrar no fim, que é o que substitui os hooks
nesta máquina.

**Passo 4. `/demanda`.** Copie a pasta `agentes/skills/demanda/` do repositório para
`~/.agents/skills/demanda/`, sem alteração.

**Passo 5. Agente `qa`.** Só se `npx` = sim **e** MCP liberado = sim: copie
`copilot/agents/qa.agent.md` para `~/.copilot/agents/qa.agent.md`, sem alteração.
Senão, pule e avise que o `qa` precisa do Playwright.

**Passo 6. MCP.** Só se MCP liberado = sim. Mescle em `~/.copilot/mcp-config.json` (lido
pela CLI do Copilot), criando o arquivo se faltar, dentro de `mcpServers`:

- se `npx` = sim:
  `"playwright": {"command": "npx", "args": ["@playwright/mcp@latest"], "type": "stdio", "tools": ["*"]}`
- se Context7 liberado = sim:
  `"context7": {"url": "https://mcp.context7.com/mcp", "type": "http", "tools": ["*"]}`

Servidor que já existe com o mesmo nome fica como está. Para o VS Code, que guarda os
servidores no próprio `mcp.json` do usuário, peça ao usuário para conferir em
**Configure Tools** se aparecem; se não, ele adiciona pelo comando **MCP: Add Server**, com
os mesmos valores.

**Passo 7. Commit sem atribuição.**

- Mescle `"includeCoAuthoredBy": false` em `~/.copilot/settings.json`, criando o arquivo
  se faltar.
- No VS Code, peça ao usuário para abrir **Preferences: Open User Settings (JSON)** e
  acrescentar `"git.addAICoAuthor": "off"`. Se a configuração estiver bloqueada pela
  organização, avise.

**Passo 8. Superpowers.** Só se CLI do copilot = sim, e fora da pasta `copilot-shim`. Peça
ao usuário para digitar, um por vez:
`copilot plugin marketplace add obra/superpowers#<versão>` e
`copilot plugin install superpowers@superpowers-dev`, com `<versão>` igual ao
`SUPERPOWERS_REF` do `instalar.py` do repositório. Sem a CLI, pule e avise.

**Passo 9. Registro da versão instalada.** Crie `~/.copilot/dev-ai-setup-manual.txt` com
o commit do repositório (peça ao usuário o resultado de `git rev-parse --short HEAD` no
clone), a data e o que foi pulado. É a base para a próxima atualização.

**Passo 10. Conferência.** Liste:

- os arquivos criados e mesclados;
- o que ficou de fora e por quê (os hooks sempre; o resto conforme os testes);
- a busca por `{{` nos arquivos gravados, que deve voltar vazia.

Depois, peça ao usuário para recarregar o VS Code (**Developer: Reload Window**).

---

## Parte 4. À mão, sem o agente

Para quando o modo Agent não existe (Teste 6). Os mesmos destinos da Parte 3, feitos
pelo Explorer e pelo VS Code:

1. **Copiar.** No Explorer do Windows, copie:
   - `cofre\_SISTEMA` do clone para a pasta do cofre;
   - `agentes\skills\demanda` para `%USERPROFILE%\.agents\skills\demanda`;
   - com Node e MCP liberados, `copilot\agents\qa.agent.md` para
     `%USERPROFILE%\.copilot\agents\`;
   - `cofre\_SISTEMA\AGENTS-CODEX.md` para `%USERPROFILE%\.copilot\copilot-instructions.md`
     (copiar e renomear).
2. **Trocar os marcadores.** No VS Code, com o workspace da Parte 2, use **Replace in
   Files** (`Ctrl+Shift+H`) com "files to include" apontando para a pasta do cofre e para
   `.copilot`, uma vez por marcador da tabela da Parte 3. Confira com uma busca por `{{`.
3. **Instruções do VS Code.** Crie `%USERPROFILE%\.copilot\instructions\dev-ai-setup.instructions.md`
   com as três linhas de cabeçalho do Passo 3 e, abaixo, o conteúdo do
   `copilot-instructions.md` já com os marcadores trocados.
4. **Esqueleto do cofre, JSON e o resto:** os Passos 2, 6, 7 e 9 da Parte 3, criando os
   arquivos pelo VS Code.

---

## Atualizar depois

1. No clone, anote o commit atual (está em `~/.copilot/dev-ai-setup-manual.txt`) e rode
   `git pull`.
2. Veja o que mudou nas peças do Copilot:

   ```powershell
   git diff <commit-anotado>..HEAD --stat -- cofre agentes copilot
   ```

3. No modo Agent, peça: "Aplique nos destinos da Parte 3 de
   copilot/INSTALACAO-MANUAL.md só o que mudou entre `<commit-anotado>` e `HEAD`, com os
   mesmos COFRE e CLIENTES." O agente mostra a diferença antes de gravar; edição feita
   na máquina aparece nela.
4. Atualize o commit em `~/.copilot/dev-ai-setup-manual.txt`.
