"""1.38.0: marcações manuais das etapas do trabalho (o que não é marcado é detectado pelo estado do projeto)."""


def upgrade(con):
    con.execute("BEGIN IMMEDIATE")
    con.execute("""CREATE TABLE IF NOT EXISTS etapa (versao TEXT NOT NULL, chave TEXT NOT NULL,
        estado TEXT NOT NULL CHECK (estado IN ('feita','pendente')), nota TEXT NOT NULL DEFAULT '',
        autor TEXT NOT NULL CHECK (autor IN ('ia','pessoa')), atualizado_em TEXT NOT NULL, PRIMARY KEY (versao, chave))""")
    con.commit()


def downgrade(con):
    con.execute("BEGIN IMMEDIATE")
    con.execute("DROP TABLE IF EXISTS etapa")
    con.commit()
