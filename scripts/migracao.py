"""Atualiza o esquema dos bancos SQLite com a biblioteca Caribou (em vendor/, nada a instalar).
Cada mudança de esquema é um arquivo novo em migracoes/<banco>/vAAAAMMDDHHMMSS_nome.py, com upgrade(con) e
downgrade(con). Nunca altere uma migration já publicada: crie outra. Dentro de upgrade, abra a transação com
con.execute("BEGIN IMMEDIATE") e termine com con.commit(): assim uma falha no meio não deixa o banco pela metade."""
import sqlite3, sys
from contextlib import closing
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI / "vendor"))
import caribou

PROJETO, CONFIG = AQUI / "migracoes" / "projeto", AQUI / "migracoes" / "config"


def _situacao(banco):
    """(versão gravada, se o banco já tem tabelas), sem alterar nada"""
    if not Path(banco).is_file():
        return "0", False
    with closing(sqlite3.connect(f"{Path(banco).resolve().as_uri()}?mode=ro", uri=True, timeout=20)) as con:
        tabelas = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        linha = con.execute("SELECT version FROM migration_version").fetchone() if "migration_version" in tabelas else None
    return str(linha[0]) if linha else "0", bool(tabelas)


def pendentes(banco, pasta):
    atual = _situacao(banco)[0]
    return [f.stem for f in sorted(Path(pasta).glob("v*.py")) if f.stem[1:15] > atual]


def aplicar(banco, pasta):
    """roda o que falta e devolve os nomes; um banco que já tinha dados ganha uma cópia antes"""
    faltam = pendentes(banco, pasta)
    if not faltam:
        return []
    banco = Path(banco)
    versao, tinha = _situacao(banco)
    copia = None
    if tinha:
        copia = banco.with_name(f"{banco.stem}.antes-de-migrar-{versao}.db")
        if not copia.exists():
            with closing(sqlite3.connect(banco, timeout=20)) as de, closing(sqlite3.connect(copia)) as para:
                de.backup(para)
    try:
        caribou.upgrade(str(banco), str(pasta))
    except (caribou.Error, sqlite3.Error) as e:
        extra = f" A cópia de antes está em {copia}." if copia else ""
        raise RuntimeError(f"não consegui atualizar {banco}: {e}.{extra}")
    return faltam
