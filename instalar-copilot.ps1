# Instalador do kit so para o GitHub Copilot, sem Python: para maquina em que a politica
# bloqueia o Python. Gera o mesmo que o instalar.py para o Copilot, menos os hooks do
# segundo cerebro, que sao scripts Python: o copilot-instructions.md ja manda ler os
# indices no inicio e registrar no fim quando o bloco dos hooks nao chega.
#
# Uso:  powershell -ExecutionPolicy Bypass -File instalar-copilot.ps1            mostra o que muda
#       powershell -ExecutionPolicy Bypass -File instalar-copilot.ps1 -Aplicar   grava, com backup
#       -Cofre D:/pasta -Clientes nome1,nome2   com o segundo cerebro (sem hooks)
#       -Pastas 'D:/a;D:/b|D:/c'                pastas de cada cliente, na ordem de -Clientes
#                                               (clientes separados por |, pastas por ;)
#       -SemCofre                               so as regras, em ~/.claude/regras
#       -Forcar                                 sobrescreve tambem o que foi editado na maquina
#
# Escrito para o Windows PowerShell 5.1 e so com ASCII: o 5.1 le .ps1 sem BOM como ANSI,
# entao todo acento vem de U('\u00cd') em vez de literal.
param(
    [switch] $Aplicar,
    [string] $Cofre,
    [string[]] $Clientes,
    [string] $Pastas,
    [switch] $SemCofre,
    [switch] $Forcar,
    [switch] $SemSuperpowers,
    [switch] $SemPerguntas,
    [string] $Casa = $HOME,
    [string] $AppData = $env:APPDATA,
    [string] $Maquina = (Join-Path $PSScriptRoot 'maquina.json')
)
$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch { }
$Repo = $PSScriptRoot
$Utf8 = New-Object System.Text.UTF8Encoding($false)

function U([string] $s) { [regex]::Unescape($s) }

