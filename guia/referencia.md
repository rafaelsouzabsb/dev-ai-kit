# Referência

Configuração, clientes, peças, extras, doctor, status e publicação. A instalação e os comandos estão no [README](../README.md).

## Mudar a configuração

O repositório é a fonte: **edite aqui**, commite e rode `--aplicar`.

**O `/demanda`, o `/resumo-sessao` e o `qa` têm uma fonte só**, em `fontes/`. Os trechos que valem só para uma ferramenta ficam entre `<!-- claude -->` e `<!-- /claude -->`, ou entre `<!-- codex -->` e `<!-- /codex -->`. Depois de editar a fonte, refaça os arquivos gerados (as cópias soltas em `claude/`, `agentes/`, `codex/`, `cursor/` e `copilot/`, a árvore `plugin/` e os manifestos do plugin) e commite tudo. Se a fonte e os gerados estiverem fora de sincronia, o instalador e os testes recusam rodar.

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
- é também o único caminho de uma edição do `_SISTEMA` até as outras estações, porque ele [não sincroniza com o cofre](como-funciona.md#o-que-sincroniza);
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

**No `instalar-copilot.ps1`**, o `-Clientes` sozinho deixaria os clientes sem pasta. O `-Pastas` informa as pastas de cada cliente, na ordem do `-Clientes`, com os clientes separados por `|` e as pastas de um cliente por `;`:

```powershell
powershell -ExecutionPolicy Bypass -File instalar-copilot.ps1 -Cofre D:/segundo-cerebro -Clientes a,b -Pastas 'D:/a1;D:/a2|D:/b' -Aplicar
```

O `instalar.py`, quando o `maquina.json` traz clientes sem pasta, pergunta por elas.

**E-mail de commit por contratante.** Na primeira sessão num repositório git de um cliente do mapa, o agente pergunta uma vez qual e-mail aquela contratante espera nos commits, sugerindo os que você já usou ali, e grava com `mapear.py --cliente <nome> --email <email>` (`--email -` desliga a checagem). Depois disso, se o `user.email` do repositório for outro, o início da sessão traz um aviso para corrigir antes do primeiro commit. Os e-mails ficam só no `config.json` da máquina.

## Repositório e espelho do cofre

| Opção, junto com `--aplicar` | Chave no `config.json` | Valor vazio |
|---|---|---|
| `--remoto-cofre=URL` | `remoto_cofre` | para de sincronizar; o `origin` do cofre fica |
| `--espelho-cofre=PASTA` | `espelho_cofre` | esquece o espelho; o remoto `backup`, o `post-commit` e o `post-merge` ficam |

A escolha vale para os `--aplicar` seguintes, sem repetir a opção. Na primeira instalação, as duas chaves podem vir do `maquina.json`. Sem `--aplicar`, o instalador só mostra o que mudaria. URL com senha ou caminho relativo saem com 2, sem fazer nada. Passo a passo, o que sincroniza e os avisos: [Cofre em várias estações](como-funciona.md#cofre-em-várias-estações).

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
| `orquestrador` | A seção "Modo orquestrador" sai do `~/.claude/CLAUDE.md` (entre os marcadores `orquestrador:inicio` e `orquestrador:fim`). Se o arquivo foi editado na máquina, fica como está, como no `--aplicar`. Enquanto a peça estiver desligada, o `--coletar` pula o `CLAUDE.md`. No Codex, o `--aplicar` não grava o padrão de modelo e esforço do subagente no `config.toml`. O que já foi gravado fica: para tirar, apague as duas chaves `default_subagent_*` da tabela `[agents]`. |
| `guarda` | O hook continua no `settings.json` e sai logo no início, sem perguntar nada. |
| `plugin` | O plugin `dev-ai-kit` (`/demanda`, `/resumo-sessao` e o `qa`), do mesmo jeito que o Superpowers: `enabledPlugins` no Claude, `enabled = false` no Codex, `copilot plugin disable` no Copilot. No Cursor, que não tem chave para desligar plugin local, o clone nativo sai de `~/.cursor/plugins/local/` e espera em `~/.cursor/dev-ai-kit-desligado`, de onde o `--ligar` o devolve. A cópia solta que o plugin substituiu não volta. |
| `superpowers` | Claude: `enabledPlugins` em `false`. Codex: `enabled = false` na seção do plugin no `config.toml` (a CLI do Codex não tem `disable`). Copilot: `copilot plugin disable`. No Cursor, com a importação do Claude ligada, segue o Claude; com o clone local do kit, o instalador avisa para desligar pela tela de plugins. O `--aplicar` só desliga: religar fica com o `--ligar`, para não religar o que alguém desligou à mão. |

A escolha fica em `~/.claude/dev-ai-setup-pecas.json`, lida pelo instalador e pelos hooks. O `--aplicar` a respeita, o `--status` lista as peças desligadas e o `--remover` não apaga o arquivo. O `instalar-copilot.ps1` não tem esse comando.

> **Não verificado** (2026-11-25): se o Codex respeita o `enabled = false` do Superpowers e se o Cursor deixa de importar um plugin desligado no Claude.

## Extras

Peças de terceiros e uma tarefa agendada, que o `--aplicar` oferece uma a uma. O manifesto é o `extras.json`; o código de terceiros é baixado na hora da instalação e nunca entra neste repositório nem no pacote público, só a referência.

| Id | Tipo | Origem | Caminho | Commit | Licença |
|---|---|---|---|---|---|
| `grilling` | skill | `mattpocock/skills` | `skills/productivity/grilling` | `fe3b143` | MIT |
| `grill-with-docs` | skill | `mattpocock/skills` | `skills/engineering/grill-with-docs` | `fe3b143` | MIT |
| `domain-modeling` | skill | `mattpocock/skills` | `skills/engineering/domain-modeling` | `fe3b143` | MIT |
| `thermo-nuclear-code-quality-review` | skill | `michael-denyer/pstack-claude` | `plugins/pstack/skills/thermo-nuclear-code-quality-review` | `abedb40` | MIT |
| `security-audit` | skill | `cloudflare/security-audit-skill` | `skills/security-audit` | `c1c8a8c` | MIT |
| `rea` | pacote npm | `rea-agents` 6.8.0 | skill `reverse-engineer-anything` e MCP no Claude | versão fixa | MIT |
| `curadoria` | tarefa | do kit | `curadoria.py`, dia 1 às 9h | do kit | do kit |

As skills vão para `~/.claude/skills/` (Claude) e `~/.agents/skills/` (Codex, Cursor e Copilot), na versão do commit fixo.

**A pergunta.** O `--aplicar` pergunta por extra, com Não como padrão. O `--sim` não alcança os extras: quem aceita tudo sem olhar não instala código de terceiros. Sem terminal para perguntar, o extra fica sem resposta, com um aviso, e nada é instalado. Para escolher sem a pergunta:

```bash
python instalar.py --aplicar --extras=grilling,security-audit
```

```bash
python instalar.py --aplicar --sem-extras
```

A escolha fica no estado da máquina, e o `--aplicar` seguinte não pergunta de novo. O `--desligar=` e o `--ligar=` aceitam o id de um extra: desligar tira a skill (ou a tarefa) da máquina, e religar a instala de novo, na versão do manifesto.

**Pasta que já existe.** Se o destino da skill já existe e não é do kit, o instalador pergunta antes de adotá-lo (Não é o padrão). Adotado, vira do kit e é atualizado com o manifesto. Recusado, fica como está e a pergunta não volta.

**Atualizar uma versão fixa.** Cada extra aponta para um commit completo, que não muda sozinho. Para subir:
1. edite o `commit` (ou a `versao`, no REA) em `extras.json`;
2. rode os testes, e uma vez com a rede ligada, para o teste que baixa o commit de verdade:
   ```powershell
   $env:DEV_AI_SETUP_REDE = "1"; python -m unittest discover tests
   ```
3. commite;
4. rode `python instalar.py --aplicar` em cada máquina.

**REA** (`rea-agents`, engenharia reversa de JavaScript, Electron, web e binários). Precisa de um Node na faixa do próprio pacote (`^22.23.4 || ^24.22.1 || >=26.12.1`, lida do `extras.json`). O instalador procura um Node compatível e instala o pacote com o `npm` que acompanha aquele Node, não com o primeiro `npm` do PATH. Registra o MCP no Claude com o catálogo completo de ferramentas: na 6.8.0 não há filtro por família, então todas as ferramentas do REA aparecem na lista do Claude. Só entra no Claude. O `--doctor` confere o Node, a versão do pacote e o registro.

**Curadoria agendada.** O extra `curadoria` só é oferecido com o segundo cérebro e agenda o `curadoria.py` no dia 1, às 9h, no agendador de cada sistema: `schtasks` no Windows, um LaunchAgent no macOS e uma linha de crontab no Linux. Ver [Segundo cérebro em cada ferramenta](como-funciona.md#segundo-cérebro-em-cada-ferramenta). Se o app do Claude ainda tem a tarefa antiga `curadoria-mensal-cofre` (Scheduled tasks), o kit avisa para apagá-la lá: com as duas, o relatório sai em dobro. O `--doctor` confere que a tarefa existe e que aponta para o lançador atual.

## Doctor

Confere a máquina item a item e **só lê**: nada é gravado na máquina, e os hooks rodam numa cópia temporária. Cada linha sai como `OK`, `AVISO` ou `FALHA`, com o comando de correção embaixo quando há.

```bash
python instalar.py --doctor
```

| Grupo | O que confere |
|---|---|
| `base` | Python (3.9 ou mais novo), git, `maquina.json` e o estado do kit |
| `instalacao` | cada arquivo do kit na máquina contra o repositório: ausente, desatualizado ou editado na máquina |
| `clis` | Claude, Codex, Cursor e Copilot detectados, `claude` duplicado de outra instalação e `claude` abaixo da 2.1.354, em que `opus` e `sonnet` ainda apontam para modelos anteriores ao 5.6 (`AVISO`) |
| `superpowers` | versão instalada em cada ferramenta contra a fixa; aviso quando o GitHub tem uma versão estável mais nova que a fixa (sem acesso ao GitHub, não consulta) |
| `mcp` | Playwright, Context7 e MarkItDown em cada ferramenta; Playwright em `@latest` ou em outra versão é `AVISO`; o MarkItDown é testado com limite de 15 s |
| `hooks` | cada hook gravado nas ferramentas, rodado pelo comando exato que está lá, com o Python real, numa cópia temporária; as 6 partes do `SessionStart` juntas contra o texto inteiro |
| `guarda` | uma pergunta e um silêncio de verdade, pelo pipe do hook |
| `permissoes` | regras `allow` do `~/.claude/settings.json` que valem revisão: login na URL (sai só o número da regra), caminho que não existe mais e `git add`/`git commit` liberados. Só `AVISO`: nenhuma regra é tirada sozinha |
| `esforco` | nível de esforço de cada modelo atual no `~/.claude/settings.json`; `AVISO` quando há `effortLevel` no topo e falta o nível por modelo, porque o do topo não vale para eles |
| `cofre` | repositório git (cofre dentro de outro repositório é `FALHA`), `user.email`, trava velha do git, `_SISTEMA` ainda versionado e pastas fora das categorias. Com `--remoto-cofre`: versão do git, `origin`, branch, o que falta enviar, última sincronização e pendências, sem consultar o remoto. Com `--espelho-cofre`: hooks, acesso à pasta e cada branch em dia |
| `extras` | cada extra instalado na versão do manifesto, o Node e o pacote do REA, e a tarefa da curadoria |

A última linha resume, por exemplo `doctor: 45 ok, 6 aviso(s), 0 falha(s)`. A saída é 1 se houver `FALHA` e 0 só com `AVISO`.

Por padrão, só sai da máquina a consulta às versões publicadas do Superpowers: um `git ls-remote` no GitHub, limitado a 10 s, sem pedir credencial; sem resposta, o item fica OK como não consultado. Com `--rede`, o grupo `mcp` também fala o protocolo MCP com o Context7 e converte um arquivo no MarkItDown:

```bash
python instalar.py --doctor --rede
```

O `--aplicar` termina com o mesmo doctor, e a falha dele entra no quadro de pendências. O `--rede` vale nele também.

## Status e remoção

```bash
python instalar.py --status
```

Os hooks não travam a sessão quando falham, mas anotam o erro em `~/.claude/hooks/segundo-cerebro/state/erro.log` (a guarda, em `~/.claude/hooks/guarda/state/erro.log`), e o `--status` mostra quantos houve.

Desfaz a instalação (pergunta antes):

```bash
python instalar.py --remover
```

O `--remover` tira os arquivos instalados pelo kit, os hooks do segundo cérebro (Claude, Codex, Cursor e Copilot), o `executar.cmd` e as skills dos extras, sempre com backup; a tarefa agendada da curadoria também sai. Ficam:
- os arquivos editados na máquina depois da instalação;
- o cofre e o `_SISTEMA`, com o `origin`, o remoto `backup` e os hooks do espelho, que continuam copiando cada commit;
- os segredos guardados em `~/.dev-ai-setup/segredos` (apague antes com `segredo.py apagar NOME`, se quiser);
- o `config.json` do hook;
- os plugins e o Obsidian;
- os servidores MCP (Playwright, Context7 e MarkItDown) e o venv do MarkItDown (`~/.claude/hooks/venv-markitdown`; quem instalou antes pelo `pip` do sistema tem o pacote lá). Para tirar: `claude mcp remove <nome> --scope user`, a seção `[mcp_servers.<nome>]` do `config.toml` do Codex, a entrada nos JSONs do Cursor e do Copilot, e apagar a pasta do venv (ou `pip uninstall markitdown-mcp markitdown`, no caso antigo).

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
5. faz um commit "Versao gerada do commit `<commit>` do kit", com o seu login e o e-mail noreply do GitHub (`<id>+<login>@users.noreply.github.com`, os dois lidos do `gh`; o `user.name` não entra), e o push na `main`;
6. cria a tag `v<KIT_PLUGIN_VERSAO>` do plugin, se ela ainda não existe, e a envia junto com a `main` num push só (`--atomic`). Se a tag já existe e os arquivos do plugin (`plugin/` e os manifestos) mudaram desde ela, recusa antes de commitar e pede para subir a versão.
7. cria a release `kit-<ano>.<mês>.<dia>` (`.2`, `.3`... se já houver uma no dia), com o assunto dos commits deste repositório desde a publicação anterior e a versão do plugin. Assunto que cita dado pessoal fica de fora. A release só mostra o que saiu: as máquinas continuam instalando o plugin pela tag `v`, que não muda por causa dela.

Sem mudança desde a última publicação, ele avisa e não faz commit (só cria a tag ou a release, se faltar). O repositório público fica em `https://github.com/<dono do origin>/dev-ai-kit` (`NOME_PUBLICO` no `instalar.py`), e o push usa a credencial do git da máquina (`gh auth setup-git`). Issue ou PR aberto lá tem de ser portado à mão para cá: o público é só saída.
