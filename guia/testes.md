# Testes

```bash
python -m unittest discover tests
```

Rode antes de commitar mudança no instalador ou nos hooks. Os testes rodam em pastas temporárias e não tocam em `~/.claude`, `~/.codex` nem no cofre. O GitHub Actions (`.github/workflows/testes.yml`) roda a mesma suíte no Windows, no macOS e no Ubuntu, com Python 3.9 e 3.12, a cada push de branch no repositório público. O push da tag não dispara: ela aponta para o commit que o push da `main` já testa. O macOS roda no `macos-15-intel`, porque desde 2026-11 o arm64 hospedado do GitHub fica uns 15 minutos na fila e cancela o job sem rodar nada. A imagem Intel sai em 2027; nessa hora o rótulo volta para o arm64 ou passa para a imagem Intel seguinte. No privado, onde o minuto de macOS conta 10 vezes na cota do plano, o push roda só Ubuntu com 3.12, e a matriz completa sai pelo disparo manual (Actions → testes → Run workflow). Commit só de `.md` não dispara. Ele não substitui abrir as ferramentas: ver os hooks disparando no Claude, no Codex, no Cursor e no Copilot continua manual.

| Área | O que os testes cobrem |
|---|---|
| Instalação e coleta | ida e volta entre `--aplicar` e `--coletar` (um cliente, vários, sem cofre); edição feita na máquina; versão fixa do Superpowers; fonte única; `--remover`; leitura de caminho com acento; caminhos e lançadores (`executar.cmd`, `executar.sh`) de cada sistema, em `plataforma.py` |
| Mesclas | `settings.json` e `hooks.json` rodados duas vezes, preservando hooks de terceiros; `autoCompactWindow`, `idleCompaction` e `language` seguindo o padrão só quando são do kit (registro, padrão antigo, valor da máquina mantido); esforço por modelo só onde falta |
| Segundo cérebro | contexto em partes abaixo do teto de 10.000, que juntas dão o texto inteiro, e o aviso quando passa das partes; reconhecimento de escrita no cofre pelo `stop.py`; cenários do `Stop` do Codex, inclusive commit de outra ferramenta no cofre; hooks do Cursor e do Copilot, e os do Claude calados quando a entrada é do Cursor; entrada com BOM, que o pipe do PowerShell 5.1 manda; detecção de projeto e log de erro dos hooks |
| Sincronização do cofre | duas estações e um repositório de verdade, em pasta temporária: envio, recebimento, conflito, credencial, marcador de conflito, rede muda, processos simultâneos, os comandos dos avisos rodados como estão escritos, `--remoto-cofre` (repositório público, históricos sem relação, arquivo aberto no Windows, recebimento pela metade) e `--espelho-cofre` |
| Clientes | mapeamento de pasta para cliente (`mapear.py` e `--cliente`) e a pergunta para pasta fora do mapa; cliente final (níveis de pasta, filtro por `cliente_final`, aviso de cliente final sem pasta); e-mail de commit (sugestão do histórico, silêncio quando bate, aviso quando diverge) |
| Compactação local | extração de um transcript de exemplo; formato desconhecido (sem injeção, com rastro no log); sessão sem erros; reinjeção abaixo do teto de 10.000; resumo da `/resumo-sessao` voltando uma vez (e virando ordem de leitura quando é grande); `PostCompact` gravando o resumo |
| Guarda | pelo pipe real (JSON no stdin): os casos que perguntam, os que passam calados (`git push`, `reset --soft`, `.env.example`, `process.env`, `migrations add`), entrada quebrada saindo com 0 e indo para o log, mescla no `settings.json` com e sem o cofre, preservando hooks de terceiros e saindo no `--remover` |
| Segredos | `segredo.py` só com valor falso e numa casa temporária, com conferência de que a pasta real não mudou: arquivo sem o texto puro, valor ausente da saída e dos erros, digitação oculta num console de verdade (lê a tela), recusa sem terminal, nome que escapa da pasta, git e OneDrive, código de saída e argumentos do filho. Quase tudo só roda no Windows; nos outros sistemas, o teste é que o script avisa e não grava |
| Ligar e desligar | peça desligada que sobrevive ao `--aplicar`; religar devolvendo o arquivo idêntico; `CLAUDE.md` editado na máquina intocado; `--coletar` sem levar a seção removida; `config.toml` do Codex; hooks calados com o aviso no `SessionStart` |
| Dependências | instalação do que falta (CLIs, Node, Playwright), com a pergunta, o `--sim` e a falta de terminal; sintaxe dos scripts de entrada e dos de instalação pela web |
| Context7 e MarkItDown | `claude mcp add` só do que falta; MarkItDown registrado só com o pacote instalado; `pip install` na versão fixa e o comando à mostra quando falha; mescla no Cursor e no Copilot igual à do `instalar-copilot.ps1`; `config.toml` do Codex (uma vez só, CRLF mantido, seção do usuário intocada, TOML válido); cliente MCP do `--testar-mcp` contra servidores falsos, por stdio e por HTTP com SSE e sessão; vigilância da curadoria com servidor que publica skill, sem `resources`, com texto alterado ou removido entre rodadas e que cai no meio do handshake |
| Pacote | checagem de privacidade; saída da instalação pela web e do clone do README |
| Doctor | cada grupo com máquina boa e máquina quebrada, o que é `AVISO` e o que é `FALHA`, só leitura, hooks pelo comando gravado, `--rede` fora do padrão, e o doctor no fim do `--aplicar` |
| Extras | manifesto (commit completo, licença, nome seguro no Windows), pergunta com `--sim` e sem terminal, `--extras=` e `--sem-extras`, adoção de pasta, troca por rename, ligar e desligar, REA com Node compatível, tarefa agendada por sistema; o download de verdade só com `DEV_AI_SETUP_REDE=1` |
| Robustez | pré-checagem de JSON e TOML, quadro de pendências e códigos de saída, órfãos com backup, backup do original, Playwright em versão fixa, MarkItDown em venv, guarda de banco, `Stop` pelo transcript, orçamento dos índices, nenhum teste lendo stdin |

