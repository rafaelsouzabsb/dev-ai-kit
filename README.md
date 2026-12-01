# dev-ai-kit

Configuração do Claude Code, do Codex, do Cursor e do GitHub Copilot que uso em todas as máquinas. Um instalador leva tudo para a máquina, e o repositório continua sendo a fonte: edite aqui, commite e aplique. Dentro da máquina, o kit se chama `dev-ai-setup` (pastas de backup, estado e instruções).

## O que vem no kit

| Peça | Onde entra | O que faz |
|---|---|---|
| **Modo orquestrador** | Claude (`~/.claude/CLAUDE.md`) | Quando delegar a subagente, qual modelo usar e como fazer o briefing. |
| **`/demanda`** | as quatro ferramentas | Lê a task, classifica o tamanho e escolhe o caminho; chama o Superpowers só em demanda grande. |
| **Agente `qa`** | as quatro ferramentas | Valida a entrega no navegador, em desktop e mobile, contra os critérios de aceite. |
| **Superpowers** | as quatro ferramentas | Plugin `obra/superpowers`, na mesma versão fixa em todas. |
| **Segundo cérebro** | as quatro ferramentas (opcional) | Cofre de notas no Obsidian, com hooks que injetam os índices no início da sessão e cobram o registro no fim, mais o `_SISTEMA` (protocolo, regras de trabalho e de código, templates). |
| **Guarda** | só Claude | Pede confirmação antes de migration, DACPAC, push forçado, `reset --hard` e leitura de `.env`. |
| **Context7 e MarkItDown** | as quatro ferramentas | MCP com a documentação da biblioteca na versão do projeto, e conversão local de PDF, Word, Excel e PowerPoint em Markdown. |
| **Compactação local** | só Claude | Compacta em ~75% da janela e guarda o que o `/compact` costuma perder. Tudo na máquina, sem modelo e sem enviar nada a terceiros. |

**O que nunca entra aqui:** as notas do cofre e o mapa de clientes de cada máquina. Cada cofre nasce vazio e aprende com o trabalho daquela máquina.

## Sumário

