"""Banco do projeto (<projeto>/dados.db, SQLite): ficha do imóvel, orçamento, produtos e histórico de preços.
Uso: python banco.py listar   <projeto> [--sem-preco]          itens da versão, com ids, produtos e preços
     python banco.py preco    <projeto> <arquivo.json | ->     grava preços: [{"item": 3, "loja": "...",
                                                               "preco": 99.9, "url": "https://...",
                                                               "produto": "...", "data": "AAAA-MM-DD"}]
     python banco.py estimar  <projeto> <item> <min> <max> [fonte]
     python banco.py escolher <projeto> <item> <produto | nenhum>
     python banco.py importar <projeto> <orcamento.json>
<projeto> pode ser a pasta do imóvel ou a de uma versão (v1, v2...), que é a que vale; sem versão, a última."""
import json, re, sqlite3, sys
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path

NOME = "dados.db"
VERSAO = re.compile(r"v\d+")
CATEGORIAS = ("servicos", "materiais", "eletrodomesticos", "moveis")
LISTAS = ("o_que_construtora_entrega", "moveis_que_ja_tem", "moveis_desejados", "eletrodomesticos_desejados")

ESQUEMA = """
CREATE TABLE IF NOT EXISTS ficha (chave TEXT PRIMARY KEY, valor TEXT NOT NULL);          -- planta, imovel, preferencias, obs
CREATE TABLE IF NOT EXISTS comodo (id INTEGER PRIMARY KEY, ordem INTEGER NOT NULL, nome TEXT, largura REAL,
  comprimento REAL, extra TEXT NOT NULL DEFAULT '{}');
CREATE TABLE IF NOT EXISTS ficha_lista (id INTEGER PRIMARY KEY, lista TEXT NOT NULL, ordem INTEGER NOT NULL,
  valor TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS loja (id INTEGER PRIMARY KEY, nome TEXT NOT NULL UNIQUE COLLATE NOCASE);
CREATE TABLE IF NOT EXISTS produto (id INTEGER PRIMARY KEY, nome TEXT NOT NULL, categoria TEXT NOT NULL,
  obs TEXT NOT NULL DEFAULT '', criado_em TEXT NOT NULL, UNIQUE (categoria, nome));
CREATE TABLE IF NOT EXISTS oferta (id INTEGER PRIMARY KEY, produto_id INTEGER NOT NULL REFERENCES produto ON DELETE CASCADE,
  loja_id INTEGER NOT NULL REFERENCES loja, url TEXT NOT NULL DEFAULT '', UNIQUE (produto_id, loja_id, url));
CREATE TABLE IF NOT EXISTS preco (id INTEGER PRIMARY KEY, oferta_id INTEGER NOT NULL REFERENCES oferta ON DELETE CASCADE,
  valor REAL NOT NULL CHECK (valor > 0), data TEXT NOT NULL, autor TEXT NOT NULL CHECK (autor IN ('ia','pessoa')),
  criado_em TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS item (id INTEGER PRIMARY KEY, versao TEXT NOT NULL, categoria TEXT NOT NULL,
  grupo TEXT NOT NULL DEFAULT '', nome TEXT NOT NULL, quantidade REAL NOT NULL DEFAULT 1 CHECK (quantidade > 0),
  unidade TEXT NOT NULL DEFAULT 'un', origem TEXT NOT NULL DEFAULT '', busca TEXT NOT NULL DEFAULT '',
  confirmar TEXT NOT NULL DEFAULT '', obs TEXT NOT NULL DEFAULT '', manual INTEGER NOT NULL DEFAULT 0,
  quantidade_editada INTEGER NOT NULL DEFAULT 0, fora_da_planta INTEGER NOT NULL DEFAULT 0,
  removido INTEGER NOT NULL DEFAULT 0, estimativa_min REAL, estimativa_max REAL,
  estimativa_fonte TEXT NOT NULL DEFAULT '', UNIQUE (versao, categoria, nome));
CREATE TABLE IF NOT EXISTS item_produto (item_id INTEGER NOT NULL REFERENCES item ON DELETE CASCADE,
  produto_id INTEGER NOT NULL REFERENCES produto ON DELETE CASCADE, escolhido INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (item_id, produto_id));
CREATE UNIQUE INDEX IF NOT EXISTS um_escolhido ON item_produto (item_id) WHERE escolhido = 1;
CREATE TABLE IF NOT EXISTS projeto (chave TEXT PRIMARY KEY, valor TEXT NOT NULL);        -- nome do projeto, importações
"""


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
    con = sqlite3.connect(Path(projeto) / NOME, timeout=20)
    con.row_factory = sqlite3.Row
    try:
        con.execute("PRAGMA foreign_keys = ON")
        con.executescript(ESQUEMA)
        with con:
            yield con
    finally:
        con.close()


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


