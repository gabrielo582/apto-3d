"""Banco do projeto (<projeto>/dados.db, SQLite): ficha do imóvel, orçamento, produtos e histórico de preços.
Uso: python banco.py listar   <projeto> [--sem-preco]          itens da versão, com ids, produtos e preços
     python banco.py preco    <projeto> <arquivo.json | ->     grava preços: [{"item": 3, "loja": "...",
       banco.py conferir-links <versao>      (ofertas sem link de produto, não conferidas ou sem estoque)
                                                               "preco": 99.9, "url": "https://...",
                                                               "produto": "...", "data": "AAAA-MM-DD"}]
     python banco.py estimar  <projeto> <item> <min> <max> [fonte]
     python banco.py escolher <projeto> <item> <produto | nenhum>
     python banco.py remover  <projeto> <item>                     tira o item do total (dá para trazer de volta)
     python banco.py importar <projeto> <orcamento.json>
<projeto> pode ser a pasta do imóvel ou a de uma versão (v1, v2...), que é a que vale; sem versão, a última."""
import json, re, sqlite3, sys, unicodedata
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import migracao

NOME = "dados.db"
VERSAO = re.compile(r"v\d+")
CATEGORIAS = (("servicos", "Serviços (sessões)"), ("materiais", "Materiais de reforma"),   # as que o levantamento usa
              ("eletrodomesticos", "Eletrodomésticos e derivados"), ("moveis", "Móveis"),
              ("marcenaria", "Marcenaria planejada"), ("iluminacao", "Iluminação"),           # estas a IA preenche
              ("decoracao", "Decoração"), ("enxoval", "Enxoval"))
LISTAS = ("o_que_construtora_entrega", "moveis_que_ja_tem", "moveis_desejados", "eletrodomesticos_desejados")

MIGRACOES = migracao.PROJETO


def localizar(caminho):
    """(pasta do projeto, versão) a partir da pasta do imóvel, de uma versão, da saída ou de um arquivo dentro delas"""
    p = Path(caminho).expanduser().resolve()
    if p.is_file() or p.suffix in (".json", ".db"):
        p = p.parent
    projeto = next((d for d in (p, *p.parents[:3]) if (d / NOME).is_file()), None)
    if projeto is None:
        projeto = p
        if projeto.name == "publicar":
            projeto = projeto.parent
        if projeto.name in ("saida", "orcamento", "entrada"):
            projeto = projeto.parent
        if VERSAO.fullmatch(projeto.name):
            projeto = projeto.parent
    versao = next((x for x in p.relative_to(projeto).parts if VERSAO.fullmatch(x)), None)
    if not versao:
        pastas = [d.name for d in projeto.glob("v*") if d.is_dir() and VERSAO.fullmatch(d.name)]
        versao = max(pastas, key=lambda n: int(n[1:]), default="v1")
    return projeto, versao


@contextmanager
def abrir(projeto):
    """conexão com transação: grava ao sair sem erro, desfaz se algo falhar"""
    atualizar(projeto)
    con = sqlite3.connect(Path(projeto) / NOME, timeout=20)
    con.row_factory = sqlite3.Row
    try:
        con.execute("PRAGMA foreign_keys = ON")
        with con:
            yield con
    finally:
        con.close()


def atualizar(projeto):
    """leva o banco do projeto ao esquema atual; devolve as migrations aplicadas"""
    return migracao.aplicar(Path(projeto) / NOME, MIGRACOES)


def agora():
    return datetime.now().isoformat(timespec="seconds")


# ------------------------------------------------------------------ ficha
def ler_ficha(con, base):
    """a ficha no formato de dicionário; base dá os campos em branco"""
    ficha = json.loads(json.dumps(base))
    for r in con.execute("SELECT chave, valor FROM ficha"):
        ficha[r["chave"]] = json.loads(r["valor"])
    ficha["comodos"] = [{**json.loads(r["extra"]), "nome": r["nome"], "largura": r["largura"],
                         "comprimento": r["comprimento"]} for r in con.execute("SELECT * FROM comodo ORDER BY ordem")]
    for lista in LISTAS:
        ficha[lista] = [json.loads(r["valor"]) for r in
                        con.execute("SELECT valor FROM ficha_lista WHERE lista = ? ORDER BY ordem", (lista,))]
    return ficha


def gravar_ficha(con, dados, base):
    """grava só o que veio em dados; planta, imovel e preferencias são juntados campo a campo, listas substituídas"""
    desconhecidos = set(dados) - set(base)
    if desconhecidos:
        raise ValueError(f"campos que a ficha não tem: {', '.join(sorted(desconhecidos))}")
    atual = ler_ficha(con, base)
    for chave, valor in dados.items():
        if chave == "comodos":
            con.execute("DELETE FROM comodo")
            for n, c in enumerate(valor):
                extra = {k: v for k, v in c.items() if k not in ("nome", "largura", "comprimento")}
                con.execute("INSERT INTO comodo (ordem, nome, largura, comprimento, extra) VALUES (?,?,?,?,?)",
                            (n, c.get("nome"), c.get("largura"), c.get("comprimento"), json.dumps(extra, ensure_ascii=False)))
        elif chave in LISTAS:
            con.execute("DELETE FROM ficha_lista WHERE lista = ?", (chave,))
            con.executemany("INSERT INTO ficha_lista (lista, ordem, valor) VALUES (?,?,?)",
                            [(chave, n, json.dumps(v, ensure_ascii=False)) for n, v in enumerate(valor)])
        else:
            novo = {**atual[chave], **valor} if isinstance(atual.get(chave), dict) else valor
            con.execute("INSERT OR REPLACE INTO ficha VALUES (?,?)", (chave, json.dumps(novo, ensure_ascii=False)))


