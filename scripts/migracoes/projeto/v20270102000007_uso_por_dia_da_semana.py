"""1.37.0: tempo de uso de cada aparelho separado entre segunda a sexta e fim de semana."""

COLUNAS = ("horas_util", "dias_util", "horas_fds", "dias_fds")


def upgrade(con):
    con.execute("BEGIN IMMEDIATE")
    existentes = {r[1] for r in con.execute("PRAGMA table_info(consumo)")}
    for nome in COLUNAS:
        if nome not in existentes:
            con.execute(f"ALTER TABLE consumo ADD COLUMN {nome} REAL")
    con.commit()


def downgrade(con):
    con.execute("BEGIN IMMEDIATE")
    for nome in COLUNAS:
        con.execute(f"ALTER TABLE consumo DROP COLUMN {nome}")
    con.commit()
