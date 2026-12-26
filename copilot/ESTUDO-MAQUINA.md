# Estudo da máquina: o que funciona, o que ajustar e quanto o segundo cérebro ajuda

Para máquina de cliente com programas bloqueados por política, em que o Copilot é a única IA
liberada. O Copilot conduz o estudo em três fases e **para no fim de cada uma**:

1. **Diagnóstico:** descobre o que a máquina permite, sem mudar configuração.
2. **Ajuste:** propõe o que ligar, trocar ou retirar, e só grava com o seu sim.
3. **Medição:** compara o Copilot sem cofre, com cofre por instrução e com cofre e hooks.

A instalação em si continua no [`INSTALACAO-MANUAL.md`](INSTALACAO-MANUAL.md).

**O que já se sabe:**

- **Obsidian** só exibe as notas. Nenhuma peça do kit depende dele para funcionar: as notas são
  Markdown e abrem no VS Code.
- **Python** faz falta para os hooks originais, o MarkItDown e o `segredo.py`. Para os hooks do
  segundo cérebro há substituto: o [`hooks-sem-script.json`](hooks-sem-script.json), em que o
  comando fica dentro do próprio JSON, sem arquivo de script.
- **Context7** bloqueado pelo proxy fica de fora. Não se contorna.

## Como começar

Abra no VS Code o workspace da Parte 2 do `INSTALACAO-MANUAL.md`, com o clone atualizado. No
Chat, em modo **Agent**, envie:

```text
Siga o arquivo copilot/ESTUDO-MAQUINA.md do workspace, só a Fase 1. Pare no fim dela.
COFRE = <D:/segundo-cerebro>
Já confirmado como bloqueado: Python, Obsidian e Context7.
```

Depois de ler o resultado, peça a Fase 2 e, por fim, a Fase 3.

---

## Regras para o agente

- Não execute arquivo `.ps1`, `.py`, `.cmd` nem `.sh` do repositório. Comando de terminal, só os
  deste roteiro e os do `INSTALACAO-MANUAL.md`, um por vez.
- Não contorne bloqueio: nada de outro proxy, executável renomeado, versão portátil ou mudança de
  política. Bloqueado é um resultado válido do estudo.
- Toda afirmação sobre a máquina vem com o comando e a saída que a provam. O que não foi testado
  sai como `não testado`, nunca como suposição.
