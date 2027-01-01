"""Confere o que vem no modelo de outra pessoa antes de virar parte de um projeto.
O apartamento.py é um programa: só passa se usar as peças do maquete.py, números, textos, listas e laços simples.
O projeto.json leva comandos que o SolidCraft executa: só passam os que o próprio maquete.py gera."""
import ast, io, json, re, tokenize
from pathlib import Path

MAQUETE = Path(__file__).resolve().parent / "maquete.py"
EMBUTIDOS = {"range", "len", "min", "max", "round", "abs", "enumerate", "zip", "dict", "list", "tuple", "float", "int",
             "str", "sum", "sorted", "reversed"}
NOS = (ast.Module, ast.ImportFrom, ast.alias, ast.Expr, ast.Assign, ast.AugAssign, ast.For, ast.If, ast.Pass,
       ast.Call, ast.keyword, ast.Name, ast.Load, ast.Store, ast.Constant, ast.Tuple, ast.List, ast.Dict, ast.Set,
       ast.UnaryOp, ast.USub, ast.UAdd, ast.Not, ast.BinOp, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod,
       ast.Compare, ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.In, ast.NotIn, ast.BoolOp, ast.And, ast.Or,
       ast.IfExp, ast.Subscript, ast.Slice, ast.Starred, ast.ListComp, ast.comprehension, ast.JoinedStr, ast.FormattedValue)
COMANDOS = {"solid.box", "solid.cylinder", "solid.fillet", "appearance.assign", "component.create", "component.move_bodies"}
NOME_FOTO = re.compile(r"[\w\- ]{1,80}")


def pecas():
    """as funções e constantes do maquete.py que uma descrição usa; gerar() grava arquivo e fica de fora"""
    nomes = set()
    for n in ast.parse(MAQUETE.read_text(encoding="utf-8")).body:
        if isinstance(n, ast.FunctionDef) and not n.name.startswith("_") and n.name != "gerar":
            nomes.add(n.name)
        elif isinstance(n, ast.Assign):
            alvos = [x for t in n.targets for x in ast.walk(t) if isinstance(x, ast.Name)]
            nomes |= {x.id for x in alvos if x.id.isupper() and len(x.id) > 1}
    return nomes


def descricao(conteudo):
    """(código limpo, []) se for seguro executar; senão (None, motivos). O código devolvido é reescrito a partir
    do que foi conferido, sem comentários nem declaração de codificação."""
    if len(conteudo) > 300_000:
        return None, ["arquivo grande demais"]
    try:
        arvore = ast.parse(conteudo.decode("utf-8-sig"))
        nos = list(ast.walk(arvore))
        conhecidos = pecas()
        criados = {n.id for n in nos if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
        motivos = []
        for n in nos:
            linha = getattr(n, "lineno", "?")
            if not isinstance(n, NOS):
                motivos.append(f"linha {linha}: {type(n).__name__} não é permitido")
            elif isinstance(n, ast.ImportFrom):
                if n.module != "maquete" or n.level or any(a.asname or a.name not in conhecidos | {"*"} for a in n.names):
                    motivos.append(f"linha {linha}: só vale importar do maquete")
            elif isinstance(n, ast.Name):
                if n.id.startswith("_") or n.id not in conhecidos | EMBUTIDOS | criados:
                    motivos.append(f"linha {linha}: nome não permitido: {n.id}")
        if motivos:
            return None, motivos[:20]
        return ast.unparse(arvore) + "\n", []
    except (SyntaxError, ValueError, UnicodeError, RecursionError, MemoryError) as e:
        return None, [f"não é um Python válido: {type(e).__name__}"]


def projeto(conteudo):
    """motivos para não aceitar um projeto.json; lista vazia quando está em ordem"""
    try:
        dados = json.loads(conteudo.decode("utf-8-sig"))
        for c in dados.get("commands", []):
            if set(c) - {"command", "params"} or c["command"] not in COMANDOS or any(
                    k in ("path", "file", "dir") for k in c.get("params", {})):
                return [f"comando não permitido: {str(c.get('command'))[:60]}"]
        if not all(NOME_FOTO.fullmatch(f["nome"]) for f in dados.get("fotos", [])):
            return ["nome de foto não permitido"]
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError) as e:
        return [f"arquivo ilegível: {type(e).__name__}"]
    return []


def sem_comentarios(texto):
    """o mesmo código sem os comentários, que podem ter anotação pessoal; devolve o original se não der"""
    try:
        linhas = texto.splitlines(True)
        for t in reversed(list(tokenize.generate_tokens(io.StringIO(texto).readline))):
            if t.type == tokenize.COMMENT:
                lin, col = t.start
                resto = linhas[lin - 1]
                fim = "\n" if resto.endswith("\n") else ""
                linhas[lin - 1] = resto[:col].rstrip() + fim
        return "".join(linhas)
    except (tokenize.TokenError, SyntaxError, IndentationError):
        return texto
