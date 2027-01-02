"""Monta o orçamento da reforma e da mobília a partir da lista de compras (só Python, sem internet).

A lista sai da planta (levantamento.py). A busca de preços é feita pela IA, na conversa, navegando nas lojas
(assets/orcamento/coletor.js), e cada preço é gravado com loja, link da página e data. Este script só confere
e soma.

  python orcamento.py --modelo <arquivo.json>               cria a lista em branco (importe com banco.py)
  python orcamento.py <versao> [pasta_saida]
      grava saida/orcamento/orcamento.md (para ler) e orcamento.csv (para abrir no Excel)

Cada item da lista tem uma categoria (servicos, materiais, eletrodomesticos, moveis), uma quantidade e:
  "cotacoes": [{"loja": "...", "preco": 1234.5, "url": "https://...", "data": "AAAA-MM-DD"}]   produtos
  "estimativa": {"min": 300, "max": 450}   serviços, por unidade (ex.: diária de pedreiro)
Item sem cotação nem estimativa entra na lista como "sem cotação" e fica fora do total."""
import csv, json, re, sys
from datetime import date
from pathlib import Path

import banco

AQUI = Path(__file__).resolve().parent.parent
MODELO = AQUI / "assets" / "orcamento" / "modelo.json"
CATEGORIAS = {
    "servicos": "Serviços (sessões)",
    "materiais": "Materiais de reforma",
    "eletrodomesticos": "Eletrodomésticos e derivados",
    "moveis": "Móveis",
    "marcenaria": "Marcenaria planejada",
    "iluminacao": "Iluminação",
    "decoracao": "Decoração",
    "enxoval": "Enxoval",
}
DATA = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def reais(v):
    s = f"{v:,.2f}"
    return "R$ " + s.replace(",", "§").replace(".", ",").replace("§", ".")


def checar(lista):
    """devolve a lista de problemas; vazia quer dizer que está tudo certo"""
    erros = []
    itens = lista.get("itens")
    if not isinstance(itens, list) or not itens:
        return ["a lista não tem 'itens'"]
    categorias = lista.get("categorias") or CATEGORIAS
    for n, it in enumerate(itens, 1):
        rot = f"item {n} ({it.get('nome') or 'sem nome'})"
        if it.get("categoria") not in categorias:
            erros.append(f"{rot}: 'categoria' deve ser uma de: {', '.join(categorias)}")
        if not it.get("nome"):
            erros.append(f"{rot}: falta o 'nome'")
        q = it.get("quantidade", 1)
        if not isinstance(q, (int, float)) or isinstance(q, bool) or q <= 0:
            erros.append(f"{rot}: 'quantidade' deve ser um número maior que zero")
        for c in it.get("cotacoes") or []:
            p = c.get("preco")
            if not isinstance(p, (int, float)) or isinstance(p, bool) or p <= 0:
                erros.append(f"{rot}: 'preco' de '{c.get('loja')}' deve ser um número maior que zero")
            if not c.get("loja"):
                erros.append(f"{rot}: cada cotação precisa de 'loja'")
            if c.get("url") and not str(c["url"]).startswith("http"):
                erros.append(f"{rot}: o 'url' deve começar com http")
            if not DATA.match(str(c.get("data", ""))):
                erros.append(f"{rot}: 'data' da cotação deve ser AAAA-MM-DD")
        est = it.get("estimativa")
        if est is not None:
            lo, hi = est.get("min"), est.get("max")
            if not all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in (lo, hi)) or not 0 <= lo <= hi:
                erros.append(f"{rot}: 'estimativa' precisa de 'min' e 'max' numéricos, com min <= max")
    return erros


def linha(it):
    """(preço unitário mínimo, máximo, total mínimo, total máximo, de onde veio)"""
    q = it.get("quantidade", 1)
    cot = it.get("cotacoes") or []
    est = it.get("estimativa")
    if cot:
        precos = [c["preco"] for c in cot]
        melhor = min(cot, key=lambda c: c["preco"])
        lojas = len({c["loja"] for c in cot})
        origem = f"{lojas} loja(s), {len(cot)} preço(s); menor em {melhor['loja']}"
        return min(precos), max(precos), min(precos) * q, max(precos) * q, origem
    if est is not None:
        return est["min"], est["max"], est["min"] * q, est["max"] * q, "estimativa"
    return None, None, None, None, "sem cotação"