Dois testes usam as ferramentas de verdade. O do MarkItDown converte um arquivo pela CLI e pelo MCP e roda sempre que o pacote está instalado (sem rede). O do Context7 vai à internet e só roda com a variável `DEV_AI_SETUP_REDE=1`:

```powershell
$env:DEV_AI_SETUP_REDE = "1"; python -m unittest tests.test_instalar.Context7DeVerdade
```

## Comportamento do `/demanda`

A suíte acima não diz se o modelo classifica a demanda certo. Para isso há um teste de comportamento: cada caso de `tests/comportamento/casos.json` vai ao `claude -p` de verdade, com o plugin carregado do clone (`--plugin-dir`), sobre uma cópia do projeto fictício de `tests/comportamento/projeto/`. O teste confere se a classificação anunciada no passo 3 da skill está entre as aceitas pelo caso. Ele gasta tokens (cerca de US$ 0,12 por caso) e usa o login do Claude da máquina, por isso fica fora do `unittest discover` e do CI. Rode depois de mudar o texto do `/demanda`:

```powershell
python tests/comportamento/rodar.py
```

Para repetir só alguns casos, várias vezes, porque o modelo varia de uma rodada para outra:

```powershell
python tests/comportamento/rodar.py --casos campo-novo-no-banco,permissao-de-exclusao --vezes 3
```

Cada rodada sai em pasta temporária, com só leitura (`Read`, `Grep`, `Glob`) e sem os hooks e plugins do `settings.json` do usuário (`--setting-sources project`). Não é ambiente isolado: o `~/.claude/CLAUDE.md` da máquina continua entrando, e o resultado pode variar entre máquinas. A rodada só passa se a skill `dev-ai-kit:demanda` aparece no início da sessão do `claude`; sem isso, o modelo classificaria por intuição e o caso passaria pelo motivo errado. O tempo de cada rodada (`--timeout`, 600 segundos) derruba a árvore de processos, porque no Windows o `claude` do npm é um `.cmd` que abre o node como filho. Pelo mesmo `.cmd`, a entrada de um caso não deve ter `%`, nem `&`, `|`, `<`, `>` ou `^` fora de aspas. Uma instrução extra manda parar no passo 3 e terminar com a linha `CLASSIFICACAO: <classe>`, que é o que o teste lê. O transcrito de cada rodada fica na pasta indicada na primeira linha da saída. O `tests/test_comportamento.py`, este sim na suíte, cobre o executor sem chamar o modelo: casos válidos, leitura do stream, comando só leitura e projeto fictício.
