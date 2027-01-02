"""1.37.0: dados técnicos no catálogo de produtos e vínculo de produto com ponto de iluminação, elétrica ou clima."""

COLUNAS = (("potencia_w", "REAL"), ("fluxo_lm", "REAL"), ("temperatura_k", "INTEGER"), ("tensao_v", "INTEGER"),
           ("corrente_a", "INTEGER"))


def upgrade(con):
    con.execute("BEGIN IMMEDIATE")
    existentes = {r[1] for r in con.execute("PRAGMA table_info(produto)")}
    for nome, tipo in COLUNAS:
        if nome not in existentes:
            con.execute(f"ALTER TABLE produto ADD COLUMN {nome} {tipo}")
    con.execute("CREATE TABLE IF NOT EXISTS ponto_produto (ponto_id INTEGER NOT NULL REFERENCES ponto_instalacao ON DELETE CASCADE, "
                "produto_id INTEGER NOT NULL REFERENCES produto ON DELETE CASCADE, escolhido INTEGER NOT NULL DEFAULT 0, "
                "PRIMARY KEY (ponto_id, produto_id))")
    con.commit()


def downgrade(con):
    con.execute("BEGIN IMMEDIATE")
    con.execute("DROP TABLE ponto_produto")
    for nome, _ in COLUNAS:
        con.execute(f"ALTER TABLE produto DROP COLUMN {nome}")
    con.commit()
