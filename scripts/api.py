"""API de edição do orçamento, usada pelo servidor.py só no modo local."""
import apresentacao
import banco
import etapas
import pecas, instalacoes
import energia
import orcamento
import quiz
import json

ORCAMENTO = None                                    # (pasta do projeto, versão), definido pelo servidor


def estado():
    pasta, versao = ORCAMENTO
    with quiz.abrir(pasta) as con:
        perguntas = quiz.perguntas(con)
        categorias = banco.categorias(con)
        itens = banco.itens(con, versao)
        da_planta = [{"codigo": p["codigo"], "rotulo": pecas.rotulo(p)} for p in pecas.listar(con, versao)]
        produtos = [{**dict(r), "ofertas": banco.ofertas(con, r["id"])} for r in
                    con.execute(f"SELECT id, nome, tipo, obs, {', '.join(banco.TECNICOS)} FROM produto ORDER BY nome COLLATE NOCASE")]
        pontos_produtos = instalacoes.produtos_dos_pontos(con, versao)
        ambientes = banco.itens_dos_ambientes(con, versao)
        lojas = [r[0] for r in con.execute("SELECT nome FROM loja ORDER BY nome")]
        grupos = banco.grupos(con, versao)
        tipos = dict(con.execute("SELECT chave, tipo FROM categoria").fetchall())
        lista = banco.lista(con, versao)
        pendentes = [{"codigo": p["codigo"], "nome": p["nome"], "ambiente": p["ambiente"], "obs": p["obs"]}
                     for p in pecas.pendentes(con, versao)]
        titulo = con.execute("SELECT valor FROM projeto WHERE chave = 'titulo'").fetchone()
        carregada = banco.carregada(con, versao)
    linhas = orcamento.montar(lista)
    totais, sem = {}, 0
    for l in linhas:
        if l["total_min"] is None:
            sem += 1
        else:
            lo, hi = totais.get(l["categoria"], (0, 0))
            totais[l["categoria"]] = (lo + l["total_min"], hi + l["total_max"])
    de_item = {(l["categoria"], l["nome"]): l for l, i in zip(linhas, lista["itens"]) if "grupo_id" not in i}
    for it in itens:
        l = de_item.get((it["categoria"], it["nome"]))
        it["total_min"], it["total_max"] = (l["total_min"], l["total_max"]) if l else (None, None)
        if it["servico_grupo_id"] and it["estimativa_min"] is not None:     # dentro do grupo, só informativo
            it["total_min"], it["total_max"] = (it["estimativa_min"] * it["quantidade"], it["estimativa_max"] * it["quantidade"])
    por_nome = {(l["categoria"], l["nome"]): l for l in linhas}
    for a in ambientes:
        l = por_nome.get((a["categoria"], a["nome"]), {})
        a["total_min"], a["total_max"] = l.get("total_min"), l.get("total_max")
        del a["ofertas"]
    return {"ambientes": ambientes, "pontos_produtos": pontos_produtos, "titulo": titulo[0] if titulo else None, "versao": versao, "carregada": carregada, "pecas": da_planta, "perguntas": perguntas, "itens": itens, "grupos": grupos, "pendentes": pendentes, "produtos": produtos, "lojas": lojas,
            "categorias": [{"chave": c, "nome": n, "basica": c in dict(banco.CATEGORIAS), "servico": tipos.get(c) == "servico"}
                           for c, n in categorias.items()],
            "totais": totais, "sem_preco": sem,
            "total_min": sum(t[0] for t in totais.values()) if totais else None,
            "total_max": sum(t[1] for t in totais.values()) if totais else None}


def item_da_versao(con, d, versao):
    item = int(d["item"])
    if banco.achar_item(con, item)["versao"] != versao:
        raise ValueError("esta subcategoria é de outra versão")
    return item


def item_de_produto(con, d, versao):
    item = item_da_versao(con, d, versao)
    if banco.eh_servico(con, banco.achar_item(con, item)["categoria"]):
        raise ValueError("serviço não leva produto: use estimativa, grupo e cotação")
    return item