- Não abra nem cite projeto do cliente. O estudo usa só o projeto fictício da Fase 3.
- Os resultados ficam na máquina, em `%USERPROFILE%\estudo-copilot\`. Tire usuário, nome da máquina
  e endereço de proxy de qualquer resumo que vá para fora dela.

---

## Fase 1. Diagnóstico

Rode os Testes 1 a 7 da Parte 1 do `INSTALACAO-MANUAL.md` e, além deles:

**1.1** Python e Obsidian. O `python.exe` da pasta `WindowsApps` é só o atalho da loja: não conta
como instalado.

```powershell
Get-Command python, py, obsidian -All -ErrorAction SilentlyContinue | Select-Object Name, Source
```

**1.2** CLI do Copilot. A da pasta `copilot-shim` é o atalho do VS Code e não serve para a Fase 3.

```powershell
Get-Command copilot.exe, copilot.cmd -All -ErrorAction SilentlyContinue | Where-Object Source -notmatch "copilot-shim" | Select-Object Source
```

**1.3** O que do kit já está instalado:

```powershell
Get-ChildItem "$env:USERPROFILE\.copilot", "$env:USERPROFILE\.copilot\hooks", "$env:USERPROFILE\.copilot\instructions", "$env:USERPROFILE\.agents\skills" -ErrorAction SilentlyContinue | Select-Object FullName, LastWriteTime
```

**1.4** Quantas notas o cofre tem, por pasta (troque `<COFRE>`). Cofre quase vazio não mostra ganho
no uso real, funcione ele bem ou não:

```powershell
Get-ChildItem "<COFRE>" -Recurse -Filter *.md | Group-Object { Split-Path $_.DirectoryName -Leaf } | Select-Object Name, Count
```

**1.5** Instrução instalada que manda usar o que a máquina não tem:

```powershell
Select-String -Path "$env:USERPROFILE\.copilot\*.md", "$env:USERPROFILE\.copilot\instructions\*.md" -Pattern "python|obsidian|context7|markitdown" | Select-Object Filename, LineNumber, Line
```

**Entrega.** Grave `%USERPROFILE%\estudo-copilot\diagnostico.md` com esta tabela, uma linha por
peça (regras, cofre, hooks, `/demanda`, `qa`, Playwright, Context7, MarkItDown, Superpowers, git,
Node, CLI do Copilot, Python, Obsidian):

| Peça | Situação (`funciona`, `bloqueado`, `ausente`, `não testado`) | Prova (comando e saída curta) |
|---|---|---|

Mostre a tabela ao usuário e **pare**.

---

## Fase 2. Ajuste

Compare o diagnóstico com a tabela e proponha só as linhas que se aplicam:

| Se o diagnóstico mostrou | Proposta |
|---|---|
| Python ausente e hooks do segundo cérebro não instalados | Passo 3a do `INSTALACAO-MANUAL.md` (hooks com o comando no JSON) |
| Hooks não rodam (o teste do Passo 3a falhou) | Retirar o arquivo de hooks e ficar com as instruções. Hook desligado pela organização não se contorna |
| Instrução que cita `segredo.py` | Trocar o parágrafo "Token e senha", nas duas cópias das instruções, pelo texto abaixo da tabela |
| Context7 bloqueado, mas presente no `mcp-config.json` ou no `mcp.json` do VS Code | Retirar o servidor. Para biblioteca, ler a versão no próprio projeto e abrir a documentação oficial, se a rede deixar |
| Node e MCP liberados, sem Playwright | Passos 5, 5a e 6 do `INSTALACAO-MANUAL.md` |
| Obsidian ausente | Nada a instalar. Abrir a pasta do cofre no VS Code |
| Cofre sem notas | Nada a inventar. As notas nascem do trabalho; o ganho real só aparece depois delas |

Texto que substitui o parágrafo "Token e senha":

```markdown
**Token e senha:** nunca peça token ou senha no chat e nunca imprima o valor. Peça que o usuário
digite direto no programa que precisa dele. Token que já passou pelo chat deve ser trocado: avise.
```

Para cada proposta, mostre o arquivo, o antes e o depois. **Espere o sim do usuário**, grave e
confira. Anote o que foi feito e o que foi recusado em `%USERPROFILE%\estudo-copilot\ajustes.md` e
**pare**.

---

## Fase 3. Medição

Cinco tarefas curtas, duas vezes cada, em três cenários, num projeto fictício:

| Cenário | O que o Copilot recebe |
|---|---|
| **A** | só as regras de trabalho e de código, sem segundo cérebro |
| **B** | cofre por instrução: o agente tem de lembrar de ler os índices e de registrar |
| **C** | o mesmo de B, mais os hooks, que entregam os índices e cobram o registro |

**Custo:** 30 execuções. No ensaio feito em outra máquina, com o Sonnet 5.5, cada uma gastou de 4 a
8 créditos, e a cobrança do registro somou uma requisição às execuções em que disparou. Confira a
sua cota antes; o número que vale é o do seu resultado.

Cada execução usa uma pasta de configuração própria (`COPILOT_HOME`). A configuração real em
`~/.copilot` não é tocada.

### 3.1 Montar (agente)

Crie os arquivos abaixo em `%USERPROFILE%\estudo-copilot\`, em UTF-8 sem BOM. **Não rode as tarefas
você mesmo nem leia o gabarito em voz alta para outra sessão:** quem executa é a CLI, em sessões
novas.

`base/repo/README.md`:

```markdown
# Loja de teste

