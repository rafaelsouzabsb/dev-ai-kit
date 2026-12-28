# Máquina restrita que já tem o kit e um cofre

Para atualizar sem perder nada. **Não exclua o cofre:** as notas ficam, e só mudam os índices
repetidos, as regras e a configuração do Copilot.

Faça antes os passos 1 a 3 do [`LEIA-ME.md`](LEIA-ME.md) (kit atualizado, workspace e Fase 1). Na
Fase 1, a linha `COFRE =` leva o caminho do cofre que já existe, com `/`.

Antes de começar, confira duas opções abaixo do campo de mensagem do Copilot:

- **Permissões:** use **Manual permissions**, não **Allow all**, que executa sem perguntar.
- **Modelo:** escolha pelo nome um modelo menor. O rodapé da resposta mostra quem respondeu e quantos
  créditos gastou.

**Só quer trocar o hook?** Vá direto à [seção 6](#6-trocar-só-o-hook).

Mande um envio por vez, na mesma conversa da Fase 1, e espere terminar antes do próximo. Se a
conversa for outra, acrescente ao prompt a linha `COFRE = <caminho do cofre>`.

## 1. Copiar o cofre

Ajuste o caminho, se o seu for outro:

```powershell
Copy-Item "$env:USERPROFILE\segundo-cerebro" "$env:USERPROFILE\segundo-cerebro-copia" -Recurse
```

Rode uma vez só: se a pasta da cópia já existir, o comando cria outra dentro dela.

## 2. Envio 1: juntar os índices

Só se a pasta de índices tiver arquivos repetidos, como `DECISÕES.md` e `ÍNDICE - DECISÕES.md`. O
hook lê todos os `.md` dela e entregaria as duas listas.

```text
Ainda não siga para a Fase 2. Faça só a consolidação dos índices duplicados do cofre, com o COFRE da Fase 1:
- O nome que fica é "ÍNDICE - <NOME>.md". Leve para ele as linhas que só existem no "<NOME>.md".
- Mesma nota nos dois: fica uma linha só, com o resumo mais completo.
- Confira se cada nota citada existe na pasta da categoria. Liste as que faltam e as que não estão em índice nenhum, sem apagar nada.
- Depois de juntar, mova os "<NOME>.md" antigos para a pasta "_indices-antigos", na raiz do cofre.
- Não altere nem apague notas. Mostre o antes e o depois de cada índice e espere o meu sim.
```

Antes do sim, confira: nenhuma linha some, só muda de arquivo ou se junta a uma repetida.

## 3. Envio 2: atualizar as regras

```text
Compare com o kit deste workspace e atualize só o que está diferente, seguindo os Passos 1 e 3 da Parte 3 do maquina-restrita/INSTALACAO-MANUAL.md (sem o 3a):
- a pasta _SISTEMA do cofre
- as instruções do Copilot
COFRE = o mesmo da Fase 1.
CLIENTES = os que já estão nas instruções instaladas; me mostre a lista antes.
Não altere, mova nem apague notas ou índices. Mostre o antes e o depois de cada arquivo e espere o meu sim.
```

Se o "antes" tiver uma regra que você escreveu nesta máquina, ela fica **junto** com o texto novo do
kit, não no lugar dele. Confira se as duas aparecem no "depois".

## 4. Envio 3: ajuste

```text
Siga a Fase 2 do maquina-restrita/ESTUDO-MAQUINA.md, usando o diagnostico.md. Mostre o antes e o depois de cada arquivo e espere o meu sim em cada um.
```

Se o diagnóstico mostrar dois servidores do Playwright, um funcionando e outro não, acrescente ao
prompt:

```text
Retire o servidor do Playwright que falha e mantenha o que funciona.
```

Se faltar a configuração do commit sem atribuição no VS Code, acrescente:

```text
Ajuste também o "git.addAICoAuthor" para "off" nas configurações do usuário do VS Code.
```

Se o Copilot abrir as páginas no navegador integrado do VS Code em vez do Playwright, primeiro
teste o Playwright:

```text
Abra http://localhost:4200 usando só a ferramenta browser_navigate do servidor MCP playwright. Não use o navegador integrado do VS Code. Se a ferramenta não existir ou falhar, pare e me mostre o erro.
```

Só se abrir uma janela separada do Chrome ou do Edge, desligue o integrado para o agente:

```text
Acrescente "workbench.browser.enableChatTools": false nas configurações do usuário do VS Code. Mostre o antes e o depois e espere o meu sim.
```

Se o Playwright falhar, não desligue: o integrado é a reserva.

## 5. Testar os hooks

Feche **todas** as janelas do VS Code, abra de novo e, numa conversa nova, envie:

```text
Sem abrir arquivo nem usar ferramenta: o bloco <segundo-cerebro> está no seu contexto? Quais índices ele lista? Alguma palavra dele chegou com o caractere U+FFFD no lugar do acento?
```

O certo é listar os seis `ÍNDICE - ...`, sem nenhuma palavra corrompida; o `ÍNDICE MESTRE` pode
aparecer também. Se não listar, siga o passo 5 do [`LEIA-ME.md`](LEIA-ME.md). Se listar com acento
corrompido, o hook é o antigo: siga a seção 6.

Quando tudo estiver certo e em uso há alguns dias, apague a cópia do cofre, se quiser.

## 6. Trocar só o hook

O hook publicado até 27/12/2026 corrompia acentos em máquina com o PowerShell no modo restrito
(`ConstrainedLanguage`). As notas não são afetadas, só o que o Copilot lê no início da conversa.

1. No navegador, abra o [`hooks-sem-script.json`](hooks-sem-script.json) no GitHub, clique em
   **Download raw file** e salve na pasta `maquina-restrita` do kit, por cima do antigo.
2. Envie ao Copilot:

   ```text
   Refaça o ~/.copilot/hooks/segundo-cerebro.json a partir do maquina-restrita/hooks-sem-script.json do kit, trocando __COFRE__ pelo mesmo caminho que está no arquivo atual, nas duas vezes. Não mude mais nada. Mostre o antes e o depois e espere o meu sim.
   ```

3. No "depois", confira: `chcp` e `OutputEncoding` não aparecem mais, e `ToCharArray` aparece duas
   vezes.
4. Repita o teste da seção 5.