# ------------------------------------------------------------------ orçamento
def numero(v, nome="valor"):
    if not isinstance(v, (int, float)) or isinstance(v, bool) or not 0 < v < 1e9:
        raise ValueError(f"{nome} deve ser um número maior que zero")
    return float(v)


def achar_item(con, item):
    r = con.execute("SELECT * FROM item WHERE id = ?", (item,)).fetchone()
    if not r:
        raise ValueError(f"não há item {item}")
    return r


def categorias(con):
    """{chave: nome}, na ordem de exibição"""
    return {r["chave"]: r["nome"] for r in con.execute("SELECT chave, nome FROM categoria ORDER BY ordem")}


def texto(v, nome, obrigatorio=True, limite=200):
    v = str(v or "").strip()
    if obrigatorio and not v:
        raise ValueError(f"preencha: {nome}")
    if len(v) > limite:
        raise ValueError(f"{nome}: texto longo demais")
    return v


def eh_servico(con, categoria):
    r = con.execute("SELECT tipo FROM categoria WHERE chave = ?", (categoria,)).fetchone()
    return bool(r) and r["tipo"] == "servico"


def nova_categoria(con, nome, tipo="produto"):
    if tipo not in ("produto", "servico"):
        raise ValueError("a categoria é de produtos ou de serviços")
    nome = texto(nome, "nome da categoria", limite=60)
    if con.execute("SELECT 1 FROM categoria WHERE nome = ?", (nome,)).fetchone():
        raise ValueError("já existe uma categoria com esse nome")
    sem_acento = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode().lower()
    base = re.sub(r"[^a-z0-9]+", "-", sem_acento).strip("-") or "categoria"
    chave, n = base, 2
    while chave in categorias(con):
        chave, n = f"{base}-{n}", n + 1
    con.execute("INSERT INTO categoria (chave, nome, ordem, tipo) VALUES (?, ?, (SELECT COALESCE(MAX(ordem), 0) + 1 FROM categoria), ?)",
                (chave, nome, tipo))
    return chave


TECNICOS = {"potencia_w": (0, 20000), "fluxo_lm": (0, 100000), "temperatura_k": (1000, 10000), "tensao_v": (100, 240),
            "corrente_a": (1, 63), "consumo_kwh_mes": (0, 5000)}


def dados_tecnicos(con, produto, dados):
    """grava só os campos presentes em `dados`; vazio apaga"""
    novos = {}
    for chave, (minimo, maximo) in TECNICOS.items():
        if chave not in dados:
            continue
        v = dados[chave]
        if v not in (None, ""):
            v = float(str(v).replace(",", "."))
            if not minimo <= v <= maximo:
                raise ValueError(f"{chave} fora do intervalo ({minimo} a {maximo})")
            v = v if chave in ("potencia_w", "fluxo_lm", "consumo_kwh_mes") else int(v)
        novos[chave] = None if v == "" else v
    if novos:
        con.execute(f"UPDATE produto SET {', '.join(k + ' = ?' for k in novos)} WHERE id = ?", (*novos.values(), produto))


def salvar_produto(con, nome, tipo="", obs="", produto=None):
    """cadastra no catálogo, ou altera o produto informado"""
    nome, tipo, obs = texto(nome, "nome do produto"), texto(tipo, "tipo", False, 60), texto(obs, "observação", False, 1000)
    if con.execute("SELECT 1 FROM produto WHERE nome = ? COLLATE NOCASE AND id IS NOT ?", (nome, produto)).fetchone():
        raise ValueError("já há um produto com esse nome no catálogo")
    if produto is None:
        return con.execute("INSERT INTO produto (nome, categoria, tipo, obs, criado_em) VALUES (?,'',?,?,?)",
                           (nome, tipo, obs, agora())).lastrowid
    if not con.execute("UPDATE produto SET nome = ?, tipo = ?, obs = ? WHERE id = ?", (nome, tipo, obs, produto)).rowcount:
        raise ValueError(f"não há produto {produto}")
    return produto


def link_de_produto(url):
    """o link leva à página de um produto? recusa raiz da loja, busca e categoria (não substitui abrir a página)"""
    u = urlsplit(str(url or "").strip())
    if u.scheme not in ("http", "https") or not u.netloc or u.netloc.startswith("lista."):
        return False
    partes = [p.lower() for p in u.path.split("/") if p]
    if not partes or partes[0] in ("busca", "search", "s", "pesquisa", "categoria", "categorias", "c", "colecao", "lista"):
        return False
    return not {"q", "query", "term", "k", "busca"} & set(parse_qs(u.query))


