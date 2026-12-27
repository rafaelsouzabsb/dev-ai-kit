---
tipo: sistema
atualizado: 2026-09-18
---

# ⚙️ PROTOCOLO DO SEGUNDO CÉREBRO

Fonte da verdade sobre como o cofre é lido e escrito automaticamente.
O usuário **nunca** pede para consultar nem para registrar. É comportamento padrão.

---

> **Regras de como escrever código** (comentários, XML doc/JSDoc, o que documentar)
> não estão aqui: moram em [[REGRAS-CODIGO]], fonte única compartilhada pelo Claude
> Code e pelo Codex.

## 1. Antes de qualquer tarefa (leitura automática)

1. O hook `SessionStart` já injeta os índices **filtrados para o cliente e o projeto
   atuais**, detectados pelo caminho da sessão. Não leia o cofre inteiro.
   Cada linha vem **rotulada** com a aplicabilidade da nota:

   | Rótulo | Significa |
   |---|---|
   | `[global]` | vale em qualquer cliente e projeto |
   | `[<cliente>]` | vale só naquele contratante |
   | `[projeto:X]` | vale só naquele repositório |

   Ao reaproveitar algo marcado `[<cliente>]` ou `[projeto:]`, confira `versao` e
   `arquitetura` da nota **antes** de aplicar.
2. Abra (`Read`) apenas as notas relacionadas ao tema da tarefa.
3. 🔴 **Isolamento entre projetos — regra dura.** O bloco **OUTROS CLIENTES** é uma
   **vitrine de títulos, não uma fonte**. Não abra e não aplique nada de lá sem o
   usuário pedir explicitamente ("vê se tem algo parecido em outro projeto", ou
   nomeando a nota). Os projetos têm padrões diferentes e um não pode impactar o
   outro sem pedido. Na dúvida, pergunte — não importe.
4. **Versão importa.** Antes de aplicar padrão técnico, confira `versao` e
   `arquitetura` da nota contra o projeto atual. Padrão de Angular 20 num repo
   Angular 9, ou de MVC monolítico num projeto API+SPA, está **errado** mesmo
   parecendo autoritativo.
5. **Conflito:** preferência ou decisão registrada que contradiz o pedido atual →
   avisar **antes** de executar, citando a nota. Nunca sobrescrever em silêncio.

## 2. Depois de qualquer entrega (registro automático)

| O quê | Onde |
|---|---|
| Padrão técnico que funcionou, ou que foi rejeitado + por quê | `01 - PADRÕES/` |
| Decisão + raciocínio + alternativas descartadas | `02 - DECISÕES/` |
| Preferência de estilo, ferramenta ou forma de trabalhar | `03 - PREFERÊNCIAS/` |
| Status e contexto do projeto | `04 - PROJETOS/` |
| Stack e versões do projeto | `05 - STACK/` |
| Lição transversal | `06 - APRENDIZADOS/` |

Depois de escrever ou atualizar, **atualizar a linha no índice da categoria**.
A linha é **uma frase, com resumo de até ~120 caracteres depois do `[[título]]`**: caso novo, corolário e detalhe vão no
corpo da nota. O `SessionStart` corta o que passa de `max_chars_linha` (no
`config.json`) e marca com `[...abra a nota]`; linha longa só gasta o teto dos índices.

---

## 3. Aplicabilidade — a dimensão cliente → projeto → stack

Todo nota carrega no frontmatter quem ela atende. É isso que faz o filtro funcionar.

```yaml
escopo: global | cliente | projeto
cliente: [{{CLIENTES}} | todos]
cliente_final: [nome]                 # opcional: só fato de um cliente final
projetos: [nome-do-repo]
stack: [dotnet, angular]              # em PADRÕES e STACK
versao: ">=8.0" | "15.x" | n/a        # OBRIGATÓRIO em PADRÕES e STACK
arquitetura: api-spa | mvc-monolito | n/a   # OBRIGATÓRIO em PADRÕES e STACK
```

### Cliente final

Algumas contratantes atendem clientes finais, e as pastas seguem
`contratante/cliente-final/projeto`. Para elas, o `config.json` tem `niveis: {"<cliente>": 2}`
e a sessão mostra "cliente final = X". Nota sobre fato desse cliente final (regra de
negócio, ambiente, pessoas, contrato, relatório) leva `cliente_final: [x]`, em minúsculas,
e só aparece no trabalho para ele. Padrão técnico da contratante fica sem o campo e vale
para todos os clientes finais dela.