ROTULOS = {"marcar_etapa": "marcou uma etapa", "renomear": "mudou o nome", "responder": "respondeu uma pergunta", "restaurar_resposta": "voltou uma resposta",
           "nova_pergunta": "criou uma pergunta", "editar_pergunta": "editou uma pergunta", "escolher": "escolheu um produto",
           "ligar": "vinculou um produto", "desligar": "desvinculou um produto", "salvar_produto": "salvou um produto",
           "excluir_produto": "excluiu um produto", "preco": "registrou um preço", "novo_ponto": "marcou um ponto no mapa",
           "apagar_ponto": "apagou um ponto do mapa", "remover": "removeu um item", "restaurar": "trouxe um item de volta",
           "regerar": "atualizou os anexos", "ligar_pecas": "ligou itens à planta", "salvar_textos": "editou os textos do projeto", "servico_na_peca": "criou um serviço numa peça",
           "salvar_ponto_inst": "editou um plano de instalação", "apagar_ponto_inst": "apagou um ponto de instalação",
           "propor_instalacao": "pediu sugestão de pontos",
           "salvar_conforto": "ajustou o conforto térmico", "salvar_consumo": "ajustou o consumo de um aparelho", "salvar_consumos": "ajustou o uso dos aparelhos", "salvar_tarifa": "mudou os dados da conta de energia", "ligar_ponto": "vinculou um produto a um ponto",
           "desligar_ponto": "desvinculou um produto de um ponto", "escolher_ponto": "escolheu o produto de um ponto", "tensao_imovel": "definiu a tensão das tomadas"}
INSTALACAO = ("salvar_consumos", "salvar_consumo", "salvar_tarifa", "salvar_ponto_inst", "apagar_ponto_inst", "propor_instalacao", "salvar_conforto", "tensao_imovel")


def instalacao(d, saida):
    """pontos de iluminação, elétrica e climatização (aba Ambientes)"""
    pasta, versao = ORCAMENTO
    if not (saida / "projeto.json").is_file():
        raise ValueError("a planta ainda não foi gerada")
    dados = json.loads((saida / "projeto.json").read_text(encoding="utf-8"))
    with quiz.abrir(pasta) as con:
        if d["acao"] == "apagar_ponto_inst":
            instalacoes.remover(con, versao, [int(d["id"])])
        elif d["acao"] == "propor_instalacao":
            instalacoes.propor(con, versao, dados, pecas.listar(con, versao), d["plano"])
        elif d["acao"] == "salvar_conforto":
            instalacoes.gravar_conforto(con, versao, dict(d["conforto"]))
        elif d["acao"] == "salvar_consumo":
            energia.gravar_consumo(con, versao, str(d["chave"]), dict(d["consumo"]))
        elif d["acao"] == "salvar_consumos":
            for l in list(d["linhas"])[:200]:
                energia.gravar_consumo(con, versao, str(l["chave"]), dict(l["consumo"]))
        elif d["acao"] == "salvar_tarifa":
            energia.gravar_tarifa(con, versao, dict(d["tarifa"]))
        elif d["acao"] == "tensao_imovel":
            instalacoes.tensao_do_imovel(con, versao, d["volts"])
        else:
            instalacoes.gravar(con, versao, dict(d["ponto"]), dados)


def ponto(d, saida):
    """cria ou apaga um ponto do mapa; saida = pasta com projeto.json e fotos"""
    pasta, versao = ORCAMENTO
    with quiz.abrir(pasta) as con:
        if d["acao"] == "apagar_ponto":
            return pecas.apagar_ponto(con, versao, d["codigo"])
        if not (saida / "projeto.json").is_file():
            raise ValueError("a planta ainda não foi gerada; marque o ponto depois que ela aparecer")
        dados = json.loads((saida / "projeto.json").read_text(encoding="utf-8"))
        foto = saida / "fotos" / "geral_topo.png"
        return pecas.criar_ponto(con, versao, dados, d["x"], d["y"], d["nome"], d["categoria"], d.get("obs", ""),
                                 foto if foto.is_file() else None)


# o que vale antes de a lista sair da planta: preferências, nome do projeto e o catálogo de produtos
ANTES_DA_PLANTA = {"marcar_etapa", "salvar_textos", "renomear", "responder", "restaurar_resposta", "nova_pergunta", "editar_pergunta", "exportar_pergunta",
                   "remover_pergunta", "salvar_produto", "excluir_produto", "preco"}


