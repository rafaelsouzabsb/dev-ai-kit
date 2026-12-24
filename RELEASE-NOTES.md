# Notas de versão do plugin dev-ai-kit

O que muda em cada tag `v<versão>` do plugin (`/demanda`, `/resumo-sessao` e o agente `qa`). Para receber uma versão nova, rode `python instalar.py --aplicar` em cada máquina e reinicie as ferramentas.

## 1.0.11 (2026-12-23)

- `/demanda` no Claude: abre as notas do segundo cérebro que tocam o assunto. O texto dizia que elas já estavam no contexto, mas o hook traz só os índices.
- `/demanda`: o briefing do `qa` passa a levar as regras de negócio, que o agente usa para testar o caminho negativo.
- `/resumo-sessao` no Claude: lê o identificador da sessão também no PowerShell e, com a peça `compactacao` desligada, não promete que o resumo volta sozinho.

## 1.0.10 (2026-12-16)

- Cursor: a variante do Cursor ganha a `/resumo-sessao`. Ela grava o resumo em `~/.cursor/resumos/` e diz como trazê-lo de volta colando o caminho no chat, porque o Cursor não tem hook que o devolva ao contexto. A partir do Cursor 3.35, que lê o `.cursor-plugin` do plugin importado do Claude, ela tinha sumido do Cursor.
- Cursor: o `qa` perde o `readonly: true`. Em agente de plugin o campo é ignorado, e no agente solto o modo só leitura do Cursor bloqueia também o terminal, o que impede o `qa` de rodar a regressão.
- A `/resumo-sessao` passa a ter fonte única em `fontes/resumo-sessao.md`; a versão do Claude não muda.

## 1.0.9 (2026-12-16)

- `/demanda`: trocar o perfil numa checagem de acesso que já existe também é mudança de permissão, e portanto grande, mesmo que seja uma linha. Numa rodada de testes o modelo tinha classificado esse caso como bug de causa evidente, por não criar permissão nova.

## 1.0.8 (2026-12-16)

- `/demanda` do plugin do Claude: diz que, no Cursor, que importa este plugin, o agente se chama só `qa`, e não `dev-ai-kit:qa` como no Claude Code.

## 1.0.7 (2026-12-16)

- Plugin nativo do Cursor (`.cursor-plugin/plugin.json`), com a skill `demanda` e o agente `qa` só leitura do Cursor. O kit clona o repositório público na tag em `~/.cursor/plugins/local/dev-ai-kit` só quando o Claude não tem o plugin. Com o plugin no Claude, o Cursor continua importando o dele, e o clone nativo sai, para a `demanda` e o `qa` não aparecerem duas vezes.
- Com o plugin nativo, o `qa` solto de `~/.cursor/agents/` sai, e a `demanda` solta de `~/.agents/skills/` também, quando o Codex e o Copilot presentes já têm o plugin.
- Nenhuma mudança no texto das skills nem do agente.

## 1.0.6 (2026-12-15)

- Os manifestos passam a trazer autor, licença e palavras-chave. No Codex, o plugin ganha nome, descrição curta e longa, categoria e prompts de exemplo no navegador de plugins do app.
- No Codex, a descrição e as palavras-chave citam só o `demanda`, que é o que o plugin dele leva (o `qa` continua cópia solta em `~/.codex/agents/`).
- Nenhuma mudança no texto das skills nem do agente.

## 1.0.5 (2026-12-15)

- `/demanda`: qualquer mudança de schema (até uma coluna opcional), de permissão ou de dado existente é sempre grande, sem reavaliar se o risco parece baixo. Antes, o modelo citava a regra e classificava como média ou pequena.
- `/demanda`: a regra vale também para bug com causa evidente, e pedido para restringir ou liberar acesso conta como mudança de permissão, mesmo descrito como defeito.
- `/demanda`: pequena é só uma camada (só back ou só front); back e front juntos é média, mesmo com poucos arquivos.
- Testes de comportamento do `/demanda` com o `claude -p` de verdade (ver [guia/testes.md](guia/testes.md)).

## 1.0.4 (2026-12-15)

- `/demanda` no Codex: os revisores rodam com `gpt-6.3-astra` em esforço `high` e `fork_turns: "none"`; o implementador fica no modelo padrão de subagente da máquina.

## 1.0.3 (2026-12-09)

- `/demanda` grande: o `writing-plans` recebe o método subagent-driven como já escolhido e não pergunta Native ou SDD (mudança do Superpowers 7.0.2).

## 1.0.2 (2026-12-06)

- `/demanda` média no Claude: a revisão independente do diff roda com `opus` em esforço `high`.

## 1.0.1 (2026-12-04)

- `/resumo-sessao` grava o resumo em `~/.claude/hooks`, e não numa pasta relativa à skill, que muda a cada versão do plugin.

## 1.0.0 (2026-12-04)

- Primeira versão como plugin: `/demanda`, `/resumo-sessao` e o agente `qa`, com prefixo `dev-ai-kit:` e versão por tag.