def montar(lista):
    linhas = []
    for it in lista["itens"]:
        u_min, u_max, t_min, t_max, origem = linha(it)
        linhas.append({
            "categoria": it["categoria"], "nome": it["nome"], "quantidade": it.get("quantidade", 1),
            "unidade": it.get("unidade", "un"), "unit_min": u_min, "unit_max": u_max,
            "total_min": t_min, "total_max": t_max, "origem": origem,
            "cotacoes": it.get("cotacoes") or [], "obs": it.get("obs", ""),
            "confirmar": it.get("confirmar", ""), "base": it.get("origem", ""),
            "fonte": (it.get("estimativa") or {}).get("fonte", ""), "servicos": it.get("servicos") or [],
        })
    return linhas


def escrever(lista, linhas, pasta):
    pasta.mkdir(parents=True, exist_ok=True)
    cats = {}
    for l in linhas:
        c = cats.setdefault(l["categoria"], {"min": 0.0, "max": 0.0, "sem": 0})
        if l["total_min"] is None:
            c["sem"] += 1
        else:
            c["min"] += l["total_min"]
            c["max"] += l["total_max"]
    tot_min = sum(c["min"] for c in cats.values())
    tot_max = sum(c["max"] for c in cats.values())
    sem = [l for l in linhas if l["total_min"] is None]
    datas = sorted({c["data"] for l in linhas for c in l["cotacoes"]})
    proj = lista.get("projeto", "Projeto")
    md = [f"# Orçamento: {proj}", "",
          f"Preços pesquisados em: {', '.join(datas) if datas else 'não há cotações'}. Preços mudam; confira antes de comprar.",
          "Serviços são **estimativas**, não cotações: peça de 2 a 3 orçamentos a profissionais.", "",
          f"Itens com preço de 2 ou mais lojas: {sum(len({c['loja'] for c in l['cotacoes']}) > 1 for l in linhas)}; "
          f"de 1 loja só: {sum(len({c['loja'] for c in l['cotacoes']}) == 1 for l in linhas)}; "
          f"estimativas: {sum(l['origem'] == 'estimativa' for l in linhas)}; sem preço: {len(sem)}.", "",
          "## Resumo", "", "| Categoria | Mínimo | Máximo | Sem cotação |", "|---|---|---|---|"]
    for k, nome in (lista.get("categorias") or CATEGORIAS).items():
        if k in cats:
            c = cats[k]
            md.append(f"| {nome} | {reais(c['min'])} | {reais(c['max'])} | {c['sem']} |")
    md += [f"| **Total** | **{reais(tot_min)}** | **{reais(tot_max)}** | {len(sem)} |", ""]
    for k, nome in (lista.get("categorias") or CATEGORIAS).items():
        itens = [l for l in linhas if l["categoria"] == k]
        if not itens:
            continue
        md += [f"## {nome}", "", "| Item | Qtd | Preço unitário | Total | Origem |", "|---|---|---|---|---|"]
        for l in itens:
            if l["total_min"] is None:
                md.append(f"| {l['nome']} | {l['quantidade']} {l['unidade']} | — | sem cotação | — |")
                continue
            pu = reais(l["unit_min"]) if l["unit_min"] == l["unit_max"] else f"{reais(l['unit_min'])} a {reais(l['unit_max'])}"
            tt = reais(l["total_min"]) if l["total_min"] == l["total_max"] else f"{reais(l['total_min'])} a {reais(l['total_max'])}"
            md.append(f"| {l['nome']} | {l['quantidade']} {l['unidade']} | {pu} | {tt} | {l['origem']} |")
        md.append("")
    notas = [l for l in linhas if l["confirmar"] or l["obs"]]
    if notas:
        md += ["## A conferir", ""]
        md += [f"- {l['nome']}: {'; '.join(x for x in (l['confirmar'], l['obs']) if x)}" for l in notas]
        md.append("")
    md += ["## De onde saiu cada quantidade", ""]
    md += [f"- {l['nome']} ({l['quantidade']} {l['unidade']}): {l['base']}" for l in linhas if l["base"]]
    md += ["", "## Fontes", ""]
    for l in linhas:
        for c in l["cotacoes"]:
            prod = f" ({c['produto']})" if c.get("produto") else ""
            md.append(f"- {l['nome']}: {c['loja']}{prod}, {reais(c['preco'])} em {c['data']}, <{c['url']}>")
        if l["fonte"]:
            md.append(f"- {l['nome']}: estimativa baseada em <{l['fonte']}>")
    if not any(l["cotacoes"] or l["fonte"] for l in linhas):
        md.append("- nenhuma cotação registrada")
    md += ["", "Frete, montagem e impostos só entram se a página da loja os incluir; confira."]
    (pasta / "orcamento.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    def num(v):
        # vírgula decimal e separador de campo ';': é o que o Excel em português lê como número
        return "" if v is None else f"{v:.2f}".replace(".", ",")

    with open(pasta / "orcamento.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["categoria", "item", "quantidade", "unidade", "preco_unitario_min", "preco_unitario_max",
                    "total_min", "total_max", "origem", "loja", "preco", "url", "data_consulta", "produto"])
        for l in linhas:
            base = [(lista.get("categorias") or CATEGORIAS)[l["categoria"]], l["nome"], l["quantidade"], l["unidade"],
                    num(l["unit_min"]), num(l["unit_max"]), num(l["total_min"]), num(l["total_max"]), l["origem"]]
            if not l["cotacoes"]:
                w.writerow(base + ["", "", l["fonte"], "", ""])
            for c in l["cotacoes"]:
                w.writerow(base + [c["loja"], num(c["preco"]), c["url"], c["data"], c.get("produto", "")])
    return tot_min, tot_max, len(sem)


