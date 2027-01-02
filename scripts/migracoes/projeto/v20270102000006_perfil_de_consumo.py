"""1.37.0: nível (econômico, intermediário, básico) escolhido por aparelho na conta de energia."""


def upgrade(con):
    con.execute("BEGIN IMMEDIATE")
    if "nivel" not in {r[1] for r in con.execute("PRAGMA table_info(consumo)")}:
        con.execute("ALTER TABLE consumo ADD COLUMN nivel INTEGER")
    con.commit()


def downgrade(con):
    con.execute("BEGIN IMMEDIATE")
    con.execute("ALTER TABLE consumo DROP COLUMN nivel")
    con.commit()
