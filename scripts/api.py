"""API de edição do orçamento, usada pelo servidor.py só no modo local."""
import banco
import orcamento

ORCAMENTO = None                                    # (pasta do projeto, versão), definido pelo servidor


def estado():
    pasta, versao = ORCAMENTO
    with banco.abrir(pasta) as con:
        itens = banco.itens(con, versao)
        produtos = [dict(r) for r in con.execute("SELECT id, nome, categoria FROM produto ORDER BY nome")]
        linhas = {(l["categoria"], l["nome"]): l for l in orcamento.montar(banco.lista(con, versao))}
    totais, sem = {}, 0
    for it in itens:
        l = linhas.get((it["categoria"], it["nome"]))
        it["total_min"], it["total_max"] = (l["total_min"], l["total_max"]) if l else (None, None)
        if l and l["total_min"] is None:
            sem += 1
        elif l:
            lo, hi = totais.get(it["categoria"], (0, 0))
            totais[it["categoria"]] = (lo + l["total_min"], hi + l["total_max"])
    return {"versao": versao, "categorias": orcamento.CATEGORIAS, "itens": itens, "produtos": produtos,
            "totais": totais, "sem_preco": sem,
            "total_min": sum(t[0] for t in totais.values()) if totais else None,
            "total_max": sum(t[1] for t in totais.values()) if totais else None}


def agir(d):
    """uma ação da página. ValueError, KeyError ou TypeError quer dizer pedido inválido: nada é gravado"""
    pasta, versao = ORCAMENTO
    acao = d["acao"]
    with banco.abrir(pasta) as con:
        if acao == "novo_item":
            nome = str(d["nome"]).strip()
            if not nome:
                raise ValueError("dê o nome do item")
            if con.execute("SELECT 1 FROM item WHERE versao = ? AND categoria = ? AND nome = ?",
                           (versao, d["categoria"], nome)).fetchone():
                raise ValueError("este item já está na lista")
            banco.gravar_lista(con, versao, {"itens": [{"categoria": d["categoria"], "nome": nome, "manual": True,
                                                       "quantidade": d["quantidade"], "origem": "acrescentado à mão"}]},
                               da_planta=False)
        else:
            item = int(d["item"])
            if banco.achar_item(con, item)["versao"] != versao:
                raise ValueError("este item é de outra versão")
            if acao == "preco":
                banco.registrar_preco(con, item, d["loja"], d["preco"], d.get("url"), d.get("produto"), autor="pessoa")
            elif acao == "escolher":
                banco.escolher(con, item, None if d["produto"] is None else int(d["produto"]))
            elif acao == "ligar":
                banco.ligar(con, item, int(d["produto"]))
            elif acao == "desligar":
                con.execute("DELETE FROM item_produto WHERE item_id = ? AND produto_id = ?", (item, int(d["produto"])))
            elif acao == "quantidade":
                con.execute("UPDATE item SET quantidade = ?, quantidade_editada = 1 WHERE id = ?",
                            (banco.numero(d["quantidade"], "quantidade"), item))
            elif acao == "estimar":
                banco.estimar(con, item, d["minimo"], d["maximo"])
            elif acao == "remover":
                con.execute("UPDATE item SET removido = 1 WHERE id = ?", (item,))
            elif acao == "restaurar":
                con.execute("UPDATE item SET removido = 0, fora_da_planta = 0, manual = MAX(manual, fora_da_planta) "
                            "WHERE id = ?", (item,))
            else:
                raise ValueError("ação desconhecida")
