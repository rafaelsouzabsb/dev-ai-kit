---
tipo: padrao
escopo: cliente          # global = vale em qualquer cliente | cliente | projeto
cliente: [<{{CLIENTES_CURTO}}|todos>]
# cliente_final: [nome]   # opcional: só fato de um cliente final da contratante
projetos: []
stack: [<dotnet|angular|...>]
versao: "<>=8.0 | 15.x | n/a>"          # OBRIGATORIO — "n/a" so se nao depender de versao
arquitetura: <api-spa | mvc-monolito | n/a>   # OBRIGATORIO
status: adotado          # adotado | rejeitado
tags: [padrao]
criado: AAAA-MM-DD
atualizado: AAAA-MM-DD
---

# <assunto>

> **Antes de aplicar esta nota em outro projeto:** confira `versao` e `arquitetura`
> acima contra o projeto atual. Padrão certo na versão errada é conselho errado.

## O padrão
<o que é, em 2-4 linhas>

## Por que funciona (ou por que foi rejeitado)
<motivo — se rejeitado, registrar a objeção do usuário com as palavras dele>

## Exemplo
```
<código mínimo>
```

## Onde já foi aplicado
- [[projeto]] — <versão / resultado>

> Funcionou em **outro cliente**? **Proponha** a promoção ao usuário. Só depois do sim mude
> `escopo` para `global`, generalize o texto e registre a promoção no Histórico.

## Relacionado
- [[ ]]

## Histórico
- AAAA-MM-DD — criado em [[projeto]]