def registrar_preco(con, item, loja, valor, url="", produto="", data=None, autor="ia"):
    """liga um produto ao item e acrescenta o preço ao histórico da oferta; devolve o id do produto"""
    it = achar_item(con, item)
    loja, url, produto = str(loja or "").strip(), str(url or "").strip(), str(produto or "").strip() or it["nome"]
    data = data or date.today().isoformat()
    valor = numero(valor, "preço")
    if not loja:
        raise ValueError("falta a loja")
    if url and not url.startswith(("http://", "https://")):
        raise ValueError("o link deve começar com http:// ou https://")
    if autor == "ia" and not url:
        raise ValueError("preço pesquisado precisa do link da página")
    date.fromisoformat(data)
    con.execute("INSERT OR IGNORE INTO loja (nome) VALUES (?)", (loja,))
    loja_id = con.execute("SELECT id FROM loja WHERE nome = ?", (loja,)).fetchone()[0]
    con.execute("INSERT OR IGNORE INTO produto (nome, categoria, criado_em) VALUES (?,?,?)",
                (produto, it["categoria"], agora()))
    pid = con.execute("SELECT id FROM produto WHERE categoria = ? AND nome = ?", (it["categoria"], produto)).fetchone()[0]
    con.execute("INSERT OR IGNORE INTO oferta (produto_id, loja_id, url) VALUES (?,?,?)", (pid, loja_id, url))
    oferta = con.execute("SELECT id FROM oferta WHERE produto_id = ? AND loja_id = ? AND url = ?",
                         (pid, loja_id, url)).fetchone()[0]
    ultimo = con.execute("SELECT valor, data FROM preco WHERE oferta_id = ? ORDER BY data DESC, id DESC LIMIT 1",
                         (oferta,)).fetchone()
    if not ultimo or (ultimo["valor"], ultimo["data"]) != (valor, data):
        con.execute("INSERT INTO preco (oferta_id, valor, data, autor, criado_em) VALUES (?,?,?,?,?)",
                    (oferta, valor, data, autor, agora()))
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


def ofertas(con, produto):
    saida = []
    for o in con.execute("SELECT o.id, o.url, l.nome AS loja FROM oferta o JOIN loja l ON l.id = o.loja_id "
                         "WHERE o.produto_id = ? ORDER BY l.nome", (produto,)):
        historico = [dict(h) for h in con.execute(
            "SELECT valor, data, autor FROM preco WHERE oferta_id = ? ORDER BY data DESC, id DESC", (o["id"],))]
        if historico:
            saida.append({"id": o["id"], "loja": o["loja"], "url": o["url"], "preco": historico[0]["valor"],
                          "data": historico[0]["data"], "historico": historico})
    return saida


def itens(con, versao):
    """todos os itens da versão, com as opções de produto, as ofertas e o histórico"""
    saida = []
    for r in con.execute("SELECT * FROM item WHERE versao = ? ORDER BY categoria, grupo, id", (versao,)):
        it = dict(r)
        it["produtos"] = [{**dict(p), "ofertas": ofertas(con, p["id"])} for p in con.execute(
            "SELECT p.id, p.nome, ip.escolhido FROM item_produto ip JOIN produto p ON p.id = ip.produto_id "
            "WHERE ip.item_id = ? ORDER BY p.id", (r["id"],))]
        saida.append(it)
    return saida


