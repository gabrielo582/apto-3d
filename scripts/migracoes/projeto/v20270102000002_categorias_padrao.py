"""1.37.0: mais categorias padrão no orçamento. Quem já criou uma com o mesmo nome fica com a sua."""

NOVAS = (("marcenaria", "Marcenaria planejada"), ("iluminacao", "Iluminação"), ("decoracao", "Decoração"),
         ("enxoval", "Enxoval"))


def upgrade(con):
    con.execute("BEGIN IMMEDIATE")
    for chave, nome in NOVAS:
        if con.execute("SELECT 1 FROM categoria WHERE nome = ? AND chave <> ?", (nome, chave)).fetchone():
            nome += " (padrão)"
        con.execute("INSERT OR IGNORE INTO categoria (chave, nome, ordem, tipo) "
                    "VALUES (?, ?, (SELECT COALESCE(MAX(ordem), 0) + 1 FROM categoria), 'produto')", (chave, nome))
    # os itens que já existem mudam junto, com preços e vínculos (a mesma regra do levantamento)
    for chave, filtro in (("iluminacao", "nome LIKE 'Plafon%' OR nome LIKE 'Pendente%' OR nome LIKE 'Abajur%'"),
                          ("decoracao", "nome LIKE 'Tapete%' OR nome LIKE 'Vaso com planta%'"),
                          ("enxoval", "nome LIKE 'Travesseiro%' OR nome LIKE 'Jogo de cama%'"),
                          ("marcenaria", "nome LIKE '%planejado%'")):
        con.execute(f"UPDATE OR IGNORE item SET categoria = ? WHERE categoria IN ('materiais', 'moveis') "
                    f"AND servico_grupo_id IS NULL AND ({filtro})", (chave,))
    con.commit()


def downgrade(con):
    con.execute("BEGIN IMMEDIATE")
    for chave, _ in NOVAS:
        con.execute("DELETE FROM categoria WHERE chave = ? AND chave NOT IN (SELECT categoria FROM item)", (chave,))
    con.commit()
