# -*- coding: utf-8 -*-
"""SessionStart com source=compact — devolve ao contexto o que foi guardado antes do corte.

Junta duas fontes, nesta ordem:
  1. o resumo detalhado que a skill /resumo-sessao gravou em state/resumo-<sessao>.md;
  2. o bloco literal que o pre_compact.py extraiu do transcript.

Hook separado do session_start.py porque o Claude Code corta cada additionalContext em
10.000 caracteres: acima disso o modelo ve so um preview de 2.000 e o caminho de um
arquivo que ninguem manda ler. O contexto do segundo cerebro sozinho ja passa disso.
"""
import io
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sc_common import load_config, read_stdin_json, emit, nothing, STATE_DIR, desligada  # noqa: E402
from pre_compact import ler_estado, _corta  # noqa: E402

TETO_DO_HOOK = 10000
LIMITE_PADRAO = 9500

COMPACTACAO = u"""<compactacao-local>
O contexto acabou de ser compactado. O bloco abaixo foi extraido do transcript antes do
resumo, sem modelo ({gerado_em}). Onde divergir do resumo em caminho de arquivo, texto de
erro ou pedido do usuario, vale este bloco: ele e literal.
{secoes}
</compactacao-local>
"""

RESUMO_INLINE = u"""<resumo-da-sessao>
Resumo detalhado que voce mesmo escreveu (skill /resumo-sessao) pouco antes desta
compactacao. Trate-o como a memoria principal da sessao.

{texto}
</resumo-da-sessao>
"""

RESUMO_ARQUIVO = u"""<resumo-da-sessao>
Antes desta compactacao, voce escreveu um resumo detalhado da sessao (skill /resumo-sessao)
com {tamanho} caracteres, grande demais para vir aqui. ANTES de responder ou agir, leia o
arquivo inteiro com a ferramenta Read e trate-o como a memoria principal da sessao:
{caminho}
</resumo-da-sessao>
"""


def resumo_path(session_id):
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", session_id or "sem-sessao")[:120]
    return os.path.join(STATE_DIR, "resumo-" + safe + ".md")


def _secao(titulo, itens, limite):
    """Divide o teto entre os itens, para um item longo nao apagar os mais recentes.
    O que ainda sobrar sai do comeco: o fim da lista e o mais recente."""
    cabecalho = u"\n== %s ==\n" % titulo
    corte = u"[... cortado pelo teto ...]\n"
    limite = max(len(corte) + 1, limite - len(cabecalho) - 1)
    por_item = max(120, limite // max(len(itens), 1) - 1)
    texto = u"\n".join(_corta(i, por_item) for i in itens)
    if len(texto) > limite:
        texto = corte + texto[-(limite - len(corte)):].lstrip()
    return cabecalho + texto + u"\n"


def bloco_compactacao(estado, limite=LIMITE_PADRAO):
    """Bloco literal extraido pelo pre_compact.py, ou None se o estado nao serve."""
    if not isinstance(estado, dict) or estado.get("situacao") != "ok":
        return None
    pedidos = estado.get("pedidos") or []
    arquivos = estado.get("arquivos") or []
    erros = estado.get("erros") or []
    if not (pedidos or arquivos or erros) or limite < 800:
        return None

    total = limite
    limite = max(600, total - len(COMPACTACAO) - 40)
    # metade do teto para os pedidos: sao o que o resumo mais parafraseia
    secoes = []
    if pedidos:
        omitidos = (estado.get("total_pedidos") or len(pedidos)) - len(pedidos)
        linhas = [u"[1] " + pedidos[0]]
        if omitidos > 0:
            linhas.append(u"[... %d pedidos intermediarios omitidos ...]" % omitidos)
        linhas += [u"[%d] %s" % (i + 1 + max(omitidos, 0), p) for i, p in enumerate(pedidos[1:], 1)]
        secoes.append(_secao(u"PEDIDOS DO USUARIO (palavra por palavra, do mais antigo)",
                             linhas, limite // 2))
    if arquivos:
        secoes.append(_secao(u"ARQUIVOS CRIADOS OU EDITADOS (o ultimo por ultimo)",
                             [u"- %-8s %s" % (a.get("acao", ""), a.get("caminho", ""))
                              for a in arquivos], limite // 5))
    if erros:
        linhas = [u"$ [%s] %s\n%s\n" % (e.get("ferramenta", ""), e.get("comando", ""),
                                        e.get("erro", "")) for e in erros]
        secoes.append(_secao(u"ULTIMOS ERROS DE COMANDO (texto literal)", linhas,
                             limite - limite // 2 - limite // 5))
    texto = COMPACTACAO.format(gerado_em=estado.get("gerado_em") or u"?",
                               secoes=u"".join(secoes))
    return texto[:total] if len(texto) > total else texto


def bloco_resumo(session_id, limite):
    """(texto do bloco, caminho a arquivar) do resumo da skill, ou (u'', None)."""
    caminho = resumo_path(session_id)
    if not os.path.isfile(caminho):
        return u"", None
    with io.open(caminho, encoding="utf-8", errors="replace") as f:
        texto = f.read().strip()
    if not texto:
        return u"", caminho
    inline = RESUMO_INLINE.format(texto=texto)
    if len(inline) <= limite:
        return inline, caminho
    arquivado = _arquivado(caminho)
    return RESUMO_ARQUIVO.format(tamanho=len(texto),
                                 caminho=arquivado.replace("\\", "/")), caminho


def _arquivado(caminho):
    return caminho[:-3] + u".reinjetado.md"


def contexto_pos_compactacao(data, limite=LIMITE_PADRAO):
    """Texto a injetar, ate `limite` caracteres. O resumo vem primeiro e leva ate 60%."""
    limite = min(limite, TETO_DO_HOOK - 200)
    sid = data.get("session_id")
    resumo, caminho = bloco_resumo(sid, int(limite * 0.6))
    bloco = bloco_compactacao(ler_estado(sid), limite - len(resumo)) or u""
    if caminho:
        # usado uma vez: na proxima compactacao, so volta se a skill rodar de novo
        destino = _arquivado(caminho)
        if os.path.exists(destino):
            os.remove(destino)
        os.rename(caminho, destino)
    return resumo + bloco


def main():
    try:
        data = read_stdin_json()
    except Exception:
        data = {}
    if ("cursor_version" in data or data.get("source") != "compact"
            or desligada("compactacao")):
        nothing()
    try:
        limite = int(load_config().get("max_chars_compactacao", LIMITE_PADRAO))
    except Exception:
        limite = LIMITE_PADRAO
    texto = contexto_pos_compactacao(data, limite)
    if not texto:
        nothing()
    emit({
        "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": texto,
        },
        "suppressOutput": True,
    })


if __name__ == "__main__":
    try:
        main()
    except Exception:
        from sc_common import registrar_erro
        registrar_erro("reinjecao.py")
        sys.exit(0)