def ofertar(con, produto, loja, valor, url="", data=None, autor="ia", sem_estoque=None, conferido=False):
    """acrescenta um preço ao histórico do produto naquela loja"""
    if not con.execute("SELECT 1 FROM produto WHERE id = ?", (produto,)).fetchone():
        raise ValueError(f"não há produto {produto}")
    loja, url = texto(loja, "loja", limite=80), texto(url, "link", False, 2000)
    data = data or date.today().isoformat()
    valor = numero(valor, "preço")
    if url and not url.startswith(("http://", "https://")):
        raise ValueError("o link deve começar com http:// ou https://")
    if autor == "ia" and not url:
        raise ValueError("preço pesquisado precisa do link da página")
    date.fromisoformat(data)
    con.execute("INSERT OR IGNORE INTO loja (nome) VALUES (?)", (loja,))
    loja_id = con.execute("SELECT id FROM loja WHERE nome = ?", (loja,)).fetchone()[0]
    con.execute("INSERT OR IGNORE INTO oferta (produto_id, loja_id, url) VALUES (?,?,?)", (produto, loja_id, url))
    oferta = con.execute("SELECT id FROM oferta WHERE produto_id = ? AND loja_id = ? AND url = ?",
                         (produto, loja_id, url)).fetchone()[0]
    if sem_estoque is not None:
        con.execute("UPDATE oferta SET sem_estoque = ? WHERE id = ?", (int(bool(sem_estoque)), oferta))
    if conferido:
        con.execute("UPDATE oferta SET conferido_em = ? WHERE id = ?", (data, oferta))
    ultimo = con.execute("SELECT valor, data FROM preco WHERE oferta_id = ? ORDER BY data DESC, id DESC LIMIT 1",
                         (oferta,)).fetchone()
    if not ultimo or (ultimo["valor"], ultimo["data"]) != (valor, data):
        con.execute("INSERT INTO preco (oferta_id, valor, data, autor, criado_em) VALUES (?,?,?,?,?)",
                    (oferta, valor, data, autor, agora()))


def registrar_preco(con, item, loja, valor, url="", produto="", data=None, autor="ia", sem_estoque=None, conferido=False):
    """preço de um produto para um item: acha ou cadastra o produto, guarda o preço e liga os dois"""
    it = achar_item(con, item)
    nome = str(produto or "").strip()
    # sem nome, o produto leva o do item e só vale na mesma categoria; com nome, é o do catálogo
    r = con.execute("SELECT id FROM produto WHERE nome = ? COLLATE NOCASE AND (? OR categoria = ?) "
                    "ORDER BY categoria = ? DESC, id", (nome or it["nome"], bool(nome), it["categoria"], it["categoria"])).fetchone()
    pid = r[0] if r else con.execute("INSERT INTO produto (nome, categoria, criado_em) VALUES (?,?,?)",
                                     (nome or it["nome"], it["categoria"], agora())).lastrowid
    ofertar(con, pid, loja, valor, url, data, autor, sem_estoque, conferido)
    ligar(con, item, pid)
    return pid


def ligar(con, item, produto):
    achar_item(con, item)
    if not con.execute("SELECT 1 FROM produto WHERE id = ?", (produto,)).fetchone():
        raise ValueError(f"não há produto {produto}")
    con.execute("INSERT OR IGNORE INTO item_produto (item_id, produto_id) VALUES (?,?)", (item, produto))


def escolher(con, item, produto):
    """produto=None volta a comparar todas as opções"""
    achar_item(con, item)
    con.execute("UPDATE item_produto SET escolhido = 0 WHERE item_id = ?", (item,))
    if produto is not None:
        if not con.execute("UPDATE item_produto SET escolhido = 1 WHERE item_id = ? AND produto_id = ?",
                           (item, produto)).rowcount:
            raise ValueError("este produto não é uma opção deste item")


def estimar(con, item, minimo, maximo, fonte=""):
    achar_item(con, item)
    lo, hi = numero(minimo, "mínimo"), numero(maximo, "máximo")
    if lo > hi:
        raise ValueError("o mínimo é maior que o máximo")
    con.execute("UPDATE item SET estimativa_min = ?, estimativa_max = ?, estimativa_fonte = ? WHERE id = ?",
                (lo, hi, fonte, item))


# ------------------------------------------------------------------ serviços: grupos e cotações de prestadores
def achar_grupo(con, grupo, versao):
    r = con.execute("SELECT * FROM servico_grupo WHERE id = ? AND versao = ?", (grupo, versao)).fetchone()
    if not r:
        raise ValueError("não há esse grupo de serviços")
    return r


