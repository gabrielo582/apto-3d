"""1.29.0: oferta sem estoque e a data em que o link foi conferido."""


def upgrade(con):
    con.execute("BEGIN IMMEDIATE")
    colunas = {r[1] for r in con.execute("PRAGMA table_info(oferta)")}
    if "sem_estoque" not in colunas:
        con.execute("ALTER TABLE oferta ADD COLUMN sem_estoque INTEGER NOT NULL DEFAULT 0")
    if "conferido_em" not in colunas:
        con.execute("ALTER TABLE oferta ADD COLUMN conferido_em TEXT")
    con.commit()


def downgrade(con):
    con.execute("BEGIN IMMEDIATE")
    con.execute("ALTER TABLE oferta DROP COLUMN sem_estoque")
    con.execute("ALTER TABLE oferta DROP COLUMN conferido_em")
    con.commit()
