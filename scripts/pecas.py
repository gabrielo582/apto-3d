"""Cada móvel e aparelho da planta ganha um código (P01, P02...) que fica no banco, se liga aos itens do orçamento e
aparece numa vista aérea. O código acompanha a peça quando ela muda de lugar e nunca é reaproveitado."""
import base64, html, json, math, struct
from pathlib import Path

import levantamento

CAMPOS = ("codigo", "nome", "tipo", "ambiente", "x", "y", "w", "d", "z")
e = html.escape


def da_planta(dados):
    """as peças desenhadas, na ordem da planta, ainda sem código"""
    altura = {}
    for c in dados.get("corpos", []):
        altura[c["grupo"]] = max(altura.get(c["grupo"], 0), c["z1"])
    saida = []
    for nome, m in dados.get("moveis", {}).items():
        tipo = levantamento.base_de(nome)
        if tipo in levantamento.SEM_COMPRA:
            continue
        cx, cy = m["x"] + m["w"] / 2, m["y"] + m["d"] / 2

        def distancia(c):
            x0, y0, x1, y1 = c["r"]
            return math.hypot(max(x0 - cx, 0, cx - x1), max(y0 - cy, 0, cy - y1))
        comodo = min(dados.get("comodos", []), key=distancia, default={"nome": ""})
        saida.append({"nome": nome, "tipo": tipo, "ambiente": comodo["nome"], "x": m["x"], "y": m["y"], "w": m["w"],
                      "d": m["d"], "z": altura.get(nome, 0)})
    return saida


def numero(codigo):
    return int("".join(c for c in codigo if c.isdigit()) or 0)


def listar(con, versao):
    return [dict(r) for r in con.execute("SELECT * FROM peca WHERE versao = ? AND ativa = 1 ORDER BY codigo", (versao,))]


def sincronizar(con, versao, dados):
    """casa as peças do banco com as da planta (mesmo tipo, a mais próxima) e numera as novas"""
    novas = da_planta(dados)
    antigas = [dict(r) for r in con.execute("SELECT * FROM peca WHERE versao = ?", (versao,))]
    pares = sorted((math.hypot(a["x"] - n["x"], a["y"] - n["y"]) + (a["nome"] != n["nome"]) * .01, not a["ativa"], i, j)
                   for i, a in enumerate(antigas) for j, n in enumerate(novas) if a["tipo"] == n["tipo"])
    usadas, casadas = set(), {}
    for _, _, i, j in pares:
        if i not in usadas and j not in casadas:
            usadas.add(i)
            casadas[j] = antigas[i]
    ultimo = max((numero(r[0]) for r in con.execute("SELECT codigo FROM peca")), default=0)
    con.execute("UPDATE peca SET ativa = 0 WHERE versao = ?", (versao,))
    for j, n in enumerate(novas):
        valores = [n[k] for k in CAMPOS[1:]]
        if j in casadas:
            con.execute(f"UPDATE peca SET {', '.join(k + ' = ?' for k in CAMPOS[1:])}, ativa = 1 WHERE id = ?",
                        (*valores, casadas[j]["id"]))
        else:
            ultimo += 1
            con.execute(f"INSERT INTO peca (versao, {', '.join(CAMPOS)}) VALUES ({', '.join('?' * (len(CAMPOS) + 1))})",
                        (versao, f"P{ultimo:02d}", *valores))
    vincular(con, versao)
    return listar(con, versao)


def vincular(con, versao, item=None):
    """liga cada item às peças que o geraram no levantamento. Itens ligados à mão pela pessoa não mudam."""
    origem = {}
    for p in listar(con, versao):
        for modulares in (False, True):
            L = levantamento.Lista()
            m = {"x": p["x"], "y": p["y"], "w": p["w"], "d": p["d"]}
            levantamento.moveis({"moveis": {p["nome"]: m}}, L, modulares)
            for i in L.itens.values():
                origem.setdefault((i["categoria"], i["nome"]), set()).add(p["id"])
    sql = "SELECT id, categoria, nome FROM item WHERE versao = ? AND pecas_manual = 0"
    for i in con.execute(sql + (" AND id = ?" if item else ""), (versao, item) if item else (versao,)).fetchall():
        con.execute("DELETE FROM item_peca WHERE item_id = ?", (i["id"],))
        con.executemany("INSERT INTO item_peca VALUES (?, ?)", [(i["id"], p) for p in origem.get((i["categoria"], i["nome"]), ())])