def lista(con, versao, nome="Projeto"):
    """o orçamento no formato que orcamento.py soma: entram os preços atuais do produto escolhido ou, sem
    escolha, de todas as opções. Itens removidos ou que saíram da planta ficam de fora."""
    r = con.execute("SELECT valor FROM projeto WHERE chave = 'nome'").fetchone()
    saida = []
    for it in itens(con, versao):
        if it["removido"] or it["fora_da_planta"]:
            continue
        valem = [p for p in it["produtos"] if p["escolhido"]] or it["produtos"]
        novo = {k: it[k] for k in ("categoria", "grupo", "nome", "unidade", "origem", "busca", "confirmar", "obs")}
        q = it["quantidade"]
        novo["quantidade"] = int(q) if q == int(q) else q
        novo["manual"] = bool(it["manual"])
        novo["cotacoes"] = [{"loja": o["loja"], "preco": o["preco"], "url": o["url"], "data": o["data"],
                             "produto": p["nome"]} for p in valem for o in p["ofertas"]]
        if it["estimativa_min"] is not None:
            novo["estimativa"] = {"min": it["estimativa_min"], "max": it["estimativa_max"],
                                  "fonte": it["estimativa_fonte"]}
        saida.append(novo)
    return {"projeto": r[0] if r else nome, "itens": saida}


def gravar_lista(con, versao, nova, da_planta=True):
    """acrescenta ou atualiza os itens sem perder preços, escolhas, remoções nem quantidades editadas.
    da_planta: a lista veio do levantamento; o que não está mais nela é marcado, ou apagado se não tinha nada seu."""
    if nova.get("projeto"):
        con.execute("INSERT OR REPLACE INTO projeto VALUES ('nome', ?)", (nova["projeto"],))
    vistos = set()
    for i in nova["itens"]:
        cat, nome = i["categoria"], i["nome"]
        if cat not in CATEGORIAS:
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
            seu = it["obs"] or it["quantidade_editada"] or it["removido"] or it["estimativa_min"] is not None or \
                con.execute("SELECT 1 FROM item_produto WHERE item_id = ?", (it["id"],)).fetchone()
            if seu:
                con.execute("UPDATE item SET fora_da_planta = 1 WHERE id = ?", (it["id"],))
            else:
                con.execute("DELETE FROM item WHERE id = ?", (it["id"],))


def copiar_versao(con, de, para):
    """itens e opções passam para a nova versão; produtos e histórico de preços são compartilhados"""
    for it in con.execute("SELECT * FROM item WHERE versao = ?", (de,)).fetchall():
        dados = {k: it[k] for k in it.keys() if k != "id"}
        dados["versao"] = para
        novo = con.execute(f"INSERT INTO item ({', '.join(dados)}) VALUES ({', '.join('?' * len(dados))})",
                           tuple(dados.values())).lastrowid
        con.execute("INSERT INTO item_produto SELECT ?, produto_id, escolhido FROM item_produto WHERE item_id = ?",
                    (novo, it["id"]))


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
        candidatos += [projeto / "orcamento" / "orcamento.json", projeto / "orcamento.json"]
    arq = next((p for p in candidatos if p.is_file()), None)
    if not arq:
        return
    with abrir(projeto) as con:
        if con.execute("SELECT 1 FROM item WHERE versao = ?", (versao,)).fetchone() or \
                con.execute("SELECT 1 FROM projeto WHERE chave = ?", (f"importado:{versao}",)).fetchone():
            return
        importar(con, versao, arq)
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


def main(args):
    if len(args) < 2:
        raise SystemExit(__doc__)
    cmd, (projeto, versao), resto = args[0], localizar(args[1]), args[2:]
    if not projeto.is_dir():
        raise SystemExit(f"não há projeto em {projeto}")
    importar_antigo(projeto, versao)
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
            elif cmd == "preco" and len(resto) == 1:
                texto = sys.stdin.read() if resto[0] == "-" else Path(resto[0]).read_text(encoding="utf-8-sig")
                dados = json.loads(texto)
                for d in dados:
                    registrar_preco(con, d.get("item"), d.get("loja"), d.get("preco"), d.get("url"), d.get("produto"),
                                    d.get("data"))
                print(f"{len(dados)} preço(s) gravado(s)")
            elif cmd == "estimar" and len(resto) in (3, 4):
                estimar(con, int(resto[0]), float(resto[1]), float(resto[2]), *resto[3:])
            elif cmd == "escolher" and len(resto) == 2:
                escolher(con, int(resto[0]), None if resto[1] == "nenhum" else int(resto[1]))
            elif cmd == "importar" and len(resto) == 1:
                importar(con, versao, resto[0])
                print("importado para a versão", versao)
            else:
                raise SystemExit(__doc__)
    except (ValueError, KeyError, TypeError, OSError) as e:
        raise SystemExit(f"nada foi gravado: {e}")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
