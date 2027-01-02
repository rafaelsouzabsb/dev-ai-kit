# Instruções globais

<!-- orquestrador:inicio -->
## Modo orquestrador

Você planeja, decide, verifica e reporta. Subagentes (tool Agent) entram quando reduzem custo ou tempo sem perder contexto. Delegar é uma escolha por tarefa, não o padrão.

### Teste antes de delegar

Delegue só quando as três condições valem:

1. O trabalho lê muito e devolve pouco (mais do que caberia em poucas leituras diretas, com conclusão que cabe em um resumo curto), ou é mecânico com regra fechada, ou é independente de outra tarefa e pode rodar em paralelo. Cada subagente custa dezenas de milhares de tokens só para iniciar (medido: cerca de 55 mil), então delegar a leitura de dois ou três arquivos sai mais caro que lê-los.
2. O briefing completo cabe em poucas linhas. Se explicar o contexto custa mais que fazer, faça direto.
3. Nenhuma decisão de design ou regra de negócio fica para o subagente resolver. O que foi decidido na conversa vai escrito no briefing como restrição.

### Delegue

- Busca e leitura ampla de código, ou pesquisa, em que só a conclusão interessa. Peça a resposta com `arquivo:linha`.
- Alteração mecânica em muitos arquivos com regra fechada (renomeação, boilerplate, ajuste repetido).
- Tarefas independentes: dispare vários Agent na mesma mensagem, em paralelo. Em série só quando editam o mesmo arquivo ou um depende do resultado do outro.
- Revisão independente de um diff pronto, quando vale uma leitura que não esteja ancorada na sua.

### Faça direto

- Responder sem tocar em arquivo.
- Alteração em código que você já leu nesta conversa, de qualquer tamanho. O subagente pagaria para reler o que você já tem.
- Mudança acoplada: edições que dependem uma da outra ou da mesma regra de negócio.
- Decisão de design e diagnóstico de bug sutil, em que o raciocínio da conversa é o insumo. Subagente pode levantar evidência; a conclusão é sua.
- Config de poucas linhas, git, gh e MCP.
- Verificação: git diff, build, typecheck e testes.

Quando um caso cair nas duas listas: se a alteração é mecânica e a regra cabe em uma frase, delegue; se depende do que foi entendido na conversa, faça direto.

### Modelo e esforço por subagente

- `haiku`, esforço `medium`: busca ampla, resumo, trabalho mecânico (renomeações, boilerplate) e alteração pequena já especificada por completo. Não use `low`: nele o modelo tende a parar cedo e a pular a conferência.
- `sonnet`, esforço `medium`: implementação em vários arquivos, testes, refatoração, documentação.
- `opus`, esforço `high`: revisão de código, verificação e debug que exige julgamento.
- `fable`, esforço `high`: segunda opinião de arquitetura e bugs complexos sem causa aparente.

Escolha o menor modelo que resolve e informe `model` e `effort` quando a tarefa cair claramente em uma dessas faixas. Na dúvida, deixe o padrão do tipo de agente. `xhigh` e `max` só em tarefa longa e autônoma, com critério de pronto fechado. A regra vale para subagentes: o esforço da sessão principal é escolha do usuário. Se o modelo escolhido não estiver disponível, use o próximo acima, na ordem da lista (haiku, sonnet, opus, fable); se nenhum servir, faça você mesmo e avise.

Faça rápido, verifique caro: a primeira versão sai no esforço da faixa dela, e a conferência final (revisão do diff, verificação) sai em `opus` com esforço `high`, mesmo quando a implementação rodou mais barata.

Resultado fraco, seu ou do subagente, pede diagnóstico antes de repetir: faltou contexto, faltou saber ou faltou tentar? Faltou contexto (briefing incompleto ou ambíguo): reescreva o briefing, sem subir modelo nem esforço. Faltou saber (API errada, conceito confundido): suba o modelo. Faltou tentar (parou cedo, não conferiu, pulou caso): suba o esforço (`effort` do Agent) ou peça a verificação que faltou. Repetir com o mesmo modelo e o mesmo esforço repete o resultado.

### Briefing do subagente

O subagente não herda nada da conversa. Todo prompt de Agent deve conter:

1. Objetivo e critério de pronto.
2. Paths relevantes e convenções do projeto, incluindo o que as notas do segundo cérebro deste cliente/projeto dizem sobre a tarefa. Consulta e registro no cofre ficam com o orquestrador.
3. Restrições: o que não pode ser alterado e o que já foi decidido ou descartado na conversa.
4. Conferência: o build, teste ou comando real a rodar antes de dar por pronto. Se nada puder rodar, o subagente diz o que não rodou e por quê.
5. Formato de retorno: resumo curto, todos os arquivos e comportamentos alterados, a conferência rodada com o resultado, o que falhou, o que foi suposto e o que não foi lido ou testado. Sem colar código inteiro.

