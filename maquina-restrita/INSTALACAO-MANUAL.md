# Instalação manual no Copilot, sem script

Roteiro para máquina de cliente em que a política bloqueia o Python **e** a execução
de scripts PowerShell, de modo que nem o `instalar.py` nem o `instalar-copilot.ps1`
rodam. Aqui nada é script: os arquivos são criados pelo próprio Copilot (modo Agent do
VS Code) ou à mão, pelo Explorer e pelo VS Code.

O resultado é o mesmo do `instalar-copilot.ps1`, menos o que depende de programa que a
política bloqueia (ver a análise), e mais os hooks do segundo cérebro, que aqui têm uma
versão sem script.

Comece pelo [`LEIA-ME.md`](LEIA-ME.md), que diz a ordem dos passos. Para descobrir o que ajustar
numa máquina já instalada e medir se o segundo cérebro compensa nela, há o
[`ESTUDO-MAQUINA.md`](ESTUDO-MAQUINA.md).

- **Parte 1** é para você: análise do que dá e do que não dá para instalar, e os
  testes que confirmam.
- **Parte 2** prepara o VS Code para o Copilot poder gravar os arquivos.
- **Parte 3** é para o Copilot executar, passo a passo.
- **Parte 4** é a alternativa à mão, sem o agente.

---

## Parte 1. Análise prévia

> **Sem como copiar deste documento para a máquina?** Todos os comandos dos testes, do
> Passo 5a, do bloco do Playwright e do Superpowers estão no `comandos.txt` desta
> pasta, uma linha por comando: abra no Bloco de Notas, copie uma linha e cole no
> PowerShell. Lá o Passo 5a lê o proxy sozinho, sem digitar o endereço.

### Por que o script falhou e o que isso não bloqueia

A `ExecutionPolicy` (e o AppLocker, quando há) barram **arquivos de script**: `.ps1`,
`.py`. Ela não barra:

- comando digitado no terminal, um por vez;
- arquivo criado ou editado pelo VS Code ou pelo Copilot;
- arquivo de texto e JSON lido pelo Copilot, que é tudo o que o kit instala para ele;
- comando escrito dentro do JSON de um hook do Copilot, sem arquivo de script.

Então quase todo o kit entra. O que fica de fora é o que depende de **programa** bloqueado.

### Peça por peça

| Peça | O que é | Depende de | Nesta máquina |
|---|---|---|---|
| Regras de trabalho e de código | `~/.copilot/copilot-instructions.md` (CLI) e `~/.copilot/instructions/dev-ai-setup.instructions.md` (VS Code) | só arquivo | **Sim** |
| Segundo cérebro: cofre e `_SISTEMA` | pastas, índices, protocolo e modelos | só arquivo | **Sim**, cofre novo e vazio |
| Segundo cérebro: leitura no início e registro no fim | as regras mandam o agente ler os índices e registrar | só arquivo | **Sim, por instrução.** Sem os hooks, depende de o agente obedecer; nada cobra |
| Hooks do segundo cérebro (`sessionStart`, `agentStop`) | injetam os índices e cobram o registro | os originais, Python; os do `hooks-sem-script.json`, só o PowerShell que o Copilot já usa | **Provável: confirme no Passo 3a.** O comando fica no próprio JSON. Não roda se a organização desligou os hooks do Copilot |
| `/demanda` | skill de triagem de tamanho da demanda | só arquivo | **Sim** |
| Agente `qa` | valida a entrega no navegador | Playwright MCP, que precisa de Node (`npx`) | **Só com Node.** Sem ele, não instale o agente: ele não teria navegador |
| Playwright MCP | navegador para o agente | Node (`npx`) e a política de MCP da organização | **Teste 3 e 6** |
| Context7 MCP | documentação de biblioteca pela internet | acesso a `mcp.context7.com` e a política de MCP | **Teste 5 e 6.** Envia as perguntas para um serviço externo: confira se a política do cliente permite. Com 403 pelo proxy, fica de fora |
| Proxy corporativo | a saída para a internet passa por um proxy da empresa (Zscaler, por exemplo) | configuração do Windows, que o `npm` e o Node não leem sozinhos | **Testes 5 e 7.** Com proxy ou certificado da empresa, o Passo 5a aponta o `npm` e o Playwright para ele e para o certificado da empresa |
| MarkItDown MCP | converte documento em Markdown | Python | **Não** |
| `segredo.py` | guarda token fora do chat | Python | **Não.** O Passo 3 troca a instrução que o cita |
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

