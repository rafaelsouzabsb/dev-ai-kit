---
tipo: sistema
escopo: global
cliente: [todos]
tags: [regras, trabalho, claude-code, codex]
criado: 2026-10-11
atualizado: 2027-01-02
---

# 🧭 REGRAS DE TRABALHO: Claude Code e Codex

Regras de **como conduzir a tarefa**, válidas em qualquer cliente e qualquer projeto.
Fonte única: o `~/.claude/CLAUDE.md` importa este arquivo e o `~/.codex/AGENTS.md`
aponta para ele. Editar aqui vale para as duas ferramentas.

Regra de repositório vence esta nota, como em [[REGRAS-CODIGO]].

---

- **Tudo o que o usuário lê sai em português do Brasil:** resposta, aviso de andamento,
  pergunta, botão, plano e resumo, mesmo com contexto em inglês. Código, identificador e
  saída de ferramenta ficam como estão.
- **Planeje antes de executar** tarefas com mais de 2 passos.
- **Verificação local roda sem pedir:** build, typecheck e testes locais.
- **Peça confirmação antes de:** aplicar migration; gravar em banco, dados ou estrutura,
  exceto o que os próprios testes criam; gravar em sistema externo; rodar automação em
  ambiente compartilhado ou que passe de 10 minutos.
- **Limpeza entra no mesmo pedido:** ao pedir o ok para uma tarefa que cria cópia, base ou
  pasta temporária, inclua na pergunta apagá-las no fim, citando cada uma pelo nome. Backup
  não entra.
- **Navegador é o Playwright MCP:** para abrir, testar ou validar tela, use as
  ferramentas `browser_*` do servidor `playwright`, mesmo que elas precisem ser
  carregadas antes. O navegador embutido da ferramenta (Claude, Codex, Cursor, VS Code)
  só entra quando o Playwright não existir ou não funcionar na máquina; nesse caso,
  avise e diga o motivo.
- **Site que precisa da conta do usuário** (banco, rede social, painel de fornecedor) abre
  no Chrome dele, pela extensão da ferramenta, sem esperar o pedido. Login, senha e código
  são com ele. Sem a extensão, avise. Tela dos projetos continua no Playwright.
- **Siga a arquitetura já existente** no projeto (Clean Architecture/DDD quando houver).
- **Ao encerrar uma entrega, diga a próxima etapa** em uma linha, ou que não há nenhuma.

O que é exclusivo de uma ferramenta (o modo orquestrador e os subagentes do Claude
Code) fica no arquivo dela, não aqui.