$Claude = Join-Path $Casa '.claude'
$Copilot = Join-Path $Casa '.copilot'
$AgentsSkills = Join-Path (Join-Path $Casa '.agents') 'skills'
$RegrasLocal = Join-Path $Claude 'regras'
$Estado = Join-Path $Claude 'dev-ai-setup.json'
$VscodeSettings = Join-Path $AppData 'Code\User\settings.json'
$Backup = Join-Path $Claude ('backups\dev-ai-setup\' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
$BlocoSc = '(?s)<!-- segundo-cerebro:inicio -->.*?<!-- segundo-cerebro:fim -->\n?'

# --------------------------------------------------------------- util

function Ler([string] $p) { [IO.File]::ReadAllText($p, $Utf8).Replace("`r`n", "`n") }

function Gravar([string] $p, [string] $texto) {
    $d = Split-Path -Parent $p
    if ($d -and -not (Test-Path -LiteralPath $d)) { New-Item -ItemType Directory -Force $d | Out-Null }
    [IO.File]::WriteAllText($p, $texto, $Utf8)
}

function Assinatura([string] $texto) {
    $sha = [Security.Cryptography.SHA1]::Create()
    $bytes = $sha.ComputeHash($Utf8.GetBytes($texto))
    -join ($bytes | ForEach-Object { $_.ToString('x2') })
}

function Fazer-Backup([string] $p, [string] $rotulo) {
    if (Test-Path -LiteralPath $p -PathType Leaf) {
        $destino = Join-Path $Backup $rotulo
        New-Item -ItemType Directory -Force (Split-Path -Parent $destino) | Out-Null
        Copy-Item -LiteralPath $p $destino
    }
}

function Sim([string] $pergunta, [bool] $padrao) {
    if ($SemPerguntas) { return $padrao }
    $r = Read-Host ($pergunta + $(if ($padrao) { ' [S/n]' } else { ' [s/N]' }))
    if (-not $r) { return $padrao }
    return ($r -match '^(s|sim|y|yes)$')
}

function Nomes([object] $obj) {
    if ($null -eq $obj) { return @() }
    return @($obj.PSObject.Properties | ForEach-Object { $_.Name })
}

# --------------------------------------------------------------- maquina

function Mapa-Pastas($nomes, $texto) {
    $mapa = [ordered]@{}
    $grupos = @(([string] $texto) -split '\|')
    for ($i = 0; $i -lt $nomes.Count; $i++) {
        $g = if ($i -lt $grupos.Count) { $grupos[$i] } else { '' }
        $mapa[$nomes[$i]] = @($g -split ';' | ForEach-Object { $_.Trim().Replace('\', '/') } |
                               Where-Object { $_ })
    }
    return $mapa
}

function Ler-Maquina {
    $mq = $null
    if (Test-Path -LiteralPath $Maquina) { $mq = (Ler $Maquina) | ConvertFrom-Json }
    if ($SemCofre) { return @{ Sc = $false; Cofre = $null; Clientes = @(); Novo = $false } }
    if ($Cofre) {
        $nomes = @($Clientes | ForEach-Object { $_ -split ',' } | Where-Object { $_ })
        return @{ Sc = $true; Cofre = $Cofre.Replace('\', '/'); Clientes = $nomes; Novo = $true
                  Pastas = (Mapa-Pastas $nomes $Pastas) }
    }
    if ($mq) {
        $sc = if ($mq.PSObject.Properties['segundo_cerebro']) { [bool] $mq.segundo_cerebro }
              else { [bool] $mq.PSObject.Properties['cofre'] }
        if (-not $sc) { return @{ Sc = $false; Cofre = $null; Clientes = @(); Novo = $false } }
        return @{ Sc = $true; Cofre = $mq.cofre.Replace('\', '/'); Clientes = (Nomes $mq.clientes)
                  Novo = $false }
    }
    if (-not (Sim 'Configurar o segundo cerebro (cofre, sem hooks)?' $true)) {
        return @{ Sc = $false; Cofre = $null; Clientes = @(); Novo = $true }
    }
    $c = Read-Host 'Pasta do cofre [D:/Dev/AI/segundo-cerebro]'
    if (-not $c) { $c = 'D:/Dev/AI/segundo-cerebro' }
    $n = Read-Host 'Clientes desta maquina, separados por virgula'
    $nomes = @($n -split ',' | ForEach-Object { $_.Trim() } | Where-Object { $_ })
    $partes = @()
    foreach ($nome in $nomes) {
        $p = ''
        while (-not $p) {
            $p = Read-Host "Pastas dos projetos de $nome (separe por ;)"
            if ($null -eq $p) { throw "Sem resposta: informe -Pastas ou preencha o maquina.json." }
        }
        $partes += $p
    }
    return @{ Sc = $true; Cofre = $c.Replace('\', '/'); Clientes = $nomes; Novo = $true
              Pastas = (Mapa-Pastas $nomes ($partes -join '|')) }
}

function Trocas($m) {
    # a ordem importa: o marcador mais longo antes do que e prefixo dele
    if (-not $m.Sc) {
        return @(@('{{REGRAS_WIN}}', $RegrasLocal.Replace('/', '\')),
                 @('{{REGRAS}}', $RegrasLocal.Replace('\', '/')))
    }
    $c = $m.Cofre.TrimEnd('/')
    return @(@('{{REGRAS_WIN}}', ($c + '/_SISTEMA').Replace('/', '\')),
             @('{{REGRAS}}', $c + '/_SISTEMA'),
             @('{{COFRE_WIN}}', $c.Replace('/', '\')),
             @('{{COFRE}}', $c),
             @('{{CLIENTES}}', ($m.Clientes -join ' | ')),
             @('{{CLIENTES_CURTO}}', ($m.Clientes -join '|')))
}

function Renderizar([string] $texto, $m) {
    foreach ($t in (Trocas $m)) { $texto = $texto.Replace($t[0], $t[1]) }
    if (-not $m.Sc) { $texto = ([regex]::Replace($texto, $BlocoSc, '')).Trim("`n") + "`n" }
    return $texto
}

# --------------------------------------------------------------- alvos

function Pasta-Alvos([string] $origem, [string] $destino, [string] $prefixo, $m) {
    $base = Join-Path $Repo $origem
    Get-ChildItem -LiteralPath $base -Recurse -File | Sort-Object FullName | ForEach-Object {
        $rel = $_.FullName.Substring($base.Length + 1)
        $texto = Ler $_.FullName
        if ($_.Extension -eq '.md') { $texto = Renderizar $texto $m }
        [pscustomobject]@{ Destino = (Join-Path $destino $rel); Rotulo = ($prefixo + '/' + $rel.Replace('\', '/'))
                           Texto = $texto }
    }
}

function Alvos($m) {
    $saida = @()
    if ($m.Sc) {
        $saida += Pasta-Alvos 'cofre' $m.Cofre.Replace('/', '\') 'cofre' $m
    } else {
        foreach ($a in 'REGRAS-TRABALHO.md', 'REGRAS-CODIGO.md') {
            $saida += [pscustomobject]@{ Destino = (Join-Path $RegrasLocal $a); Rotulo = "regras/$a"
                                         Texto = (Renderizar (Ler (Join-Path $Repo "cofre\_SISTEMA\$a")) $m) }
        }
    }
    $saida += Pasta-Alvos 'agentes\skills' $AgentsSkills 'agentes/skills' $m
    $saida += Pasta-Alvos 'copilot\agents' (Join-Path $Copilot 'agents') 'copilot/agents' $m
    $instr = Renderizar (Ler (Join-Path $Repo 'cofre\_SISTEMA\AGENTS-CODEX.md')) $m
    $saida += [pscustomobject]@{ Destino = (Join-Path $Copilot 'copilot-instructions.md')
                                 Rotulo = 'copilot/copilot-instructions.md'; Texto = $instr }
    $saida += [pscustomobject]@{ Destino = (Join-Path $Copilot 'instructions\dev-ai-setup.instructions.md')
                                 Rotulo = 'copilot/instructions/dev-ai-setup.instructions.md'
                                 Texto = ("---`napplyTo: `"**`"`n---`n`n" + $instr) }
    return $saida
}

# --------------------------------------------------------------- json

function Definir($obj, [string] $chave, $valor, [bool] $soSeFalta) {
    if ($obj.PSObject.Properties[$chave]) {
        if (-not $soSeFalta) { $obj.$chave = $valor }
    } else {
        $obj | Add-Member -NotePropertyName $chave -NotePropertyValue $valor
    }
}

function Mesclar-Json([string] $p, [scriptblock] $alterar, [bool] $criar) {
    if (-not (Test-Path -LiteralPath $p)) {
        if (-not $criar) { return $null }
        $dados = New-Object PSObject
    } else {
        try { $dados = (Ler $p) | ConvertFrom-Json }
        catch { Write-Host "  aviso  $p nao e JSON puro; ajuste a mao"; return $null }
        if ($null -eq $dados) { $dados = New-Object PSObject }
    }
    $antes = $dados | ConvertTo-Json -Depth 50 -Compress
    & $alterar $dados
    if (($dados | ConvertTo-Json -Depth 50 -Compress) -eq $antes -and (Test-Path -LiteralPath $p)) { return $null }
    return (($dados | ConvertTo-Json -Depth 50) -replace "`r`n", "`n") + "`n"
}

function Json-Alvo([string] $destino, [string] $rotulo, [scriptblock] $alterar, [bool] $criar) {
    $texto = Mesclar-Json $destino $alterar $criar
    if ($texto) { [pscustomobject]@{ Destino = $destino; Rotulo = $rotulo; Texto = $texto } }
}

function Configs-Json {
    $temNpx = [bool](Get-Command npx -ErrorAction SilentlyContinue)
    if (-not $temNpx) {
        Write-Host '  aviso  sem npx (Node): o Playwright MCP e o agente qa ficam de fora'
    }
    # o MarkItDown precisa de Python e fica so com o instalar.py
    Json-Alvo (Join-Path $Copilot 'mcp-config.json') 'copilot/mcp-config.json' {
        param($d)
        Definir $d 'mcpServers' (New-Object PSObject) $true
        if ($temNpx) {
            Definir $d.mcpServers 'playwright' ([pscustomobject]@{
                command = 'npx'; args = @('@playwright/mcp@0.0.86'); type = 'stdio'; tools = @('*') }) $true
        }
        Definir $d.mcpServers 'context7' ([pscustomobject]@{
            url = 'https://mcp.context7.com/mcp'; type = 'http'; tools = @('*') }) $true
    } $true
    Json-Alvo (Join-Path $Copilot 'settings.json') 'copilot/settings.json' {
        param($d); Definir $d 'includeCoAuthoredBy' $false $false } $true
    Json-Alvo $VscodeSettings 'vscode/settings.json' {
        param($d)
        Definir $d 'git.addAICoAuthor' 'off' $false
        # sem o Playwright, o navegador integrado e o unico do agente
        $mcpVscode = Join-Path (Split-Path $VscodeSettings) 'mcp.json'
        if ((Test-Path -LiteralPath $mcpVscode) -and
            ([IO.File]::ReadAllText($mcpVscode)).Contains('@playwright/mcp')) {
            Definir $d 'workbench.browser.enableChatTools' $false $false
        }
    } $false
}

# --------------------------------------------------------------- cofre

$Categorias = @(
    @((U '00 - \u00cdNDICES'), (U '\u00cdndices, lidos primeiro, sempre'), '7f8ea3'),
    @((U '01 - PADR\u00d5ES'), (U 'Padr\u00f5es t\u00e9cnicos que funcionaram, ou que foram rejeitados'), '43a047'),
    @((U '02 - DECIS\u00d5ES'), (U 'Decis\u00f5es tomadas e o racioc\u00ednio por tr\u00e1s'), '1e88e5'),
    @((U '03 - PREFER\u00caNCIAS'), 'Estilo, ferramentas, forma de trabalhar', '8e24aa'),
    @('04 - PROJETOS', (U 'Uma nota por projeto, que \u00e9 o \u00edndice daquele projeto'), 'fb8c00'),
    @('05 - STACK', (U 'Tecnologias e vers\u00f5es usadas em cada projeto'), '00acc1'),
    @('06 - APRENDIZADOS', (U 'Li\u00e7\u00f5es transversais, \u00fateis em projetos futuros'), 'fdd835'))

function Capitalizar([string] $s) { $s.Substring(0, 1).ToUpper() + $s.Substring(1).ToLower() }

function Esqueleto-Cofre([string] $cofre, [bool] $gravar) {
    $falta = @()
    foreach ($c in $Categorias) { if (-not (Test-Path -LiteralPath (Join-Path $cofre $c[0]))) { $falta += $c[0] } }
    $idx = Join-Path $cofre $Categorias[0][0]
    $mestreArq = Join-Path $idx (U '\u00cdNDICE MESTRE.md')
    if (-not (Test-Path -LiteralPath $mestreArq)) { $falta += (U '\u00edndices') }
    if (-not (Test-Path -LiteralPath (Join-Path $cofre '.git'))) { $falta += 'git do cofre' }
    if (-not $falta -or -not $gravar) { return $falta }

    foreach ($c in $Categorias) { New-Item -ItemType Directory -Force (Join-Path $cofre $c[0]) | Out-Null }
    $mestre = (U "---\ntipo: indice\n---\n\n# \ud83e\udde0 \u00cdNDICE MESTRE\n\n") +
              (U "> Mem\u00f3ria de longo prazo, alimentada automaticamente por Claude Code e Codex.\n") +
              (U "> Este arquivo guarda ponteiros, nunca conte\u00fado.\n\n") +
              "| Categoria | $(U '\u00cdndice') |`n|---|---|`n"
    foreach ($c in $Categorias[1..6]) {
        $curto = $c[0].Substring(5)
        $titulo = (U '\u00cdNDICE - ') + $curto
        $mestre += "| $(Capitalizar $curto) | [[$titulo]] |`n"
        $arq = Join-Path $idx ($titulo + '.md')
        if (-not (Test-Path -LiteralPath $arq)) {
            Gravar $arq ("---`ntipo: indice`ncategoria: $($c[0])`n---`n`n# $(U '\u00cdNDICE'): $curto`n`n$($c[1])`n`n" +
                         "> Uma linha por nota: ``- [[Nota]]: resumo (projetos: x)```n" +
                         (U "> Se a nota j\u00e1 existe, **atualize a linha**, n\u00e3o crie outra.\n\n") +
                         (U "## Notas\n\n_(vazio)_\n\n---\n\u2190 [[\u00cdNDICE MESTRE]]\n"))
        }
    }
    $mestre += "`n`nProtocolo completo: [[PROTOCOLO]]`n"
    if (-not (Test-Path -LiteralPath $mestreArq)) { Gravar $mestreArq $mestre }

    $snippet = Join-Path $cofre '.obsidian\snippets\segundo-cerebro-cores.css'
    if (-not (Test-Path -LiteralPath $snippet)) {
        $css = (U "/* SEGUNDO C\u00c9REBRO: cores por categoria */\n")
        foreach ($c in $Categorias) {
            $css += ".nav-folder-title[data-path^=`"$($c[0])`"] { border-left: 4px solid #$($c[2]); " +
                    "color: #$($c[2]); font-weight: 600; }`n"
            $css += ".nav-file-title[data-path^=`"$($c[0])/`"] { color: #$($c[2]); }`n"
        }
        Gravar $snippet $css
        $ap = Join-Path $cofre '.obsidian\appearance.json'
        if (-not (Test-Path -LiteralPath $ap)) {
            Gravar $ap "{`n  `"enabledCssSnippets`": [`n    `"segundo-cerebro-cores`"`n  ]`n}"
        }
    }
    $gi = Join-Path $cofre '.gitignore'
    if (-not (Test-Path -LiteralPath $gi)) {
        Gravar $gi ".obsidian/workspace.json`n.obsidian/workspace-mobile.json`n.trash/`n_SISTEMA/`n"
    }
    # Mesmas regras do instalar.py: uniao nos indices, configuracao do Obsidian da estacao.
    $ga = Join-Path $cofre '.gitattributes'
    if (-not (Test-Path -LiteralPath $ga)) {
        Gravar $ga "* text=auto eol=lf`n/00*/*.md merge=union`n.obsidian/*.json merge=keep-local`n"
    }
    if (-not (Test-Path -LiteralPath (Join-Path $cofre '.git'))) {
        if (Get-Command git -ErrorAction SilentlyContinue) {
            git -C $cofre init -b main -q
            git -C $cofre config core.autocrlf false
            git -C $cofre config core.quotepath false
            git -C $cofre config merge.keep-local.name 'mantem a versao desta estacao'
            git -C $cofre config merge.keep-local.driver true
        } else {
            Write-Host '  aviso  sem git: o cofre fica sem versionamento'
        }
    }
    return $falta
}

# --------------------------------------------------------------- superpowers

function Superpowers-Ref {
    $linha = Select-String -LiteralPath (Join-Path $Repo 'instalar.py') -Pattern '^SUPERPOWERS_REF = "([^"]+)"'
    return $linha.Matches[0].Groups[1].Value
}

function Copilot-Exe {
    # o copilot do VS Code (copilot-shim) so manda instalar a CLI
    $achados = @(Get-Command copilot -All -CommandType Application -ErrorAction SilentlyContinue |
                 Where-Object { $_.Source -notmatch 'copilot-shim' })
    if ($achados) { return $achados[0].Source }
    return $null
}

function Versao-Superpowers {
    $pasta = Join-Path $Copilot 'installed-plugins\superpowers-dev\superpowers'
    foreach ($rel in 'plugin.json', '.cursor-plugin\plugin.json', '.claude-plugin\plugin.json') {
        $arq = Join-Path $pasta $rel
        if (Test-Path -LiteralPath $arq) {
            try { return ((Ler $arq) | ConvertFrom-Json).version } catch { }
        }
    }
    return $null
}

function Superpowers([bool] $gravar) {
    $ref = Superpowers-Ref
    $atual = Versao-Superpowers
    if ($atual -eq $ref.TrimStart('v')) { return }
    $exe = Copilot-Exe
    if (-not $exe) {
        Write-Host '  aviso  Superpowers: falta a CLI do Copilot (winget install GitHub.Copilot); o do VS Code nao basta'
        return
    }
    if (-not $gravar) {
        Write-Host ('  {0,-6} plugin Superpowers no Copilot ({1} -> {2})' -f
                    $(if ($atual) { 'muda' } else { 'novo' }), $(if ($atual) { $atual } else { 'ausente' }), $ref)
        return
    }
    if ($atual) { & $exe plugin marketplace remove superpowers-dev --force }
    & $exe plugin marketplace add "obra/superpowers#$ref"
    if ($LASTEXITCODE -eq 0) { & $exe plugin install superpowers@superpowers-dev }
    $v = Versao-Superpowers
    if ($v) { Write-Host "  ok     Superpowers no Copilot: $v" }
    else { Write-Host '  aviso  Superpowers: os comandos rodaram, mas a pasta do plugin nao confirma' }
}

# --------------------------------------------------------------- principal

$m = Ler-Maquina
Write-Host $(if ($m.Sc) { "segundo cerebro: $($m.Cofre) (sem hooks; clientes: $($m.Clientes -join ', '))" }
             else { 'segundo cerebro: nao (so as regras, em ~/.claude/regras)' })

$instalados = @{}
$est = $null
if (Test-Path -LiteralPath $Estado) {
    $est = (Ler $Estado) | ConvertFrom-Json
    foreach ($p in $est.instalados.PSObject.Properties) { $instalados[$p.Name] = $p.Value }
}

if ($m.Sc) {
    $falta = Esqueleto-Cofre ($m.Cofre.Replace('/', '\')) $false
    if ($falta) { Write-Host "  novo   cofre: $($falta -join ', ')" }
}

$mudancas = @(); $conflitos = @(); $emDia = @{}
foreach ($a in (Alvos $m)) {
    $atual = if (Test-Path -LiteralPath $a.Destino) { Ler $a.Destino } else { $null }
    if ($atual -eq $a.Texto) { $emDia[$a.Rotulo] = Assinatura $a.Texto; continue }
    if ($null -ne $atual -and $instalados.ContainsKey($a.Rotulo) -and
        $instalados[$a.Rotulo] -ne (Assinatura $atual) -and -not $Forcar) {
        $conflitos += $a.Rotulo
        Write-Host "  EDITADO NA MAQUINA  $($a.Rotulo)"
        continue
    }
    $mudancas += $a
    Write-Host ('  {0,-6} {1}' -f $(if ($null -eq $atual) { 'novo' } else { 'muda' }), $a.Rotulo)
}
$jsons = @(Configs-Json)
foreach ($j in $jsons) { Write-Host "  muda   $($j.Rotulo)" }
if ($conflitos) {
    Write-Host '         -> o arquivo mudou na maquina desde a ultima instalacao e ficou como esta.'
    Write-Host '            Rode com -Forcar para descartar a edicao (o backup guarda a copia).'
}
if (-not $SemSuperpowers) { Superpowers $false }

if (-not $Aplicar) {
    if ($SemPerguntas -or -not (Sim 'Aplicar agora?' $false)) { exit 0 }
}

if ($m.Sc) {
    $falta = Esqueleto-Cofre ($m.Cofre.Replace('/', '\')) $true
    if ($falta) { Write-Host "  ok     cofre: criado $($falta -join ', ')" }
}
foreach ($a in $mudancas) {
    Fazer-Backup $a.Destino $a.Rotulo
    Gravar $a.Destino $a.Texto
    $instalados[$a.Rotulo] = Assinatura $a.Texto
}
foreach ($k in $emDia.Keys) { $instalados[$k] = $emDia[$k] }
foreach ($j in $jsons) {
    Fazer-Backup $j.Destino $j.Rotulo
    Gravar $j.Destino $j.Texto
}
$commit = $null
if (Get-Command git -ErrorAction SilentlyContinue) {
    # No 5.1, com ErrorActionPreference = Stop, o stderr de comando nativo vira erro fatal
    # mesmo com 2>$null; fora de um clone (pacote do --empacotar) o git escreve no stderr.
    $commit = & { $ErrorActionPreference = 'Continue'; git -C $Repo rev-parse --short HEAD 2>$null }
    if ($LASTEXITCODE -ne 0) { $commit = $null }
}
$ordenado = [ordered]@{}
foreach ($k in ($instalados.Keys | Sort-Object)) { $ordenado[$k] = $instalados[$k] }
$novoEstado = [pscustomobject]@{ aplicado_em = (Get-Date -Format 'yyyy-MM-dd HH:mm'); commit = $commit
                                 instalados = [pscustomobject]$ordenado; segundo_cerebro = $m.Sc }
# a escolha dos extras e do instalar.py; sem isto este script a apagaria
if ($est -and $est.PSObject.Properties['extras']) {
    $novoEstado | Add-Member -NotePropertyName extras -NotePropertyValue $est.extras
}
Gravar $Estado ((($novoEstado | ConvertTo-Json -Depth 10) -replace "`r`n", "`n") + "`n")
# so grava o maquina.json que nao existe: o que ja esta la e escolha da maquina
if ($m.Novo -and -not (Test-Path -LiteralPath $Maquina)) {
    $cl = [ordered]@{}
    foreach ($n in $m.Clientes) { $cl[$n] = @(if ($m.Pastas -and $m.Pastas[$n]) { $m.Pastas[$n] }) }
    $mq = if ($m.Sc) { [pscustomobject]@{ segundo_cerebro = $true; cofre = $m.Cofre; clientes = [pscustomobject]$cl } }
          else { [pscustomobject]@{ segundo_cerebro = $false } }
    Gravar $Maquina ((($mq | ConvertTo-Json -Depth 5) -replace "`r`n", "`n") + "`n")
}
if (-not $SemSuperpowers) { Superpowers $true }
if (Test-Path -LiteralPath $Backup) { Write-Host "  backup $Backup" }
Write-Host "  ok     $($mudancas.Count + $jsons.Count) arquivo(s) gravado(s)"