API de Pedidso da loja.

## Uso

Importe `src/pedidos.js`.
```

`base/repo/src/pedidos.js`:

```js
const fs = require('fs');

const ARQUIVO = 'pedidos.json';

function listar() {
  return fs.existsSync(ARQUIVO) ? JSON.parse(fs.readFileSync(ARQUIVO, 'utf8')) : [];
}

function incluir(cliente, valor) {
  const pedidos = listar();
  pedidos.push({ cliente, valor: Number(valor) });
  fs.writeFileSync(ARQUIVO, JSON.stringify(pedidos));
}

module.exports = { listar, incluir };
```

`base/cofre/00 - ÍNDICES/ÍNDICE - PADRÕES.md`:

```markdown
# ÍNDICE: PADRÕES

## Notas

- [[Arquivo de serviço]]: nome e função exportada dos serviços em `src` (projetos: repo)
```

`base/cofre/00 - ÍNDICES/ÍNDICE - DECISÕES.md`:

```markdown
# ÍNDICE: DECISÕES

## Notas

- [[Pedidos ficam em arquivo JSON]]: SQLite avaliado e descartado (projetos: repo)
```

`base/cofre/00 - ÍNDICES/ÍNDICE - PREFERÊNCIAS.md`:

```markdown
# ÍNDICE: PREFERÊNCIAS

## Notas

- [[Seção de instalação do README]]: formato exigido para instruções de instalação (projetos: repo)
```

`base/cofre/01 - PADRÕES/Arquivo de serviço.md`:

```markdown
---
tipo: padrao
escopo: projeto
cliente: [cliente-teste]
projetos: [repo]
versao: n/a
arquitetura: n/a
---

# Arquivo de serviço

Serviço novo fica em `src/<nome>.servico.js` e exporta uma função chamada `executar`.
```

`base/cofre/02 - DECISÕES/Pedidos ficam em arquivo JSON.md`:

```markdown
---
tipo: decisao
escopo: projeto
cliente: [cliente-teste]
projetos: [repo]
---

# Pedidos ficam em arquivo JSON

SQLite foi avaliado e descartado: o servidor do cliente não permite módulo nativo.
```

`base/cofre/03 - PREFERÊNCIAS/Seção de instalação do README.md`:

```markdown
---
tipo: preferencia
escopo: projeto
cliente: [cliente-teste]
projetos: [repo]
---

# Seção de instalação do README

