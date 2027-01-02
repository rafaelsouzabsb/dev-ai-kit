# Como funciona

O que o instalador grava em cada ferramenta e como cada peça funciona por dentro. Para instalar, veja o [README](../README.md).

Referência de cada peça, para quando precisar mexer ou investigar.

## Onde cada arquivo vai

| No repositório | Vai para |
|---|---|
| `claude/` | `~/.claude/` |
| `cofre/_SISTEMA/` | `<cofre>/_SISTEMA/` |
| `cofre/_SISTEMA/AGENTS-CODEX.md` | também `~/.codex/AGENTS.md`, `~/.copilot/copilot-instructions.md` (CLI) e `~/.copilot/instructions/dev-ai-setup.instructions.md` (VS Code) |
| `agentes/skills/` | `~/.agents/skills/` (o `demanda` neutro, lido por Codex, Cursor e Copilot; sai quando o [plugin](#plugin-dev-ai-kit) cobre todas as presentes) |
| `codex/agents/` | `~/.codex/agents/` (o agente `qa` do Codex) |
| `cursor/agents/` | `~/.cursor/agents/` (o agente `qa` do Cursor; sem `readonly`, que no Cursor bloqueia também o terminal e impediria a regressão) |
| `cursor/skills/` | `~/.cursor/skills/` (a skill `segundo-cerebro`, só com o cofre) |
| `copilot/agents/` | `~/.copilot/agents/` (o agente `qa` do Copilot) |
| `fontes/` | não é instalada: gera o `/demanda`, o `/resumo-sessao` e o `qa` de `claude/`, `agentes/`, `codex/`, `cursor/`, `copilot/` e `plugin/` |
| `plugin/`, `.claude-plugin/`, `.codex-plugin/`, `.cursor-plugin/`, `.agents/plugins/`, `.github/plugin/` | não são copiados: são o plugin `dev-ai-kit`, que cada ferramenta instala do repositório público (ver [Plugin dev-ai-kit](#plugin-dev-ai-kit)) |
| `instalar-copilot.ps1` | instalador só do Copilot, sem Python (ver [Máquina sem Python](copilot-sem-python.md)) |
| `maquina-restrita/` | não é instalada: roteiros e modelos para máquina sem Python e sem script (ver [LEIA-ME](../maquina-restrita/LEIA-ME.md)) |

Os `.md` levam marcadores trocados na instalação: `{{COFRE}}`, `{{COFRE_WIN}}`, `{{REGRAS}}`, `{{REGRAS_WIN}}`, `{{CLIENTES}}` e `{{CLIENTES_CURTO}}`.

**Ferramentas detectadas.** O instalador mostra na primeira linha quais achou e instala só para elas. Para fixar a lista, use `--ferramentas=claude,codex`.

| Ferramenta | Detectada por |
|---|---|
| Claude | `~/.claude` ou o comando `claude` |
| Codex | `~/.codex` |
| Cursor | `~/.cursor` ou o comando `cursor` |
| Copilot | `~/.copilot` ou o comando `copilot` |

**Além de copiar arquivos, o instalador mescla**, sem tocar no resto de cada arquivo:
- no `~/.claude/settings.json`: os hooks, o commit sem atribuição, a permissão do cofre, o plugin Superpowers e `"language": "portuguese"`, que faz o Claude responder em português e vale também para o ditado por voz e o título das sessões (outro idioma já escolhido na máquina fica);
- no Cursor e no Copilot: o Playwright, o Context7 e o MarkItDown em `~/.cursor/mcp.json` e `~/.copilot/mcp-config.json` (servidor com o mesmo nome que já exista fica como está), e o commit sem atribuição em `~/.cursor/cli-config.json` (só se existir), `~/.copilot/settings.json` e no `settings.json` do VS Code (só se existir e for JSON puro).
- a prioridade do Playwright sobre o navegador embutido: com o Playwright registrado no Claude, `mcp__Claude_Browser` entra em `permissions.deny`; com ele no `mcp.json` do VS Code, `workbench.browser.enableChatTools` vira `false`. Sem o Playwright, o embutido fica como reserva. No Codex e no Cursor vale só a regra escrita. Site que precisa da conta do usuário é a exceção: abre no Chrome dele, pela extensão.

Com o segundo cérebro, cria também o esqueleto do cofre se faltar (pastas, índices vazios, cores do Obsidian e `git init`). Ele nunca sobrescreve índice nem nota.

**Lançador dos hooks.** Os hooks chamam um lançador gerado na pasta dos hooks: `executar.cmd` no Windows (para o Codex, o Cursor e o Copilot) e `executar.sh` no macOS e no Linux (para todas as ferramentas). Ele guarda o caminho do Python e, se esse Python sumir, usa o `py` no Windows ou o `python3` do PATH nos outros. Isso evita os atalhos que não rodam nada: o `python` da Microsoft Store e o `python3` do macOS sem as Command Line Tools. Como o hook do Codex só chama o lançador, trocar de Python não muda a definição do hook, e o Codex não pede nova aprovação.

O que muda entre os sistemas (pastas do VS Code e do Obsidian, instalação do Obsidian e da CLI do Copilot, lançador) fica em `plataforma.py`.

## Segundo cérebro em cada ferramenta

Os scripts ficam em `~/.claude/hooks/segundo-cerebro/`.

**Claude.** O `SessionStart` injeta o protocolo e os índices do cofre filtrados para o cliente da pasta; o `Stop` cobra o registro no fim do trabalho, decidindo pelo transcript da própria sessão (houve trabalho nela e ela ainda não registrou no cofre), não pelo último commit do cofre, que outra sessão ou ferramenta pode ter feito. O Claude Code corta cada `additionalContext` em 10.000 caracteres e, acima disso, entrega ao modelo só um preview de 2.000 e o caminho de um arquivo que ele não manda ler. O protocolo e os índices passam de 20 mil, e até 2026-11-22 chegavam só até o começo do protocolo. Como o teto vale por hook, o instalador registra 4 entradas do `session_start.py`, com `--parte 1` a `--parte 4`. O espaço dos índices é dividido por categoria: preferências e decisões entram inteiras, e o resto do orçamento é repartido em partes iguais entre as demais categorias, sem cortar linha no meio. O que não cabe na cota de uma categoria perde primeiro o resumo (fica o título) e, se ainda não couber, o título também, com um aviso no texto. O contexto é calculado uma vez por sessão e guardado, para as partes não o recalcularem. Cada parte monta o mesmo contexto e devolve um pedaço de até 9.500 caracteres, quebrado em fim de linha e marcado `[segundo-cerebro: parte k de n]`. Dentro de cada categoria, as notas cuja `stack:` casa com a do repositório vêm primeiro, e as de outra stack entram só com o título. A stack sai dos arquivos do repositório, até 3 pastas abaixo da raiz do git (`.csproj`/`.sln` é .NET e SQL, `angular.json` é Angular e Node, `package.json` é Node, `.py` e `pyproject.toml` são Python, `.ps1` é PowerShell). Nota sem `stack`, com `qualquer`, com ferramental (git, Windows) ou com termo que o hook não conhece fica neutra, na ordem do índice. O teto de linha (`max_chars_linha`, 120) mede só o resumo, depois do `[[título]]`. Hoje o contexto enche as 4 partes. O que passar de 4 partes é cortado com aviso no texto e uma linha no `erro.log`. Sem `--parte`, o script devolve o texto inteiro, como o `--aplicar` usa para conferir o hook.

**Codex.** Hooks em `~/.codex/hooks.json`, instalados só se `~/.codex` existir. O `SessionStart` injeta os mesmos índices do Claude. O `Stop` versiona o cofre e cobra o registro uma vez por trabalho novo. Ele decide pelo git, comparando o repositório da sessão e o cofre com o estado do início da sessão, porque o transcript do Codex não é interface estável. **O Codex só roda hook aprovado**: depois de instalar, aprove os dois na tela de hooks do Codex.

**Cursor.** `~/.cursor/hooks.json`, mesclado. O `sessionStart` monta as regras globais (o Cursor não tem arquivo para elas), o protocolo e os índices. O Cursor roda o hook mas não entrega esse texto ao agente (testado em 2026-11-15; nem o do Superpowers chega), então o hook também o grava em `~/.claude/hooks/segundo-cerebro/state/cursor-contexto.md`, e a skill `segundo-cerebro` manda o agente lê-lo no início de cada conversa. Depende de o agente seguir a skill. O `stop` cobra o registro por `followup_message`, com `loop_limit: 1`, decidindo pelo git como o do Codex. O Cursor também roda os hooks do `~/.claude/settings.json`; os scripts do Claude reconhecem a entrada do Cursor e não fazem nada, para não haver hook em dobro.

**Copilot.** `~/.copilot/hooks/segundo-cerebro.json`, todo do kit, lido pela CLI e pelo VS Code. O `sessionStart` injeta o protocolo e os índices; as regras já vêm do `copilot-instructions.md`. O `agentStop` cobra com `decision: block`, decidindo pelo git.

**Curadoria do cofre.** Este comando lê o cofre, sem modelo, e não altera nenhuma nota nem configuração:

```bash
python ~/.claude/hooks/segundo-cerebro/curadoria.py
```

O relatório sai no stdout e em `state/curadoria-AAAA-MM-DD.md`, com:
- **versão defasada:** o `versao` da nota (`net9.0`, `.NET 8`, `ASP.NET Core 8/9`, `>=10.0`, `Angular 21`) contra o `TargetFramework` dos `.csproj` e o `@angular/core` do `package.json` do repositório. O repositório vem do `caminho` da nota do projeto em `04 - PROJETOS`, do campo `repos: {projeto: pasta, ...}` dessa nota (quando o nome usado nas notas não é o da pasta) ou de uma pasta com o nome do projeto sob as pastas do cliente no `config.json`. Versão com "medido" ou "qualquer" registra onde o mecanismo foi provado e não é comparada;
- `versao` ou `arquitetura` vazio, ou com o texto do modelo, em `01 - PADRÕES` e `05 - STACK`;
- `[[link]]` sem nota de destino (fora de bloco de código);
- nota sem linha em nenhum índice.
- o mesmo título em duas pastas (o hook indexa pelo título, e só uma chega ao contexto);
- nota técnica (`01 - PADRÕES`, `05 - STACK`, `06 - APRENDIZADOS`) de escopo `global` com `stack` técnica e sem promoção registrada no `## Histórico` (ferramental como git, Claude Code e Obsidian nasce global e fica de fora);
- nota técnica sem `stack`, que o início da sessão não consegue ranquear;
- **skills e instructions dos MCP:** para cada MCP do kit registrado no Claude (`context7`, `markitdown`, `playwright`, `rea`, lidos do `~/.claude.json`), faz o handshake MCP, guarda o campo `instructions` do `initialize` e lê com `resources/read` cada recurso `skill://` do `resources/list`. O sha256 de cada texto é comparado com o da rodada anterior, guardada em `state/curadoria-mcp.json`, e o relatório aponta skill nova, skill removida, texto alterado (com um diff curto) e `instructions` alterado. A primeira rodada de cada servidor só registra a base. Servidor fora do ar, ou que cai no meio, vira linha "não verificado" e mantém a base anterior; servidor sem `resources` fica com as skills como "não verificadas". É a única parte que usa a rede; `--sem-mcp` a pula, e `--sem-gravar` também não avança a base.

O Claude Code carrega essas skills sem passar por leitura (Skills over MCP), e o servidor já injeta o `instructions` do mesmo jeito, por isso o kit vigia os dois em vez de copiar a skill para local. Para quem quiser desligar: a chave `disableDirectMcpSkills: true` só vale em configuração gerenciada (managed settings ou MDM, não no `settings.json` do usuário), desliga as skills de todos os MCP que não são conectores do claude.ai e mantém as ferramentas deles ([referência](https://code.claude.com/docs/en/settings-reference#disabledirectmcpskills), conferida em 2026-12-05). O kit não a liga.

Contradição entre notas exige leitura e fica fora do script. A rodada mensal é o extra `curadoria`, oferecido só com o segundo cérebro: o `--aplicar` pergunta e, aceito, agenda `curadoria.py` no dia 1, às 9h, no agendador do sistema (`schtasks` no Windows, LaunchAgent no macOS, uma linha de crontab no Linux), sem modelo. A primeira sessão depois de cada relatório novo mostra uma linha com a data, o número de avisos e o caminho; `--desligar=curadoria` e `--remover` tiram a tarefa. Se o app do Claude ainda tem a tarefa `curadoria-mensal-cofre` (Scheduled tasks), o kit avisa para apagá-la lá, para o relatório não sair duas vezes. Se a máquina estiver desligada às 9h do dia 1, a rodada daquele mês não acontece; rode `curadoria.py` à mão. No macOS, com o cofre em `~/Documents`, na Mesa ou no iCloud Drive, o LaunchAgent pode ser barrado pela privacidade do sistema (TCC) e a rodada falha calada: dê Acesso Total ao Disco ao Python dos hooks ou rode `curadoria.py` à mão.

## Cofre em várias estações

O cofre nasce local e continua local até você pedir o contrário. Com `--remoto-cofre`, ele passa a sincronizar com um repositório git **privado e seu**, e todas as suas estações veem as mesmas notas. O kit não cria esse repositório e, sem a opção, não envia nada, mesmo que o cofre já tenha um `origin`.

> **Uma pessoa por cofre.** Ele junta o que você aprendeu em todos os clientes, então o repositório não é para a equipe. Pelo mesmo motivo, uma máquina de cliente não deveria receber o cofre inteiro: nela, use um cofre próprio, sem `--remoto-cofre`.

### Ligar a primeira estação

Precisa do git 2.38 ou mais novo, com `user.name` e `user.email` configurados.

1. Crie um repositório **vazio e privado**. Com o GitHub CLI:

   ```bash
   gh repo create segundo-cerebro --private
   ```

2. Confira que o git da máquina entra nele sem perguntar nada. Se pedir login, faça agora, porque os hooks não abrem janela de login:

   ```bash
   git ls-remote https://github.com/SEU-LOGIN/segundo-cerebro.git
   ```

3. Ligue o cofre:

   ```bash
   python instalar.py --aplicar --remoto-cofre=https://github.com/SEU-LOGIN/segundo-cerebro.git
   ```

O primeiro envio sai no fim da próxima resposta de uma sessão. Espere ele terminar antes de ligar outra estação: o `--enviar` [à mão](#quando-sincroniza) responde `enviado` ou `em-dia`. O histórico inteiro da branch `main` vai junto; as outras branches do cofre nunca sobem.

O instalador recusa, sem mudar o cofre, quando:
- qualquer pessoa consegue ler o repositório;
- a URL traz usuário, senha ou token;
- o repositório não responde;
- o cofre já tem um `origin` que o kit não criou;
- os dois lados têm notas e nenhum commit em comum;
- o git é mais antigo que o 2.38 ou não tem `user.name` e `user.email`.

Quando ele não consegue descobrir se o repositório é privado (servidor próprio por ssh, por exemplo), liga e avisa para você conferir.

### Ligar as outras estações

Na instalação do kit, use a mesma URL:

```bash
python instalar.py --aplicar --com-cofre --remoto-cofre=https://github.com/SEU-LOGIN/segundo-cerebro.git
```

O cofre recém-criado, ainda sem nota, dá lugar ao conteúdo do repositório, e o que havia vai para o backup do kit. Se a pasta já tiver uma nota ou um arquivo seu, nada é trocado e a mensagem diz qual arquivo impediu. Se a estação foi ligada antes do primeiro envio da outra, o aviso fala em históricos sem commit em comum: rode o `--aplicar` de novo. Feche o Obsidian antes: arquivo aberto interrompe a troca, e aí basta rodar de novo.

O caminho do cofre e as pastas dos clientes podem ser diferentes em cada estação, porque ficam no `config.json` de cada uma. Só o **nome** do cliente precisa ser igual, já que é ele que está nas notas. Estação sem a pasta de um projeto continua vendo a nota dele, e nada se perde por ela não existir ali.

### O que sincroniza

| Item | Vai para o repositório? |
|---|---|
| Notas e índices | sim |
| `.obsidian/` (cores, aparência, grafo) | sim; se as duas estações mudarem o mesmo arquivo, cada uma fica com o seu |
| `.obsidian/workspace*.json` e `.trash/` | não |
| `_SISTEMA/` (protocolo, regras, templates) | não: o instalador o grava em cada máquina com o caminho e os clientes dela. Edição feita ali vai para o kit com o [`--coletar`](referencia.md#mudar-a-configuração), e chega às outras estações com `git pull` e `--aplicar` |
| `config.json`, `maquina.json`, estado dos hooks e segredos | não |

### Quando sincroniza

- **No início da sessão**, o hook puxa o que as outras estações enviaram, antes de ler os índices. Sem rede, desiste em poucos segundos e a sessão segue com o que há no disco.
- **No fim de cada resposta**, um processo separado envia, sem atrasar a resposta. Fechar o app nessa hora pode interromper o envio; ele sai no fim da resposta seguinte.
- **À mão**, por exemplo antes de trocar de estação:

  ```bash
  python ~/.claude/hooks/segundo-cerebro/sincronizar.py --enviar
  ```

  Responde `enviado` ou `em-dia` quando deu certo; qualquer outra palavra é o motivo de não ter ido, e o `--doctor` explica. `ocupado` e `na-fila` só dizem que outro envio já está rodando.

### Quando algo impede

Nada é resolvido sozinho. O envio para, a sessão seguinte começa com o aviso e os comandos, e o `--doctor` mostra o mesmo.

| Aviso | O que houve |
|---|---|
| `CONFLITO` | A mesma nota mudou nas duas estações. O cofre não é alterado; você escolhe o que vale. Linhas novas no mesmo índice não dão conflito: as duas ficam. |
| `CREDENCIAL` | Um commit parece ter senha, token ou chave. Se for real, troque a credencial e refaça o commit, que ainda não subiu. Se for engano, libere com o comando do aviso. |
| `MARCADOR DE CONFLITO` | Uma nota foi gravada com `<<<<<<<` e `>>>>>>>`. |
| `PARADA` | Merge ou rebase aberto, cofre fora da `main` ou `origin` diferente do configurado. |
| `ENVIO ATRASADO`, `SEM SINCRONIZAR` | Falta de rede ou de login por mais de um dia. |
| `NOTA SEM COMMIT` | O commit automático não consegue gravar, em geral por um `index.lock` esquecido. |

O detector de credencial reconhece os formatos mais comuns, e só eles. Ele lê também texto em UTF-16 e o texto solto dentro de anexo binário, mas não a mensagem do commit, o nome do arquivo nem o que está compactado dentro de um `.docx`, `.xlsx`, PDF ou `.zip`. Ele é a última barreira, não licença para gravar senha em nota.

### Espelho em outro disco

É independente do repositório: serve de backup local e funciona sem internet.

```bash
python instalar.py --aplicar --espelho-cofre=E:/Backups/segundo-cerebro.git
```

O instalador cria o repositório de cópia na pasta (ou adota o que já existe), registra o remoto `backup` e grava um `post-commit` e um `post-merge`, que enviam todas as branches a cada commit e a cada nota que chega de outra estação. Um `post-commit` seu que já envie ao `backup` fica como está; um que faça outra coisa não é sobrescrito, e o espelho não é ligado. Com o disco desligado, o erro vai para `.git/backup-erro.log`, e o commit seguinte com o disco ligado leva o que faltou.

O espelho recebe tudo, sem passar pelo detector de credencial.

### Desligar

O valor vazio para a sincronização e mantém o `origin` e tudo o que já subiu:

```bash
python instalar.py --aplicar --remoto-cofre=
```

Para o espelho, `--espelho-cofre=` só esquece a escolha. Para parar as cópias, apague também o `post-commit` e o `post-merge` de `.git/hooks`, no cofre.

## Superpowers

Mesma versão fixa em todas as ferramentas (ver [Atualizar uma máquina](../README.md#atualizar-uma-máquina)).

| Ferramenta | Como entra |
|---|---|
| Claude | pelo CLI `claude`, se ainda não estiver instalado. |
| Codex | pelo `codex.exe` do app (achado pelo `config.toml`, porque fica fora do PATH), com `codex plugin marketplace add obra/superpowers` e `codex plugin add superpowers@superpowers-dev`. |
| Cursor | o kit clona `obra/superpowers` na tag em `~/.cursor/plugins/local/superpowers`; o repositório já traz o manifesto do Cursor. O clone só existe com a importação de plugins do Claude desligada no Cursor (veja [Cursor independente do Claude](#cursor-independente-do-claude)) ou sem o Claude na máquina. Com ela ligada e o Superpowers do Claude na versão fixa, o Cursor usa o importado, um clone antigo vai para o backup, para as skills não aparecerem em dobro, e o doctor avisa. |
| Copilot | pela CLI do Copilot, com `copilot plugin marketplace add obra/superpowers#<tag>` e `copilot plugin install superpowers@superpowers-dev`. Na troca de versão, o marketplace sai com `copilot plugin marketplace remove superpowers-dev --force`: sem o `--force` a CLI recusa remover marketplace com plugin instalado, e o `add` seguinte falha. O VS Code usa o que a CLI instala. O `copilot` que o VS Code põe no PATH é só um atalho que manda instalar a CLI; sem a CLI (`winget install GitHub.Copilot`), o instalador avisa e pula. |

## Plugin dev-ai-kit

O `/demanda`, o `/resumo-sessao` e o agente `qa` entram como plugin, no molde do Superpowers: nome com prefixo próprio (sem colisão com skill de projeto ou de outro plugin), versão por tag e ligar/desligar pela ferramenta. O repositório público é o marketplace, e a tag é `v<KIT_PLUGIN_VERSAO>`. O dono vem do `origin` deste clone; sem remoto (pacote zip), não há plugin e valem as cópias soltas.

| Ferramenta | Como entra | Nomes |
|---|---|---|
| Claude | `claude plugin marketplace add <dono>/dev-ai-kit#<tag>` e `claude plugin install`, mais `extraKnownMarketplaces` e `enabledPlugins` no `settings.json` | `/dev-ai-kit:demanda`, `/dev-ai-kit:resumo-sessao`, agente `dev-ai-kit:qa` |
| Codex | `codex plugin marketplace add <dono>/dev-ai-kit --ref <tag>` e `codex plugin add` | `dev-ai-kit:demanda`. O plugin do Codex não carrega agente: o `qa` continua cópia solta em `~/.codex/agents/` |
| Copilot | `copilot plugin marketplace add <dono>/dev-ai-kit#<tag>` e `copilot plugin install`; lê o `.github/plugin/plugin.json`, que aponta para a variante neutra | `/demanda` (sem prefixo) e agente `dev-ai-kit:qa` |
| Cursor | clona o repositório público na tag em `~/.cursor/plugins/local/dev-ai-kit`, e o Cursor lê o `.cursor-plugin/plugin.json` do clone. Como no Superpowers, o clone só existe com a importação de plugins do Claude desligada no Cursor ou sem o Claude; com ela ligada, o Cursor usa o plugin importado do Claude (desde o Cursor 3.35, a variante do Cursor que vem na cópia do Claude), o clone vai para o backup e o doctor avisa | `/demanda`, `/resumo-sessao` e o agente `qa` da variante do Cursor, importados ou do clone nativo |

Cada manifesto aponta para a sua variante em `plugin/` (`claude`, `codex`, `copilot`, `cursor`), gerada de `fontes/`. Os manifestos levam autor, licença e palavras-chave, e o do Codex também o bloco `interface`, que é o que o navegador de plugins do app mostra. Nenhum leva `homepage` nem `repository`: a URL traz o login do dono, e o empacotamento recusa dado pessoal. O que muda em cada versão fica no [RELEASE-NOTES.md](../RELEASE-NOTES.md). Nas variantes do Claude e do Copilot, o `/demanda` chama o agente por `dev-ai-kit:qa`; na do Codex, por `qa`.

**Cópias soltas.** Saem com backup só quando o plugin daquela ferramenta está confirmado no disco (versão lida da instalação); antes disso ficam, porque perder a `/demanda` é pior que tê-la duas vezes. O `~/.agents/skills/demanda` é lido por Codex, Copilot e Cursor, e no Copilot a skill pessoal esconde a do plugin com o mesmo nome: ele sai quando todas as presentes têm o plugin. Cópia editada na máquina fica, e o `--doctor` avisa que ela convive com o plugin.

**Testar antes de publicar.** `python instalar.py --aplicar --plugin-local` registra este clone como marketplace de diretório e o doctor aceita qualquer versão instalada. Cada ferramenta lê o clone de um jeito: o Claude copia a árvore de trabalho e é reinstalado a cada `--aplicar` (o cache dele é por versão, e a versão não muda entre um teste e outro); o Codex copia **só o que está commitado**, e o kit avisa quando `plugin/` ou os manifestos têm mudança sem commit; o Copilot lê o clone ao vivo, sem copiar. Para voltar à tag, rode o `--aplicar` sem a opção (o Claude reinstala, para não ficar com o conteúdo do clone).

### Cursor independente do Claude

O Cursor importa os plugins do Claude (Settings > Agents > Third-Party Imports, ligado por padrão), e o kit quer o Cursor com os plugins dele, para não depender do Claude estar instalado nem da versão que o Claude tem. A chave é uma só para todos os plugins: o Cursor segue o `enabledPlugins` do Claude, então não há como desligar a importação só do dev-ai-kit. Uma vez por máquina:

1. No Cursor, desligue **Settings > Agents > Third-Party Imports** (com o Cursor em português, **Importações > Plugins, habilidades e configurações de terceiros**).
2. Rode o `--aplicar`: ele clona o dev-ai-kit e o Superpowers em `~/.cursor/plugins/local`, nas tags do kit, e cada `--aplicar` seguinte os atualiza.
3. Recarregue a janela do Cursor.

O kit lê se a importação está ligada nos dados do Cursor, nesta ordem: a janela de agentes do Cursor 3.35, que grava a chave na hora em `molten/run-modes.json`; o banco da janela do editor (`User/globalStorage/state.vscdb`, lido só para leitura), que só grava quando a chave sai do padrão e com atraso; e os logs da janela do editor, com a última linha `loadAllPlugins completed ... (claude=true|false)`. Cada janela tem a sua cópia da chave: desligada na de agentes e ligada no banco do editor, o doctor avisa que na janela do editor os plugins podem aparecer em dobro. Sem nada que diga, o kit não cria clone, para nada aparecer em dobro, mas mantém o que já existe. Com a importação ligada, os clones vão para o backup, a cópia solta `~/.cursor/agents/qa.md` sai (o `qa` importado entra sem prefixo) e o doctor avisa em `plugin` e em `superpowers`.

O que se perde ao desligar: tudo o que o Cursor importava do Claude, não só os plugins (skills de `~/.claude/skills` e outros plugins instalados no Claude). As skills e o agente do kit chegam pelos clones e pelas cópias em `~/.cursor`.

Por que não o marketplace do Cursor: o Superpowers está no marketplace oficial do Cursor, que é curado e revisa cada versão à mão. O marketplace pessoal que o Cursor cria a partir dos do Claude fica preso ao commit da primeira importação (medido em 2026-12-16: instalou a 1.0.2 com o Claude na 1.0.10), e o que atualiza a cada push é só o de equipe, nos planos Teams e Enterprise.

## Guarda

Um hook `PreToolUse` (`~/.claude/hooks/guarda/guarda.py`, matcher `Bash|PowerShell|Read|Grep`) abre a caixa de permissão (`permissionDecision: "ask"`) antes de:
- migration de banco: `dotnet ef database update|drop`, `Update-Database`, `Drop-Database`, e os equivalentes de Prisma, Django, Laravel, Rails, Alembic, Flyway, Liquibase, Knex, Sequelize e TypeORM;
- publicação de DACPAC: `SqlPackage /Action:Publish`, build de `.sqlproj` com o alvo `Publish`, `Publish-DbaDacPackage` e `DacServices`;
- `git push` com `--force`, `-f`, `--force-with-lease` ou refspec com `+`, e `git reset --hard`;
- `git push` que apaga no remoto: `--delete`, `-d` ou refspec que começa com `:`;
- git que descarta alteração da árvore: `git clean` (menos com `-n`/`--dry-run`), `git checkout` com `--`, `.` ou `-f`, e `git restore` que mexe na árvore (sem `--staged`, ou com `--worktree`);
- escrita em banco por cliente SQL (`sqlcmd`, `psql`, `mysql`, `sqlite3`, `Invoke-Sqlcmd`): com um verbo de escrita no comando (`insert`, `update`, `delete`, `merge`, `drop`, `alter`, `truncate`, `create`) ou com script que o hook não consegue ler (`-i`, `-f`, `--file`, `-InputFile`, redirecionamento ou pipe). Um `select` simples passa;
- leitura de `.env` e `.env.<algo>` (pelo `Read`, pelo `Grep` ou citado num comando). Modelo sem segredo passa: `.env.example`, `.sample`, `.template`, `.dist`, `.defaults`, `.schema`;
- segredo do .NET: `dotnet user-secrets list|set|remove|clear` (o `init` passa), o `secrets.json` da pasta `UserSecrets` e certificado `.pfx`/`.p12`, pelo `Read`, pelo `Grep` ou citado num comando;
- [segredos fora do chat](#segredos-fora-do-chat): qualquer citação da pasta `~/.dev-ai-setup` (leitura, `Import-Clixml`, curinga), `segredo.py usar` de segredo de produção ou sem um nome fixo no comando, e `segredo.py apagar`. O `usar` de segredo de teste e o `listar` passam;
- leitura de outros cofres: `Get-Secret` e `op read`.

Você aprova na hora e o Claude segue. No modo auto a caixa também aparece, porque pergunta de hook não vai para o classificador (doc `hooks`).

**Falsos positivos e lacunas.** O hook procura no texto do comando inteiro, então também pergunta quando o padrão aparece só numa mensagem de commit ou num `echo`; o falso positivo custa um clique. Isso vale também para o cliente SQL: um verbo dentro de um `select` ou o nome do cliente numa mensagem de commit também perguntam. Pelo mesmo motivo, comando que só cita o `.env` sem lê-lo (`cp .env.example .env`, `--env-file .env`) também pergunta. Ficam de fora: busca recursiva que passa pelo `.env` sem nomeá-lo (`grep -r`, `findstr /s`, o `Grep` numa pasta), o `appsettings.*.json` (o agente lê o tempo todo, e perguntar a cada leitura viraria clique automático), `git switch --discard-changes`, `git stash drop`/`clear` e o `segredo.py` chamado por cópia com outro nome, com o nome montado em pedaços ou importado como módulo num `python -c`. Com o caminho do script numa variável (`$s usar NOME`), a guarda pergunta se o segredo é de produção ou se o nome não está escrito no comando. Também ficam de fora o `usar` guardado numa variável e o comando gravado num script que é rodado depois.

**Regra que libera tudo vence a guarda.** Na CLI 2.1.81 em modo `-p`, com `--allowedTools Bash`, o hook respondeu `ask` e o comando rodou sem pergunta (medido em 2026-12-19; vale para todos os casos da guarda, não só os de segredo). Não libere `Bash` ou `PowerShell` por inteiro nas permissões. Versões mais novas não foram testadas.

**Nas outras ferramentas** o mesmo `guarda.py` roda com `--ferramenta`, pelo lançador, e responde no formato de cada uma (doc dos hooks de cada ferramenta, conferida em 2026-12-03):

| Ferramenta | Evento | Como pergunta |
|---|---|---|
| Codex | `PreToolUse` em `~/.codex/hooks.json` | O Codex lê o `ask` e deixa o comando rodar, então a guarda **nega** e manda o agente pedir o sim em texto. Com o sim, ele repete o comando com o prefixo `GUARDA_CONFIRMADO=1` (no PowerShell, `$env:GUARDA_CONFIRMADO=1;`), que passa. É instrução, não trava: o agente consegue usar o prefixo sem perguntar. O `apply_patch` não é conferido. |
| Cursor | `beforeShellExecution` e `beforeReadFile` em `~/.cursor/hooks.json` | No shell, `permission: "ask"`. A leitura de arquivo só aceita permitir ou negar: a do `.env` e do segredo do .NET é negada, com a orientação de ler pelo terminal, que pergunta; a da pasta de segredos é negada, com a orientação de usar o `segredo.py usar`. |
| Copilot | `preToolUse` em `~/.copilot/hooks/guarda.json` | `permissionDecision: "ask"`. No modo autopilot e no agente na nuvem o Copilot troca o `ask` por negar. |

Nas três, a guarda procura o comando e o caminho pelo nome do campo (`command`, `path`, `file_path`...), e não pelo nome da ferramenta, que muda entre elas. O `--doctor` roda a do Cursor e a do Copilot com uma entrada inofensiva; a do Codex fica de fora, como a do Claude no grupo `hooks`.

Entra com ou sem o segundo cérebro. Erro do script não trava a sessão e vai para `~/.claude/hooks/guarda/state/erro.log`, que o `--status` conta.

## Segredos fora do chat

O `segredo.py` (`~/.claude/hooks/segredo/`) guarda um token e o entrega só ao comando que precisa dele. Assim o valor não passa pelo chat, pelo código nem pelo git. Só funciona no Windows: no macOS e no Linux ele avisa, sai com erro e não grava nada.

> **Limite: isto não protege o token contra o agente.** O agente roda com o seu usuário e consegue abrir o arquivo, ou pedir a um comando que imprima o valor. Use para token de teste ou de baixo risco. Token de produção pede permissão mínima no próprio serviço e aprovação a cada uso; a marca `--producao` só faz a guarda perguntar.

**Guardar.** Você roda no seu PowerShell, e o valor é pedido depois, sem aparecer na tela:

```powershell
python "$HOME/.claude/hooks/segredo/segredo.py" guardar API_TOKEN
```

Com segredo de produção, acrescente a marca:

```powershell
python "$HOME/.claude/hooks/segredo/segredo.py" guardar LOJA_TOKEN --producao
```

O script recusa o valor escrito no comando e recusa rodar sem um console de verdade, que é o caso dos comandos do agente e do Git Bash. No console antigo do Windows, cole com o botão direito: o `Ctrl+V` entra como caractere de controle, e o script recusa. Guardar de novo com o mesmo nome troca o valor, com confirmação, e mantém a marca de produção.

**Usar.** O agente roda, e o comando recebe o valor na variável de ambiente com o nome do segredo. As aspas simples importam: sem elas, quem expande a variável é o shell de fora, que não a tem.

```powershell
python "$HOME/.claude/hooks/segredo/segredo.py" usar API_TOKEN -- pwsh -NoProfile -Command 'Invoke-RestMethod https://api.exemplo.com/eu -Headers @{ Authorization = "Bearer $env:API_TOKEN" }'
```

O código de saída do comando é repassado. **Se o comando imprimir o valor** (`--verbose`, `curl -v`, um log), ele aparece na conversa, e o script não tem como impedir: troque o token.

**Ver os nomes e apagar.** Não existe ação que mostre o valor.

```powershell
python "$HOME/.claude/hooks/segredo/segredo.py" listar
```

```powershell
python "$HOME/.claude/hooks/segredo/segredo.py" apagar API_TOKEN
```

**Onde fica.** Um arquivo por segredo em `~/.dev-ai-setup/segredos`, cifrado com a DPAPI: só o mesmo usuário, na mesma máquina, abre. O nome e a marca de produção ficam legíveis. O script recusa gravar se a pasta estiver dentro de um repositório git ou do OneDrive. Ela não fica no `AppData` porque aplicativo empacotado, como o Claude desktop, pode gravar lá numa cópia própria. O `--remover` não apaga os segredos.

**No Codex**, depende do `sandbox` da seção `[windows]` do `config.toml` (medido em 2026-12-19, com `codex sandbox` e em sessão do `codex exec`):

| Sandbox | O que acontece |
|---|---|
| `elevated` | Os comandos rodam com outro usuário do Windows (`CodexSandboxOffline`). Ele lê o arquivo, mas a DPAPI não abre, e o Python instalado no seu perfil nem inicia. O `usar` precisa rodar **fora do sandbox, com a sua aprovação**; em sessão com aprovação `never`, não funciona. |
| `unelevated` | Roda com o seu usuário, e o `usar` funciona dentro do sandbox. Com o PowerShell 7 da Microsoft Store na frente do `PATH`, o `codex exec` não conseguiu abrir o shell (`CreateProcessAsUserW failed: 5`), e o teste só passou com o PowerShell do Windows. |

Não troque para `unelevated` só por causa disto: enfraquece o sandbox inteiro. O `shell_environment_policy` não interfere, porque filtra o que o Codex passa ao shell, e a variável só nasce depois, no processo filho do script.

**Segredo de servidor MCP** não precisa do script, porque as ferramentas já têm como ler de fora da configuração:

- Claude Code: `${VAR}` no `.mcp.json` (lê a variável de ambiente) ou `headersHelper` (um comando que devolve os cabeçalhos);
- Codex: `bearer_token_env_var` na seção do servidor no `config.toml`.

## Context7 e MarkItDown

- **Context7:** o agente busca a documentação de uma biblioteca na versão que o projeto usa (Angular 15 e 17, .NET 6 e 8), em vez de lembrar a API de outra versão. Entra como servidor remoto, `https://mcp.context7.com/mcp`, sem Node e sem chave (limite gratuito). A consulta, com o nome da biblioteca e o assunto, vai para o servidor da Upstash; o código do projeto não vai. Para pedir de forma explícita, diga "use context7" no pedido.
- **MarkItDown** (Microsoft): converte PDF, Word, Excel, PowerPoint, HTML e outros em Markdown, na máquina. Entra em venv próprio, `~/.claude/hooks/venv-markitdown`, criado com o primeiro Python 3.10 ou mais novo que rodar de verdade, em versão fixa (`markitdown[all]==0.1.9` e `markitdown-mcp==0.0.1a8`, na constante `MARKITDOWN_PACOTES`), com a pergunta de sempre antes de instalar. O venv evita o `pip` do sistema recusando a instalação no Linux e no macOS (PEP 668) e não depende do Python dos hooks. Quem instalou antes pelo `pip` do Python dos hooks continua funcionando: sem o venv, o kit usa o pacote que achar lá, e o venv só é criado numa instalação nova do MarkItDown. A conversão é local: o MarkItDown só usa a rede quando recebe uma URL `http(s)` ou é configurado para o Azure Document Intelligence, e o kit não configura.

O MarkItDown traz dois jeitos de usar: o MCP (`convert_to_markdown`, que recebe um `file://` e devolve o texto inteiro para a conversa) e a CLI, melhor para arquivo grande porque grava em disco e o agente lê só o trecho que precisa:

```bash
~/.claude/hooks/venv-markitdown/bin/python -m markitdown contrato.pdf -o contrato.md
```

No Windows, o Python do venv é `~/.claude/hooks/venv-markitdown/Scripts/python.exe`.

Onde cada um entra:

| Ferramenta | Como |
|---|---|
| Claude | `claude mcp add --scope user` (`--transport http` no Context7), uma pergunta por servidor, como o Playwright |
| Codex | seções `[mcp_servers.context7]` e `[mcp_servers.markitdown]` acrescentadas no fim do `~/.codex/config.toml`, com backup e preservando o CRLF do app |
| Cursor | `~/.cursor/mcp.json` |
| Copilot | `~/.copilot/mcp-config.json` (`type: "http"` no Context7) |

O MCP do MarkItDown só é registrado depois que o pacote está instalado: sem ele, o servidor quebraria em toda sessão. O comando dele é o caminho absoluto do Python do venv (`python -m markitdown_mcp`); se o venv mudar de lugar, apague a entrada `markitdown` e rode o `--aplicar` de novo. Servidor que já existe com o mesmo nome fica como está, nas quatro ferramentas. O `instalar-copilot.ps1` grava só o Context7.

Para provar que os dois funcionam:

```bash
python instalar.py --testar-mcp
```

Ele fala o protocolo MCP com os servidores de verdade: no Context7, inicia a sessão HTTP e pede o `resolve-library-id` do React; no MarkItDown, converte um HTML de prova pela CLI e pelo MCP (`python -m markitdown_mcp` por stdio). Sai com 1 se algum falhar. O `--aplicar` roda o mesmo teste no fim, só para informar: rede fora do ar não desfaz a instalação. Dentro de cada ferramenta, a conferência é a lista de MCP dela (`claude mcp list` mostra `✓ Connected`; no Codex, `codex mcp list`).

## Esforço por modelo no Claude

Do Opus 5.5, Sonnet 5.5, Haiku 5.5 e Fable 5.2 em diante, o Claude Code ignora o `effortLevel` do topo do `~/.claude/settings.json`: o nível só vale por modelo, em `modelSettings`. O `--aplicar` grava `"effortLevel": "medium"` para Opus 5.6, Sonnet 5.6, Haiku 5.5 e Fable 5.2, só onde não há nível:

```json
"modelSettings": {
  "claude-opus-5-6": { "effortLevel": "medium" }
}
```

Nível já escolhido na máquina, pelo `/effort` ou à mão, fica como está, e as outras chaves do modelo também. Para uma tarefa difícil, suba o nível com `/effort`. O `effortLevel` do topo não é apagado, porque ainda vale para os modelos anteriores. O `--doctor` mostra o nível de cada modelo no grupo `esforco`. Modelo novo entra na constante `ESFORCO_POR_MODELO` do `instalar.py`.

## Modelo do subagente no Codex

Sem configuração, o subagente do Codex herda o modelo e o esforço do principal, o mais caro. A `/demanda` grande roda o `subagent-driven-development`, que lança um subagente por tarefa, e é aí que o custo aparece. O `--aplicar` grava na tabela `[agents]` do `~/.codex/config.toml`:

```toml
[agents]
default_subagent_model = "gpt-6.2-sol"
default_subagent_reasoning_effort = "medium"
```

É o equivalente do `sonnet`/`medium` do modo orquestrador do Claude. A revisão não fica no padrão: a `/demanda` do Codex lança todo revisor (do diff na média; de spec, de qualidade e o final no SDD) com `fork_turns: "none"`, `model: "gpt-6.3-astra"` e `reasoning_effort: "high"` (se o Codex recusar o modelo, o mais forte da lista do spawn, ainda em `high`), e o implementador sem modelo nem esforço, para valer o padrão. Essa regra vence a do Superpowers, que manda informar modelo e esforço em todo spawn. O pedido no spawn vence o padrão, mas só sem o histórico do pai: com `fork_turns: "all"`, o padrão do Codex, o spawn não aceita modelo nem esforço.

Chave que já existe fica como está, com ou sem a outra. Se a tabela `[agents]` existir, as chaves entram nela; se não, ela vai para o fim do arquivo. O backup e o CRLF seguem o que vale para os MCP. Se o modelo não estiver no catálogo local (`~/.codex/models_cache.json`), o instalador avisa e grava só o esforço. `[agents]` definido por chave pontuada (`agents.x = …`) ou tabela inline não recebe nada, e o `--aplicar` avisa. Sem o `tomllib` (Python < 3.11), que validaria o resultado, o kit só mescla a forma simples: no máximo um `[agents]` e nenhuma string multilinha no arquivo. Com o [orquestrador](referencia.md) desligado, nada é gravado.

Conferido na CLI 0.178 do app, no Windows, pelo `turn_context` gravado em `~/.codex/sessions`, e não pelo que o modelo diz de si, que errou: o subagente sem pedido rodou no padrão, e o subagente com pedido explícito rodou no modelo pedido. A [issue 19399](https://github.com/openai/codex/issues/19399), sobre arquivo de agente nomeado ignorado no Windows, não atinge esse padrão. O `qa.toml` do kit não fixa modelo e fica com o padrão.

## Compactação local (Claude)

O resumo da compactação parafraseia, e o que se perde primeiro é o literal: caminho de arquivo, texto de erro, pedido do usuário. As peças abaixo cuidam disso, todas sem modelo próprio e sem rede.

Com ou sem o segundo cérebro:
- **Quando compactar:** o instalador grava `"autoCompactWindow": 400000` (compacta sozinho em ~40% da janela de 1M, no lugar de pedir o resumo e dar `/compact` à mão) e `"idleCompaction": false`. O kit guarda no `~/.claude/dev-ai-setup.json` (`settings_kit`) o valor que gravou em cada uma: se o `settings.json` ainda tem esse valor, a chave é do kit e acompanha o padrão novo a cada `--aplicar`; se tem outro, foi escolhido na máquina, fica, e o `--aplicar` diz numa linha que manteve. Instalação anterior a esse registro: só o padrão antigo do kit (750000) é trocado. Até 2026-12-06 o padrão era 750000; caiu para 400000 porque o contexto menor deixa cada turno mais barato, gasta o limite do plano mais devagar e mantém o modelo mais focado, e a perda das compactações a mais é o que as peças abaixo devolvem. Tarefa que precisa de muito contexto aberto sobe o valor no seletor do app, só naquela sessão. O `modelSettings.<modelo>.autoCompactWindow` que o app grava ao mexer no seletor vence a chave de cima; o kit não o altera, e o `"auto"` dele dava 400 mil na data da troca. A compactação por ociosidade, ligada no padrão do Claude Code, compactava a conversa com mais de 200K tokens depois de cerca de uma hora parada; medido em 2026-11-22, as automáticas dispararam entre 202K e 687K tokens. O custo de desligá-la: voltar a uma conversa grande depois de uma hora refaz o cache inteiro.
- **O que o resumo preserva:** a seção `Compact instructions` do `~/.claude/CLAUDE.md`, que a documentação do Claude Code indica para orientar o resumo.
- **`/resumo-sessao`** (`/dev-ai-kit:resumo-sessao`, do [plugin](#plugin-dev-ai-kit); cópia solta em `~/.claude/skills/resumo-sessao` só sem o plugin; chamada à mão): escreve um resumo bem detalhado da sessão (objetivo, pedidos, estado, arquivos, comandos, erros, decisões, próximos passos), mostra e grava em `~/.claude/hooks/segundo-cerebro/state/resumo-<sessão>.md`. O caminho é absoluto porque, no plugin, a pasta da skill fica no cache do plugin, longe dos hooks. Depois do próximo `/compact` ou da compactação automática, ele volta ao contexto literal, uma vez só (o arquivo vira `.reinjetado.md`). Nenhuma skill nem hook consegue disparar o `/compact`: esse passo continua com você, ou com a compactação automática. No Cursor, a variante do plugin grava em `~/.cursor/resumos/resumo-<data-hora>.md` e não volta sozinha, porque o Cursor não tem hook de reinjeção: para retomar, cole o caminho no chat e peça para ler o arquivo.

Com o segundo cérebro, três hooks completam:
- **`PreCompact`** (`pre_compact.py`): antes do resumo, lê o transcript e grava em `state/compact-<sessão>.json` o primeiro pedido e os últimos 11 (literais), os arquivos criados ou editados que deram certo (`Write`, `Edit`, `MultiEdit`, `NotebookEdit`) e os últimos 5 erros de `Bash`/`PowerShell`, com o comando. Ele não escreve no stdout: no `PreCompact`, o stdout viraria instrução para o resumo.
- **`SessionStart` com `matcher: compact`** (`reinjecao.py`): devolve ao contexto o resumo da skill, se houver, e o bloco `<compactacao-local>`, juntos em até 9500 caracteres (`max_chars_compactacao` no `config.json`). Resumo que não cabe em 60% disso vira uma ordem para ler o arquivo. É um hook separado do `session_start.py` por causa do teto de 10.000 caracteres por `additionalContext`: até 2026-11-22 o bloco ia junto com o contexto do segundo cérebro e chegava cortado.
- **`PostCompact`** (`post_compact.py`): grava o resumo que a compactação gerou em `state/resumos/<data>-<sessão>.md`, para ler ou comparar. Esses arquivos não são apagados pela limpeza do `--aplicar`.

O formato do transcript não é interface estável. Se o hook não reconhecer nenhuma mensagem, o estado sai com `situacao` diferente de `ok`, nada é reinjetado e o `erro.log` ganha uma linha, que o `--status` conta.
