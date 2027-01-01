"""Quiz de preferências do projeto, guardado no dados.db com o histórico de cada resposta.
Uso: python quiz.py <projeto>                          mostra as perguntas ainda sem resposta
     python quiz.py <projeto> --respostas              o que a pessoa já respondeu (leia antes de perguntar)
     python quiz.py <projeto> --responder <arq.json|->   {"chave": "valor" ou ["valor", ...]}
     python quiz.py <projeto> --nova "pergunta" ["resposta"]
     python quiz.py <projeto> --historico <chave>
As perguntas da skill estão em assets/onboarding/perguntas.json; as da pessoa ficam só no banco dela."""
import json, sys
from contextlib import contextmanager
from pathlib import Path

import banco

PADRAO = Path(__file__).resolve().parent.parent / "assets" / "onboarding" / "perguntas.json"


def sincronizar(con):
    """traz as perguntas da skill para o banco, sem tocar nas respostas nem nas perguntas da pessoa"""
    padrao = json.loads(PADRAO.read_text(encoding="utf-8"))
    for n, p in enumerate(padrao):
        con.execute("INSERT INTO pergunta (chave, secao, texto, ajuda, tipo, opcoes, ordem) VALUES (?,?,?,?,?,?,?) "
                    "ON CONFLICT (chave) DO UPDATE SET secao = excluded.secao, texto = excluded.texto, ajuda = excluded.ajuda,"
                    " tipo = excluded.tipo, opcoes = excluded.opcoes, ordem = excluded.ordem, ativa = 1 WHERE propria = 0",
                    (p["chave"], p["secao"], p["texto"], p.get("ajuda", ""), p["tipo"],
                     json.dumps(p.get("opcoes", []), ensure_ascii=False), n))
    chaves = [p["chave"] for p in padrao]
    con.execute(f"UPDATE pergunta SET ativa = 0 WHERE propria = 0 AND chave NOT IN ({','.join('?' * len(chaves))})", chaves)


@contextmanager
def abrir(projeto):
    with banco.abrir(projeto) as con:
        sincronizar(con)
        yield con


def perguntas(con):
    saida = []
    for r in con.execute("SELECT * FROM pergunta WHERE ativa = 1 ORDER BY propria, ordem, id").fetchall():
        p = dict(r)
        p["opcoes"] = json.loads(p["opcoes"])
        p["historico"] = [{"id": h["id"], "valor": json.loads(h["valor"]), "autor": h["autor"], "quando": h["criado_em"]}
                          for h in con.execute("SELECT * FROM resposta WHERE pergunta_id = ? ORDER BY id DESC", (r["id"],))]
        p["valor"] = p["historico"][0]["valor"] if p["historico"] else None
        saida.append(p)
    return saida


def respondida(p):
    return p["valor"] not in (None, "", [])


def responder(con, chave, valor, autor="ia"):
    """guarda uma resposta nova; a anterior continua no histórico"""
    p = con.execute("SELECT * FROM pergunta WHERE chave = ? AND ativa = 1", (chave,)).fetchone()
    if not p:
        raise ValueError(f"não há a pergunta {chave}")
    if p["tipo"] == "varias":
        valor = [valor] if isinstance(valor, str) else valor
        if not isinstance(valor, list) or len(valor) > 40:
            raise ValueError(f"{chave}: a resposta é uma lista")
        valor = [v for v in (banco.texto(x, chave, False) for x in valor) if v]
    else:
        if not isinstance(valor, str):
            raise ValueError(f"{chave}: a resposta é um texto")
        valor = banco.texto(valor, chave, False, 2000)
    novo = json.dumps(valor, ensure_ascii=False)
    atual = con.execute("SELECT valor FROM resposta WHERE pergunta_id = ? ORDER BY id DESC LIMIT 1", (p["id"],)).fetchone()
    if (atual and atual[0] == novo) or (not atual and not valor):
        return
    con.execute("INSERT INTO resposta (pergunta_id, valor, autor, criado_em) VALUES (?,?,?,?)",
                (p["id"], novo, autor, banco.agora()))