def agir(d):
    """uma ação da página. ValueError, KeyError ou TypeError quer dizer pedido inválido: nada é gravado"""
    pasta, versao = ORCAMENTO
    acao = d["acao"]
    with quiz.abrir(pasta) as con:
        vincula = acao == "salvar_produto" and d.get("item") is not None
        if (acao not in ANTES_DA_PLANTA or vincula) and not banco.carregada(con, versao):
            raise ValueError("a lista ainda não saiu da planta; por enquanto, só o catálogo de produtos aceita lançamentos")
        if acao == "marcar_etapa":
            etapas.marcar(con, versao, str(d["chave"]), d.get("estado"), "pessoa")
        elif acao == "salvar_textos":
            apresentacao.gravar(con, versao, d["textos"], "pessoa")
        elif acao == "renomear":
            con.execute("INSERT OR REPLACE INTO projeto VALUES ('titulo', ?)", (banco.texto(d["titulo"], "nome do projeto", limite=80),))
        elif acao == "responder":
            quiz.responder(con, d["chave"], d["valor"], "pessoa")
        elif acao == "restaurar_resposta":
            quiz.restaurar(con, int(d["resposta"]))
        elif acao == "nova_pergunta":
            quiz.nova(con, d["texto"], d.get("resposta"), "pessoa", titulo=d.get("titulo", ""), tipo=d.get("tipo") or "texto",
                      opcoes=d.get("opcoes") or [], exportar=d.get("exportar", True))
        elif acao == "editar_pergunta":
            quiz.definir(con, d["texto"], d.get("titulo", ""), d.get("tipo") or "texto", d.get("opcoes") or [],
                         d.get("exportar", True), d["chave"])
        elif acao == "exportar_pergunta":
            quiz.marcar_exportar(con, d["chave"], d["exportar"])
        elif acao == "remover_pergunta":
            quiz.remover(con, d["chave"])
        elif acao == "nova_categoria":
            banco.nova_categoria(con, d["nome"], d.get("tipo") or "produto")
        elif acao == "excluir_categoria":
            if d["chave"] in dict(banco.CATEGORIAS):
                raise ValueError("as categorias básicas não podem ser excluídas")
            if con.execute("SELECT 1 FROM item WHERE categoria = ?", (d["chave"],)).fetchone():
                raise ValueError("a categoria tem subcategorias (em alguma versão); só dá para excluir vazia")
            con.execute("DELETE FROM categoria WHERE chave = ?", (d["chave"],))
        elif acao == "novo_item":
            nome = banco.texto(d["nome"], "nome da subcategoria")
            ambiente = banco.texto(d.get("ambiente"), "ambiente", False, 60)
            nome = f"{nome} ({ambiente})" if ambiente else nome
            if con.execute("SELECT 1 FROM item WHERE versao = ? AND categoria = ? AND nome = ?",
                           (versao, d["categoria"], nome)).fetchone():
                raise ValueError("já existe essa subcategoria; informe um ambiente para diferenciar")
            banco.gravar_lista(con, versao, {"itens": [{"categoria": d["categoria"], "nome": nome, "manual": True,
                                                       "quantidade": d["quantidade"], "origem": "acrescentado à mão",
                                                       "unidade": banco.texto(d.get("unidade"), "unidade", False, 12)}]},
                               da_planta=False)
        elif acao == "salvar_grupo":
            banco.salvar_grupo(con, versao, d["titulo"], d.get("categoria"), [int(i) for i in d["itens"]], d.get("planejado"),
                               d.get("obs"), None if d.get("grupo") is None else int(d["grupo"]))
        elif acao == "excluir_grupo":
            banco.achar_grupo(con, int(d["grupo"]), versao)
            con.execute("DELETE FROM servico_grupo WHERE id = ?", (int(d["grupo"]),))
        elif acao == "tirar_do_grupo":
            item = item_da_versao(con, d, versao)
            grupo = banco.achar_item(con, item)["servico_grupo_id"]
            if grupo is None:
                raise ValueError("esse serviço não está em um grupo")
            con.execute("UPDATE item SET servico_grupo_id = NULL WHERE id = ?", (item,))
            if not con.execute("SELECT 1 FROM item WHERE servico_grupo_id = ?", (grupo,)).fetchone():
                con.execute("DELETE FROM servico_grupo WHERE id = ?", (grupo,))        # grupo vazio não fica
        elif acao == "ligar_pecas":
            pecas.ligar(con, versao, item_da_versao(con, d, versao), d["codigos"])
        elif acao == "servico_na_peca":
            # serviço sob medida para uma peça da planta (um armário, por exemplo), com valor opcional
            peca = next((p for p in pecas.listar(con, versao) if p["codigo"] == d["codigo"]), None)
            if not peca:
                raise ValueError("não há essa peça na planta")
            nome = f'{banco.texto(d["nome"], "nome do serviço")} ({d["codigo"]}, {peca["ambiente"]})'
            if con.execute("SELECT 1 FROM item WHERE versao = ? AND categoria = 'servicos' AND nome = ?", (versao, nome)).fetchone():
                raise ValueError("essa peça já tem um serviço com esse nome")
            banco.gravar_lista(con, versao, {"itens": [{"categoria": "servicos", "nome": nome, "manual": True, "quantidade": 1,
                                                       "origem": "serviço sob medida de uma peça", "unidade": "serviço"}]},
                               da_planta=False)
            item = con.execute("SELECT id FROM item WHERE versao = ? AND categoria = 'servicos' AND nome = ?",
                               (versao, nome)).fetchone()[0]
            if d.get("valor") is not None:
                banco.estimar(con, item, d["valor"], d["valor"], "valor informado por você")
            pecas.ligar(con, versao, item, [d["codigo"]])
        elif acao == "salvar_cotacao":
            banco.salvar_cotacao(con, versao, int(d["grupo"]), d["prestador"], d["valor"], d.get("contato"), d.get("data"),
                                 d.get("obs"), d.get("aceita"), None if d.get("cotacao") is None else int(d["cotacao"]))
        elif acao == "excluir_cotacao":
            banco.achar_grupo(con, int(d["grupo"]), versao)
            con.execute("DELETE FROM cotacao_servico WHERE id = ? AND grupo_id = ?", (int(d["cotacao"]), int(d["grupo"])))
        elif acao == "salvar_produto":
            # cadastro no catálogo; o primeiro preço e o vínculo com uma subcategoria são opcionais
            produto = None if d.get("produto") is None else int(d["produto"])
            pid = banco.salvar_produto(con, d["nome"], d.get("tipo"), d.get("obs"), produto)
            banco.dados_tecnicos(con, pid, d)
            if d.get("ponto") is not None:
                instalacoes.ligar_produto(con, versao, int(d["ponto"]), pid)
            if d.get("preco") is not None or str(d.get("loja") or "").strip() or str(d.get("url") or "").strip():
                banco.ofertar(con, pid, d.get("loja"), d.get("preco"), d.get("url"), autor="pessoa", sem_estoque=d.get("sem_estoque"))
            if d.get("item") is not None:
                banco.ligar(con, item_de_produto(con, d, versao), pid)
        elif acao in ("ligar_ponto", "desligar_ponto", "escolher_ponto"):
            fazer = {"ligar_ponto": instalacoes.ligar_produto, "desligar_ponto": instalacoes.desligar_produto,
                     "escolher_ponto": instalacoes.escolher_produto}[acao]
            fazer(con, versao, int(d["ponto"]), int(d["produto"]))
        elif acao == "excluir_produto":
            if con.execute("SELECT 1 FROM ponto_produto pp JOIN ponto_instalacao p ON p.id = pp.ponto_id "
                           "WHERE pp.produto_id = ? AND p.removido = 0", (int(d["produto"]),)).fetchone():
                raise ValueError("o produto está vinculado a um ponto da aba Ambientes; tire o vínculo antes")
            if con.execute("SELECT 1 FROM item_produto WHERE produto_id = ?", (int(d["produto"]),)).fetchone():
                raise ValueError("o produto está vinculado a uma subcategoria; tire o vínculo antes")
            con.execute("DELETE FROM produto WHERE id = ?", (int(d["produto"]),))
        elif acao == "preco":
            banco.ofertar(con, int(d["produto"]), d["loja"], d["preco"], d.get("url"), autor="pessoa", sem_estoque=d.get("sem_estoque"))
        else:
            item = item_da_versao(con, d, versao)
            if acao == "escolher":
                banco.escolher(con, item, None if d["produto"] is None else int(d["produto"]))
            elif acao == "ligar":
                banco.ligar(con, item_de_produto(con, d, versao), int(d["produto"]))
            elif acao == "desligar":
                con.execute("DELETE FROM item_produto WHERE item_id = ? AND produto_id = ?", (item, int(d["produto"])))
            elif acao == "editar_item":
                q = banco.numero(d["quantidade"], "quantidade")
                con.execute("UPDATE item SET quantidade_editada = quantidade_editada OR quantidade <> ?, quantidade = ?, "
                            "obs = ? WHERE id = ?", (q, q, banco.texto(d.get("obs"), "observação", False, 1000), item))
            elif acao == "estimar":
                banco.estimar(con, item, d["minimo"], d["maximo"], banco.texto(d.get("fonte"), "fonte", False, 2000))
            elif acao == "remover":
                con.execute("UPDATE item SET removido = 1 WHERE id = ?", (item,))
            elif acao == "restaurar":
                con.execute("UPDATE item SET removido = 0, fora_da_planta = 0, manual = MAX(manual, fora_da_planta) "
                            "WHERE id = ?", (item,))
            else:
                raise ValueError("ação desconhecida")
