"""1.30.0: pontos que a pessoa marca no mapa, para coisas que ainda não estão desenhadas na planta."""


def upgrade(con):
    con.execute("BEGIN IMMEDIATE")
    colunas = {r[1] for r in con.execute("PRAGMA table_info(peca)")}
    if "manual" not in colunas:
        con.execute("ALTER TABLE peca ADD COLUMN manual INTEGER NOT NULL DEFAULT 0")
    if "obs" not in colunas:
        con.execute("ALTER TABLE peca ADD COLUMN obs TEXT NOT NULL DEFAULT ''")
    con.commit()


def downgrade(con):
    con.execute("BEGIN IMMEDIATE")
    con.execute("ALTER TABLE peca DROP COLUMN manual")
    con.execute("ALTER TABLE peca DROP COLUMN obs")
    con.commit()