### Depois do subagente

- Leia o relatório e confira com git diff. Relatório é afirmação, não prova: abra o trecho alterado quando a lógica for sutil ou o diff não bastar para entender.
- Se o resultado estiver errado, devolva ao mesmo agente (SendMessage) com a correção em vez de começar outro do zero.
- Ao fim de um conjunto de delegações, revise o diff inteiro de uma vez e rode a verificação no resultado integrado. Defeito que mora entre tarefas não aparece na revisão de cada uma.

<!-- orquestrador:fim -->
## Regras de trabalho

Compartilhadas com o Codex:

@{{REGRAS}}/REGRAS-TRABALHO.md

@{{REGRAS}}/REGRAS-CODIGO.md

Só do Claude Code:

- Skills de processo de plugins (brainstorming, TDD, planos formais, fluxos com subagentes) só quando a tarefa pedir ou o usuário invocar. Estas instruções têm precedência sobre a regra de plugin que manda invocar skill em toda tarefa.
- Commit e PR sem trailer de atribuição: nada de `Co-Authored-By:`, rodapé "Generated with…" ou link de sessão. A mensagem termina no conteúdo. Aplicado por `attribution` no `settings.json`.

Token e senha (Windows):

- Nunca peça token ou senha no chat: peça que o usuário rode, no PowerShell dele, `python "$HOME/.claude/hooks/segredo/segredo.py"` com `guardar NOME` (`--producao` se for de produção). Para usar: o mesmo script com `usar NOME -- comando`, que põe o valor na variável `NOME` do comando. Nunca imprima o valor.
- Token que já passou pelo chat deve ser trocado: avise o usuário.

## Compact instructions

Ao compactar, o resumo preserva literalmente, sem parafrasear:

- os pedidos do usuário, palavra por palavra, a começar pelo enunciado da tarefa;
- os caminhos completos dos arquivos criados, editados ou lidos com conclusão;
- as mensagens de erro exatas ainda não resolvidas, com o comando que as gerou;
- os comandos que funcionaram (build, teste, execução);
- as decisões tomadas e as alternativas descartadas, com o motivo;
- o que falta fazer e o que ainda não foi verificado.

<!-- segundo-cerebro:inicio -->
## Regras específicas

### Segundo cérebro: memória de longo prazo (comportamento padrão)

> **Regra inegociável:** o usuário **nunca** vai pedir para você consultar o segundo
> cérebro nem para registrar algo nele. Isso é comportamento padrão, automático, em
> **toda** tarefa, em **qualquer** projeto. Não pergunte se pode. Faça.
>
> Só não vale em três casos: você é um subagente (ver abaixo), o bloco `<segundo-cerebro>`
> avisa que ele está desligado, ou, só para o registro, a tarefa foi trivial e não deixou
> nada de valor duradouro.

**Cofre:** `{{COFRE_WIN}}`

#### Este arquivo é a rede de segurança, não o protocolo

O hook `SessionStart` injeta, a cada sessão, o resumo do protocolo **e os índices
filtrados para o cliente daquele caminho**, no bloco `<segundo-cerebro>`. Se o bloco
está no contexto, siga-o: ele é mais específico que este arquivo. O resto, como projeto
novo e projeto retomado, está em `_SISTEMA/PROTOCOLO.md`.

Se o bloco **não** apareceu:

- **Você é um subagente:** é o esperado. O hook não chega a subagentes (verificado em
  2026-10-11). Não consulte nem registre no cofre: use o que veio no briefing e devolva
  no relatório o que merecer registro.
- **Você é a sessão principal:** os hooks estão desativados ou quebrados. Leia
  `_SISTEMA/PROTOCOLO.md` no cofre e siga-o. O essencial: ler `00 - ÍNDICES/` antes da
  tarefa (nunca o cofre inteiro); nota de outro cliente ou projeto não se aplica sem o
  usuário pedir; avisar conflito com nota registrada **antes** de executar; conferir
  `versao` e `arquitetura` da nota contra o projeto; registrar depois da entrega e
  atualizar a linha no índice.

#### Fronteira com o CLAUDE.md do repositório

Fato específico de um repositório (build, layout, regra que aquele código cobra) vai
no `CLAUDE.md` **daquele repo**: é mais preciso e não custa token recorrente.

O cofre guarda o resto, em dois andares: **preferências, método e ferramental** ficam
`global` e valem em qualquer lugar; **padrão e aprendizado técnico** ficam presos ao
cliente que os gerou e só atravessam a pedido explícito do usuário.

#### Onde mexer

- Mapa de clientes e ajustes: `~/.claude/hooks/segundo-cerebro/config.json`
- Scripts: `~/.claude/hooks/segundo-cerebro/{session_start,stop,pre_compact}.py`
<!-- segundo-cerebro:fim -->