- [Instalar numa máquina nova](#instalar-numa-máquina-nova)
- [Comandos do instalador](#comandos-do-instalador)
- [Atualizar uma máquina](#atualizar-uma-máquina)
- [Mudar a configuração](#mudar-a-configuração)
- [Clientes e projetos](#clientes-e-projetos)
- [Ligar e desligar peças](#ligar-e-desligar-peças)
- [Status e remoção](#status-e-remoção)
- [Compartilhar com outra pessoa](#compartilhar-com-outra-pessoa)
- [Como funciona](#como-funciona)
- [Testes](#testes)
- [Fora do escopo](#fora-do-escopo)
- [Licença](#licença)

## Instalar numa máquina nova

Funciona no Windows, no macOS e no Linux.


### 1. Clone o repositório

```bash
git clone https://github.com/rafaelsouzabsb/dev-ai-kit.git D:/Dev/AI/dev-ai-kit
```

```bash
cd D:/Dev/AI/dev-ai-kit
```

Fora do Windows, troque a pasta por uma do seu sistema, como `~/dev-ai-kit`.

### 2. Rode o script de entrada

Ele confere o que o instalador precisa e chama o `instalar.py`, que mostra o que vai fazer e pergunta se aplica. Argumentos são repassados ao `instalar.py` (`sh instalar.sh --status`).

**Windows**, no PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File instalar.ps1
```

**macOS e Linux**, no terminal:

```bash
sh instalar.sh
```

| Sistema | O script de entrada cuida de | Fica com você |
|---|---|---|
| Windows | Python e git (com o Git Bash), pelo `winget`, perguntando antes | nada |
| macOS | abre a instalação das Command Line Tools, que trazem `git` e `python3` | clicar em Instalar; instalar o Homebrew, que pede a senha de administrador (o script mostra o comando) |
| Linux | confere o `python3` | instalar `python3` e `git` pela distribuição |

Se o Python já estiver lá, dá para rodar o `instalar.py` direto. Fora do Windows, o comando é `python3`.

Faz as perguntas e mostra o que vai fazer, sem aplicar:

```bash
python instalar.py
```

Aplica:

```bash
python instalar.py --aplicar
```

### 3. Responda se quer o segundo cérebro

Na primeira vez, o instalador pergunta **"Configurar o segundo cérebro?"**. Para responder sem a pergunta, use `--com-cofre` ou `--sem-cofre`. A escolha fica gravada em `~/.claude/dev-ai-setup.json`.

| Resposta | O que entra |
|---|---|
| **Sim** | Tudo: cofre, hooks, `_SISTEMA`, instruções do Codex e Obsidian. Se o Obsidian faltar, ele é instalado pelo `winget` no Windows e pelo Homebrew no macOS; no Linux, o instalador pede para baixar. O cofre é registrado no Obsidian (feche o Obsidian antes). |
| **Não** | Orquestrador, `/demanda`, agente `qa`, Superpowers e as regras de trabalho e de código em `~/.claude/regras/`. A seção do segundo cérebro sai do `CLAUDE.md` e nenhum hook é instalado. |

Com "sim", ele pergunta também:

1. **A pasta do cofre.** O padrão é `D:/Dev/AI/segundo-cerebro` no Windows e `~/segundo-cerebro` nos outros sistemas. Ele avisa se o caminho tem espaço ou acento, ou se a pasta já tem arquivos sem ser um cofre. Um cofre existente é aproveitado, sem tocar em notas nem índices.
2. **Os clientes**, um por vez: o nome e as pastas onde vivem os projetos dele. É preciso pelo menos um. Caminho fora do mapa recebe só o que é global.

As respostas ficam em `maquina.json`, que não vai para o git, e o `--aplicar` seguinte não pergunta de novo. Para instalar sem perguntas, preencha o `maquina.json` antes, a partir do `maquina.example.json`. O `maquina.json` só é usado na primeira vez: a partir daí, a configuração da máquina mora em `~/.claude/hooks/segundo-cerebro/config.json`.

Para ligar o segundo cérebro depois:

```bash
python instalar.py --com-cofre --aplicar
```

### 4. Aceite (ou não) o que falta

O `--aplicar` oferece instalar o que falta para o kit funcionar inteiro, uma pergunta por item e com Não como padrão:

- **CLI do Claude**, quando a pasta `~/.claude` existe mas o comando `claude` não (caso de quem só tem o app de desktop). Sem ela, o Superpowers do Claude não entra.
- **CLI do Copilot**, quando o Copilot foi detectado sem ela.
- **Node e o Playwright MCP do Claude**, que o agente `qa` usa.
- **MarkItDown**, pelo `pip` do Python dos hooks, e os MCP do Context7 e do MarkItDown no Claude.

Usa o `winget` no Windows, o Homebrew no macOS e o `npm` no Linux; o Node no Linux fica com você. `--sim` aceita tudo sem perguntar. Sem terminal para perguntar, nada é instalado.

### 5. Reinicie as ferramentas

Reinicie o Claude Code (e as outras ferramentas abertas). **No Codex, aprove os hooks** na tela de hooks: ele só roda hook aprovado.

### Máquina sem Python, só com o Copilot (Windows)

Para máquina de cliente cuja política bloqueia o Python. O `instalar-copilot.ps1` roda no Windows PowerShell 5.1, sem nada além do clone, e grava para o Copilot o mesmo que o `instalar.py`: as regras em `copilot-instructions.md` e em `instructions/`, o agente `qa`, o `/demanda`, o commit sem atribuição, o Playwright MCP (só com `npx` no PATH), o Context7 e o Superpowers (só com a CLI do Copilot). Com o segundo cérebro, cria o esqueleto do cofre e o `_SISTEMA`, igual ao do Python. Um teste em `tests/` compara a saída dos dois.

**O que fica de fora:**
- o **MarkItDown**, que precisa de Python;
- os **hooks do segundo cérebro**, que são Python. Sem o bloco `<segundo-cerebro>` no contexto, quem garante a leitura dos índices no início e o registro no fim é o próprio `copilot-instructions.md`. Funciona, mas depende de o agente obedecer, e nada cobra o registro no fim da tarefa;
- o `--ligar`/`--desligar` de peças.

Antes, confira se a política deixa rodar script. O `-ExecutionPolicy Bypass` não vence política definida por GPO (`MachinePolicy` ou `UserPolicy`), nem AppLocker:

```powershell
Get-ExecutionPolicy -List
```

> **Se a política também bloqueia script**, siga o [`copilot/INSTALACAO-MANUAL.md`](copilot/INSTALACAO-MANUAL.md): análise do que dá para instalar, testes por comando digitado e o roteiro para o próprio Copilot (modo Agent) criar os arquivos, sem script.

Mostra o que muda e pergunta se aplica:

```powershell
powershell -ExecutionPolicy Bypass -File instalar-copilot.ps1
```

Com o segundo cérebro, sem perguntas (o cofre de lá nasce vazio):

```powershell
powershell -ExecutionPolicy Bypass -File instalar-copilot.ps1 -Cofre D:/segundo-cerebro -Clientes nome-do-cliente -Aplicar
```

Só as regras, sem o cofre:

```powershell
powershell -ExecutionPolicy Bypass -File instalar-copilot.ps1 -SemCofre -Aplicar
```

As respostas ficam em `maquina.json`, se ele ainda não existir, e o estado em `~/.claude/dev-ai-setup.json`, no mesmo formato do Python. Arquivo editado na máquina não é sobrescrito sem `-Forcar`, e todo arquivo sobrescrito vai antes para `~/.claude/backups/dev-ai-setup/`. Para atualizar, faça `git pull` e rode de novo.

## Comandos do instalador

Todos são opções do `python instalar.py`. Sem opção, ele só mostra o que faria.

| Opção | O que faz |
|---|---|
| `--aplicar` | Instala ou atualiza. Com `--forcar`, sobrescreve também o que foi editado na máquina. |
| `--diff` | Mostra o que mudaria, com diff. |
| `--status` | Versão do kit, Superpowers, MCP do Claude, versão do MarkItDown, peças desligadas e erros dos hooks. |
| `--remover` | Desfaz a instalação (pergunta antes). |
| `--coletar` | Traz para o repositório o que foi editado na máquina. |
| `--gerar` | Refaz os arquivos gerados a partir de `fontes/`. |
| `--com-cofre` / `--sem-cofre` | Responde à pergunta do segundo cérebro. |
| `--ferramentas=claude,codex` | Fixa as ferramentas, no lugar da detecção. |
| `--sim` | Aceita sem perguntar a instalação do que falta. |
| `--cliente=nome=pasta` | Mapeia um cliente; com `--niveis=2`, uma contratante com clientes finais. |
| `--desligar=` / `--ligar=` | Desliga ou religa peças, sem desinstalar. |
| `--testar-mcp` | Testa o Context7 e o MarkItDown falando o protocolo MCP de verdade. |
| `--empacotar` | Gera um zip do kit para outra pessoa, sem dado pessoal. |
| `--publicar` | Leva o mesmo conteúdo do `--empacotar` para o repositório público. |
| `--publicar-web` | Publica no gist os scripts de `web/`. |

## Atualizar uma máquina

```bash
git pull
```

O que mudaria, com diff:

```bash
python instalar.py --diff
```

```bash
python instalar.py --aplicar
```

Todo arquivo sobrescrito ganha backup em `~/.claude/backups/dev-ai-setup/<data-hora>/`. O `--aplicar` mantém os 10 backups mais novos e apaga o estado de sessão com mais de 30 dias.

**Edição feita na máquina não é sobrescrita.** O instalador guarda em `~/.claude/dev-ai-setup.json` a assinatura de cada arquivo que instalou. Se o arquivo mudou na máquina desde então, ele aparece como `EDITADO NA MAQUINA` e fica como está. Para resolver:
- `--coletar` traz a edição para o repositório;
- `--aplicar --forcar` descarta a edição e instala a versão do repositório.

**O Superpowers fica numa versão fixa** (`SUPERPOWERS_REF` no `instalar.py`, hoje `v7.0.2`), igual no Claude, no Codex, no Cursor e no Copilot. O `--aplicar` leva todas para essa versão. Para atualizar, troque a constante, rode os testes, commite e aplique em cada máquina.

## Mudar a configuração

O repositório é a fonte: **edite aqui**, commite e rode `--aplicar`.

**O `/demanda` e o `qa` têm uma fonte só**, em `fontes/`. Os trechos que valem só para uma ferramenta ficam entre `<!-- claude -->` e `<!-- /claude -->`, ou entre `<!-- codex -->` e `<!-- /codex -->`. Depois de editar a fonte, refaça os quatro arquivos em `claude/` e `codex/` e commite tudo. Se a fonte e os gerados estiverem fora de sincronia, o instalador e os testes recusam rodar.

```bash
python instalar.py --gerar
```

**Edição feita direto na máquina** (por exemplo, o histórico de uma regra no `_SISTEMA` do cofre) volta para o repositório com o `--coletar`, que troca caminho e clientes pelos marcadores. Confira o resultado com `git diff`.

```bash
python instalar.py --coletar
```

```bash
git diff
```

Limites do `--coletar`:
- **não grava arquivo que cite um cliente**, pelo nome ou pela pasta dos projetos dele, porque o repositório vai para máquinas de outros clientes. Tire a citação na máquina e rode de novo, ou use `--forcar` se tiver certeza;
- arquivo gerado a partir de `fontes/` não é coletado: a mudança vai na fonte;
- só cobre arquivos que já existem no repositório. Skill ou agente novo precisa ser copiado para `claude/` à mão.

## Clientes e projetos

Só se aplica com o segundo cérebro.

**Projeto novo** dentro da pasta de um cliente já mapeado é reconhecido sozinho: o nome do projeto é a primeira pasta depois da pasta do cliente.

**Contratante com clientes finais.** Quando as pastas seguem `contratante/cliente-final/projeto`, o cliente tem `niveis: 2` no `config.json`. A sessão passa a mostrar "cliente final = X", e o projeto é a pasta abaixo dele. Cliente final novo também é reconhecido sozinho. Nota sobre um fato desse cliente final leva `cliente_final: [x]` no frontmatter e só aparece no trabalho para ele; padrão técnico da contratante fica sem o campo e vale para todos. Se o `cliente_final` de uma nota não corresponder a nenhuma pasta da contratante, o aviso de integridade aponta.

**Cliente novo** entra de dois jeitos:
- **Pelo agente.** Quando uma sessão abre numa pasta fora do mapa, o contexto manda o agente perguntar uma vez de qual cliente ela é (um do mapa, um novo ou nenhum). Com a resposta, ele roda o `mapear.py`, que grava no `config.json`. A resposta "nenhum" também fica gravada, para a pergunta não voltar naquela pasta. O agente não deduz o cliente pelo nome da pasta.
- **Pelo instalador**, para mapear antes de abrir a pasta. Várias pastas vão separadas por `;`, e o nome `nenhum` marca a pasta como sem cliente:

```bash
python instalar.py --cliente=cliente-a=D:/Dev/ClienteA
```

Para uma contratante com clientes finais:

```bash
python instalar.py --cliente=cliente-b=D:/Dev/ClienteB --niveis=2
```

Nos dois casos, vale a partir da próxima sessão.

**E-mail de commit por contratante.** Na primeira sessão num repositório git de um cliente do mapa, o agente pergunta uma vez qual e-mail aquela contratante espera nos commits, sugerindo os que você já usou ali, e grava com `mapear.py --cliente <nome> --email <email>` (`--email -` desliga a checagem). Depois disso, se o `user.email` do repositório for outro, o início da sessão traz um aviso para corrigir antes do primeiro commit. Os e-mails ficam só no `config.json` da máquina.

## Ligar e desligar peças

Para trabalhar um tempo sem uma peça, sem desinstalar nada. Vale para a máquina toda, a partir da próxima sessão:

```bash
python instalar.py --desligar=superpowers,orquestrador
```

```bash
python instalar.py --ligar=superpowers
```

| Peça | Desligada |
|---|---|
| `segundo-cerebro` | Os hooks continuam instalados e saem logo no início. O `SessionStart` injeta só um aviso de que o segundo cérebro está desligado; sem ele, o `CLAUDE.md` e o `AGENTS.md` tomariam a falta do bloco por hook quebrado e mandariam ler o protocolo à mão. O `Stop` não cobra o registro nem commita o cofre. Vale no Claude, no Codex, no Cursor e no Copilot. |
| `compactacao` | Os hooks `PreCompact`, `PostCompact` e `reinjecao.py` não fazem nada. O `autoCompactWindow` e o `idleCompaction` do `settings.json` ficam como estão. |
| `orquestrador` | A seção "Modo orquestrador" sai do `~/.claude/CLAUDE.md` (entre os marcadores `orquestrador:inicio` e `orquestrador:fim`). Se o arquivo foi editado na máquina, fica como está, como no `--aplicar`. Enquanto a peça estiver desligada, o `--coletar` pula o `CLAUDE.md`. |
| `guarda` | O hook continua no `settings.json` e sai logo no início, sem perguntar nada. |
| `superpowers` | Claude: `enabledPlugins` em `false`. Codex: `enabled = false` na seção do plugin no `config.toml` (a CLI do Codex não tem `disable`). Copilot: `copilot plugin disable`. O Cursor importa o plugin do Claude; com um clone local do Cursor, o instalador avisa para desligar pela tela de plugins. O `--aplicar` só desliga: religar fica com o `--ligar`, para não religar o que alguém desligou à mão. |

A escolha fica em `~/.claude/dev-ai-setup-pecas.json`, lida pelo instalador e pelos hooks. O `--aplicar` a respeita, o `--status` lista as peças desligadas e o `--remover` não apaga o arquivo. O `instalar-copilot.ps1` não tem esse comando.

> **Não verificado** (2026-11-25): se o Codex respeita o `enabled = false` do Superpowers e se o Cursor deixa de importar um plugin desligado no Claude.

## Status e remoção

```bash
python instalar.py --status
```

Os hooks não travam a sessão quando falham, mas anotam o erro em `~/.claude/hooks/segundo-cerebro/state/erro.log` (a guarda, em `~/.claude/hooks/guarda/state/erro.log`), e o `--status` mostra quantos houve.

Desfaz a instalação (pergunta antes):

```bash
python instalar.py --remover
```

O `--remover` tira os arquivos instalados pelo kit, os hooks do segundo cérebro (Claude, Codex, Cursor e Copilot) e o `executar.cmd`, sempre com backup. Ficam:
- os arquivos editados na máquina depois da instalação;
- o cofre e o `_SISTEMA`;
- o `config.json` do hook;
- os plugins e o Obsidian;
- os servidores MCP (Playwright, Context7 e MarkItDown) e o pacote do MarkItDown. Para tirar: `claude mcp remove <nome> --scope user`, a seção `[mcp_servers.<nome>]` do `config.toml` do Codex, a entrada nos JSONs do Cursor e do Copilot, e `pip uninstall markitdown-mcp markitdown`.

## Compartilhar com outra pessoa

```bash
python instalar.py --empacotar
```

Gera `dist/dev-ai-setup-<data>-<commit>.zip` a partir do último commit. Alteração ainda não commitada não entra, e o comando avisa quando houver alguma. O pacote sai:
- sem o histórico do git;
- sem o `maquina.json`;
- sem a seção de histórico das regras, que são decisões de quem montou o kit;
- sem o `git clone` do repositório privado nem a instalação pela web no README.

Antes de gerar, o comando procura no pacote o seu nome, os clientes e as pastas deles, a identidade do git e o dono do repositório remoto. Também roda os testes dentro do pacote. Se achar algum desses dados, ou se um teste falhar, ele não gera nada e lista o que encontrou.

### Publicar no repositório público

O repositório público `dev-ai-kit` é o conteúdo do `--empacotar`, sem histórico, com um commit por versão. Este repositório continua sendo a fonte: a mudança é feita aqui, commitada, e depois publicada.

```bash
python instalar.py --publicar
```

O comando:
1. monta o pacote do último commit, com a mesma checagem de dado pessoal e os mesmos testes do `--empacotar`, e para se algum falhar;
2. ajusta o README para quem chega pelo repositório público: o título vira `dev-ai-kit` e o passo 1 manda cloná-lo, no lugar de descompactar o pacote;
3. clona o repositório público numa pasta temporária e **espelha** o pacote nele, então o que saiu da fonte também sai de lá;
4. mostra o `git diff --stat` e pergunta se publica (Não é o padrão; `--sim` publica sem perguntar);
5. faz um commit "Versao gerada do commit `<commit>` do kit", com o seu login e o e-mail noreply do GitHub (`<id>+<login>@users.noreply.github.com`, os dois lidos do `gh`; o `user.name` não entra), e o push na `main`.

Sem mudança desde a última publicação, ele avisa e não faz commit. O repositório público fica em `https://github.com/<dono do origin>/dev-ai-kit` (`NOME_PUBLICO` no `instalar.py`), e o push usa a credencial do git da máquina (`gh auth setup-git`). Issue ou PR aberto lá tem de ser portado à mão para cá: o público é só saída.

## Como funciona

Referência de cada peça, para quando precisar mexer ou investigar.

### Onde cada arquivo vai

| No repositório | Vai para |
|---|---|
| `claude/` | `~/.claude/` |
| `cofre/_SISTEMA/` | `<cofre>/_SISTEMA/` |
| `cofre/_SISTEMA/AGENTS-CODEX.md` | também `~/.codex/AGENTS.md`, `~/.copilot/copilot-instructions.md` (CLI) e `~/.copilot/instructions/dev-ai-setup.instructions.md` (VS Code) |
| `agentes/skills/` | `~/.agents/skills/` (o `demanda` neutro, lido por Codex, Cursor e Copilot) |
| `codex/agents/` | `~/.codex/agents/` (o agente `qa` do Codex) |
| `cursor/agents/` | `~/.cursor/agents/` (o agente `qa` do Cursor, com `readonly: true`) |
| `cursor/skills/` | `~/.cursor/skills/` (a skill `segundo-cerebro`, só com o cofre) |
| `copilot/agents/` | `~/.copilot/agents/` (o agente `qa` do Copilot) |
| `fontes/` | não é instalada: gera o `/demanda` e o `qa` de `claude/` e `codex/` |
| `instalar-copilot.ps1` | instalador só do Copilot, sem Python (ver [Máquina sem Python](#máquina-sem-python-só-com-o-copilot-windows)) |

Os `.md` levam marcadores trocados na instalação: `{{COFRE}}`, `{{COFRE_WIN}}`, `{{REGRAS}}`, `{{REGRAS_WIN}}`, `{{CLIENTES}}` e `{{CLIENTES_CURTO}}`.

**Ferramentas detectadas.** O instalador mostra na primeira linha quais achou e instala só para elas. Para fixar a lista, use `--ferramentas=claude,codex`.

| Ferramenta | Detectada por |
|---|---|
| Claude | `~/.claude` ou o comando `claude` |
| Codex | `~/.codex` |
| Cursor | `~/.cursor` ou o comando `cursor` |
| Copilot | `~/.copilot` ou o comando `copilot` |

**Além de copiar arquivos, o instalador mescla**, sem tocar no resto de cada arquivo:
- no `~/.claude/settings.json`: os hooks, o commit sem atribuição, a permissão do cofre e o plugin Superpowers;
- no Cursor e no Copilot: o Playwright, o Context7 e o MarkItDown em `~/.cursor/mcp.json` e `~/.copilot/mcp-config.json` (servidor com o mesmo nome que já exista fica como está), e o commit sem atribuição em `~/.cursor/cli-config.json` (só se existir), `~/.copilot/settings.json` e no `settings.json` do VS Code (só se existir e for JSON puro).

Com o segundo cérebro, cria também o esqueleto do cofre se faltar (pastas, índices vazios, cores do Obsidian e `git init`). Ele nunca sobrescreve índice nem nota.

**Lançador dos hooks.** Os hooks chamam um lançador gerado na pasta dos hooks: `executar.cmd` no Windows (para o Codex, o Cursor e o Copilot) e `executar.sh` no macOS e no Linux (para todas as ferramentas). Ele guarda o caminho do Python e, se esse Python sumir, usa o `py` no Windows ou o `python3` do PATH nos outros. Isso evita os atalhos que não rodam nada: o `python` da Microsoft Store e o `python3` do macOS sem as Command Line Tools. Como o hook do Codex só chama o lançador, trocar de Python não muda a definição do hook, e o Codex não pede nova aprovação.

O que muda entre os sistemas (pastas do VS Code e do Obsidian, instalação do Obsidian e da CLI do Copilot, lançador) fica em `plataforma.py`.

### Segundo cérebro em cada ferramenta

Os scripts ficam em `~/.claude/hooks/segundo-cerebro/`.

**Claude.** O `SessionStart` injeta o protocolo e os índices do cofre filtrados para o cliente da pasta; o `Stop` cobra o registro no fim do trabalho. O Claude Code corta cada `additionalContext` em 10.000 caracteres e, acima disso, entrega ao modelo só um preview de 2.000 e o caminho de um arquivo que ele não manda ler. O protocolo e os índices passam de 20 mil, e até 2026-11-22 chegavam só até o começo do protocolo. Como o teto vale por hook, o instalador registra 4 entradas do `session_start.py`, com `--parte 1` a `--parte 4`. Cada uma monta o mesmo contexto e devolve um pedaço de até 9.500 caracteres, quebrado em fim de linha e marcado `[segundo-cerebro: parte k de n]`. Hoje dá 3 partes; a 4ª é folga e sai vazia. O que passar de 4 partes é cortado com aviso no texto e uma linha no `erro.log`. Sem `--parte`, o script devolve o texto inteiro, como o `--aplicar` usa para conferir o hook.

**Codex.** Hooks em `~/.codex/hooks.json`, instalados só se `~/.codex` existir. O `SessionStart` injeta os mesmos índices do Claude. O `Stop` versiona o cofre e cobra o registro uma vez por trabalho novo. Ele decide pelo git, comparando o repositório da sessão e o cofre com o estado do início da sessão, porque o transcript do Codex não é interface estável. **O Codex só roda hook aprovado**: depois de instalar, aprove os dois na tela de hooks do Codex.

**Cursor.** `~/.cursor/hooks.json`, mesclado. O `sessionStart` monta as regras globais (o Cursor não tem arquivo para elas), o protocolo e os índices. O Cursor roda o hook mas não entrega esse texto ao agente (testado em 2026-11-15; nem o do Superpowers chega), então o hook também o grava em `~/.claude/hooks/segundo-cerebro/state/cursor-contexto.md`, e a skill `segundo-cerebro` manda o agente lê-lo no início de cada conversa. Depende de o agente seguir a skill. O `stop` cobra o registro por `followup_message`, com `loop_limit: 1`, decidindo pelo git como o do Codex. O Cursor também roda os hooks do `~/.claude/settings.json`; os scripts do Claude reconhecem a entrada do Cursor e não fazem nada, para não haver hook em dobro.

**Copilot.** `~/.copilot/hooks/segundo-cerebro.json`, todo do kit, lido pela CLI e pelo VS Code. O `sessionStart` injeta o protocolo e os índices; as regras já vêm do `copilot-instructions.md`. O `agentStop` cobra com `decision: block`, decidindo pelo git.

**Curadoria do cofre.** Este comando lê o cofre, sem modelo e sem rede, e não altera nenhuma nota:

```bash
python ~/.claude/hooks/segundo-cerebro/curadoria.py
```

O relatório sai no stdout e em `state/curadoria-AAAA-MM-DD.md`, com:
- **versão defasada:** o `versao` da nota (`net9.0`, `.NET 8`, `ASP.NET Core 8/9`, `>=10.0`, `Angular 21`) contra o `TargetFramework` dos `.csproj` e o `@angular/core` do `package.json` do repositório. O repositório vem do `caminho` da nota do projeto em `04 - PROJETOS`, do campo `repos: {projeto: pasta, ...}` dessa nota (quando o nome usado nas notas não é o da pasta) ou de uma pasta com o nome do projeto sob as pastas do cliente no `config.json`. Versão com "medido" ou "qualquer" registra onde o mecanismo foi provado e não é comparada;
- `versao` ou `arquitetura` vazio, ou com o texto do modelo, em `01 - PADRÕES` e `05 - STACK`;
- `[[link]]` sem nota de destino (fora de bloco de código);
- nota sem linha em nenhum índice.

Contradição entre notas exige leitura e fica fora do script. A rodada periódica (mensal basta) é uma tarefa agendada do Claude que roda o script e resume o relatório.

### Superpowers

Mesma versão fixa em todas as ferramentas (ver [Atualizar uma máquina](#atualizar-uma-máquina)).

| Ferramenta | Como entra |
|---|---|
| Claude | pelo CLI `claude`, se ainda não estiver instalado. |
| Codex | pelo `codex.exe` do app (achado pelo `config.toml`, porque fica fora do PATH), com `codex plugin marketplace add obra/superpowers` e `codex plugin add superpowers@superpowers-dev`. |
| Cursor | o Cursor importa os plugins do Claude (Third-Party Imports, ligado por padrão). Com o Superpowers do Claude na versão fixa, o kit não instala outro, e um clone antigo em `~/.cursor/plugins/local/superpowers` vai para o backup, para as skills não aparecerem em dobro. Sem o Claude, o kit clona `obra/superpowers` na tag nessa pasta; o repositório já traz o manifesto do Cursor. Se você desligar a importação no Cursor, o Superpowers some de lá; instale-o pela tela de plugins do Cursor. |
| Copilot | pela CLI do Copilot, com `copilot plugin marketplace add obra/superpowers#<tag>` e `copilot plugin install superpowers@superpowers-dev`. O VS Code usa o que a CLI instala. O `copilot` que o VS Code põe no PATH é só um atalho que manda instalar a CLI; sem a CLI (`winget install GitHub.Copilot`), o instalador avisa e pula. |

### Guarda (Claude)

Um hook `PreToolUse` (`~/.claude/hooks/guarda/guarda.py`, matcher `Bash|PowerShell|Read|Grep`) abre a caixa de permissão (`permissionDecision: "ask"`) antes de:
- migration de banco: `dotnet ef database update|drop`, `Update-Database`, `Drop-Database`, e os equivalentes de Prisma, Django, Laravel, Rails, Alembic, Flyway, Liquibase, Knex, Sequelize e TypeORM;
- publicação de DACPAC: `SqlPackage /Action:Publish`, build de `.sqlproj` com o alvo `Publish`, `Publish-DbaDacPackage` e `DacServices`;
- `git push` com `--force`, `-f`, `--force-with-lease` ou refspec com `+`, e `git reset --hard`;
- leitura de `.env` e `.env.<algo>` (pelo `Read`, pelo `Grep` ou citado num comando). Modelo sem segredo passa: `.env.example`, `.sample`, `.template`, `.dist`, `.defaults`, `.schema`.

Você aprova na hora e o Claude segue. No modo auto a caixa também aparece, porque pergunta de hook não vai para o classificador (doc `hooks`).

**Falsos positivos e lacunas.** O hook procura no texto do comando inteiro, então também pergunta quando o padrão aparece só numa mensagem de commit ou num `echo`; o falso positivo custa um clique. Pelo mesmo motivo, comando que só cita o `.env` sem lê-lo (`cp .env.example .env`, `--env-file .env`) também pergunta. Ficam de fora: busca recursiva que passa pelo `.env` sem nomeá-lo (`grep -r`, `findstr /s`, o `Grep` numa pasta), os segredos do .NET (`appsettings.*.json`, `dotnet user-secrets`) e `git clean`, `git checkout -- .` e `git push --delete`.

Entra com ou sem o segundo cérebro, só no Claude: Codex, Cursor e Copilot não têm a guarda. Erro do script não trava a sessão e vai para `~/.claude/hooks/guarda/state/erro.log`, que o `--status` conta.

### Context7 e MarkItDown

- **Context7:** o agente busca a documentação de uma biblioteca na versão que o projeto usa (Angular 15 e 17, .NET 6 e 8), em vez de lembrar a API de outra versão. Entra como servidor remoto, `https://mcp.context7.com/mcp`, sem Node e sem chave (limite gratuito). A consulta, com o nome da biblioteca e o assunto, vai para o servidor da Upstash; o código do projeto não vai. Para pedir de forma explícita, diga "use context7" no pedido.
- **MarkItDown** (Microsoft): converte PDF, Word, Excel, PowerPoint, HTML e outros em Markdown, na máquina. Entra como pacote Python no mesmo Python dos hooks, em versão fixa (`markitdown[all]==0.1.9` e `markitdown-mcp==0.0.1a8`, na constante `MARKITDOWN_PACOTES`), com a pergunta de sempre antes do `pip install`. Exige Python 3.10 ou mais novo. A conversão é local: o MarkItDown só usa a rede quando recebe uma URL `http(s)` ou é configurado para o Azure Document Intelligence, e o kit não configura.

O MarkItDown traz dois jeitos de usar: o MCP (`convert_to_markdown`, que recebe um `file://` e devolve o texto inteiro para a conversa) e a CLI, melhor para arquivo grande porque grava em disco e o agente lê só o trecho que precisa:

```bash
python -m markitdown contrato.pdf -o contrato.md
```

Onde cada um entra:

| Ferramenta | Como |
|---|---|
| Claude | `claude mcp add --scope user` (`--transport http` no Context7), uma pergunta por servidor, como o Playwright |
| Codex | seções `[mcp_servers.context7]` e `[mcp_servers.markitdown]` acrescentadas no fim do `~/.codex/config.toml`, com backup e preservando o CRLF do app |
| Cursor | `~/.cursor/mcp.json` |
| Copilot | `~/.copilot/mcp-config.json` (`type: "http"` no Context7) |

O MCP do MarkItDown só é registrado depois que o pacote está instalado: sem ele, o servidor quebraria em toda sessão. O comando dele é o caminho absoluto do Python (`python.exe -m markitdown_mcp`); se o Python mudar de lugar, apague a entrada `markitdown` e rode o `--aplicar` de novo. Servidor que já existe com o mesmo nome fica como está, nas quatro ferramentas. O `instalar-copilot.ps1` grava só o Context7.

Para provar que os dois funcionam:

```bash
python instalar.py --testar-mcp
```

Ele fala o protocolo MCP com os servidores de verdade: no Context7, inicia a sessão HTTP e pede o `resolve-library-id` do React; no MarkItDown, converte um HTML de prova pela CLI e pelo MCP (`python -m markitdown_mcp` por stdio). Sai com 1 se algum falhar. O `--aplicar` roda o mesmo teste no fim, só para informar: rede fora do ar não desfaz a instalação. Dentro de cada ferramenta, a conferência é a lista de MCP dela (`claude mcp list` mostra `✓ Connected`; no Codex, `codex mcp list`).

### Compactação local (Claude)

O resumo da compactação parafraseia, e o que se perde primeiro é o literal: caminho de arquivo, texto de erro, pedido do usuário. As peças abaixo cuidam disso, todas sem modelo próprio e sem rede.

Com ou sem o segundo cérebro:
- **Quando compactar:** o instalador grava `"autoCompactWindow": 750000` (compacta sozinho em ~75% da janela de 1M, no lugar de pedir o resumo e dar `/compact` à mão) e `"idleCompaction": false`, só quando a chave não existe: quem mudar na máquina mantém a escolha. A compactação por ociosidade, ligada no padrão do Claude Code, compactava a conversa com mais de 200K tokens depois de cerca de uma hora parada; medido em 2026-11-22, as automáticas dispararam entre 202K e 687K tokens. O custo de desligá-la: voltar a uma conversa grande depois de uma hora refaz o cache inteiro.
- **O que o resumo preserva:** a seção `Compact instructions` do `~/.claude/CLAUDE.md`, que a documentação do Claude Code indica para orientar o resumo.
- **`/resumo-sessao`** (`~/.claude/skills/resumo-sessao`, chamada à mão): escreve um resumo bem detalhado da sessão (objetivo, pedidos, estado, arquivos, comandos, erros, decisões, próximos passos), mostra e grava em `state/resumo-<sessão>.md`. Depois do próximo `/compact` ou da compactação automática, ele volta ao contexto literal, uma vez só (o arquivo vira `.reinjetado.md`). Nenhuma skill nem hook consegue disparar o `/compact`: esse passo continua com você, ou com a compactação automática.

Com o segundo cérebro, três hooks completam:
- **`PreCompact`** (`pre_compact.py`): antes do resumo, lê o transcript e grava em `state/compact-<sessão>.json` o primeiro pedido e os últimos 11 (literais), os arquivos criados ou editados que deram certo (`Write`, `Edit`, `MultiEdit`, `NotebookEdit`) e os últimos 5 erros de `Bash`/`PowerShell`, com o comando. Ele não escreve no stdout: no `PreCompact`, o stdout viraria instrução para o resumo.
- **`SessionStart` com `matcher: compact`** (`reinjecao.py`): devolve ao contexto o resumo da skill, se houver, e o bloco `<compactacao-local>`, juntos em até 9500 caracteres (`max_chars_compactacao` no `config.json`). Resumo que não cabe em 60% disso vira uma ordem para ler o arquivo. É um hook separado do `session_start.py` por causa do teto de 10.000 caracteres por `additionalContext`: até 2026-11-22 o bloco ia junto com o contexto do segundo cérebro e chegava cortado.
- **`PostCompact`** (`post_compact.py`): grava o resumo que a compactação gerou em `state/resumos/<data>-<sessão>.md`, para ler ou comparar. Esses arquivos não são apagados pela limpeza do `--aplicar`.

O formato do transcript não é interface estável. Se o hook não reconhecer nenhuma mensagem, o estado sai com `situacao` diferente de `ok`, nada é reinjetado e o `erro.log` ganha uma linha, que o `--status` conta.

## Testes

```bash
python -m unittest discover tests
```

Rode antes de commitar mudança no instalador ou nos hooks. Os testes rodam em pastas temporárias e não tocam em `~/.claude`, `~/.codex` nem no cofre. O GitHub Actions (`.github/workflows/testes.yml`) roda a mesma suíte no Windows, no macOS e no Ubuntu, com Python 3.9 e 3.12, a cada push. Ele não substitui abrir as ferramentas: ver os hooks disparando no Claude, no Codex, no Cursor e no Copilot continua manual.

| Área | O que os testes cobrem |
|---|---|
| Instalação e coleta | ida e volta entre `--aplicar` e `--coletar` (um cliente, vários, sem cofre); edição feita na máquina; versão fixa do Superpowers; fonte única; `--remover`; leitura de caminho com acento; caminhos e lançadores (`executar.cmd`, `executar.sh`) de cada sistema, em `plataforma.py` |
| Mesclas | `settings.json` e `hooks.json` rodados duas vezes, preservando hooks de terceiros; `autoCompactWindow` |
| Segundo cérebro | contexto em partes abaixo do teto de 10.000, que juntas dão o texto inteiro, e o aviso quando passa das partes; reconhecimento de escrita no cofre pelo `stop.py`; cenários do `Stop` do Codex, inclusive commit de outra ferramenta no cofre; hooks do Cursor e do Copilot, e os do Claude calados quando a entrada é do Cursor; entrada com BOM, que o pipe do PowerShell 5.1 manda; detecção de projeto e log de erro dos hooks |
| Clientes | mapeamento de pasta para cliente (`mapear.py` e `--cliente`) e a pergunta para pasta fora do mapa; cliente final (níveis de pasta, filtro por `cliente_final`, aviso de cliente final sem pasta); e-mail de commit (sugestão do histórico, silêncio quando bate, aviso quando diverge) |
| Compactação local | extração de um transcript de exemplo; formato desconhecido (sem injeção, com rastro no log); sessão sem erros; reinjeção abaixo do teto de 10.000; resumo da `/resumo-sessao` voltando uma vez (e virando ordem de leitura quando é grande); `PostCompact` gravando o resumo |
| Guarda | pelo pipe real (JSON no stdin): os casos que perguntam, os que passam calados (`git push`, `reset --soft`, `.env.example`, `process.env`, `migrations add`), entrada quebrada saindo com 0 e indo para o log, mescla no `settings.json` com e sem o cofre, preservando hooks de terceiros e saindo no `--remover` |
| Ligar e desligar | peça desligada que sobrevive ao `--aplicar`; religar devolvendo o arquivo idêntico; `CLAUDE.md` editado na máquina intocado; `--coletar` sem levar a seção removida; `config.toml` do Codex; hooks calados com o aviso no `SessionStart` |
| Dependências | instalação do que falta (CLIs, Node, Playwright), com a pergunta, o `--sim` e a falta de terminal; sintaxe dos scripts de entrada e dos de instalação pela web |
| Context7 e MarkItDown | `claude mcp add` só do que falta; MarkItDown registrado só com o pacote instalado; `pip install` na versão fixa e o comando à mostra quando falha; mescla no Cursor e no Copilot igual à do `instalar-copilot.ps1`; `config.toml` do Codex (uma vez só, CRLF mantido, seção do usuário intocada, TOML válido); cliente MCP do `--testar-mcp` contra servidores falsos, por stdio e por HTTP com SSE e sessão |
| Pacote | checagem de privacidade; saída da instalação pela web e do clone do README |

Dois testes usam as ferramentas de verdade. O do MarkItDown converte um arquivo pela CLI e pelo MCP e roda sempre que o pacote está instalado (sem rede). O do Context7 vai à internet e só roda com a variável `DEV_AI_SETUP_REDE=1`:

```powershell
$env:DEV_AI_SETUP_REDE = "1"; python -m unittest tests.test_instalar.Context7DeVerdade
```

## Fora do escopo

- Bloqueio real de edição no `qa` do Codex: o agente herda as permissões da sessão e só as instruções o impedem de editar.
- As permissões e diretórios de projeto do `settings.json`, que são de cada máquina.

## Licença

[MIT](LICENSE).
