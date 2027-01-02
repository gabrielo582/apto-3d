"""1.37.0: consumo de energia (ajustes por equipamento e tarifa) e circulação de ar desenhada por cômodo."""


def upgrade(con):
    con.execute("BEGIN IMMEDIATE")
    if "consumo_kwh_mes" not in {r[1] for r in con.execute("PRAGMA table_info(produto)")}:
        con.execute("ALTER TABLE produto ADD COLUMN consumo_kwh_mes REAL")
    # só o que a pessoa (ou a IA) ajustou; o resto sai dos padrões calculados
    con.execute("CREATE TABLE IF NOT EXISTS consumo (id INTEGER PRIMARY KEY, versao TEXT NOT NULL, chave TEXT NOT NULL, "
                "nome TEXT NOT NULL DEFAULT '', comodo TEXT NOT NULL DEFAULT '', ponto_id INTEGER, potencia_w REAL, "
                "horas_dia REAL, dias_mes REAL, fator REAL, produto_id INTEGER REFERENCES produto ON DELETE SET NULL, "
                "removido INTEGER NOT NULL DEFAULT 0, atualizado_em TEXT NOT NULL DEFAULT '', UNIQUE (versao, chave))")
    con.execute("CREATE TABLE IF NOT EXISTS energia_config (versao TEXT NOT NULL, chave TEXT NOT NULL, valor REAL NOT NULL, "
                "PRIMARY KEY (versao, chave))")
    con.execute("CREATE TABLE IF NOT EXISTS fluxo_ar (id INTEGER PRIMARY KEY, versao TEXT NOT NULL, "
                "cenario TEXT NOT NULL CHECK (cenario IN ('sem','com')), comodo TEXT NOT NULL, "
                "caminhos TEXT NOT NULL DEFAULT '[]', descricao TEXT NOT NULL DEFAULT '', origem TEXT NOT NULL DEFAULT 'ia', "
                "atualizado_em TEXT NOT NULL DEFAULT '', UNIQUE (versao, cenario, comodo))")
    con.commit()


def downgrade(con):
    con.execute("BEGIN IMMEDIATE")
    for tabela in ("consumo", "energia_config", "fluxo_ar"):
        con.execute(f"DROP TABLE {tabela}")
    con.execute("ALTER TABLE produto DROP COLUMN consumo_kwh_mes")
    con.commit()