def salvar_grupo(con, versao, titulo, categoria, itens, planejado=None, obs="", grupo=None):
    """cria ou altera um grupo; itens são os ids dos serviços que ficam nele"""
    titulo, obs = texto(titulo, "título do grupo"), texto(obs, "observação", False, 1000)
    planejado = None if planejado is None else numero(planejado, "valor planejado")
    if grupo is not None:
        categoria = achar_grupo(con, grupo, versao)["categoria"]
    if not eh_servico(con, categoria):
        raise ValueError("só categorias de serviços têm grupos")
    if not itens:
        raise ValueError("marque pelo menos um serviço")
    for i in itens:
        it = achar_item(con, i)
        if it["versao"] != versao or it["categoria"] != categoria:
            raise ValueError("há um serviço que não é desta categoria")
    if con.execute("SELECT 1 FROM servico_grupo WHERE versao = ? AND categoria = ? AND titulo = ? AND id IS NOT ?",
                   (versao, categoria, titulo, grupo)).fetchone():
        raise ValueError("já existe um grupo com esse título")
    if grupo is None:
        grupo = con.execute("INSERT INTO servico_grupo (versao, categoria, titulo, planejado, obs) VALUES (?,?,?,?,?)",
                            (versao, categoria, titulo, planejado, obs)).lastrowid
    else:
        con.execute("UPDATE servico_grupo SET titulo = ?, planejado = ?, obs = ? WHERE id = ?", (titulo, planejado, obs, grupo))
    con.execute("UPDATE item SET servico_grupo_id = NULL WHERE servico_grupo_id = ?", (grupo,))
    con.executemany("UPDATE item SET servico_grupo_id = ? WHERE id = ?", [(grupo, i) for i in itens])
    return grupo


def salvar_cotacao(con, versao, grupo, prestador, valor, contato="", data=None, obs="", aceita=False, cotacao=None):
    achar_grupo(con, grupo, versao)
    data = data or date.today().isoformat()
    date.fromisoformat(data)
    campos = (texto(prestador, "prestador"), texto(contato, "contato", False, 200), numero(valor, "valor da cotação"),
              data, texto(obs, "observação", False, 1000), int(bool(aceita)))
    if aceita:
        con.execute("UPDATE cotacao_servico SET aceita = 0 WHERE grupo_id = ?", (grupo,))
    if cotacao is None:
        con.execute("INSERT INTO cotacao_servico (prestador, contato, valor, data, obs, aceita, grupo_id) VALUES (?,?,?,?,?,?,?)",
                    (*campos, grupo))
    elif not con.execute("UPDATE cotacao_servico SET prestador = ?, contato = ?, valor = ?, data = ?, obs = ?, aceita = ? "
                         "WHERE id = ? AND grupo_id = ?", (*campos, cotacao, grupo)).rowcount:
        raise ValueError("não há essa cotação")


def grupos(con, versao):
    """grupos da versão, com cotações e o valor que vale: cotação aceita, senão a faixa das cotações,
    senão o valor planejado, senão a soma das estimativas dos serviços"""
    saida = []
    for r in con.execute("SELECT * FROM servico_grupo WHERE versao = ? ORDER BY id", (versao,)).fetchall():
        g = dict(r)
        g["cotacoes"] = [dict(c) for c in con.execute("SELECT * FROM cotacao_servico WHERE grupo_id = ? ORDER BY valor", (r["id"],))]
        ativos = con.execute("SELECT * FROM item WHERE servico_grupo_id = ? AND removido = 0 AND fora_da_planta = 0 "
                             "ORDER BY id", (r["id"],)).fetchall()
        g["servicos"] = [{"nome": i["nome"], "quantidade": i["quantidade"], "unidade": i["unidade"]} for i in ativos]
        com = [i for i in ativos if i["estimativa_min"] is not None]
        g["previsto_min"] = sum(i["estimativa_min"] * i["quantidade"] for i in com) if com else None
        g["previsto_max"] = sum(i["estimativa_max"] * i["quantidade"] for i in com) if com else None
        g["sem_estimativa"] = len(ativos) - len(com)
        aceitas = [c["valor"] for c in g["cotacoes"] if c["aceita"]]
        valores = aceitas or [c["valor"] for c in g["cotacoes"]]
        if valores:
            g["min"], g["max"], g["base"] = min(valores), max(valores), "cotação aceita" if aceitas else "cotações"
        elif g["planejado"] is not None:
            g["min"], g["max"], g["base"] = g["planejado"], g["planejado"], "planejado"
        elif g["referencia_min"] is not None:
            g["min"], g["max"], g["base"] = g["referencia_min"], g["referencia_max"], "modelo importado"
        elif com:
            g["min"], g["max"], g["base"] = g["previsto_min"], g["previsto_max"], "estimativa"
        else:
            g["min"], g["max"], g["base"] = None, None, "sem preço"
        saida.append(g)
    return saida


def ofertas(con, produto):
    saida = []
    for o in con.execute("SELECT o.id, o.url, o.sem_estoque, o.conferido_em, l.nome AS loja FROM oferta o JOIN loja l ON l.id = o.loja_id "
                         "WHERE o.produto_id = ? ORDER BY l.nome", (produto,)):
        historico = [dict(h) for h in con.execute(
            "SELECT valor, data, autor FROM preco WHERE oferta_id = ? ORDER BY data DESC, id DESC", (o["id"],))]
        if historico:
            saida.append({"id": o["id"], "loja": o["loja"], "url": o["url"], "preco": historico[0]["valor"],
                          "sem_estoque": bool(o["sem_estoque"]), "conferido_em": o["conferido_em"],
                          "data": historico[0]["data"], "historico": historico})
    return saida


