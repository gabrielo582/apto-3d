"""1.37.0: pontos de iluminação, elétrica e climatização (aba Ambientes), com posição e dados técnicos,
e o conforto térmico desejado em cada cômodo."""


def upgrade(con):
    con.execute("BEGIN IMMEDIATE")
    con.execute("CREATE TABLE IF NOT EXISTS ponto_instalacao (id INTEGER PRIMARY KEY AUTOINCREMENT, versao TEXT NOT NULL, "
                "plano TEXT NOT NULL, tipo TEXT NOT NULL, comodo TEXT NOT NULL DEFAULT '', x REAL, y REAL, altura REAL, "
                "comprimento REAL, orientacao TEXT NOT NULL DEFAULT 'h', quantidade INTEGER NOT NULL DEFAULT 1, "
                "descricao TEXT NOT NULL DEFAULT '', potencia_w REAL, fluxo_lm REAL, temperatura_k INTEGER, corrente_a INTEGER, tensao_v INTEGER, "
                "situacao TEXT NOT NULL DEFAULT 'novo', comando TEXT NOT NULL DEFAULT '', "
                "origem TEXT NOT NULL DEFAULT 'pessoa', removido INTEGER NOT NULL DEFAULT 0, atualizado_em TEXT NOT NULL)")
    con.execute("CREATE TABLE IF NOT EXISTS conforto (versao TEXT NOT NULL, comodo TEXT NOT NULL, temp_min REAL, temp_max REAL, "
                "funcionamento TEXT NOT NULL DEFAULT '', origem TEXT NOT NULL DEFAULT 'pessoa', atualizado_em TEXT NOT NULL, "
                "PRIMARY KEY (versao, comodo))")
    con.commit()


def downgrade(con):
    con.execute("BEGIN IMMEDIATE")
    con.execute("DROP TABLE ponto_instalacao")
    con.execute("DROP TABLE conforto")
    con.commit()