def restaurar(con, resposta):
    """volta a uma resposta antiga, acrescentando-a como a mais nova"""
    r = con.execute("SELECT p.chave, r.valor FROM resposta r JOIN pergunta p ON p.id = r.pergunta_id WHERE r.id = ?",
                    (resposta,)).fetchone()
    if not r:
        raise ValueError("não há essa resposta no histórico")
    responder(con, r["chave"], json.loads(r["valor"]), "pessoa")


def nova(con, texto, resposta="", autor="ia"):
    texto = banco.texto(texto, "pergunta", limite=300)
    if con.execute("SELECT 1 FROM pergunta WHERE texto = ? COLLATE NOCASE AND ativa = 1", (texto,)).fetchone():
        raise ValueError("essa pergunta já existe")
    n = con.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM pergunta").fetchone()[0]
    chave = f"propria_{n}"
    con.execute("INSERT INTO pergunta (chave, secao, texto, tipo, ordem, propria) VALUES (?, 'Suas perguntas', ?, 'texto', ?, 1)",
                (chave, texto, n))
    responder(con, chave, resposta or "", autor)
    return chave


def remover(con, chave):
    """tira uma pergunta da própria pessoa (o histórico fica no banco)"""
    if not con.execute("UPDATE pergunta SET ativa = 0 WHERE chave = ? AND propria = 1", (chave,)).rowcount:
        raise ValueError("só dá para remover perguntas criadas por você")


def respostas(con):
    """{chave: resposta atual} do que foi respondido"""
    return {p["chave"]: p["valor"] for p in perguntas(con) if respondida(p)}


def resumo(con):
    """[{pergunta, resposta}] para a IA usar"""
    return [{"pergunta": p["texto"], "resposta": p["valor"]} for p in perguntas(con) if respondida(p)]


def mostrar(valor):
    return ", ".join(valor) if isinstance(valor, list) else valor


def main(args):
    if not args or args[0].startswith("-"):
        raise SystemExit(__doc__)
    projeto, resto = banco.localizar(args[0])[0], args[1:]
    if not (projeto / banco.NOME).is_file():
        raise SystemExit(f"não há projeto em {projeto} (crie com onboarding.py --novo)")
    try:
        with abrir(projeto) as con:
            if not resto:
                todas = perguntas(con)
                faltam = [p for p in todas if not respondida(p)]
                print(f"{len(todas) - len(faltam)} de {len(todas)} respondidas.")
                for p in faltam:
                    op = f"  [{p['tipo']}: {' | '.join(p['opcoes'])}]" if p["opcoes"] else ""
                    print(f"- {p['chave']}: {p['texto']}{op}")
            elif resto == ["--respostas"]:
                for p in perguntas(con):
                    if respondida(p):
                        print(f"- {p['chave']}: {p['texto']} -> {mostrar(p['valor'])}")
            elif resto[0] == "--responder" and len(resto) == 2:
                bruto = sys.stdin.buffer.read() if resto[1] == "-" else Path(resto[1]).read_bytes()
                dados = json.loads(bruto.decode("utf-8-sig"))
                for chave, valor in dados.items():
                    responder(con, chave, valor)
                print(f"{len(dados)} resposta(s) gravada(s)")
            elif resto[0] == "--nova" and len(resto) in (2, 3):
                print("criada:", nova(con, *resto[1:]))
            elif resto[0] == "--historico" and len(resto) == 2:
                for p in perguntas(con):
                    if p["chave"] == resto[1]:
                        for h in p["historico"]:
                            print(f"{h['quando']}  ({h['autor']})  {mostrar(h['valor']) or '(em branco)'}")
            else:
                raise SystemExit(__doc__)
    except (ValueError, KeyError, TypeError, AttributeError, OSError) as e:
        raise SystemExit(f"nada foi gravado: {e}")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
