#!/bin/sh
# Entrada do instalador no macOS e no Linux: garante o python3 e chama o instalar.py.
# Sem argumentos, mostra o que mudaria e pergunta se aplica. Com argumentos, repassa.
cd "$(dirname "$0")" || exit 1

if [ "$(uname)" = "Darwin" ] && ! xcode-select -p >/dev/null 2>&1; then
    # o python3 do macOS sem as Command Line Tools e so um atalho que pede para instala-las
    echo "Faltam as Command Line Tools da Apple (trazem git e python3)."
    echo "Abrindo a instalacao. Conclua na janela que abrir e rode este script de novo."
    xcode-select --install
    exit 1
fi
if ! command -v python3 >/dev/null 2>&1; then
    echo "Falta o python3. Instale pelo gerenciador de pacotes da distribuicao e rode de novo."
    exit 1
fi
if [ "$(uname)" = "Darwin" ] && ! command -v brew >/dev/null 2>&1; then
    echo "aviso  Homebrew ausente: Obsidian, CLIs e Node vao ficar para instalar a mao."
    echo "       Para instalar o Homebrew (pede a senha de administrador):"
    echo '       /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"'
fi

if [ $# -gt 0 ]; then
    exec python3 instalar.py "$@"
fi
python3 instalar.py || exit $?
printf "Aplicar agora? [s/N] "
read -r resposta
case "$resposta" in
    s|S|sim|SIM|y|Y|yes) exec python3 instalar.py --aplicar ;;
esac