**Teste 5.** Rede e proxy. Abra o `testar-rede-proxy.txt` desta pasta no Bloco de Notas,
copie a linha inteira e cole no terminal. Ele testa cada endereço pelo proxy do Windows,
com a sua credencial, e grava o resultado em `rede-proxy.txt`. Leia assim:

- coluna do meio `proxy <endereço>:<porta>`: a máquina sai por proxy. Anote o endereço e a
  porta: é o PROXY do Passo 5a. `direto` em tudo: PROXY = nenhum;
- `registry.npmjs.org` com `ok`: o `npm` alcança os pacotes (Playwright);
- `mcp.context7.com` com `BLOQUEADO PELO PROXY?`: abra o endereço no navegador. Se aparecer
  a página de bloqueio da empresa, ela barra o Context7 de propósito: Context7 liberado =
  não. Não tente contornar;
- `PROXY PEDE AUTENTICACAO (407)`: o proxy não aceitou a credencial do Windows. Não ponha
  usuário e senha na URL do proxy (ficariam em texto puro no `.npmrc`): fale com a TI;
- `api.githubcopilot.com` com `ok`: o Copilot funciona por essa rede.

Mesmo com `direto` em tudo, um 403 ou um erro de certificado ainda pode ser inspeção da
empresa (o Zscaler também funciona sem proxy configurado, pelo próprio agente instalado no
Windows): faça o Teste 7.

O `Test-NetConnection` e o `curl.exe` não servem aqui: eles ignoram o proxy do Windows e
acusam bloqueio em tudo, mesmo quando o navegador abre os sites.

**Teste 6.** Política do Copilot na organização, pelo VS Code:

1. No Chat, o seletor de modo mostra **Agent**? Sem ele, a Parte 3 não roda: vá para a
   Parte 4.
2. No modo Agent, o ícone de ferramentas (**Configure Tools**) mostra a seção de MCP?
   Sem ela, a organização desligou MCP: Playwright, Context7 e o `qa` ficam de fora.
3. Em **Settings**, procure `chat.mcp` e `chat.agent`. Configuração com o aviso
   "managed by your organization" não pode ser mudada por você.

**Teste 7.** Só com `npx`: o certificado raiz da empresa. Rede que inspeciona HTTPS apresenta
um certificado próprio, que o Windows conhece e o Node não. O comando lista os certificados
raiz menos comuns da máquina; anote um trecho único do `Subject` do que tem o nome do proxy
(por exemplo, `Zscaler Root CA`). Sem nenhum da empresa: CERTIFICADO = nenhum.

```powershell
Get-ChildItem Cert:\LocalMachine\Root, Cert:\CurrentUser\Root | Where-Object { $_.Subject -notmatch "Microsoft|DigiCert|GlobalSign|Sectigo|USERTrust|Comodo|AAA Certificate|ISRG|Baltimore|VeriSign|Entrust|Go ?Daddy|Starfield|Amazon|thawte|QuoVadis|Certum|IdenTrust" } | Format-List Subject, NotAfter, Thumbprint
```

**Por que `.cmd` nos comandos do Node.** No PowerShell, `npm` e `npx` digitados chamam o
`npm.ps1` e o `npx.ps1` da pasta do Node, que são scripts sem assinatura: a política os
bloqueia. Digitando `npm.cmd` e `npx.cmd`, roda a versão `.cmd`, que não passa pela
política de scripts. Se o Teste 1 deu `ConstrainedLanguage` (AppLocker), nem o `.cmd` pode
rodar: aí o Playwright e o `qa` ficam de fora.

### Resultado esperado mais provável

