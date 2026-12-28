# dev-ai-kit

Configuração do Claude Code, do Codex, do Cursor e do GitHub Copilot que uso em todas as máquinas. Um instalador leva tudo para a máquina, e o repositório continua sendo a fonte: edite aqui, commite e aplique. Dentro da máquina, o kit se chama `dev-ai-setup` (pastas de backup, estado e instruções).

## O que vem no kit

| Peça | Onde entra | O que faz |
|---|---|---|
| **Modo orquestrador** | Claude (`~/.claude/CLAUDE.md`) | Quando delegar a subagente, qual modelo usar e como fazer o briefing. |
| **`/demanda`** | as quatro ferramentas | Lê a task, classifica o tamanho e escolhe o caminho; chama o Superpowers só em demanda grande. Vem no [plugin `dev-ai-kit`](guia/como-funciona.md#plugin-dev-ai-kit): `/dev-ai-kit:demanda` no Claude (o autocompletar acha por `/demanda`). |
| **Agente `qa`** | as quatro ferramentas | Valida a entrega no navegador, em desktop e mobile, contra os critérios de aceite. No plugin, `dev-ai-kit:qa`. |
| **Superpowers** | as quatro ferramentas | Plugin `obra/superpowers`, na mesma versão fixa em todas. |
| **Segundo cérebro** | as quatro ferramentas (opcional) | Cofre de notas no Obsidian, com hooks que injetam os índices no início da sessão e cobram o registro no fim, mais o `_SISTEMA` (protocolo, regras de trabalho e de código, templates). |
| **Guarda** | as quatro ferramentas | Pede confirmação (no Codex, nega e pede o sim em texto) antes de migration, DACPAC, escrita em banco, push forçado ou que apaga branch, `reset --hard`, git que descarta alteração (`clean`, `checkout --`, `restore`), leitura de `.env`, de segredo do .NET e da pasta de segredos, e uso de segredo de produção. |
| **Segredos** | Claude, Codex, Cursor e Copilot, só no Windows | `segredo.py`: guarda token de teste cifrado, fora do chat, e entrega o valor só ao comando que precisa dele ([como usar e limites](guia/como-funciona.md#segredos-fora-do-chat)). |
| **Context7 e MarkItDown** | as quatro ferramentas | MCP com a documentação da biblioteca na versão do projeto, e conversão local de PDF, Word, Excel e PowerPoint em Markdown. A curadoria mensal avisa quando um MCP do kit muda a skill ou as instruções que publica; para desligar as skills de MCP existe a chave `disableDirectMcpSkills`, só em configuração gerenciada, que o kit não liga ([detalhes](guia/como-funciona.md#segundo-cérebro-em-cada-ferramenta)). |
| **Compactação local** | só Claude | Compacta em ~40% da janela e guarda o que o `/compact` costuma perder. Tudo na máquina, sem modelo e sem enviar nada a terceiros. |

**O que nunca entra aqui:** as notas do cofre e o mapa de clientes de cada máquina. Cada cofre nasce vazio e aprende com o trabalho daquela máquina. Quem trabalha em mais de uma pode ligar o cofre a um repositório git privado seu ([como](guia/como-funciona.md#cofre-em-várias-estações)).

## Sumário

- [O que vem no kit](#o-que-vem-no-kit)
- [Instalar numa máquina nova](#instalar-numa-máquina-nova)
- [Comandos do instalador](#comandos-do-instalador)
- [Atualizar uma máquina](#atualizar-uma-máquina)
- [Mais documentação](#mais-documentação)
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

O cofre fica só nesta máquina. Para usar o mesmo cofre em outra, ou copiar cada nota para outro disco, veja [Cofre em várias estações](guia/como-funciona.md#cofre-em-várias-estações).

Para ligar o segundo cérebro depois:

```bash
python instalar.py --com-cofre --aplicar
```

### 4. Aceite (ou não) o que falta

O `--aplicar` oferece instalar o que falta para o kit funcionar inteiro, uma pergunta por item e com Não como padrão:

- **CLI do Claude**, quando a pasta `~/.claude` existe mas o comando `claude` não (caso de quem só tem o app de desktop). Sem ela, o Superpowers do Claude não entra.
- **CLI do Copilot**, quando o Copilot foi detectado sem ela.
- **Node e o Playwright MCP do Claude**, que o agente `qa` usa.
- **MarkItDown**, num venv próprio (ver [Context7 e MarkItDown](guia/como-funciona.md#context7-e-markitdown)), e os MCP do Context7 e do MarkItDown no Claude.

Usa o `winget` no Windows, o Homebrew no macOS e o `npm` no Linux; o Node no Linux fica com você. `--sim` aceita tudo sem perguntar, menos os [extras](guia/referencia.md#extras). Sem terminal para perguntar, nada é instalado. O `winget` roda com `--accept-package-agreements` e `--accept-source-agreements` quando você aceita com `--sim`.

Os extras (skills de terceiros, REA e a curadoria agendada) têm a própria pergunta, depois desta. No fim, o `--aplicar` roda o [doctor](guia/referencia.md#doctor).

### 5. Reinicie as ferramentas

Reinicie o Claude Code (e as outras ferramentas abertas). **No Codex, aprove os hooks** na tela de hooks: ele só roda hook aprovado.

### Máquina sem Python, só com o Copilot (Windows)

Para máquina de cliente cuja política bloqueia o Python, o `instalar-copilot.ps1` grava para o Copilot o mesmo que o `instalar.py`, só com o Windows PowerShell 5.1. Passo a passo em [guia/copilot-sem-python.md](guia/copilot-sem-python.md). Se a política bloqueia também script, comece pelo [maquina-restrita/LEIA-ME.md](maquina-restrita/LEIA-ME.md).

## Comandos do instalador

Todos são opções do `python instalar.py`. Sem opção, ele só mostra o que faria. Opção que ele não conhece sai com 2, sem fazer nada: um erro de digitação não vira instalação.

| Opção | O que faz |
|---|---|
| `--aplicar` | Instala ou atualiza. Com `--forcar`, sobrescreve também o que foi editado na máquina. |
| `--diff` | Mostra o que mudaria, com diff. |
| `--status` | Versão do kit, Superpowers, MCP do Claude, versão do MarkItDown, peças desligadas, extras instalados e erros dos hooks. |
| `--remover` | Desfaz a instalação (pergunta antes). |
| `--coletar` | Traz para o repositório o que foi editado na máquina. |
| `--gerar` | Refaz os arquivos gerados a partir de `fontes/`. |
| `--com-cofre` / `--sem-cofre` | Responde à pergunta do segundo cérebro. |
| `--ferramentas=claude,codex` | Fixa as ferramentas, no lugar da detecção. |
| `--sim` | Aceita sem perguntar a instalação do que falta. |
| `--cliente=nome=pasta` | Mapeia um cliente; com `--niveis=2`, uma contratante com clientes finais. |
| `--remoto-cofre=URL` | Junto com `--aplicar`, sincroniza o cofre com um repositório git privado seu. Vazio, para de sincronizar. Ver [Cofre em várias estações](guia/como-funciona.md#cofre-em-várias-estações). |
| `--espelho-cofre=PASTA` | Junto com `--aplicar`, copia cada commit do cofre para outro disco. |
| `--desligar=` / `--ligar=` | Desliga ou religa peças e extras (pelo id), sem desinstalar. |
| `--extras=a,b` / `--sem-extras` | Escolhe os [extras](guia/referencia.md#extras) sem a pergunta: só os listados, ou nenhum. |
| `--testar-mcp` | Testa o Context7 e o MarkItDown falando o protocolo MCP de verdade. |
| `--doctor` | Confere a máquina item a item, só leitura; sai 1 se houver FALHA. Ver [Doctor](guia/referencia.md#doctor). |
| `--rede` | Junto com `--doctor` ou `--aplicar`, liga o teste de rede dos MCP (Context7 e MarkItDown). Sem ele, só sai da máquina a consulta às versões publicadas do Superpowers (um `git ls-remote` no GitHub, limitado a 10 s). |
| `--empacotar` | Gera um zip do kit para outra pessoa, sem dado pessoal. |
| `--publicar` | Leva o mesmo conteúdo do `--empacotar` para o repositório público, com a tag do plugin e uma release por publicação. |
| `--plugin-local` | Junto com `--aplicar`, instala o plugin `dev-ai-kit` do próprio clone, sem tag, para provar uma mudança antes de publicar. |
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

Todo arquivo sobrescrito ganha backup em `~/.claude/backups/dev-ai-setup/<data-hora>/`. O `--aplicar` mantém os 10 backups mais novos e apaga o estado de sessão com mais de 30 dias. A primeira versão de cada arquivo que o kit mexeu fica também em `backups/dev-ai-setup/original/`, que a rotação não apaga: é o que a máquina tinha antes do kit.

**Antes de gravar**, o instalador lê os JSON e TOML da máquina que vai mesclar (`settings.json`, `~/.claude.json`, `hooks.json`, `config.toml`, os `mcp.json`). Se algum estiver inválido, ele não grava nada nesse arquivo, lista a falha no quadro de pendências e deixa o arquivo como está. Arquivo com BOM é lido normalmente.

**Arquivo que saiu do repositório sai da máquina.** Se o kit instalou um arquivo e a origem dele foi removida do repositório, o `--aplicar` e o `--remover` o tiram, com backup. Se ele foi editado na máquina, fica, com um aviso.

**O fim do `--aplicar`** tem um quadro de pendências com o que falhou (`!!`) e o que merece atenção (`aviso`). A saída é 1 se houver alguma falha, e 0 se houver só aviso.

**Edição feita na máquina não é sobrescrita.** O instalador guarda em `~/.claude/dev-ai-setup.json` a assinatura de cada arquivo que instalou. Se o arquivo mudou na máquina desde então, ele aparece como `EDITADO NA MAQUINA` e fica como está. Para resolver:
- `--coletar` traz a edição para o repositório;
- `--aplicar --forcar` descarta a edição e instala a versão do repositório.

**O Superpowers e o Playwright ficam em versão fixa.** O Playwright MCP entra como `@playwright/mcp@0.0.86` (`PLAYWRIGHT_VERSAO`), não mais `@latest`. Uma entrada antiga com `@latest` no Claude, no Cursor ou no Copilot não é trocada sozinha (servidor com o mesmo nome fica como está); o `--doctor` a aponta, e para corrigir é remover a entrada e rodar o `--aplicar`.

**O Superpowers fica numa versão fixa** (`SUPERPOWERS_REF` no `instalar.py`, hoje `v7.1.0`), igual no Claude, no Codex, no Cursor e no Copilot. No Cursor, o kit usa clones próprios do Superpowers e do plugin dev-ai-kit, e isso pede desligar uma vez a importação dos plugins do Claude no Cursor ([como](guia/como-funciona.md#cursor-independente-do-claude)). O `--aplicar` leva todas para essa versão. Ela não sobe sozinha, porque o `/demanda` depende das skills do Superpowers e uma versão nova pode mudá-las; o doctor avisa quando sai uma versão estável mais nova. Para atualizar, leia as notas da versão, troque a constante, rode os testes, commite e aplique em cada máquina.

**O plugin `dev-ai-kit` também** (`KIT_PLUGIN_VERSAO`, tag `v<versão>` do repositório público). Mudou o `/demanda`, o `/resumo-sessao` ou o `qa`: suba a constante, registre o que mudou no [RELEASE-NOTES.md](RELEASE-NOTES.md) (sem a entrada da versão nova, os testes falham), rode `--gerar` e os testes, commite, `--publicar` (cria a tag) e `--aplicar` em cada máquina. Sem subir a versão, o `--publicar` recusa, porque a máquina na tag antiga nunca receberia a mudança.

## Mais documentação

| Arquivo | O que tem |
|---|---|
| [guia/referencia.md](guia/referencia.md) | Mudar a configuração, clientes e projetos, ligar e desligar peças, extras, doctor, status e remoção, compartilhar e publicar |
| [guia/como-funciona.md](guia/como-funciona.md) | Onde cada arquivo vai, segundo cérebro em cada ferramenta, Superpowers, plugin `dev-ai-kit`, guarda, Context7 e MarkItDown, compactação local |
| [guia/copilot-sem-python.md](guia/copilot-sem-python.md) | Instalação só com o PowerShell, para máquina de cliente sem Python |
| [maquina-restrita/LEIA-ME.md](maquina-restrita/LEIA-ME.md) | Passo a passo para máquina de cliente sem Python e sem script: instalar, diagnosticar e medir pelo próprio Copilot |
| [guia/testes.md](guia/testes.md) | O que a suíte cobre e como rodar |

## Fora do escopo

- Bloqueio real de edição no `qa` do Codex: o agente herda as permissões da sessão e só as instruções o impedem de editar.
- As permissões e diretórios de projeto do `settings.json`, que são de cada máquina.

## Licença

[MIT](LICENSE).