def escrever_publico(lista, linhas, pasta):
    """planilha e relatório que vão para a página e o zip: item, quantidade e valor atual. Nada de lojas, links,
    histórico, observações ou dados de prestadores."""
    pasta.mkdir(parents=True, exist_ok=True)
    categorias = lista.get("categorias") or CATEGORIAS

    def num(v):
        return "" if v is None else f"{v:.2f}".replace(".", ",")

    def inclui(l):
        return "; ".join(f"{s['nome']} ({s['quantidade']:g} {s['unidade']})" for s in l["servicos"])

    md = [f"# Orçamento: {lista.get('projeto', 'Projeto')}", "", "Valores estimados; confira antes de fechar.", ""]
    with open(pasta / "orcamento.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["categoria", "item", "quantidade", "unidade", "valor_min", "valor_max", "inclui"])
        for chave, nome in categorias.items():
            ls = [l for l in linhas if l["categoria"] == chave]
            if not ls:
                continue
            md += [f"## {nome}", "", "| Item | Qtd | Valor |", "|---|---|---|"]
            for l in ls:
                w.writerow([nome, l["nome"], l["quantidade"], l["unidade"], num(l["total_min"]), num(l["total_max"]), inclui(l)])
                valor = "sem preço" if l["total_min"] is None else reais(l["total_min"]) if l["total_min"] == l["total_max"] \
                    else f"{reais(l['total_min'])} a {reais(l['total_max'])}"
                item = f"{l['nome']}: {inclui(l)}" if l["servicos"] else l["nome"]
                md.append(f"| {item.replace('|', '/')} | {l['quantidade']} {l['unidade']} | {valor} |")
            md.append("")
    (pasta / "orcamento.md").write_text("\n".join(md) + "\n", encoding="utf-8")


def main(args):
    if not args:
        raise SystemExit(__doc__)
    if args[0] == "--modelo":
        if len(args) < 2:
            raise SystemExit("use: orcamento.py --modelo <arquivo.json>")
        destino = Path(args[1])
        destino.write_bytes(MODELO.read_bytes())
        print("Lista em branco criada:", destino)
        return 0
    alvo = Path(args[0])
    if alvo.suffix == ".json" and alvo.is_file():              # lista avulsa em arquivo
        pasta = Path(args[1]) / "orcamento" if len(args) > 1 else alvo.parent / "saida" / "orcamento"
        try:
            # utf-8-sig aceita o BOM que o Bloco de Notas do Windows põe no começo do arquivo
            lista = json.loads(alvo.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as e:
            raise SystemExit(f"não consegui ler {alvo}: {e}")
    else:
        projeto, versao = banco.localizar(alvo)
        lista = banco.orcamento_do_banco(alvo)
        if not lista:
            raise SystemExit(f"não há orçamento no banco de {projeto} (versão {versao}): rode levantamento.py")
        destino = Path(args[1]) if len(args) > 1 else projeto / versao / "saida"
        pasta = destino / "orcamento"
    erros = checar(lista)
    if erros:
        print("A lista tem problemas, corrija e rode de novo:")
        for e in erros:
            print("  -", e)
        return 1
    linhas = montar(lista)
    tmin, tmax, sem = escrever(lista, linhas, pasta)
    print(f"Total estimado: {reais(tmin)} a {reais(tmax)}  ({sem} item(ns) sem cotação, fora do total)")
    print("Gravado:", pasta / "orcamento.md", "e", pasta / "orcamento.csv")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
