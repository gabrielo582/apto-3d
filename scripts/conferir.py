"""Avisos sobre uma descrição que desenha sem erro, mas provavelmente está errada. O montar.py chama sozinho.
Nada é bloqueado: quem escreveu a descrição lê cada aviso e decide se corrige ou se é assim mesmo."""

SOLTOS = ("Tapete", "Cadeira", "Banqueta", "Pendente", "TV", "Suporte", "Armario aereo", "Armario sobre", "Planta")


def _inter(a, b):
    x0, y0, x1, y1 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    return (x0, y0, x1, y1) if x1 - x0 > 1e-6 and y1 - y0 > 1e-6 else None


def _area(r):
    return (r[2] - r[0]) * (r[3] - r[1]) if r else 0


def coberto(alvo, retangulos):
    """fração de `alvo` coberta pela união dos retângulos"""
    partes = [p for p in (_inter(alvo, r) for r in retangulos) if p]
    xs = sorted({v for p in partes for v in (p[0], p[2])})
    total = 0
    for x0, x1 in zip(xs, xs[1:]):
        fim = None
        for y0, y1 in sorted((p[1], p[3]) for p in partes if p[0] <= x0 + 1e-9 and p[2] >= x1 - 1e-9):
            ini = y0 if fim is None else max(y0, fim)
            total += max(0, y1 - ini) * (x1 - x0)
            fim = y1 if fim is None else max(fim, y1)
    return total / _area(alvo) if _area(alvo) else 0


def _onde(r):
    return f"x {r[0]:.2f} a {r[2]:.2f}, y {r[1]:.2f} a {r[3]:.2f}"


def _vizinhos(a, b, folga):
    """a faixa entre dois retângulos lado a lado separados por até `folga`; None se não são vizinhos"""
    for e in (0, 1):
        o = 1 - e
        ini, fim = max(a[o], b[o]), min(a[o + 2], b[o + 2])
        for p, q in ((a, b), (b, a)):
            vao = q[e] - p[e + 2]
            if -1e-6 <= vao <= folga and fim - ini > .3:
                r = [0, 0, 0, 0]
                r[e], r[e + 2], r[o], r[o + 2] = p[e + 2], q[e], ini, fim
                return tuple(r)
    return None


def conferir(P):
    avisos = []
    paredes = [tuple(p) for p in P["paredes"]]
    comodos = [(c["nome"], tuple(c["r"])) for c in P["comodos"]]
    portas = [tuple(p["r"]) for p in P["portas"]]
    for tipo, lista in (("parede", paredes), ("cômodo", [r for _, r in comodos]), ("porta", portas),
                        ("janela", [tuple(j["r"]) for j in P["janelas"]])):
        for r in lista:
            if r[0] >= r[2] or r[1] >= r[3]:
                avisos.append(f"{tipo} com medidas invertidas ou nulas (x0 < x1 e y0 < y1): {r}")
    for i, (nome, r) in enumerate(comodos):
        for outro, s in comodos[i + 1:]:
            if _area(_inter(r, s)) > .01:
                avisos.append(f"os cômodos {nome} e {outro} se sobrepõem ({_area(_inter(r, s)):.2f} m² contados duas vezes)")
            faixa = _vizinhos(r, s, .30)
            if faixa and _area(faixa) > 1e-6 and coberto(faixa, paredes + portas) < .5:
                avisos.append(f"falta parede entre {nome} e {outro}? há um vazio em {_onde(faixa)}")
    for tipo, lista in (("porta", P["portas"]), ("janela", P["janelas"])):
        for p in lista:
            r = tuple(p["r"])
            if coberto(r, paredes) < .9:
                avisos.append(f"{tipo} fora de uma parede: {_onde(r)}")
    for nome, r in comodos:
        volta = (r[0] - .25, r[1] - .25, r[2] + .25, r[3] + .25)
        if not any(_inter(volta, p) for p in portas) and \
                not any(s is not r and _vizinhos(r, s, .02) for _, s in comodos):
            avisos.append(f"o cômodo {nome} não tem porta nem passagem")
    moveis = []
    alturas = P.get("alturas", {})
    for nome, m in P["moveis"].items():
        z = alturas.get(nome, (0, 9))
        if z[1] < .08:                       # soleira, friso: não ocupa lugar
            continue
        r = (m["x"], m["y"], m["x"] + m["w"], m["y"] + m["d"])
        miolo = (r[0] + .04, r[1] + .04, r[2] - .04, r[3] - .04)
        if _area(miolo) > 0 and not nome.startswith(("TV", "Suporte", "Pendente")):
            if coberto(miolo, [s for _, s in comodos]) < .9:
                avisos.append(f"{nome} está fora dos cômodos ou atravessa uma parede ({_onde(r)})")
        if not nome.startswith(SOLTOS):
            moveis.append((nome, r))
    for i, (nome, r) in enumerate(moveis):
        for outro, s in moveis[i + 1:]:
            a, b = alturas.get(nome, (0, 9)), alturas.get(outro, (0, 9))
            mesma_altura = min(a[1], b[1]) - max(a[0], b[0]) > .05
            if mesma_altura and _area(_inter(r, s)) > .5 * min(_area(r), _area(s)):
                avisos.append(f"{nome} e {outro} ocupam o mesmo lugar")
    nomes = [f[0] if isinstance(f, (list, tuple)) else f.get("nome") for f in P["fotos"]]
    for n in sorted({n for n in nomes if nomes.count(n) > 1}):
        avisos.append(f"duas fotos com o nome {n}: uma grava por cima da outra")
    return avisos