Com Python e scripts bloqueados, o normal é sobrar: regras, cofre com `_SISTEMA`, hooks do
segundo cérebro na versão sem script, `/demanda`, commit sem atribuição e, se houver Node e MCP
liberado, Playwright, `qa` e Context7. Ficam de fora: MarkItDown, `segredo.py` e, sem a CLI, o
Superpowers. Atrás de proxy
que bloqueia a categoria de IA, o Context7 também sai, e o Playwright precisa do Passo 5a.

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
Siga a "Parte 3" do arquivo maquina-restrita/INSTALACAO-MANUAL.md do workspace.
COFRE = <D:/segundo-cerebro>
CLIENTES = <nome-do-cliente>
Resultado dos testes da Parte 1: npx <sim|não>, git <sim|não>, CLI do copilot <sim|não>, MCP liberado <sim|não>, Context7 liberado <sim|não>.
PROXY = <endereço:porta, ou "nenhum">
CERTIFICADO = <trecho único do Subject, ex.: Zscaler Root CA, ou "nenhum">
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
trocados. No `PROTOCOLO.md`, deixe de fora as seções 8 ("Como a automação funciona") e 9 ("Grupos de
cor do grafo"): descrevem os hooks em Python e o Obsidian, que esta máquina não tem.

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
Eles mandam ler os índices no início e registrar no fim, e continuam valendo se os hooks do
Passo 3a não rodarem.

Nas duas cópias, troque a seção 8 ("Regras de código"), que só aponta para dois arquivos, pelo texto
deles: `REGRAS-TRABALHO.md` e `REGRAS-CODIGO.md`, sem o "Histórico" e sem a tabela "Onde moram as
outras regras globais". Embutida, a regra chega em toda conversa; por endereço, depende de o agente
abrir o arquivo.

Frase escrita nesta máquina, que não vem do kit, fica: acrescente o texto novo ao lado dela, sem
trocar um pelo outro. Se os dois se contradisserem, pergunte.

Nas duas cópias, troque também o parágrafo "Token e senha", que depende do `segredo.py` (Python), por:

```markdown
**Token e senha:** nunca peça token ou senha no chat e nunca imprima o valor. Peça que o usuário
digite direto no programa que precisa dele. Token que já passou pelo chat deve ser trocado: avise.
```

**Passo 3a. Hooks do segundo cérebro, sem script.** Copie `maquina-restrita/hooks-sem-script.json` do
repositório para `~/.copilot/hooks/segundo-cerebro.json`, trocando `__COFRE__` (aparece duas
vezes) por COFRE, com `/`. Não mude mais nada: o comando fica dentro do JSON de propósito.

- `sessionStart` entrega os índices no bloco `<segundo-cerebro>`.
- `agentStop` cobra o registro quando o repositório mudou e nenhuma nota mudou. A cobrança
  abre mais uma volta do agente, que pode contar como mais uma requisição da cota. Para ficar sem
  ela, apague a chave `agentStop`. Ele usa o git; fora de um repositório, não cobra.

Para conferir, depois de reabrir o VS Code (Passo 10), o usuário abre uma conversa nova e envia:
`Sem abrir arquivo nem usar ferramenta: o bloco <segundo-cerebro> está no seu contexto? Quais
índices ele lista?` A resposta certa cita os seis índices (`ÍNDICE - PADRÕES`, ...). Se não
citar, veja o erro no painel **Output** do VS Code. Hook desligado pela organização não se
contorna: apague o arquivo e fique só com as instruções.

**Passo 4. `/demanda`.** Copie a pasta `agentes/skills/demanda/` do repositório para
`~/.agents/skills/demanda/`, sem alteração.

**Passo 5. Agente `qa`.** Só se `npx` = sim **e** MCP liberado = sim: copie
`copilot/agents/qa.agent.md` para `~/.copilot/agents/qa.agent.md`, sem alteração.
Senão, pule e avise que o `qa` precisa do Playwright.

**Passo 5a. Proxy e certificado para o Node.** Só se `npx` = sim e PROXY ou CERTIFICADO
não for "nenhum". O `npm` e o Node não usam o proxy nem os certificados do Windows; sem este
passo, o `npx` do Playwright não baixa nada. **Nunca** use `npm config set strict-ssl false`
nem `NODE_TLS_REJECT_UNAUTHORIZED=0`: isso desliga a conferência de certificado de todo
download e não é a correção. Nos comandos, use `npm.cmd`, não `npm` (ver "Por que `.cmd`"
na Parte 1).

1. Só se PROXY não for "nenhum". Peça ao usuário para digitar, um por vez, trocando
   `<PROXY>`: `npm.cmd config set proxy http://<PROXY>` e
   `npm.cmd config set https-proxy http://<PROXY>`. O endereço leva `http://` mesmo para
   HTTPS: é o protocolo de conversa com o proxy. Nunca ponha usuário e senha na URL.
2. Só se CERTIFICADO não for "nenhum". Peça ao usuário para digitar este comando, trocando
   `<CERTIFICADO>` pelo trecho anotado no Teste 7. Ele grava em
   `%USERPROFILE%\.copilot\ca-empresa.pem`, no formato que o Node lê, todos os
   certificados raiz com esse nome (um vencido ao lado do atual não atrapalha):

   ```powershell
   $c = @(Get-ChildItem Cert:\LocalMachine\Root, Cert:\CurrentUser\Root | Where-Object Subject -like "*<CERTIFICADO>*"); if ($c.Count -eq 0) { "Nenhum certificado com esse nome: confira o Teste 7" } else { $c | ForEach-Object { "-----BEGIN CERTIFICATE-----`r`n" + [Convert]::ToBase64String($_.RawData, "InsertLineBreaks") + "`r`n-----END CERTIFICATE-----" } | Out-File "$env:USERPROFILE\.copilot\ca-empresa.pem" -Encoding ascii; "Gravados: " + $c.Count }
   ```

   Depois, um por vez:
   - `setx NODE_EXTRA_CA_CERTS "$env:USERPROFILE\.copilot\ca-empresa.pem"`, que faz o Node
     **somar** esse certificado aos que ele já conhece, nos programas abertos daqui em
     diante;
   - `$env:NODE_EXTRA_CA_CERTS = "$env:USERPROFILE\.copilot\ca-empresa.pem"`, que vale já
     para este terminal (o `setx` não muda o terminal aberto).

   Não use `npm.cmd config set cafile`: ele **troca** a lista de certificados do `npm` pelo
   arquivo, em vez de somar.
3. Confira, no mesmo terminal, com `npm.cmd ping`: `npm notice PONG` quer dizer que o
   `npm` alcança o registro. Erro `SELF_SIGNED_CERT_IN_CHAIN`,
   `UNABLE_TO_GET_ISSUER_CERT_LOCALLY` ou `UNABLE_TO_VERIFY_LEAF_SIGNATURE` é certificado
   errado ou ausente: volte ao Teste 7. `ECONNREFUSED`, `ETIMEDOUT` ou `ECONNRESET` é
   endereço de proxy errado: volte ao Teste 5.

O VS Code só enxerga o `NODE_EXTRA_CA_CERTS` depois de fechado e aberto de novo. Não feche
agora: o Passo 10 pede isso no fim, para não interromper este roteiro.

**Passo 6. MCP.** Só se MCP liberado = sim. Mescle em `~/.copilot/mcp-config.json` (lido
pela CLI do Copilot), criando o arquivo se faltar, dentro de `mcpServers`:

- se `npx` = sim:
  `"playwright": {"command": "npx", "args": ["@playwright/mcp@0.0.86"], "type": "stdio", "tools": ["*"]}`.
  Com o Passo 5a feito, acrescente ao Playwright o ambiente do proxy e do certificado,
  com o caminho por extenso e barras `/` (barra invertida quebra o JSON):
  `"env": {"HTTPS_PROXY": "http://<PROXY>", "NODE_EXTRA_CA_CERTS": "C:/Users/<usuario>/.copilot/ca-empresa.pem"}`.
  Sem proxy, tire o `HTTPS_PROXY`; sem certificado, o `NODE_EXTRA_CA_CERTS`. Esse ambiente
  serve ao processo do Playwright. O navegador que ele abre, Chrome ou Edge, costuma seguir
  o proxy e os certificados do Windows sozinho; se ele não abrir sites externos, acrescente
  `"--proxy-server=http://<PROXY>"` aos `args`. Sites em `localhost` não passam pelo proxy.
- se Context7 liberado = sim:
  `"context7": {"url": "https://mcp.context7.com/mcp", "type": "http", "tools": ["*"]}`

Servidor que já existe com o mesmo nome fica como está. Para o VS Code, que guarda os
servidores no próprio `mcp.json` do usuário, peça ao usuário para conferir em
**Configure Tools** se aparecem; se não, ele abre **MCP: Open User Configuration** e cola
os mesmos servidores, com o `env` (o **MCP: Add Server** não pergunta o ambiente).

**Passo 6a. Playwright no lugar do navegador integrado.** Só depois de o Playwright abrir uma
página a partir do chat do VS Code. O Copilot prefere o navegador integrado enquanto as
ferramentas dele estiverem ligadas. Peça ao usuário para abrir **Preferences: Open User Settings
(JSON)** e acrescentar `"workbench.browser.enableChatTools": false`. Se o Playwright não
funcionar nesta máquina, não mexa: o integrado é a reserva.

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
`SUPERPOWERS_REF` do `instalar.py` do repositório. Se a CLI veio pelo `npm` e o
`copilot` esbarrar na política de scripts, troque por `copilot.cmd` (ver "Por que `.cmd`"
na Parte 1). Sem a CLI, pule e avise.

**Passo 8b. Plugin `dev-ai-kit`.** Mesma condição do Passo 8. Traz o `/demanda` e o agente
`dev-ai-kit:qa` na versão publicada, no lugar das cópias dos Passos 4 e 5. Peça ao usuário
para digitar, um por vez:
`copilot plugin marketplace add <dono>/dev-ai-kit#v<versão>` e
`copilot plugin install dev-ai-kit@dev-ai-kit`, com `<dono>` igual ao do `origin` do clone e
`<versão>` igual ao `KIT_PLUGIN_VERSAO` do `instalar.py`. Se instalou e o Copilot é a única
ferramenta da máquina (sem Codex nem Cursor, que leem a mesma pasta), apague
`~/.agents/skills/demanda/` e `~/.copilot/agents/qa.agent.md`: a skill pessoal com o mesmo
nome esconde a do plugin. Se falhou, as cópias ficam e valem como antes.

**Passo 9. Registro da versão instalada.** Crie `~/.copilot/dev-ai-setup-manual.txt` com
o commit do repositório (peça ao usuário o resultado de `git rev-parse --short HEAD` no
clone), a data e o que foi pulado. É a base para a próxima atualização.

**Passo 10. Conferência.** Liste:

- os arquivos criados e mesclados;
- o que ficou de fora e por quê, conforme os testes;
- a busca por `{{` e por `__COFRE__` nos arquivos gravados, que deve voltar vazia.

Depois, peça ao usuário para fechar todas as janelas do VS Code e abrir de novo. O
**Developer: Reload Window** não basta: ele não relê as variáveis de ambiente, e o
`NODE_EXTRA_CA_CERTS` do Passo 5a só vale num VS Code aberto depois do `setx`. Com ele reaberto,
peça ao usuário para fazer a conferência do Passo 3a.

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

   Depois, faça à mão os cortes e trocas dos Passos 1 e 3 da Parte 3: seções 8 e 9 do
   `PROTOCOLO.md`, seção 8 e parágrafo "Token e senha" das instruções.
2. **Trocar os marcadores.** No VS Code, com o workspace da Parte 2, use **Replace in
   Files** (`Ctrl+Shift+H`) com "files to include" apontando para a pasta do cofre e para
   `.copilot`, uma vez por marcador da tabela da Parte 3. Confira com uma busca por `{{`.
3. **Instruções do VS Code.** Crie `%USERPROFILE%\.copilot\instructions\dev-ai-setup.instructions.md`
   com as três linhas de cabeçalho do Passo 3 e, abaixo, o conteúdo do
   `copilot-instructions.md` já com os marcadores trocados.
4. **Esqueleto do cofre, JSON e o resto:** os Passos 2, 3a, 5a (com proxy), 6, 7 e 9 da
   Parte 3, criando os arquivos pelo VS Code e digitando os comandos no terminal.

---

## Atualizar depois

1. No clone, anote o commit atual (está em `~/.copilot/dev-ai-setup-manual.txt`) e rode
   `git pull`.
2. Veja o que mudou nas peças do Copilot:

   ```powershell
   git diff <commit-anotado>..HEAD --stat -- cofre agentes copilot maquina-restrita
   ```

3. No modo Agent, peça: "Aplique nos destinos da Parte 3 de
   maquina-restrita/INSTALACAO-MANUAL.md só o que mudou entre `<commit-anotado>` e `HEAD`, com os
   mesmos COFRE e CLIENTES." O agente mostra a diferença antes de gravar; edição feita
   na máquina aparece nela.
4. Atualize o commit em `~/.copilot/dev-ai-setup-manual.txt`.
