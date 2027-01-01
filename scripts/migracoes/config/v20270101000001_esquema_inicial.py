"""Configurações: pasta de instalação, programas achados e outros."""
TABELAS = ("opcao (chave TEXT PRIMARY KEY, valor TEXT NOT NULL)", "programa (nome TEXT PRIMARY KEY, dados TEXT NOT NULL)",
           "outro (nome TEXT PRIMARY KEY, dados TEXT NOT NULL)")


def upgrade(con):
    con.execute("BEGIN IMMEDIATE")
    for tabela in TABELAS:
        con.execute(f"CREATE TABLE IF NOT EXISTS {tabela}")
    con.commit()


def downgrade(con):
    raise NotImplementedError("não há como voltar da primeira versão")
