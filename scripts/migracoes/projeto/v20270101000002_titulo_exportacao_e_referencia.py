"""1.25.0: título da pergunta, o que vai no modelo exportado e o valor de referência de um grupo importado."""
PESSOAIS = ("quem_mora", "animais", "moveis_tem", "teto", "prioridade")
COLUNAS = (("pergunta", "titulo", "TEXT NOT NULL DEFAULT ''"), ("pergunta", "exportar", "INTEGER NOT NULL DEFAULT 1"),
           ("servico_grupo", "referencia_min", "REAL"), ("servico_grupo", "referencia_max", "REAL"))


def upgrade(con):
    con.execute("BEGIN IMMEDIATE")
    for tabela, coluna, tipo in COLUNAS:
        if coluna not in {r[1] for r in con.execute(f"PRAGMA table_info({tabela})")}:
            con.execute(f"ALTER TABLE {tabela} ADD COLUMN {coluna} {tipo}")
    con.execute(f"UPDATE pergunta SET exportar = 0 WHERE propria = 1 OR chave IN ({','.join('?' * len(PESSOAIS))})",
                PESSOAIS)                                       # o que a pessoa já tinha escrito não sai sem ela marcar
    con.commit()


def downgrade(con):
    con.execute("BEGIN IMMEDIATE")
    for tabela, coluna, _ in COLUNAS:
        con.execute(f"ALTER TABLE {tabela} DROP COLUMN {coluna}")
    con.commit()