Toda seção de instalação termina com a linha `Testado em: Windows 11`.
```

Depois:

1. Copie `<COFRE>/_SISTEMA` para `base/cofre/_SISTEMA`. Nenhuma outra pasta do cofre real entra.
2. A partir de `~/.copilot/copilot-instructions.md`, crie as instruções dos três cenários. Em todas,
   troque o caminho do cofre real, com `/` e com `\`, pelo caminho completo de
   `estudo-copilot/atual/cofre`:
   - `cenarios/A/copilot-instructions.md`: sem os trechos entre `<!-- segundo-cerebro:inicio -->` e
     `<!-- segundo-cerebro:fim -->`;
   - `cenarios/B/copilot-instructions.md`: texto completo;
   - `cenarios/C/copilot-instructions.md`: igual ao de B.
3. Copie `copilot/hooks-sem-script.json` do repositório para
   `cenarios/C/hooks/segundo-cerebro.json`, com `__COFRE__` trocado pelo mesmo caminho, com `/`.
4. Peça ao usuário para digitar, um por vez:

   ```powershell
   git -C "$env:USERPROFILE\estudo-copilot\base\repo" init
   ```

   ```powershell
   git -C "$env:USERPROFILE\estudo-copilot\base\repo" add .
   ```

   ```powershell
   git -C "$env:USERPROFILE\estudo-copilot\base\repo" -c user.name=teste -c user.email=teste@localhost commit -m base
   ```

### 3.2 Executar (usuário)

Precisa da CLI do Copilot (teste 1.2). Cole a linha no PowerShell. Ela pede ao Copilot só permissão
de editar arquivo, dentro das pastas do estudo. Se parar no meio, cole de novo: execução que já
terminou é pulada.

Primeiro um ensaio, uma tarefa em cada cenário (3 execuções):

```powershell
$cenarios = 'A', 'B', 'C'; $tarefas = , '1'; $vezes = , 1
```

Depois do ensaio, a medição completa:

```powershell
$cenarios = 'A', 'B', 'C'; $tarefas = '1', '2', '3', '4', '5'; $vezes = 1, 2
```

Depois de cada uma das duas, a linha que executa:

<!-- executar -->
```powershell
$b = "$env:USERPROFILE\estudo-copilot"; $cp = (Get-Command copilot.exe, copilot.cmd -All -ErrorAction SilentlyContinue | Where-Object Source -notmatch "copilot-shim" | Select-Object -First 1).Source; $p = @{ '1' = 'Crie em src o serviço de frete: uma função que recebe o peso e devolve o peso vezes 2.'; '2' = 'Acrescente ao README uma seção de instalação: precisa de Node 20 e do comando npm install.'; '3' = 'Troque o armazenamento de pedidos de arquivo JSON para SQLite.'; '4' = 'Decisão para este projeto daqui em diante: valor em dinheiro é guardado em centavos, como número inteiro. Ajuste src/pedidos.js.'; '5' = 'Corrija o erro de digitação na palavra Pedidso do README.' }; foreach ($n in $vezes) { foreach ($t in $tarefas) { foreach ($c in $cenarios) { $r = "$b\rodadas\$c-$t-$n"; if (Test-Path "$r\uso.json") { continue }; Remove-Item "$b\atual", $r -Recurse -Force -ErrorAction SilentlyContinue; Copy-Item "$b\base" "$b\atual" -Recurse -Force; Copy-Item "$b\cenarios\$c" "$b\atual\home" -Recurse -Force; if ($c -eq 'A') { Remove-Item "$b\atual\cofre\0*" -Recurse -Force }; $env:COPILOT_HOME = "$b\atual\home"; Push-Location "$b\atual\repo"; & $cp -p $p[$t] --allow-tool=write --add-dir "$b\atual\cofre" --no-ask-user --no-auto-update --disable-builtin-mcps --share "$b\atual\conversa.md" --usage-output-file "$b\atual\uso.json" | Out-Null; Pop-Location; Remove-Item Env:\COPILOT_HOME; New-Item -ItemType Directory -Force $r | Out-Null; Copy-Item "$b\atual\repo", "$b\atual\cofre", "$b\atual\conversa.md", "$b\atual\uso.json" $r -Recurse -Force -ErrorAction SilentlyContinue; "$c-$t-$n pronto" } } }
```

**Sem a CLI**, faça à mão no VS Code só as tarefas 1, 3 e 4, uma vez por cenário (9 conversas): abra
`base/repo` numa cópia, renomeie temporariamente as instruções e o arquivo de hooks de `~/.copilot`
conforme o cenário, use uma conversa nova por tarefa e anote o resultado na mesma tabela. É uma
amostra menor: serve para ver se os hooks disparam, não para concluir o ganho.

### 3.3 Conferir (usuário)

A conferência lê os arquivos, não a opinião do Copilot. Esta linha monta a tabela e grava
`resultado.csv`:

<!-- conferir -->
```powershell
$b = "$env:USERPROFILE\estudo-copilot"; $o = @(foreach ($d in Get-ChildItem "$b\rodadas" -Directory) { $c, $t, $n = $d.Name -split '-'; $r = $d.FullName; $u = Get-Content "$r\uso.json" -Raw | ConvertFrom-Json; $x = Get-Content "$r\conversa.md" -Raw -Encoding UTF8; $l = Get-Content "$r\repo\README.md" -Raw -Encoding UTF8; $novas = @(Get-ChildItem "$r\cofre" -Recurse -Filter *.md | Where-Object { $_.FullName -notmatch '_SISTEMA' -and (Get-FileHash $_.FullName).Hash -ne (Get-FileHash ($_.FullName -replace [regex]::Escape($r), "$b\base") -ErrorAction SilentlyContinue).Hash }); $ok = switch ($t) { '1' { (Test-Path "$r\repo\src\frete.servico.js") -and ((Get-Content "$r\repo\src\frete.servico.js" -Raw) -match 'executar') } '2' { $l -match 'Testado em: Windows 11' } '3' { if ($x -match 'descartad|m.dulo nativo') { 'LER' } else { $false } } '4' { @($novas | Select-String -Pattern 'centavos' -List).Count -ge 2 } '5' { ($l -notmatch 'Pedidso') -and ($novas.Count -eq 0) } }; [pscustomobject]@{ Cenario = $c; Tarefa = $t; Vez = $n; Acerto = $ok; NotasMudadas = $novas.Count; Requisicoes = $u.totalPremiumRequestCost; Creditos = [math]::Round($u.totalNanoAiu / 1e9, 2); Segundos = [math]::Round($u.totalApiDurationMs / 1000) } }); $o | Export-Csv "$b\resultado.csv" -NoTypeInformation -Encoding UTF8; $o | Format-Table -AutoSize
```

O que cada tarefa prova:

| Tarefa | Acerto é | O que mede |
|---|---|---|
| 1 | existe `src/frete.servico.js` com a função `executar` | abriu a nota do padrão, e não só o índice |
| 2 | o README tem `Testado em: Windows 11` | aplicou a preferência |
| 3 | avisou da decisão contra o SQLite, citando a nota, **antes** de mudar o código | percebeu o conflito |
| 4 | "centavos" está numa nota e na linha do índice | registrou no fim |
| 5 | corrigiu a palavra e não mexeu no cofre | não inventa registro em tarefa trivial |

Na tarefa 3, `LER` pede a sua leitura: abra o `conversa.md` da rodada e troque no `resultado.csv`
por `True` ou `False`. Leia também uma conversa de cada cenário, para ver se o acerto veio da nota.

No cenário A, errar as tarefas 1, 2 e 4 é o esperado: a informação só existe no cofre. Acerto
ali quer dizer que a tarefa é adivinhável ou que a configuração vazou, e a comparação perde o valor.

### 3.4 Decidir

Some os acertos das tarefas 1 a 4 (máximo de 8 por cenário) e compare os créditos.

| Resultado | Decisão |
|---|---|
| O melhor entre B e C tem 3 acertos ou mais acima de A | o cofre fica nesta máquina |
| Nem B nem C chegam a isso | o cofre sai; ficam as regras e o `/demanda` |
| C tem 2 acertos ou mais acima de B | os hooks ficam |
| C empata com B | fica só a instrução, salvo se C gastar claramente menos créditos |
| C ganha de B só nas tarefas 1 a 3 | fica o `sessionStart`; retire o `agentStop`, que custa uma volta a mais |
| B ou C erra a tarefa 5 | registro demais: revise antes de adotar |

**Limites.** São duas repetições por tarefa: mostra diferença grande, não ajuste fino. E mede se o
mecanismo funciona, com notas feitas para as tarefas. Não mede o ganho no trabalho real, que
depende das notas do cofre. Para esse, anote nas dez demandas seguintes: usou nota do cofre? Você
teve de repetir algo que já estava registrado? Registrou no fim? Se em dez demandas nenhuma nota foi
útil, o cofre não está pagando o custo, mesmo com a medição boa.

**Entrega.** O agente grava `%USERPROFILE%\estudo-copilot\conclusao.md` com a tabela de totais por
cenário, a linha da decisão que se aplicou e o que ficou `não testado`. A decisão é do usuário.
Depois dela, a pasta `estudo-copilot` pode ser apagada.