def itens(con, versao):
    """todos os itens da versão, com as opções de produto, as ofertas e o histórico"""
    saida = []
    onde = {}
    for r in con.execute("SELECT ip.item_id, p.codigo FROM item_peca ip JOIN peca p ON p.id = ip.peca_id "
                         "WHERE p.versao = ? AND p.ativa = 1 ORDER BY p.codigo", (versao,)):
        onde.setdefault(r[0], []).append(r[1])
    for r in con.execute("SELECT * FROM item WHERE versao = ? ORDER BY categoria, grupo, id", (versao,)):
        it = dict(r)
        it["pecas"] = onde.get(it["id"], [])
        it["produtos"] = [{**dict(p), "ofertas": ofertas(con, p["id"])} for p in con.execute(
            "SELECT p.id, p.nome, p.tipo, p.obs, ip.escolhido FROM item_produto ip JOIN produto p ON p.id = ip.produto_id "
            "WHERE ip.item_id = ? ORDER BY p.id", (r["id"],))]
        saida.append(it)
    return saida


# onde entra no orçamento o que é comprado para cada plano da aba Ambientes
DOS_AMBIENTES = {"iluminacao": ("iluminacao", "Iluminação"), "eletrica": ("materiais", "Elétrica"),
                 "climatizacao": ("eletrodomesticos", "Climatização")}


def itens_dos_ambientes(con, versao):
    """as compras que vêm dos pontos com produto vinculado: uma linha por plano, tipo e produto (o escolhido).
    Não são gravadas como item: mudam junto com o ponto."""
    import instalacoes
    juntos = {}
    for p in con.execute("SELECT p.plano, p.tipo, p.comodo, p.quantidade, pp.produto_id FROM ponto_instalacao p "
                         "JOIN ponto_produto pp ON pp.ponto_id = p.id AND pp.escolhido = 1 "
                         "WHERE p.versao = ? AND p.removido = 0 ORDER BY p.plano, p.id", (versao,)):
        grupo = juntos.setdefault((p["plano"], p["tipo"], p["produto_id"]), {"quantidade": 0, "comodos": []})
        grupo["quantidade"] += p["quantidade"] or 1
        if p["comodo"] and p["comodo"] not in grupo["comodos"]:
            grupo["comodos"].append(p["comodo"])
    saida, usados = [], set()
    for (plano, tipo, produto), g in juntos.items():
        categoria, rotulo = DOS_AMBIENTES[plano]
        # o nome vai para o site publicado: tipo e cômodos, nunca o produto
        base = f"{rotulo}: {instalacoes.TIPOS[plano].get(tipo, (tipo,))[0]} ({', '.join(g['comodos']) or 'sem cômodo'})"
        nome, n = base, 1
        while (categoria, nome) in usados:
            n += 1
            nome = f"{base} {n}"
        usados.add((categoria, nome))
        saida.append({"categoria": categoria, "nome": nome, "quantidade": g["quantidade"], "unidade": "un", "plano": plano,
                      "produto_id": produto, "produto": con.execute("SELECT nome FROM produto WHERE id = ?", (produto,)).fetchone()[0],
                      "ofertas": ofertas(con, produto)})
    return saida


def lista(con, versao, nome="Projeto"):
    """o orçamento no formato que orcamento.py soma: entram os preços atuais do produto escolhido ou, sem
    escolha, de todas as opções. Itens removidos ou que saíram da planta ficam de fora."""
    r = con.execute("SELECT valor FROM projeto WHERE chave IN ('titulo','nome') ORDER BY chave DESC").fetchone()    # titulo: o que a pessoa deu
    saida = []
    for it in itens(con, versao):
        if it["removido"] or it["fora_da_planta"] or it["servico_grupo_id"]:
            continue                                        # os agrupados entram na linha do grupo
        valem = [p for p in it["produtos"] if p["escolhido"]] or it["produtos"]
        novo = {k: it[k] for k in ("categoria", "grupo", "nome", "unidade", "origem", "busca", "confirmar", "obs")}
        q = it["quantidade"]
        novo["quantidade"] = int(q) if q == int(q) else q
        novo["manual"] = bool(it["manual"])
        novo["pecas"] = it["pecas"]
        novo["cotacoes"] = [{"loja": o["loja"], "preco": o["preco"], "url": o["url"], "data": o["data"],
                             "produto": p["nome"]} for p in valem for o in p["ofertas"]]
        com_estoque = [{"loja": o["loja"], "preco": o["preco"], "url": o["url"], "data": o["data"], "produto": p["nome"]}
                       for p in valem for o in p["ofertas"] if not o["sem_estoque"]]
        novo["cotacoes"] = com_estoque or novo["cotacoes"]      # sem nenhuma disponível, vale o último preço
        if it["estimativa_min"] is not None:
            novo["estimativa"] = {"min": it["estimativa_min"], "max": it["estimativa_max"],
                                  "fonte": it["estimativa_fonte"]}
        saida.append(novo)
    for a in itens_dos_ambientes(con, versao):
        validas = [o for o in a["ofertas"] if not o["sem_estoque"]] or a["ofertas"]
        saida.append({"categoria": a["categoria"], "grupo": "", "nome": a["nome"], "quantidade": a["quantidade"], "unidade": "un",
                      "manual": True, "pecas": [], "cotacoes": [{"loja": o["loja"], "preco": o["preco"], "url": o["url"],
                                                                 "data": o["data"], "produto": a["produto"]} for o in validas]})
    # do grupo saem só título, serviços e valor: nunca prestador, contato ou planejamento
    for g in grupos(con, versao):
        if not g["servicos"] and g["min"] is None:
            continue
        linha = {"categoria": g["categoria"], "nome": g["titulo"], "quantidade": 1, "unidade": "serviço",
                 "servicos": g["servicos"], "grupo_id": g["id"], "cotacoes": []}
        # as peças dos serviços do grupo: o cartão do site público mostra o grupo nelas
        pecas_do_grupo = sorted({c for it in itens(con, versao) if it["servico_grupo_id"] == g["id"]
                                 and not it["removido"] and not it["fora_da_planta"] for c in it["pecas"]})
        if pecas_do_grupo:
            linha["pecas"] = pecas_do_grupo
        if g["min"] is not None:
            linha["estimativa"] = {"min": g["min"], "max": g["max"]}
        saida.append(linha)
    return {"projeto": r[0] if r else nome, "categorias": categorias(con), "itens": saida}