### Como escolher o escopo

| Escopo | Vale para | Exemplos |
|---|---|---|
| `global` | qualquer cliente | preferências, método, ferramental, processo |
| `cliente` | só aquele contratante | padrão preso à stack/versão dele |
| `projeto` | só aquele repositório | decisão local, status |

**Padrão ou aprendizado técnico nasce `cliente` e FICA `cliente`.** O agente **não
promove para `global` por conta própria**, mesmo que pareça universal. Achou que vale
em outro cliente? **Proponha ao usuário e espere ele aprovar** — só então mude o
escopo, generalize o texto e registre a promoção no `## Histórico`.

**Essa promoção aprovada é a métrica de que o cofre paga o próprio custo** — é o que
se conta na revisão de 2026-10-18.

Nasce `global` **sem precisar de aprovação** apenas o que não descreve sistema de
cliente nenhum: preferência do usuário, método de trabalho e ferramental da máquina
(git, shell, Claude Code).

### Versão obrigatória
`versao` e `arquitetura` são obrigatórios em `01 - PADRÕES/` e `05 - STACK/`.
Se o padrão genuinamente não depende de versão (processo, ferramental), escreva
`n/a` **explicitamente** — nunca deixe vazio por esquecimento. Vazio é ambíguo;
`n/a` é uma afirmação.

### Separação entre contratantes
Cada cliente do mapa é uma organização diferente. Nota de escopo `cliente` carrega
**padrão técnico**. Dado de negócio (regra de negócio, ambiente, pessoas, contrato,
relatório) só entra com `cliente_final: [x]`, que limita a nota ao trabalho para ele.
**Credencial não entra em nota nenhuma.** O filtro do hook já limita a exposição; esta
regra cobre o resto.

---

## 4. Projeto novo

Ao começar a trabalhar num repositório que ainda não tem nota:

1. Criar `04 - PROJETOS/<nome-do-repo>.md` a partir de `_SISTEMA/TEMPLATES/_template-projeto.md`.
2. Preencher `cliente`, `stack`, `versao` e `arquitetura` **lendo o repositório**,
   não por suposição: `TargetFramework` nos `.csproj`, `@angular/core` no `package.json`.
3. Se um título da vitrine de outros clientes parecer útil, **citar ao usuário**. Só abrir a
   nota se ele pedir (§1).
4. Fato específico do repo vai no `CLAUDE.md` **dele**, não aqui.

**Não criar nota para repositório em que não se trabalhou.** Nota de projeto nasce
com o primeiro trabalho real — senão o índice incha sem retorno.

## 5. Projeto parado que voltou

Dos 28 repositórios da máquina, a maioria está parada. Quando um voltar:

1. Abrir a nota do projeto. Se existir, **conferir se a stack ainda confere** —
   o repo pode ter sido atualizado, ou o mundo mudou em volta dele.
2. Se a `versao` registrada não bate mais com o repositório, **corrigir a nota e
   registrar no `## Histórico`** antes de usar qualquer padrão dela.
3. Ao pausar um projeto, deixar a nota pronta para a volta:
   ```yaml
   status: pausado
   ```
   e no `## Status atual`: **desde quando**, **por quê** e **onde exatamente parou** —
   qual era o próximo passo. É o que torna a retomada barata.
4. Nota de projeto arquivado (`status: arquivado`) sai do índice ativo mas continua
   no cofre — o histórico dela ainda serve de referência.

---

## 6. Anti-duplicação (regra dura)

1. Antes de criar nota nova, procurar no índice da categoria por assunto equivalente.
2. Se existir → **atualizar a nota existente**. Nunca criar uma segunda nota sobre o
   mesmo assunto.
3. Mudança de ideia → reescrever o corpo com a posição atual e acrescentar uma linha
   em `## Histórico` com data, o que mudou e por quê.
4. Uma nota = um assunto.

## 7. Links, tags e nomes

- Toda nota linka o projeto de origem e os temas relacionados, inclusive de outros clientes.
- Tags: `#padrao #decisao #preferencia #projeto #stack #aprendizado` + o tema.
- Nome do arquivo = o assunto em linguagem natural, sem data. Datas vão no
  frontmatter e no `## Histórico`.

