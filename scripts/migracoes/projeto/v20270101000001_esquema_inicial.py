"""Esquema até a versão 1.24.0. Serve para banco novo e para os criados antes das migrations."""
import sqlite3

ESQUEMA = """
CREATE TABLE IF NOT EXISTS ficha (chave TEXT PRIMARY KEY, valor TEXT NOT NULL);          -- planta, imovel, preferencias, obs
CREATE TABLE IF NOT EXISTS comodo (id INTEGER PRIMARY KEY, ordem INTEGER NOT NULL, nome TEXT, largura REAL,
  comprimento REAL, extra TEXT NOT NULL DEFAULT '{}');
CREATE TABLE IF NOT EXISTS ficha_lista (id INTEGER PRIMARY KEY, lista TEXT NOT NULL, ordem INTEGER NOT NULL,
  valor TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS categoria (chave TEXT PRIMARY KEY, nome TEXT NOT NULL UNIQUE COLLATE NOCASE,
  ordem INTEGER NOT NULL);                                                                -- item é a subcategoria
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
CREATE TABLE IF NOT EXISTS pergunta (id INTEGER PRIMARY KEY, chave TEXT NOT NULL UNIQUE, secao TEXT NOT NULL,
  texto TEXT NOT NULL, ajuda TEXT NOT NULL DEFAULT '', tipo TEXT NOT NULL CHECK (tipo IN ('uma','varias','texto')),
  opcoes TEXT NOT NULL DEFAULT '[]', ordem INTEGER NOT NULL DEFAULT 0, propria INTEGER NOT NULL DEFAULT 0,
  ativa INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS resposta (id INTEGER PRIMARY KEY, pergunta_id INTEGER NOT NULL REFERENCES pergunta,  -- histórico
  valor TEXT NOT NULL, autor TEXT NOT NULL CHECK (autor IN ('ia','pessoa')), criado_em TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS servico_grupo (id INTEGER PRIMARY KEY, versao TEXT NOT NULL, categoria TEXT NOT NULL,
  titulo TEXT NOT NULL, planejado REAL, obs TEXT NOT NULL DEFAULT '', UNIQUE (versao, categoria, titulo));
CREATE TABLE IF NOT EXISTS cotacao_servico (id INTEGER PRIMARY KEY,                       -- prestador e contato: nunca vão a público
  grupo_id INTEGER NOT NULL REFERENCES servico_grupo ON DELETE CASCADE, prestador TEXT NOT NULL,
  contato TEXT NOT NULL DEFAULT '', valor REAL NOT NULL CHECK (valor > 0), data TEXT NOT NULL,
  obs TEXT NOT NULL DEFAULT '', aceita INTEGER NOT NULL DEFAULT 0);
CREATE UNIQUE INDEX IF NOT EXISTS uma_aceita ON cotacao_servico (grupo_id) WHERE aceita = 1;
CREATE TABLE IF NOT EXISTS projeto (chave TEXT PRIMARY KEY, valor TEXT NOT NULL);        -- nome do projeto, importações
"""
CATEGORIAS = (("servicos", "Serviços (sessões)"), ("materiais", "Materiais de reforma"),   # as que o levantamento usa
              ("eletrodomesticos", "Eletrodomésticos e derivados"), ("moveis", "Móveis"))


def upgrade(con):
    con.execute("BEGIN IMMEDIATE")
    comando = ""
    for linha in ESQUEMA.splitlines(keepends=True):
        comando += linha
        if sqlite3.complete_statement(comando):
            con.execute(comando)
            comando = ""
    colunas = lambda t: {r[1] for r in con.execute(f"PRAGMA table_info({t})")}
    if "tipo" not in colunas("produto"):
        con.execute("ALTER TABLE produto ADD COLUMN tipo TEXT NOT NULL DEFAULT ''")
    if "tipo" not in colunas("categoria"):
        con.execute("ALTER TABLE categoria ADD COLUMN tipo TEXT NOT NULL DEFAULT 'produto'")
        con.execute("UPDATE categoria SET tipo = 'servico' WHERE chave = 'servicos'")
    if "servico_grupo_id" not in colunas("item"):
        con.execute("ALTER TABLE item ADD COLUMN servico_grupo_id INTEGER REFERENCES servico_grupo ON DELETE SET NULL")
    if not con.execute("SELECT 1 FROM categoria").fetchone():
        con.executemany("INSERT INTO categoria (chave, nome, ordem, tipo) VALUES (?,?,?,?)",
                        [(c, n, i, "servico" if c == "servicos" else "produto") for i, (c, n) in enumerate(CATEGORIAS)])
    con.commit()


def downgrade(con):
    raise NotImplementedError("não há como voltar da primeira versão: use a cópia .antes-de-migrar")
