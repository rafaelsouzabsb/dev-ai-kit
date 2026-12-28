---
tipo: sistema
escopo: global
cliente: [todos]
tags: [regras, trabalho, claude-code, codex]
criado: 2026-10-11
atualizado: 2026-12-28
---

# 🧭 REGRAS DE TRABALHO: Claude Code e Codex

Regras de **como conduzir a tarefa**, válidas em qualquer cliente e qualquer projeto.
Fonte única: o `~/.claude/CLAUDE.md` importa este arquivo e o `~/.codex/AGENTS.md`
aponta para ele. Editar aqui vale para as duas ferramentas.

Regra de repositório vence esta nota, como em [[REGRAS-CODIGO]].

---

- **Planeje antes de executar** tarefas com mais de 2 passos.
- **Verificação local roda sem pedir:** build, typecheck e testes locais.
- **Peça confirmação antes de:** migrations, qualquer execução que grave em banco ou
  em sistema externo, e automações demoradas ou em ambiente compartilhado.
- **Navegador é o Playwright MCP:** para abrir, testar ou validar tela, use as
  ferramentas `browser_*` do servidor `playwright`, mesmo que elas precisem ser
  carregadas antes. O navegador embutido da ferramenta (Claude, Codex, Cursor, VS Code)
  só entra quando o Playwright não existir ou não funcionar na máquina; nesse caso,
  avise e diga o motivo.
- **Siga a arquitetura já existente** no projeto (Clean Architecture/DDD quando houver).

O que é exclusivo de uma ferramenta (o modo orquestrador e os subagentes do Claude
Code) fica no arquivo dela, não aqui.
