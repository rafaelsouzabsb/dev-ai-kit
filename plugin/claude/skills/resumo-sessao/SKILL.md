---
name: resumo-sessao
description: Gera um resumo bem detalhado da sessão atual, mostra ao usuário e grava em arquivo, para voltar ao contexto, literal, logo depois do próximo /compact. Usar quando o usuário chamar /resumo-sessao, em geral antes de compactar.
argument-hint: "[foco opcional]"
disable-model-invocation: true
---

# Resumo da sessão

Foco pedido pelo usuário (pode estar vazio): `$ARGUMENTS`

## 1. Escreva o resumo

Escreva um resumo **bem detalhado** desta sessão, para quem vai continuar o trabalho sem
ver a conversa. Literal onde importa: não parafraseie caminho, erro, comando nem pedido.
Use estas seções, nesta ordem, e omita a que não tiver conteúdo:

1. **Objetivo:** o pedido original do usuário, palavra por palavra, e como ele mudou.
2. **Pedidos e decisões do usuário:** cada pedido, aprovação ou recusa, com as palavras
   dele entre aspas e a data quando houver.
3. **Estado atual:** o que está pronto, o que está pela metade e o que não foi verificado.
4. **Arquivos:** caminho completo de cada arquivo criado ou editado, e o que mudou nele.
   Também os lidos que sustentam alguma conclusão.
5. **Comandos que funcionaram:** build, teste, execução, exatamente como rodaram.
6. **Erros:** os não resolvidos com o texto exato e o comando que os gerou; os resolvidos
   com a causa e a correção, em uma linha cada.
7. **Decisões técnicas:** o que foi decidido, por quê e o que foi descartado.
8. **Próximos passos:** em ordem, com o primeiro detalhado o bastante para começar já.

Se houver foco pedido, aprofunde nele, mas não deixe as outras seções de fora.

## 2. Grave o arquivo

Grave o resumo, só o texto dele, com a ferramenta Write, neste arquivo:

`~/.claude/hooks/segundo-cerebro/state/resumo-${CLAUDE_SESSION_ID}.md`

- Troque o `~` pela pasta do usuário e passe ao Write o caminho absoluto. O caminho não
  sai da pasta da skill porque, instalada como plugin, ela mora no cache do plugin, longe
  dos hooks. Se `${CLAUDE_SESSION_ID}` não tiver
  sido trocado pelo identificador da sessão, leia a variável de ambiente:
  `echo $CLAUDE_CODE_SESSION_ID` no Bash, `$env:CLAUDE_CODE_SESSION_ID` no PowerShell.
- Se a pasta `hooks/segundo-cerebro` não existir, o kit foi instalado sem o segundo
  cérebro e não há quem reinjete o arquivo: pule este passo e diga isso ao usuário.
- Se `~/.claude/dev-ai-setup-pecas.json` existir e listar `compactacao` em `desligadas`, o
  hook não devolve o resumo: grave assim mesmo e, no passo 3, troque a promessa de volta
  automática por "depois do `/compact`, peça para ler este arquivo".
- Já existe um resumo desta sessão ainda não usado? Sobrescreva: vale o mais recente.

## 3. Mostre e feche

Mostre o resumo ao usuário e termine com uma linha dizendo onde ele foi gravado e que,
depois do `/compact` (ou da compactação automática), ele volta ao contexto sozinho. Não
rode nem simule o `/compact`: só o usuário pode dar esse comando.
