# Entrada do instalador no Windows: confere Python e git, oferece o winget para o que
# faltar e chama o instalar.py. Sem argumentos, mostra o que mudaria e pergunta se aplica.
# Uso: powershell -ExecutionPolicy Bypass -File instalar.ps1
param([Parameter(ValueFromRemainingArguments = $true)] [string[]] $Argumentos)
Set-Location -LiteralPath $PSScriptRoot

function Atualizar-Path {
    # o winget grava o PATH no registro; este terminal so o ve se recarregar
    $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' +
                [Environment]::GetEnvironmentVariable('Path', 'User')
}

function Testar-Python([string] $Exe, [string[]] $Pre) {
    if (-not (Get-Command $Exe -ErrorAction SilentlyContinue)) { return $false }
    # o python do PATH pode ser o atalho da Microsoft Store, que nao roda nada
    $v = & $Exe @Pre --version 2>$null
    return ($LASTEXITCODE -eq 0 -and "$v" -match 'Python 3')
}

function Achar-Python {
    if (Testar-Python 'py' @('-3')) { return @{ Exe = 'py'; Pre = @('-3') } }
    if (Testar-Python 'python' @()) { return @{ Exe = 'python'; Pre = @() } }
    return $null
}

function Oferecer([string] $Nome, [string] $Id) {
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        Write-Host "Falta $Nome e nao ha winget. Instale a mao e rode de novo."
        exit 1
    }
    $r = Read-Host "Falta $Nome. Instalar com: winget install -e --id $Id ? [s/N]"
    if ($r -notmatch '^(s|sim|y|yes)$') { exit 1 }
    winget install -e --id $Id --source winget
    Atualizar-Path
}

$py = Achar-Python
if (-not $py) {
    Oferecer 'o Python 3' 'Python.Python.3.12'
    $py = Achar-Python
}
if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    Oferecer 'o git (traz o Git Bash, que os hooks do Claude usam)' 'Git.Git'
}
if (-not $py) {
    Write-Host 'O Python foi instalado, mas este terminal ainda nao o enxerga. Abra outro e rode de novo.'
    exit 1
}

$pre = $py.Pre
if ($Argumentos) {
    & $py.Exe @pre instalar.py @Argumentos
    exit $LASTEXITCODE
}
& $py.Exe @pre instalar.py
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
$r = Read-Host 'Aplicar agora? [s/N]'
if ($r -match '^(s|sim|y|yes)$') {
    & $py.Exe @pre instalar.py --aplicar
    exit $LASTEXITCODE
}
