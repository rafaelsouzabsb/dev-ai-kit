# Testa se esta maquina alcanca os enderecos que o kit usa na instalacao e no dia a dia.
# Roda no Windows PowerShell 5.1, sem Python e sem nada alem do clone.
# Uso: powershell -ExecutionPolicy Bypass -File testar-rede.ps1 [-Saida rede.txt]
param([string] $Saida)

# Qualquer resposta HTTP prova que a rede chegou ao destino; so "000" (sem resposta) conta
# como bloqueado. Proxy de empresa costuma devolver 403 com pagina propria: por isso o 403
# aparece separado, para ser conferido no navegador.
$enderecos = @(
    @('github.com',                           'kit e extras (git clone, gh)'),
    @('api.github.com',                       'gh e Release do repositorio privado'),
    @('codeload.github.com',                  'extras (skills por commit fixo)'),
    @('release-assets.githubusercontent.com', 'anexo de Release'),
    @('objects.githubusercontent.com',        'anexo de Release (endereco antigo)'),
    @('raw.githubusercontent.com',            'instalacao pela web e Homebrew'),
    @('gist.githubusercontent.com',           'script de entrada da instalacao pela web'),
    @('www.python.org',                       'Python (winget)'),
    @('pypi.org',                             'MarkItDown (pip)'),
    @('files.pythonhosted.org',               'MarkItDown (pacotes do pip)'),
    @('registry.npmjs.org',                   'Playwright MCP e REA (npm)'),
    @('mcp.context7.com',                     'Context7 (uso diario, nao so instalacao)'),
    @('cdn.winget.microsoft.com',             'winget (Python, git, Node, Obsidian)'),
    @('api.anthropic.com',                    'Claude Code'),
    @('api.githubcopilot.com',                'GitHub Copilot'),
    @('api.openai.com',                       'Codex')
)

if (-not (Get-Command curl.exe -ErrorAction SilentlyContinue)) {
    Write-Host 'Falta o curl.exe (vem no Windows 10 1803 ou mais novo).'
    exit 1
}

$linhas = @()
$bloqueados = 0
foreach ($e in $enderecos) {
    $codigo = & curl.exe -s -o NUL -w '%{http_code}' --max-time 10 ("https://" + $e[0]) 2>$null
    if (-not $codigo -or $codigo -eq '000') {
        $estado = 'BLOQUEADO'
        $bloqueados++
    } elseif ($codigo -eq '403') {
        $estado = 'responde 403 (pode ser o proxy: abra no navegador)'
    } else {
        $estado = "ok ($codigo)"
    }
    $linhas += ('{0,-38} {1,-50} {2}' -f $e[0], $e[1], $estado)
}

$linhas += ''
$linhas += ('{0} de {1} enderecos sem resposta.' -f $bloqueados, $enderecos.Count)
$linhas | ForEach-Object { Write-Host $_ }
if ($Saida) {
    $linhas | Out-File -FilePath $Saida -Encoding ascii
    Write-Host "Resultado gravado em $Saida"
}