def carregada(con, versao):
    """a lista da planta já foi gravada nesta versão? Antes disso só o catálogo de produtos aceita lançamentos"""
    return con.execute("SELECT 1 FROM item WHERE versao = ? AND manual = 0", (versao,)).fetchone() is not None


def gravar_lista(con, versao, nova, da_planta=True):
    """acrescenta ou atualiza os itens sem perder preços, escolhas, remoções nem quantidades editadas.
    da_planta: a lista veio do levantamento; o que não está mais nela é marcado, ou apagado se não tinha nada seu."""
    if nova.get("projeto"):
        con.execute("INSERT OR REPLACE INTO projeto VALUES ('nome', ?)", (nova["projeto"],))
    vistos = set()
    for i in nova["itens"]:
        cat, nome = i["categoria"], i["nome"]
        if cat not in categorias(con):
            raise ValueError(f"categoria desconhecida: {cat}")
        con.execute("INSERT OR IGNORE INTO item (versao, categoria, nome, manual) VALUES (?,?,?,?)",
                    (versao, cat, nome, int(bool(i.get("manual")) or not da_planta)))
        it = con.execute("SELECT * FROM item WHERE versao = ? AND categoria = ? AND nome = ?",
                         (versao, cat, nome)).fetchone()
        vistos.add(it["id"])
        campos = {k: str(i[k]) for k in ("grupo", "unidade", "origem", "busca", "confirmar", "obs") if i.get(k)}
        if not it["quantidade_editada"]:
            campos["quantidade"] = numero(i.get("quantidade", 1), f"quantidade de {nome}")
        campos["fora_da_planta"] = 0
        con.execute(f"UPDATE item SET {', '.join(k + ' = ?' for k in campos)} WHERE id = ?", (*campos.values(), it["id"]))
        for c in i.get("cotacoes") or []:
            registrar_preco(con, it["id"], c.get("loja"), c.get("preco"), c.get("url"), c.get("produto"), c.get("data"),
                            "ia" if c.get("url") else "pessoa")
        est = i.get("estimativa")
        if est and it["estimativa_min"] is None:
            con.execute("UPDATE item SET estimativa_min = ?, estimativa_max = ?, estimativa_fonte = ? WHERE id = ?",
                        (est.get("min"), est.get("max"), est.get("fonte", ""), it["id"]))
    if da_planta:
        for it in con.execute("SELECT * FROM item WHERE versao = ? AND manual = 0", (versao,)).fetchall():
            if it["id"] in vistos:
                continue
            seu = it["servico_grupo_id"] or it["obs"] or it["quantidade_editada"] or it["removido"] or it["estimativa_min"] is not None or \
                con.execute("SELECT 1 FROM item_produto WHERE item_id = ?", (it["id"],)).fetchone()
            if seu:
                con.execute("UPDATE item SET fora_da_planta = 1 WHERE id = ?", (it["id"],))
            else:
                con.execute("DELETE FROM item WHERE id = ?", (it["id"],))


