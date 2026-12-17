#!/usr/bin/env python3
"""Atualiza o estoque de white-party/data.json com o relatório 228 (Listagem Estoque) do Hunter.

Uso: python3 tools/atualiza_white_party.py RELATORIO.csv white-party/data.json [--gravar]
Sem --gravar, só mostra o que mudaria. Mexe apenas em "upd", "tam" e nas quantidades "e".
Saída: 0 = há atualização; 3 = relatório não é mais novo que o catálogo; 2 = relatório recusado.
"""
import collections, datetime as dt, json, re, sys, unicodedata

ORDEM = ["P", "M", "G", "GG", "XG", "EXG", "38", "40", "42", "44", "46", "48", "U"]
COR = {"ODALISCA E BRANCO": "ODALISCA/BRANCO"}


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", s).strip().upper()


def recusa(msg):
    print("RECUSADO:", msg)
    sys.exit(2)


def le_relatorio(caminho):
    bruto = open(caminho, "rb").read()
    try:
        txt = bruto.decode("utf-8-sig")
    except UnicodeDecodeError:
        txt = bruto.decode("latin1")
    topo = txt[:1500]
    if "Listagem Estoque" not in topo or not re.search(r"Rel:\s*228", topo):
        recusa("o arquivo não parece ser o relatório 228 do Hunter")
    q = re.search(r"(\d\d/\d\d/\d{4}) (\d\d):(\d\d)", topo)
    if not q:
        recusa("não achei a data de emissão")
    quando = dt.datetime.strptime(" ".join([q[1], q[2], q[3]]), "%d/%m/%Y %H %M")
    cab = next((l.split(";") for l in txt.splitlines() if "Referencia" in l and "Quant." in l), None)
    if not cab:
        recusa("cabeçalho diferente do esperado")
    ic, ir, iq = cab.index("Produto"), cab.index("Referencia"), cab.index("Quant.")
    por_ref = collections.defaultdict(collections.Counter)
    por_cod = collections.defaultdict(collections.Counter)
    n = 0
    for l in txt.splitlines():
        p = l.split(";")
        if len(p) <= iq or not p[1].strip().isdigit():
            continue
        try:
            qt = round(float(p[iq].replace(".", "").replace(",", ".")))
        except ValueError:
            continue
        n += 1
        cor, tam = norm(p[ic + 1]), norm(p[ic + 2])
        por_ref[norm(p[ir])][(cor, tam)] += qt
        m = re.match(r"\s*(\w+)\s*-", p[ic])
        if m:
            por_cod[norm(m[1])][(cor, tam)] += qt
    if n < 2000:
        recusa(f"só {n} linhas de produto; o relatório parece incompleto ou filtrado")
    return quando, por_ref, por_cod


def main():
    csv, alvo = sys.argv[1:3]
    d = json.load(open(alvo, encoding="utf-8"))
    quando, por_ref, por_cod = le_relatorio(csv)
    u = re.match(r"(\d\d/\d\d/\d{4}), (\d\d)h(\d\d)", d["upd"])
    atual = dt.datetime.strptime(" ".join(u.groups()), "%d/%m/%Y %H %M")
    print(f"Catálogo: {d['upd']} | Relatório: {quando:%d/%m/%Y, %Hh%M}")
    if quando <= atual and "--forcar" not in sys.argv:
        print("SEM NOVIDADE: o relatório não é mais novo que o catálogo")
        sys.exit(3)
    esg, volta, pouco, parado, sem = [], [], [], [], []
    total = 0
    for m in d["modelos"]:
        for c in m["cores"]:
            total += 1
            rot = f"{m['desc']} {m['nome']} {c['n']} (ref. {m['cod']})"
            cor = COR.get(norm(c["n"]), norm(c["n"]))
            cod = norm(m["cod"])
            novo = {}
            for fonte in (por_ref, por_cod):
                novo = {t: max(0, q) for (k, t), q in fonte.get(cod, {}).items() if k == cor}
                if novo:
                    break
            if not novo:
                sem.append(rot)
                continue
            velho = c["e"] or {}
            e = {t: novo.get(t, 0) for t in velho}
            e.update({t: q for t, q in novo.items() if q > 0})
            for t in sorted(e, key=lambda t: ORDEM.index(t) if t in ORDEM else 99):
                a, b = velho.get(t, 0), e[t]
                if a > 0 and b == 0:
                    esg.append(f"{rot} {t}")
                elif a == 0 and b > 0:
                    volta.append(f"{rot} {t}: {b}")
                elif 0 < b <= 2 and a > 2:
                    pouco.append(f"{rot} {t}: {b}")
            s0, s1 = sum(velho.values()), sum(e.values())
            if s1 >= 10 and s1 >= s0:
                parado.append((s1 * m["preco"], f"{rot}: {s1} peças"))
            c["e"] = e
            m["tam"] = sorted(set(m["tam"]) | {t for t, q in e.items() if q > 0},
                              key=lambda t: ORDEM.index(t) if t in ORDEM else 99)
    if len(sem) > total * 0.1:
        recusa(f"{len(sem)} de {total} itens do catálogo não foram achados no relatório")
    d["upd"] = f"{quando:%d/%m/%Y, %Hh%M}"
    for titulo, itens in (("ESGOTARAM", esg), ("VOLTARAM", volta), ("ÚLTIMAS PEÇAS", pouco),
                          ("NÃO ACHADOS NO RELATÓRIO (mantidos)", sem),
                          ("SEM SAÍDA DESDE O RELATÓRIO ANTERIOR (maior valor parado)",
                           [x for _, x in sorted(parado, reverse=True)[:10]])):
        print(f"\n{titulo}: {len(itens)}")
        for i in itens:
            print(" -", i)
    if "--gravar" in sys.argv:
        open(alvo, "w", encoding="utf-8").write(json.dumps(d, ensure_ascii=False))
        print("\nGRAVADO")


main()
