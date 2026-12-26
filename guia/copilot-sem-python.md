# Máquina sem Python, só com o Copilot (Windows)

Para máquina de cliente cuja política bloqueia o Python. O `instalar-copilot.ps1` roda no Windows PowerShell 5.1, sem nada além do clone, e grava para o Copilot o mesmo que o `instalar.py`: as regras em `copilot-instructions.md` e em `instructions/`, o agente `qa`, o `/demanda`, o commit sem atribuição, o Playwright MCP (só com `npx` no PATH), o Context7 e o Superpowers (só com a CLI do Copilot). Com o segundo cérebro, cria o esqueleto do cofre e o `_SISTEMA`, igual ao do Python. Um teste em `tests/` compara a saída dos dois.

**O que fica de fora:**
- o **MarkItDown**, que precisa de Python;
- os **hooks do segundo cérebro** originais, que são Python. O instalador não grava substituto: sem ele, quem garante a leitura dos índices e o registro é só o `copilot-instructions.md`, e nada cobra. Para ter hooks sem Python, copie à mão o `maquina-restrita/hooks-sem-script.json`, como no Passo 3a do [`maquina-restrita/INSTALACAO-MANUAL.md`](../maquina-restrita/INSTALACAO-MANUAL.md);
- o `--ligar`/`--desligar` de peças.

**Máquina com bloqueio de endereço.** Antes de instalar, veja o que a rede alcança. O script testa os endereços que o kit usa (GitHub, `pip`, `npm`, `winget`, Context7 e as APIs das ferramentas) e não precisa de Python. Com `-Saida`, grava o resultado num arquivo para conferir depois:

```powershell
powershell -ExecutionPolicy Bypass -File testar-rede.ps1 -Saida rede.txt
```

`BLOQUEADO` é endereço sem resposta. Resposta 403 pode ser a página do proxy da empresa: abra o endereço no navegador para conferir.

Se a política só aceita script assinado (o `-ExecutionPolicy Bypass` não vence política definida pela empresa), o mesmo teste está em uma linha só no `maquina-restrita/testar-rede.txt`: abra o arquivo no Bloco de Notas, copie a linha inteira e cole no PowerShell. Comando colado no console não passa pela política de execução. Ele mostra o resultado e grava o `rede.txt` na pasta atual.

O `curl.exe` não usa o proxy do Windows. Se ele acusar tudo bloqueado mas o navegador abrir o GitHub, a máquina sai pelo proxy da empresa: cole a linha do `maquina-restrita/testar-rede-proxy.txt`, que testa pelo proxy do sistema com a credencial do Windows, diz por qual proxy cada endereço passa e grava em `rede-proxy.txt` também a configuração de proxy da máquina. Resposta 403 que vem pelo proxy sai como `BLOQUEADO PELO PROXY?`: é o bloqueio de categoria da empresa (o Context7 e as APIs de IA costumam cair nele). Atrás de proxy, o `npm` e o Node precisam ser apontados para ele e para o certificado da empresa: o Passo 5a do [`maquina-restrita/INSTALACAO-MANUAL.md`](../maquina-restrita/INSTALACAO-MANUAL.md) faz isso por comandos digitados, sem desligar a conferência de certificado. Os comandos do roteiro estão todos no `maquina-restrita/comandos.txt`, para abrir no Bloco de Notas da própria máquina e colar um por vez.

**O segundo cérebro compensa nessa máquina?** O [`maquina-restrita/ESTUDO-MAQUINA.md`](../maquina-restrita/ESTUDO-MAQUINA.md) é um roteiro para o próprio Copilot diagnosticar a máquina, propor os ajustes e medir o ganho. O Obsidian não faz falta: ele só exibe as notas, que abrem no VS Code.

Antes, confira se a política deixa rodar script. O `-ExecutionPolicy Bypass` não vence política definida por GPO (`MachinePolicy` ou `UserPolicy`), nem AppLocker:

```powershell
Get-ExecutionPolicy -List
```

> **Se a política também bloqueia script**, comece pelo [`maquina-restrita/LEIA-ME.md`](../maquina-restrita/LEIA-ME.md). A instalação sem script está no [`maquina-restrita/INSTALACAO-MANUAL.md`](../maquina-restrita/INSTALACAO-MANUAL.md): análise do que dá para instalar, testes por comando digitado e o roteiro para o próprio Copilot (modo Agent) criar os arquivos, sem script.

Mostra o que muda e pergunta se aplica:

```powershell
powershell -ExecutionPolicy Bypass -File instalar-copilot.ps1
```

Com o segundo cérebro, sem perguntas (o cofre de lá nasce vazio):

```powershell
powershell -ExecutionPolicy Bypass -File instalar-copilot.ps1 -Cofre D:/segundo-cerebro -Clientes nome-do-cliente -Aplicar
```

Só as regras, sem o cofre:

```powershell
powershell -ExecutionPolicy Bypass -File instalar-copilot.ps1 -SemCofre -Aplicar
```

As respostas ficam em `maquina.json`, se ele ainda não existir, e o estado em `~/.claude/dev-ai-setup.json`, no mesmo formato do Python. Arquivo editado na máquina não é sobrescrito sem `-Forcar`, e todo arquivo sobrescrito vai antes para `~/.claude/backups/dev-ai-setup/`. Para atualizar, faça `git pull` e rode de novo.
