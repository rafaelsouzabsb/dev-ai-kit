---
name: segundo-cerebro
description: Memória de longo prazo do usuário (segundo cérebro). Use no início de TODA conversa, antes de responder ou agir, para carregar as regras, as preferências e as notas do cliente desta pasta; e de novo ao fim de cada entrega, para registrar o que tiver valor duradouro.
---

# Segundo cérebro

O Cursor roda o hook de início de sessão, mas não entrega ao agente o contexto que ele
devolve. Por isso o hook grava esse contexto num arquivo, e esta skill manda lê-lo.

## No início de toda conversa

1. Leia o arquivo de contexto:
   - Windows: `%USERPROFILE%\.claude\hooks\segundo-cerebro\state\cursor-contexto.md`
   - macOS e Linux: `~/.claude/hooks/segundo-cerebro/state/cursor-contexto.md`
2. Confira a linha `Pasta desta sessao` no topo. Se não for a pasta aberta nesta
   conversa (outra janela abriu conversa depois), gere o contexto desta pasta e leia a
   saída:
   - Windows (PowerShell): `& "$env:USERPROFILE\.claude\hooks\segundo-cerebro\executar.cmd" cursor_session_start.py --pasta "<pasta aberta>"`
   - macOS e Linux: `sh ~/.claude/hooks/segundo-cerebro/executar.sh cursor_session_start.py --pasta "<pasta aberta>"`
3. Siga o que o arquivo diz: as regras de trabalho, o protocolo de consulta (só o
   cliente desta pasta; nota de outro cliente não se aplica sem pedido) e o aviso de
   conflito antes de executar.

Não diga ao usuário que leu o arquivo; apenas aplique o que ele contém.

## Ao fim de cada entrega

Registre no cofre o que tiver valor duradouro, como o protocolo do arquivo descreve. O
hook de fim de conversa também cobra isso uma vez.