def copiar_versao(con, de, para):
    """itens, opções e grupos passam para a nova versão; produtos e histórico de preços são compartilhados"""
    con.execute("INSERT OR IGNORE INTO texto SELECT ?, chave, texto, autor, atualizado_em FROM texto WHERE versao = ?", (para, de))
    for p in con.execute("SELECT * FROM ponto_instalacao WHERE versao = ? ORDER BY id", (de,)).fetchall():
        dados = {k: p[k] for k in p.keys() if k != "id"}
        dados["versao"] = para
        con.execute(f"INSERT INTO ponto_instalacao ({', '.join(dados)}) VALUES ({', '.join('?' * len(dados))})",
                    tuple(dados.values()))
    # os pontos copiados mantêm os produtos vinculados (a cópia sai na mesma ordem)
    antigos = [r[0] for r in con.execute("SELECT id FROM ponto_instalacao WHERE versao = ? ORDER BY id", (de,))]
    copias = [r[0] for r in con.execute("SELECT id FROM ponto_instalacao WHERE versao = ? ORDER BY id", (para,))]
    for antigo, copia in zip(antigos, copias[-len(antigos):] if antigos else []):
        con.execute("INSERT INTO ponto_produto SELECT ?, produto_id, escolhido FROM ponto_produto WHERE ponto_id = ?", (copia, antigo))
    # circulação, tarifa e ajustes de consumo acompanham a versão (os ajustes por ponto passam ao ponto copiado)
    novo_ponto = {f"ponto:{a}": f"ponto:{c}" for a, c in zip(antigos, copias[-len(antigos):] if antigos else [])}
    for tabela in ("consumo", "energia_config", "fluxo_ar"):
        for r in con.execute(f"SELECT * FROM {tabela} WHERE versao = ?", (de,)).fetchall():
            dados = {k: r[k] for k in r.keys() if k != "id"}
            dados["versao"] = para
            if tabela == "consumo":
                dados["chave"] = novo_ponto.get(dados["chave"], dados["chave"])
            con.execute(f"INSERT OR IGNORE INTO {tabela} ({', '.join(dados)}) VALUES ({', '.join('?' * len(dados))})",
                        tuple(dados.values()))
    con.execute("INSERT INTO conforto SELECT ?, comodo, temp_min, temp_max, funcionamento, origem, atualizado_em "
                "FROM conforto WHERE versao = ?", (para, de))
    novos = {}
    for g in con.execute("SELECT * FROM servico_grupo WHERE versao = ?", (de,)).fetchall():
        novos[g["id"]] = con.execute("INSERT INTO servico_grupo (versao, categoria, titulo, planejado, obs, referencia_min, referencia_max) "
                                     "VALUES (?,?,?,?,?,?,?)", (para, g["categoria"], g["titulo"], g["planejado"], g["obs"],
                                                                g["referencia_min"], g["referencia_max"])).lastrowid
        con.execute("INSERT INTO cotacao_servico (grupo_id, prestador, contato, valor, data, obs, aceita) "
                    "SELECT ?, prestador, contato, valor, data, obs, aceita FROM cotacao_servico WHERE grupo_id = ?",
                    (novos[g["id"]], g["id"]))
    pecas = {}
    for p in con.execute("SELECT * FROM peca WHERE versao = ?", (de,)).fetchall():
        dados = {k: p[k] for k in p.keys() if k != "id"}
        dados["versao"] = para
        pecas[p["id"]] = con.execute(f"INSERT INTO peca ({', '.join(dados)}) VALUES ({', '.join('?' * len(dados))})",
                                     tuple(dados.values())).lastrowid
    for it in con.execute("SELECT * FROM item WHERE versao = ?", (de,)).fetchall():
        dados = {k: it[k] for k in it.keys() if k != "id"}
        dados["versao"] = para
        dados["servico_grupo_id"] = novos.get(dados["servico_grupo_id"])
        novo = con.execute(f"INSERT INTO item ({', '.join(dados)}) VALUES ({', '.join('?' * len(dados))})",
                           tuple(dados.values())).lastrowid
        con.execute("INSERT INTO item_produto SELECT ?, produto_id, escolhido FROM item_produto WHERE item_id = ?",
                    (novo, it["id"]))
        for r in con.execute("SELECT peca_id FROM item_peca WHERE item_id = ?", (it["id"],)).fetchall():
            con.execute("INSERT INTO item_peca VALUES (?, ?)", (novo, pecas[r[0]]))


# ------------------------------------------------------------------ arquivos das versões anteriores
def importar(con, versao, arquivo):
    dados = json.loads(Path(arquivo).read_text(encoding="utf-8-sig"))
    gravar_lista(con, versao, dados, da_planta=False)
    # no formato antigo só era manual o que estava marcado
    for i in dados["itens"]:
        con.execute("UPDATE item SET manual = ? WHERE versao = ? AND categoria = ? AND nome = ?",
                    (int(bool(i.get("manual"))), versao, i["categoria"], i["nome"]))
    con.execute("INSERT OR REPLACE INTO projeto VALUES (?, ?)", (f"importado:{versao}", str(arquivo)))


def importar_antigo(projeto, versao):
    """na primeira vez, traz o orcamento.json da versão (o arquivo fica onde está, como cópia)"""
    candidatos = [projeto / versao / "orcamento.json"]
    if versao == "v1":
        candidatos += [projeto / "orcamento" / "orcamento.json", projeto / "orcamento.json",
                       projeto / "saida" / "orcamento.json"]
    arq = next((p for p in candidatos if p.is_file()), None)
    if not arq:
        return
    try:
        with abrir(projeto) as con:
            if con.execute("SELECT 1 FROM item WHERE versao = ?", (versao,)).fetchone() or \
                    con.execute("SELECT 1 FROM projeto WHERE chave = ?", (f"importado:{versao}",)).fetchone():
                return
            importar(con, versao, arq)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        # um arquivo com defeito não pode derrubar a página nem o build: avisa e segue sem ele
        print(f"aviso: não importei {arq} ({e}); corrija e rode migrar.py", file=sys.stderr)
        return
    print(f"importado para o banco: {arq}", file=sys.stderr)


