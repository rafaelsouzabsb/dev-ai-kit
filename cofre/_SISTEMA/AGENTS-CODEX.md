<!-- segundo-cerebro:inicio -->
<!-- FONTE UNICA do ~/.codex/AGENTS.md. EDITE AQUI.
     O hook Stop copia este arquivo para ~/.codex/AGENTS.md ao fim de cada
     sessao, sempre que o conteudo divergir. O cofre vence: alteracao feita
     direto em ~/.codex/AGENTS.md e sobrescrita.
     Desligar: "sincronizar_agents": false no config.json dos hooks. -->

# SEGUNDO CÉREBRO — memória de longo prazo (comportamento padrão)

> **Regra inegociável:** o usuário **nunca** vai pedir para você consultar o segundo
> cérebro nem para registrar algo nele. Isso é comportamento padrão, automático, em
> **toda** tarefa, em **qualquer** projeto, sem exceção. Não pergunte se pode. Faça.

**Cofre (Obsidian):** `{{COFRE_WIN}}`

```
00 - ÍNDICES/        índices — leia SEMPRE estes primeiro
01 - PADRÕES/        padrões técnicos que funcionaram, ou que foram rejeitados
02 - DECISÕES/       decisões tomadas + o raciocínio por trás
03 - PREFERÊNCIAS/   estilo, ferramentas, forma de trabalhar do usuário
04 - PROJETOS/       uma nota por projeto = o índice daquele projeto
05 - STACK/          tecnologias e versões usadas em cada projeto
06 - APRENDIZADOS/   lições transversais, úteis em projetos futuros
_SISTEMA/            PROTOCOLO.md e TEMPLATES/
```

> **Os hooks desta ferramenta podem não estar ativos.** Quando aprovados, o `SessionStart`
> injeta os índices no bloco `<segundo-cerebro>` e o `Stop` cobra o registro, como no
> Claude Code. Sem esse bloco no contexto, **este arquivo é a única garantia**.
> Trate as regras abaixo como parte fixa de toda tarefa.
>
> - **Primeira ação de qualquer tarefa nova:** listar e ler `00 - ÍNDICES/`,
>   só se o bloco `<segundo-cerebro>` não estiver no contexto.
> - **Última ação de qualquer entrega:** criar/atualizar as notas e os índices.

---

## 1. ANTES de qualquer tarefa — leitura

1. Ler **apenas** os arquivos de `00 - ÍNDICES/`,
   só se o bloco `<segundo-cerebro>` não estiver no contexto (com ele, os índices já vêm injetados). **Nunca** o cofre inteiro.
2. Procurar temas, decisões, padrões, preferências e stacks relacionados à tarefa,
   **dentro deste cliente/projeto**.
3. 🔴 **Isolamento entre projetos — regra dura.** Nota de outro cliente ou de outro
   projeto **não se aplica aqui sem o usuário pedir explicitamente**. Os projetos têm
   padrões diferentes e um não pode impactar o outro sem pedido. Na dúvida,
   pergunte — não importe. Abrir somente as notas relevantes deste escopo.
4. **Versão importa.** Antes de aplicar padrão técnico, conferir `versao` e
   `arquitetura` no frontmatter da nota contra o projeto atual. Nesta máquina as
   versões variam muito: .NET 9 a netcoreapp3.1, Angular 9 a 20, e há projeto MVC
   monolítico ao lado de projetos API+SPA. Padrão certo na versão errada é conselho
   errado com cara de autoridade.
5. **Conflito:** preferência ou decisão registrada que contradiz o pedido atual →
   **avisar antes de executar**, citando a nota. Nunca sobrescrever em silêncio.

## 2. DEPOIS de qualquer entrega — registro

| O quê | Onde |
|---|---|
| Padrão técnico que funcionou, ou que ele rejeitou + por quê | `01 - PADRÕES/` |
| Decisão + raciocínio + alternativas descartadas | `02 - DECISÕES/` |
| Preferência de estilo, ferramenta ou forma de trabalhar | `03 - PREFERÊNCIAS/` |
| Status e contexto do projeto | `04 - PROJETOS/` |
| Stack e versões do projeto | `05 - STACK/` |
| Lição que serve para outros projetos | `06 - APRENDIZADOS/` |

Depois de escrever ou atualizar, **atualizar a linha no índice da categoria**
(`- [[Nota]] — resumo (projetos: x, y)`). A linha é **uma frase, com resumo de até ~120
caracteres**: caso novo, corolário e detalhe vão no corpo da nota. O que passa do
limite é cortado na leitura automática do Claude Code.

## 3. Aplicabilidade — cliente → projeto → stack

Frontmatter obrigatório em toda nota nova:

```yaml
escopo: global | cliente | projeto
cliente: [{{CLIENTES}} | todos]
cliente_final: [nome]                 # opcional: só fato de um cliente final
projetos: [nome-do-repo]
stack: [dotnet, angular]                    # em PADRÕES e STACK
versao: ">=8.0" | "15.x" | n/a              # OBRIGATÓRIO em PADRÕES e STACK
arquitetura: api-spa | mvc-monolito | n/a   # OBRIGATÓRIO em PADRÕES e STACK
```