def ligar(con, versao, item, codigos):
    """codigos=None volta ao vínculo automático"""
    if codigos is None:
        con.execute("UPDATE item SET pecas_manual = 0 WHERE id = ?", (item,))
        return vincular(con, versao, item)
    ids = {p["codigo"]: p["id"] for p in listar(con, versao)}
    errados = [c for c in codigos if c not in ids]
    if errados:
        raise ValueError(f"não existe a peça {errados[0]} nesta planta")
    con.execute("UPDATE item SET pecas_manual = 1 WHERE id = ?", (item,))
    con.execute("DELETE FROM item_peca WHERE item_id = ?", (item,))
    con.executemany("INSERT INTO item_peca VALUES (?, ?)", [(item, ids[c]) for c in set(codigos)])


def dos_itens(con, versao):
    """{id do item: [códigos]}"""
    saida = {}
    for r in con.execute("SELECT ip.item_id, p.codigo FROM item_peca ip JOIN peca p ON p.id = ip.peca_id "
                         "WHERE p.versao = ? AND p.ativa = 1 ORDER BY p.codigo", (versao,)):
        saida.setdefault(r[0], []).append(r[1])
    return saida


NOMES = {"Armario": "Armário", "Armario aereo": "Armário aéreo", "Armario sobre a geladeira": "Armário sobre a geladeira",
         "Balcao": "Balcão", "Cadeira de escritorio": "Cadeira de escritório", "Lavatorio": "Lavatório", "Sofa": "Sofá",
         "Vaso sanitario": "Vaso sanitário"}


def rotulo(p):
    medida = f"{max(p['w'], p['d']):.2f} × {min(p['w'], p['d']):.2f} m".replace(".", ",")
    return f"{NOMES.get(p['tipo'], p['tipo'])} · {p['ambiente']} · {medida}"


# ------------------------------------------------------------------ vista aérea
def _camera(f, largura, altura):
    """a mesma câmera da foto: ponto (m) -> pixel"""
    def sub(a, b):
        return [i - j for i, j in zip(a, b)]

    def norma(a):
        n = math.sqrt(sum(i * i for i in a)) or 1
        return [i / n for i in a]

    def vet(a, b):
        return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
    frente = norma(sub(f["alvo"], f["olho"]))
    direita = norma(vet(frente, [0, 0, 1]))
    cima = vet(direita, frente)
    k = altura / 2 / math.tan(f["fov"] / 2)

    def px(x, y, z):
        v = sub([x, y, z], f["olho"])
        prof = sum(i * j for i, j in zip(v, frente))
        return (largura / 2 + k * sum(i * j for i, j in zip(v, direita)) / prof,
                altura / 2 - k * sum(i * j for i, j in zip(v, cima)) / prof)
    return px


def _desenho(dados):
    """sem foto de cima: desenha a vista a partir das peças do modelo, cortada a 1,2 m"""
    corpos = sorted((c for c in dados["corpos"] if c["z0"] < 1.2), key=lambda c: min(c["z1"], 1.2))
    xs = [v for r in dados["paredes"] for v in (r[0], r[2])]
    ys = [v for r in dados["paredes"] for v in (r[1], r[3])]
    x0, x1, y0, y1 = min(xs) - .2, max(xs) + .2, min(ys) - .2, max(ys) + .2
    k = 900 / (y1 - y0)
    largura, altura = round((x1 - x0) * k), 900

    def px(x, y, z=0):
        return (x - x0) * k, (y1 - y) * k
    formas = [f'<rect width="{largura}" height="{altura}" fill="#f2f1ec"/>']
    for c in corpos:
        if c["forma"] == "circ":
            cx, cy = px(c["geo"][0], c["geo"][1])
            formas.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{c["geo"][2] * k:.1f}" fill="{e(c["cor"])}" opacity="{c["op"]}"/>')
        else:
            pts = " ".join("%.1f,%.1f" % px(*p) for p in c["geo"])
            formas.append(f'<polygon points="{pts}" fill="{e(c["cor"])}" opacity="{c["op"]}"/>')
    return "".join(formas), largura, altura, px


ESTILO = ("<style>.peca polygon{fill:transparent;stroke:transparent;stroke-width:4}.peca line{stroke:#111;stroke-width:1.5}"
          ".peca rect{fill:#161513;stroke:#fff;stroke-width:1.5}.peca text{fill:#fff;font:700 15px system-ui,sans-serif;"
          "text-anchor:middle;dominant-baseline:central}.peca:hover polygon,.peca.ativa polygon{fill:#ffb30066;stroke:#ff8f00}"
          ".peca:hover rect,.peca.ativa rect{fill:#ff8f00}.peca:hover text,.peca.ativa text{fill:#161513}</style>")