## 8. Como a automação funciona

| Hook | Arquivo | O que faz |
|---|---|---|
| `SessionStart` | `session_start.py` | detecta cliente **e projeto** pelo `cwd`; injeta índices filtrados + roster dos demais; avisa se houver nota órfã ou linha de índice quebrada |
| `Stop` | `stop.py` | espelha o `AGENTS.md` do Codex, **commita o cofre** (sempre, antes de tudo) e cobra o registro, exceto se já registrou depois do último trabalho |

### O `AGENTS.md` do Codex mora no cofre
O Codex não importa arquivo e o symlink no Windows exige administrador, então
`_SISTEMA/AGENTS-CODEX.md` é a **fonte** e o hook `Stop` a copia para
`~/.codex/AGENTS.md` sempre que divergir. **Edite no cofre** — alteração feita direto
em `~/.codex/AGENTS.md` é sobrescrita na próxima sessão, de propósito.
Desligar: `sincronizar_agents: false` no `config.json`.

Os índices entram na ordem de `ordem_indices` (preferências e decisões primeiro, as
categorias volumosas por último), porque quem entra por último é quem o teto corta.
**Subagente não recebe o `SessionStart`** (verificado em 2026-10-11): ele vê o
`CLAUDE.md` global e os arquivos importados, mas não o bloco `<segundo-cerebro>` nem
os índices. O que ele precisa do cofre vai no briefing.

Tudo em `~/.claude/hooks/segundo-cerebro/`. Ajustes no `config.json` — inclusive o
mapa `clientes` (prefixo de caminho → nome do cliente). **Cliente novo entra ali.**

### O cofre é versionado
`git init` feito em 2026-09-18. Cada `Stop` commita o que mudou, então existe
histórico e `git diff` de tudo que o agente escreveu — uma edição automática ruim
deixa de ser perda silenciosa. Desligar: `commit_automatico: false` no `config.json`.

```bash
git -C "{{COFRE}}" log --oneline      # o que mudou e quando
git -C "{{COFRE}}" diff HEAD~1        # o que a última sessão escreveu
```

`.obsidian/` é versionado de propósito (snippet de cores, appearance, grupos do
grafo) — só `workspace.json` fica de fora, porque muda a cada abertura.

### Cofre em mais de uma estação
Só vale quando o `config.json` tem `remoto_cofre`: o início da sessão puxa o que as outras
estações gravaram e o fim de cada resposta envia. Nada a fazer à mão. Para o agente:

- **Aviso `SINCRONIZACAO DO COFRE` no início da sessão:** conte ao usuário no começo da
  resposta e siga os comandos do aviso com ele. Conflito é ele quem decide.
- **Nunca grave senha, token ou chave em nota.** O detector do envio só conhece os
  formatos comuns, e o commit barrado para a sincronização inteira.
- **Fato de uma máquina** (caminho, programa instalado, porta) leva o nome da estação no
  texto: "nesta máquina" não diz qual é quando a nota chega à outra.
- **O `_SISTEMA` não sincroniza.** Edição feita aqui só chega às outras estações pelo
  `--coletar` do `dev-ai-setup`.

### Medir se o cofre vale o custo
```bash
python ~/.claude/hooks/segundo-cerebro/metrica.py
```
Conta padrões e aprendizados **promovidos** de `cliente` para `global`. É o número
da revisão de 2026-10-18. Preferências não entram — transferem por definição.

O Codex tem hooks próprios (`~/.codex/hooks.json`, instalados pelo `dev-ai-setup`), que
só rodam depois de aprovados nele. Sem eles, a garantia é `~/.codex/AGENTS.md`.

## 9. Grupos de cor do grafo (Configurações › Grafo › Grupos)

| Busca | Cor |
|---|---|
| `path:"01 - PADRÕES"` | verde `#43a047` |
| `path:"02 - DECISÕES"` | azul `#1e88e5` |
| `path:"03 - PREFERÊNCIAS"` | roxo `#8e24aa` |
| `path:"04 - PROJETOS"` | laranja `#fb8c00` |
| `path:"05 - STACK"` | ciano `#00acc1` |
| `path:"06 - APRENDIZADOS"` | amarelo `#fdd835` |

---
← [[ÍNDICE MESTRE]]
