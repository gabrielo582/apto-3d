"""1.27.0: código de cada móvel e aparelho da planta, e o vínculo deles com os itens do orçamento."""


def upgrade(con):
    con.execute("BEGIN IMMEDIATE")
    con.execute("""CREATE TABLE IF NOT EXISTS peca (id INTEGER PRIMARY KEY, versao TEXT NOT NULL, codigo TEXT NOT NULL,
        nome TEXT NOT NULL, tipo TEXT NOT NULL, ambiente TEXT NOT NULL DEFAULT '', x REAL NOT NULL, y REAL NOT NULL,
        w REAL NOT NULL, d REAL NOT NULL, z REAL NOT NULL DEFAULT 0, ativa INTEGER NOT NULL DEFAULT 1,
        UNIQUE (versao, codigo))""")
    con.execute("""CREATE TABLE IF NOT EXISTS item_peca (item_id INTEGER NOT NULL REFERENCES item(id) ON DELETE CASCADE,
        peca_id INTEGER NOT NULL REFERENCES peca(id) ON DELETE CASCADE, PRIMARY KEY (item_id, peca_id))""")
    if "pecas_manual" not in {r[1] for r in con.execute("PRAGMA table_info(item)")}:
        con.execute("ALTER TABLE item ADD COLUMN pecas_manual INTEGER NOT NULL DEFAULT 0")
    con.commit()


def downgrade(con):
    con.execute("BEGIN IMMEDIATE")
    con.execute("DROP TABLE item_peca")
    con.execute("DROP TABLE peca")
    con.execute("ALTER TABLE item DROP COLUMN pecas_manual")
    con.commit()