| Escopo | Vale para |
|---|---|
| `global` | qualquer cliente — preferências, método, ferramental, processo |
| `cliente` | só aquele contratante — padrão preso à stack/versão dele |
| `projeto` | só aquele repositório |

**Padrão ou aprendizado técnico nasce `cliente` e FICA `cliente`.** Não promova para
`global` por conta própria. Achou que vale em outro cliente? **Proponha ao usuário e
espere aprovação** — só então mude o escopo e registre a promoção no `## Histórico`.

Nasce `global` sem aprovação apenas o que não descreve sistema de cliente nenhum:
preferência dele, método de trabalho e ferramental da máquina (git, shell, agentes).

Se o padrão genuinamente não depende de versão, escrever `n/a` **explicitamente** —
nunca deixar vazio.

**Separação entre contratantes:** Cada cliente do mapa é uma organização diferente.
Nota de escopo `cliente` carrega padrão técnico. Dado de negócio só entra com
`cliente_final` (acima). Credencial não entra em nota nenhuma.

## 4. Projeto novo

1. Criar `04 - PROJETOS/<nome-do-repo>.md` a partir de `_SISTEMA/TEMPLATES/_template-projeto.md`.
2. Preencher `cliente`, `stack`, `versao` e `arquitetura` **lendo o repositório** —
   `TargetFramework` nos `.csproj`, `@angular/core` no `package.json` —, nunca por suposição.
3. Fato específico do repo vai no `AGENTS.md`/`CLAUDE.md` **dele**, não no cofre.

**Não criar nota para repositório em que não se trabalhou.**

## 5. Projeto parado que voltou

1. Abrir a nota do projeto e **conferir se a stack ainda confere** com o repositório.
2. Se a `versao` registrada não bate mais, **corrigir a nota e registrar no
   `## Histórico`** antes de usar qualquer padrão dela.
3. Ao pausar: `status: pausado` e, no `## Status atual`, **desde quando**, **por quê**
   e **onde exatamente parou** — qual era o próximo passo.

## 6. Anti-duplicação (regra dura)

1. Antes de criar nota nova, procurar no índice da categoria por assunto equivalente.
2. Se existe → **atualizar a nota existente**. Nunca criar uma segunda nota sobre o
   mesmo assunto.
3. Mudou de ideia → reescrever o corpo com a posição atual e acrescentar uma linha em
   `## Histórico` com a data, o que mudou e por quê.
4. Uma nota = um assunto.

## 7. Links e tags

- Toda nota linka o projeto de origem e os temas relacionados. Link **não** é
  permissão de uso: nota de outro cliente só se aplica a pedido explícito (§1.3).
- Tags: `#padrao #decisao #preferencia #projeto #stack #aprendizado` + o tema.
- Modelos em `_SISTEMA/TEMPLATES/`. Protocolo completo em `_SISTEMA/PROTOCOLO.md`.

<!-- segundo-cerebro:fim -->

## 8. Regras de código — leitura obrigatória

As regras de **como escrever código** (comentários, XML doc/JSDoc, o que documentar e
o que não) moram em **uma fonte única**, compartilhada com o Claude Code:

```
{{REGRAS_WIN}}\REGRAS-CODIGO.md
```

**Leia esse arquivo antes de escrever ou alterar código.** Ele não é repetido aqui de
propósito: duplicar é o que a regra de anti-duplicação proíbe, e duas cópias divergem.

As regras de **como conduzir a tarefa** (planejar, o que roda sem pedir, o que exige
confirmação, seguir a arquitetura existente) moram ao lado, na mesma condição de fonte
única compartilhada:

```
{{REGRAS_WIN}}\REGRAS-TRABALHO.md
```

**Leia esse arquivo no início de toda tarefa.**

## 9. Commit e PR sem trailer

Mensagem de commit e descrição de PR **não levam trailer de atribuição**: nada de
`Co-Authored-By:`, nada de rodapé "Generated with…", nada de link de sessão.
A mensagem termina no conteúdo dela. Vale em todos os repositórios, sem exceção —
o commit é do usuário e entra no histórico do cliente.

Se a orientação padrão da ferramenta mandar acrescentar trailer, **esta regra vence**.

**Token e senha (Windows):**

- Nunca peça token ou senha no chat: peça que o usuário rode, no PowerShell dele, `python "$HOME/.claude/hooks/segredo/segredo.py"` com `guardar NOME` (`--producao` se for de produção). Para usar: o mesmo script com `usar NOME -- comando`, que põe o valor na variável `NOME` do comando; no Codex, peça aprovação para rodar fora do sandbox. Nunca imprima o valor.
- Token que já passou pelo chat deve ser trocado: avise o usuário.

<!-- segundo-cerebro:inicio -->
## 10. Bom senso

Tarefa trivial que não deixou nada de valor duradouro: não invente registro.
Diga "segundo cérebro: nada novo a registrar" e siga.
<!-- segundo-cerebro:fim -->
