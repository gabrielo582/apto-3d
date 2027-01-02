"""1.37.0: textos do documento do projeto (aba Projeto), escritos pela IA e editáveis pela pessoa."""


def upgrade(con):
    con.execute("BEGIN IMMEDIATE")
    con.execute("CREATE TABLE IF NOT EXISTS texto (versao TEXT NOT NULL, chave TEXT NOT NULL, texto TEXT NOT NULL, "
                "autor TEXT NOT NULL DEFAULT 'ia', atualizado_em TEXT NOT NULL, PRIMARY KEY (versao, chave))")
    con.commit()


def downgrade(con):
    con.execute("BEGIN IMMEDIATE")
    con.execute("DROP TABLE texto")
    con.commit()