def orcamento_do_banco(caminho, nome="Projeto"):
    """a lista da versão em caminho, ou None se não há orçamento no banco (nem um arquivo antigo para importar)"""
    projeto, versao = localizar(caminho)
    importar_antigo(projeto, versao)
    if not (projeto / NOME).is_file():
        return None
    with abrir(projeto) as con:
        achada = lista(con, versao, nome)
    return achada if achada["itens"] else None


def titulo(caminho):
    """o nome que a pessoa deu ao projeto na página, ou None"""
    projeto, _ = localizar(caminho)
    if not (projeto / NOME).is_file():
        return None
    with abrir(projeto) as con:
        r = con.execute("SELECT valor FROM projeto WHERE chave = 'titulo'").fetchone()
    return r[0] if r else None


def main(args):
    if len(args) < 2:
        raise SystemExit(__doc__)
    cmd, (projeto, versao), resto = args[0], localizar(args[1]), args[2:]
    if not projeto.is_dir():
        raise SystemExit(f"não há projeto em {projeto}")
    importar_antigo(projeto, versao)
    grava = cmd in ("preco", "estimar", "escolher", "remover", "importar")
    if grava:
        import historico
        historico.tentar(projeto, f"antes: banco.py {cmd}")
    try:
        with abrir(projeto) as con:
            if cmd == "listar":
                for it in itens(con, versao):
                    if "--sem-preco" in resto and (it["produtos"] or it["estimativa_min"] is not None):
                        continue
                    marca = " [removido]" if it["removido"] else " [fora da planta]" if it["fora_da_planta"] else ""
                    est = "" if it["estimativa_min"] is None else f" estimativa {it['estimativa_min']:g}-{it['estimativa_max']:g}"
                    print(f"{it['id']:>4} {it['categoria']:<16} {it['quantidade']:g} {it['unidade']:<5} {it['nome']}{marca}{est}"
                          + (f"  | busca: {it['busca']}" if "--sem-preco" in resto else ""))
                    for p in it["produtos"]:
                        precos = ", ".join(f"{o['loja']} {o['preco']:.2f} ({o['data']})" for o in p["ofertas"])
                        print(f"        {'*' if p['escolhido'] else '-'} produto {p['id']}: {p['nome']}: {precos}")
                for g in [] if "--sem-preco" in resto else grupos(con, versao):
                    valor = "sem preço" if g["min"] is None else f"{g['min']:.2f}-{g['max']:.2f}"
                    print(f"grupo de serviços {g['id']}: {g['titulo']} ({len(g['servicos'])} serviços) {valor} [{g['base']}]")
            elif cmd == "preco" and len(resto) == 1:
                texto = sys.stdin.read() if resto[0] == "-" else Path(resto[0]).read_text(encoding="utf-8-sig")
                dados = json.loads(texto)
                for d in dados:
                    if not link_de_produto(d.get("url")):
                        raise ValueError(f"item {d.get('item')}: o link precisa ser a página do produto (references/regras-orcamento.md)")
                    if d.get("conferido") is not True:
                        raise ValueError(f"item {d.get('item')}: abra o link, confira preço e estoque e envie \"conferido\": true")
                    registrar_preco(con, d.get("item"), d.get("loja"), d.get("preco"), d.get("url"), d.get("produto"),
                                    d.get("data"), sem_estoque=bool(d.get("sem_estoque")), conferido=True)
                print(f"{len(dados)} preço(s) gravado(s)")
            elif cmd == "conferir-links" and not resto:
                usados = {}
                for it in itens(con, versao):
                    for p in [] if it["removido"] else it["produtos"]:
                        usados.setdefault(p["id"], (p["nome"], []))[1].append(it["nome"])
                achados = 0
                for pid, (nome, onde) in usados.items():
                    for o in ofertas(con, pid):
                        motivos = [m for m, sim in (("sem link", not o["url"]),
                                                    ("link não é de produto", o["url"] and not link_de_produto(o["url"])),
                                                    ("nunca conferido", not o["conferido_em"]),
                                                    ("sem estoque", o["sem_estoque"])) if sim]
                        if motivos:
                            achados += 1
                            print(f"{', '.join(motivos)} | {o['loja']} | {nome} | item: {onde[0]} | {o['url']}")
                print(f"{achados} oferta(s) a revisar")
            elif cmd == "estimar" and len(resto) in (3, 4):
                estimar(con, int(resto[0]), float(resto[1]), float(resto[2]), *resto[3:])
            elif cmd == "escolher" and len(resto) == 2:
                escolher(con, int(resto[0]), None if resto[1] == "nenhum" else int(resto[1]))
            elif cmd == "remover" and len(resto) == 1:
                achar_item(con, int(resto[0]))
                con.execute("UPDATE item SET removido = 1 WHERE id = ?", (int(resto[0]),))
            elif cmd == "importar" and len(resto) == 1:
                importar(con, versao, resto[0])
                print("importado para a versão", versao)
            else:
                raise SystemExit(__doc__)
    except (ValueError, KeyError, TypeError, OSError) as e:
        raise SystemExit(f"nada foi gravado: {e}")
    if grava:
        historico.tentar(projeto, f"banco.py {cmd}")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