def mapa(dados, lista, foto=None, legenda=False):
    """SVG da vista aérea com os códigos. foto: caminho da imagem da vista de cima (PNG ou JPG) e o PNG original.
    legenda=True acrescenta a tabela de códigos ao lado, para o arquivo baixado se explicar sozinho."""
    vista = next((f for f in dados.get("fotos", []) if f["nome"] == "geral_topo"), None)
    if foto and vista:
        imagem, original = foto
        largura, altura = struct.unpack(">II", Path(original).read_bytes()[16:24])
        px = _camera(vista, largura, altura)
        tipo = "image/jpeg" if Path(imagem).suffix == ".jpg" else "image/png"
        fundo = (f'<image width="{largura}" height="{altura}" href="data:{tipo};base64,'
                 f'{base64.b64encode(Path(imagem).read_bytes()).decode()}"/>')
    else:
        fundo, largura, altura, px = _desenho(dados)
    corte = 1.2 if not vista or vista.get("maquete") else 9
    pontos = [list(px(p["x"] + p["w"] / 2, p["y"] + p["d"] / 2, min(p["z"], corte))) for p in lista]
    marcas = [list(p) for p in pontos]
    for _ in range(200):                                      # afasta os códigos que ficariam um sobre o outro
        mexeu = False
        for i in range(len(marcas)):
            for j in range(i + 1, len(marcas)):
                dx, dy = marcas[j][0] - marcas[i][0], marcas[j][1] - marcas[i][1]
                if abs(dx) < 46 and abs(dy) < 26:
                    passo = (27 - abs(dy)) / 2 * (1 if dy >= 0 else -1)
                    marcas[i][1] -= passo
                    marcas[j][1] += passo
                    mexeu = True
        if not mexeu:
            break
    partes = []
    for p, (ax, ay), (mx, my) in zip(lista, pontos, marcas):
        z = min(p["z"], corte)
        cantos = [(p["x"], p["y"]), (p["x"] + p["w"], p["y"]), (p["x"] + p["w"], p["y"] + p["d"]), (p["x"], p["y"] + p["d"])]
        pts = " ".join("%.1f,%.1f" % px(x, y, z) for x, y in cantos)
        linha = f'<line x1="{ax:.1f}" y1="{ay:.1f}" x2="{mx:.1f}" y2="{my:.1f}"/>' if math.hypot(mx - ax, my - ay) > 8 else ""
        partes.append(f'<g class="peca" data-cod="{e(p["codigo"])}"><title>{e(p["codigo"])} · {e(rotulo(p))}</title>'
                      f'<polygon points="{pts}"/>{linha}<rect x="{mx - 21:.1f}" y="{my - 12:.1f}" width="42" height="24" rx="6"/>'
                      f'<text x="{mx:.1f}" y="{my:.1f}">{e(p["codigo"])}</text></g>')
    # corta a sobra em volta do imóvel, para a planta e os códigos ficarem maiores
    bordas = [px(x, y, corte if corte < 9 else 0) for r in dados.get("paredes", []) for x, y in ((r[0], r[1]), (r[2], r[3]))]
    bordas += [px(v[0], v[1], 0) for r in dados.get("paredes", []) for v in ((r[0], r[1]), (r[2], r[3]))]
    bordas += [(mx + s, my + t) for mx, my in marcas for s, t in ((-21, -12), (21, 12))]
    vx0, vy0 = (min(p[i] for p in bordas) - 14 for i in (0, 1)) if bordas else (0, 0)
    vx1, vy1 = (max(p[i] for p in bordas) + 14 for i in (0, 1)) if bordas else (largura, altura)
    total_l, total_a = vx1 - vx0, vy1 - vy0
    if legenda:
        total_l, total_a = total_l + 520, max(total_a, 30 + 22 * len(lista))
        partes.append(f'<g font-family="system-ui,sans-serif" font-size="15" fill="#161513">' + "".join(
            f'<text x="{vx1 + 16:.1f}" y="{vy0 + 30 + 22 * i:.1f}"><tspan font-weight="700">{e(p["codigo"])}</tspan> {e(rotulo(p))}</text>'
            for i, p in enumerate(lista)) + "</g>")
        fundo = f'<rect x="{vx0:.1f}" y="{vy0:.1f}" width="{total_l:.1f}" height="{total_a:.1f}" fill="#fff"/>' + fundo
    return (f'<svg xmlns="http://www.w3.org/2000/svg" class="mapa" viewBox="{vx0:.1f} {vy0:.1f} {total_l:.1f} {total_a:.1f}" '
            f'width="{total_l:.0f}" height="{total_a:.0f}">{ESTILO}{fundo}{"".join(partes)}</svg>')
