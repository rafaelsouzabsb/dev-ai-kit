---
tipo: sistema
escopo: global
cliente: [todos]
tags: [regras, codigo, claude-code, codex]
criado: 2026-09-27
atualizado: 2026-10-11
---

# 📐 REGRAS DE CÓDIGO — Claude Code e Codex

Regras de **como escrever código**, válidas em qualquer cliente e qualquer projeto.
Fonte única: o `~/.claude/CLAUDE.md` importa este arquivo e o `~/.codex/AGENTS.md`
aponta para ele. Editar aqui vale para as duas ferramentas.

Regra de repositório vence esta nota: convenção do próprio código, registrada no
`CLAUDE.md`/`AGENTS.md` daquele repo, é mais específica e tem precedência.

---

## Comentários e documentação no código

**Não escreva o que o código já diz.** Comentário que narra a linha seguinte é ruído:
envelhece sozinho, mente depois do primeiro refactor e some na leitura.

### Não comentar
- Comentário que repete o que o código já diz.
- XML doc (`/// <summary>`) ou JSDoc/TSDoc em **membro trivial, DTO, construtor** ou
  método cujo nome já explica a intenção.
- Comentário narrando alteração: `// alterado para`, `// novo método`,
  `// removido o filtro`. Isso é trabalho do histórico do git, não do arquivo.

### Comentar: só nestes quatro casos
1. **Regra de negócio não óbvia** ou exigência legal/regulatória.
2. **Lógica de entendimento complexo**, onde a intenção não sai da leitura.
3. **Decisão técnica contraintuitiva**: escreva o **porquê**, não o quê.
4. **Workaround ou limitação externa** (bug de biblioteca, comportamento de
   fornecedor, restrição de ambiente).

Vale para comentário e para summary (XML doc, JSDoc/TSDoc).

### Preferências
- **Nome claro e método pequeno** valem mais que comentário explicativo. Se precisa
  de comentário para entender o bloco, primeiro tente extrair um método com nome bom.
- **Não remova comentário útil já existente** sem motivo. Na dúvida, mantenha.

### Por que essas quatro exceções
As quatro têm em comum que a informação **não está no código**: está na lei, na
cabeça de quem decidiu, ou num sistema de terceiro. Comentário que só reescreve o
código duplica algo que já existe e passa a divergir. Comentário que guarda o
**porquê** guarda o que se perderia.

---

## Onde moram as outras regras globais

Este arquivo cobre **código**. As demais regras compartilhadas já têm dono no cofre e
não são repetidas aqui — duplicar é o que a regra de anti-duplicação proíbe:

| Assunto | Onde |
|---|---|
| Protocolo do cofre: ler índices antes, registrar depois, escopo, anti-duplicação | `_SISTEMA/PROTOCOLO.md` |
| Isolamento entre projetos, promoção `cliente → global` | `_SISTEMA/PROTOCOLO.md` §1 e §3 |
| Como conduzir a tarefa: planejar, o que roda sem pedir, o que exige confirmação | `_SISTEMA/REGRAS-TRABALHO.md` |
| Commit e PR sem trailer de atribuição | `~/.claude/CLAUDE.md` e `AGENTS-CODEX.md` |
| Fato de repo vai no `CLAUDE.md` dele, não no cofre | `~/.claude/CLAUDE.md`, seção do segundo cérebro |

O que é **exclusivo de uma ferramenta** (os hooks e os subagentes de cada uma) fica
no arquivo dela, não aqui.
