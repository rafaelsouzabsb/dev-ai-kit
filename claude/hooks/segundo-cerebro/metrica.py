# -*- coding: utf-8 -*-
"""Mede se o segundo cérebro está pagando o próprio custo.

Critério definido em "Fronteira entre CLAUDE.md de repo e o segundo cérebro"
e em "Aplicabilidade das notas cliente-projeto-stack": conta padrões e
aprendizados que nasceram num cliente e foram PROMOVIDOS para `escopo: global`
por terem funcionado em outro. Preferências não contam — elas transferem por
definição, e incluí-las inflaria a métrica.

Uso:  python metrica.py
"""
import io
import json
import os
import re
import sys

BASE = os.path.dirname(os.path.abspath(__file__))

CAT_TECNICAS = ("01 - PADRÕES", "06 - APRENDIZADOS")
CAT_TODAS = ("01 - PADRÕES", "02 - DECISÕES", "03 - PREFERÊNCIAS",
             "04 - PROJETOS", "05 - STACK", "06 - APRENDIZADOS")


def frontmatter(texto):
    meta = {}
    if not texto.startswith("---"):
        return meta
    fim = texto.find("\n---", 3)
    if fim < 0:
        return meta
    for linha in texto[3:fim].splitlines():
        m = re.match(r"^([A-Za-z_]+):\s*(.*)$", linha.rstrip())
        if not m:
            continue
        k, v = m.group(1), m.group(2).strip()
        if v.startswith("[") and v.endswith("]"):
            meta[k] = [x.strip().strip('"\'') for x in v[1:-1].split(",") if x.strip()]
        else:
            meta[k] = v.split("#")[0].strip().strip('"\'')
    return meta


def historico(texto):
    m = re.search(r"##\s*Hist[oó]rico\s*(.+)$", texto, re.S | re.I)
    return m.group(1) if m else ""


def main():
    cfg = json.load(io.open(os.path.join(BASE, "config.json"), encoding="utf-8"))
    V = os.path.normpath(cfg["vault"])

    por_cat = {}
    promovidas = []
    candidatas = []
    total = 0

    for raiz, dirs, arqs in os.walk(V):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        cat = os.path.basename(raiz)
        if cat not in CAT_TODAS:
            continue
        for a in arqs:
            if not a.endswith(".md") or a.startswith("_template"):
                continue
            titulo = os.path.splitext(a)[0]
            txt = io.open(os.path.join(raiz, a), encoding="utf-8", errors="replace").read()
            meta = frontmatter(txt)
            esc = (meta.get("escopo") or "?")
            d = por_cat.setdefault(cat, {"total": 0, "global": 0, "cliente": 0, "projeto": 0})
            d["total"] += 1
            total += 1
            if esc in d:
                d[esc] += 1
            if cat in CAT_TECNICAS:
                hist = historico(txt)
                if re.search(r"promo(v|ç)", hist, re.I):
                    promovidas.append((cat, titulo))
                elif esc == "cliente":
                    candidatas.append((cat, titulo, ",".join(meta.get("cliente") or [])))

    print("SEGUNDO CEREBRO — metrica de transferencia")
    print("=" * 58)
    print("notas: %d\n" % total)
    print("%-22s %6s %7s %8s %8s" % ("categoria", "total", "global", "cliente", "projeto"))
    for cat in CAT_TODAS:
        d = por_cat.get(cat)
        if d:
            print("%-22s %6d %7d %8d %8d" % (
                cat.encode("ascii", "replace").decode(),
                d["total"], d["global"], d["cliente"], d["projeto"]))

    print("\n" + "-" * 58)
    print("METRICA (so PADROES e APRENDIZADOS; preferencias nao contam)")
    print("  padroes/aprendizados PROMOVIDOS a global: %d" % len(promovidas))
    for cat, t in promovidas:
        print("     + %s" % t.encode("ascii", "replace").decode())
    print("  ainda presos a um cliente (candidatos):   %d" % len(candidatas))
    for cat, t, cli in candidatas:
        print("     . %s  [%s]" % (t.encode("ascii", "replace").decode(), cli))

    print("\n" + "-" * 58)
    if len(promovidas) == 0:
        print("VEREDITO: nenhuma transferencia tecnica comprovada ate agora.")
        print("  Se isso se mantiver, a premissa de transferencia nao se")
        print("  confirmou: encolher o cofre para PREFERENCIAS + DECISOES e")
        print("  baixar o custo por sessao.")
    else:
        print("VEREDITO: %d transferencia(s) comprovada(s) — a premissa se sustenta." % len(promovidas))
    print("\nComo promover: a nota funcionou em OUTRO cliente -> proponha ao usuario. So depois do")
    print("sim, mude `escopo` para `global`, generalize o texto e registre no `## Historico`.")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print("erro:", repr(e))
        sys.exit(1)
