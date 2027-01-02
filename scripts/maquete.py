"""Biblioteca do apartamento: a descrição (um arquivo .py) vira uma lista de peças usada pelas plantas 2D e pelo 3D.
Unidades em metros; a saída para o SolidCraft é em mm. x cresce para leste, y para norte.

Móveis: (x, y) é o canto inferior esquerdo (sudoeste) do espaço ocupado, já girado; `frente` é para onde o móvel
olha ("S", "N", "L", "O"); `larg` é medida olhando o móvel de frente e `prof` da frente até o fundo."""
import json, math, os, random
from contextlib import contextmanager
from pathlib import Path

PRETO, GRAFITE, ACO, INOX = "#232426", "#46494e", "#5b5f65", "#c2c6ca"
MADEIRA, MAD_ESC, MAD_CLARA, CASTANHO = "#a6794e", "#80593a", "#c3a07a", "#8a5a36"
BRANCO, OFFWHITE, LINHO, MOSTARDA, VERDE = "#f2f0eb", "#e6e2da", "#d8d0c2", "#c9962e", "#4f7a55"
ESTOFADO, ALMOFADA, ROUPA, TAPETE = "#4a4d52", "#565a60", "#eeece6", "#b0a595"
VIDRO, LUZ, ESPELHO, TELA, VITRO, GRANITO = "#a9cfdd", "#ffdf8a", "#b9d3de", "#2a3b48", "#141517", "#77767a"
PAREDE, TOPO, RODAPE = "#dcd9d2", "#6b6a66", "#f4f3ef"
PISOS = {"madeira": "#a87c52", "porcelanato": "#b4b0a8", "borracha": "#3c3e42"}
ACABAMENTOS = {"tijolo": "#9d5541", "azul": "#2f4d68", "cinza": "#92908c", "cimento": "#92908c", "azulejo": "#f0f1ee", "veludo": "#4d3b3f"}
P = None


def iniciar(nome="Apartamento", pe_direito=2.40, altura_porta=2.10, cor_parede=PAREDE):
    """chame uma vez no começo da descrição"""
    global P
    random.seed(7)
    P = {"nome": nome, "H": pe_direito, "HP": altura_porta, "cor_parede": cor_parede, "paredes": [], "vaos": [], "comodos": [],
         "paineis": [], "portas": [], "janelas": [], "fotos": [], "corpos": [], "commands": [], "cores": {},
         "grupos": {}, "moveis": {}, "partes": {}, "alturas": {}, "grupo": "Paredes", "n": 0, "tr": None,
         "corte": float(os.environ.get("CORTE", 99))}


# ------------------------------------------------------------------ peças básicas
def _pt(x, y):
    if P["tr"] is None:
        return x, y
    ox, oy, larg, prof, frente = P["tr"]
    return {"S": (ox + x, oy + y), "N": (ox + larg - x, oy + prof - y),
            "O": (ox + y, oy + larg - x), "L": (ox + prof - y, oy + x)}[frente]


@contextmanager
def _em(tr):
    P["tr"] = tr
    try:
        yield
    finally:
        P["tr"] = None


def _mm(v):
    return round(v * 1000, 2)


def _reg(cor, op, forma, geo, z0, z1):
    if P["grupo"] in P["moveis"]:                      # de que altura a que altura vai cada móvel (para conferir.py)
        a, b = P["alturas"].get(P["grupo"], (z0, z1))
        P["alturas"][P["grupo"]] = (min(a, z0, z1), max(b, z0, z1))
    P["n"] += 1
    nome = f"c{P['n']:04d}"
    P["cores"].setdefault((cor, op), []).append(nome)
    P["grupos"].setdefault(P["grupo"], []).append(nome)
    P["corpos"].append({"nome": nome, "grupo": P["grupo"], "forma": forma, "geo": geo,
                        "z0": z0, "z1": z1, "cor": cor, "op": op})
    return nome


def box(x0, y0, z0, x1, y1, z1, cor, op=1.0):
    (a, b), (c, d) = _pt(x0, y0), _pt(x1, y1)
    x0, x1, y0, y1 = min(a, c), max(a, c), min(b, d), max(b, d)
    if z0 >= P["corte"]:
        return None
    z1 = min(z1, P["corte"])
    nome = _reg(cor, op, "pol", [[x0, y0], [x1, y0], [x1, y1], [x0, y1]], z0, z1)
    P["commands"].append({"command": "solid.box", "params": {
        "corner": [_mm(x0), _mm(y0), _mm(z0)], "length": _mm(x1 - x0), "width": _mm(y1 - y0),
        "height": _mm(z1 - z0), "operation": "new", "body_name": nome}})
    return nome, (x0, y0, z0, x1, y1, z1)


def arred(x0, y0, z0, x1, y1, z1, cor, r):
    """caixa com arestas arredondadas (estofados, louças)"""
    cortada = z1 > P["corte"]
    feito = box(x0, y0, z0, x1, y1, z1, cor)
    if feito is None or cortada:
        return
    nome, (x0, y0, z0, x1, y1, z1) = feito
    xs, ys, zs = [_mm(x0), _mm(x1)], [_mm(y0), _mm(y1)], [_mm(z0), _mm(z1)]
    xm, ym, zm = [round(sum(v) / 2, 2) for v in (xs, ys, zs)]
    pts = [[xm, y, z] for y in ys for z in zs] + [[x, ym, z] for x in xs for z in zs] + \
          [[x, y, zm] for x in xs for y in ys]
    P["commands"].append({"command": "solid.fillet", "params": {"body": nome, "edges": pts, "radius": _mm(r)}})


def cil(p0, p1, d, cor, op=1.0):
    p0, p1 = (*_pt(p0[0], p0[1]), p0[2]), (*_pt(p1[0], p1[1]), p1[2])
    corte = P["corte"]
    v = [b - a for a, b in zip(p0, p1)]
    h = math.sqrt(sum(c * c for c in v))
    vertical = abs(v[0]) < 1e-9 and abs(v[1]) < 1e-9
    if min(p0[2], p1[2]) >= corte:
        return
    if max(p0[2], p1[2]) > corte:
        if not vertical:
            return
        base = min(p0[2], p1[2])
        p0, p1 = (p0[0], p0[1], base), (p0[0], p0[1], corte)
        v, h = [0, 0, corte - base], corte - base
    r = d / 2
    if vertical:
        forma, geo = "circ", [p0[0], p0[1], r]
        z0, z1 = sorted((p0[2], p1[2]))
    else:
        n = math.hypot(v[0], v[1])
        nx, ny = -v[1] / n * r, v[0] / n * r
        forma, geo = "pol", [[p0[0] + nx, p0[1] + ny], [p1[0] + nx, p1[1] + ny],
                             [p1[0] - nx, p1[1] - ny], [p0[0] - nx, p0[1] - ny]]
        z0, z1 = min(p0[2], p1[2]) - r, max(p0[2], p1[2]) + r
    nome = _reg(cor, op, forma, geo, z0, z1)
    P["commands"].append({"command": "solid.cylinder", "params": {
        "base": [_mm(c) for c in p0], "axis": [round(c / h, 6) for c in v], "diameter": _mm(d),
        "height": _mm(h), "operation": "new", "body_name": nome}})


def disco(x, y, z0, z1, d, cor, op=1.0):
    cil((x, y, z0), (x, y, z1), d, cor, op)


def movel(nome, x, y, larg, prof, frente="S", rotulo=None):
    """abre um móvel: tudo dentro do `with` vira um componente. `rotulo=""` esconde o texto na planta"""
    base, k = nome, 2
    while nome in P["moveis"]:
        nome, k = f"{base} {k}", k + 1
    w, d = (prof, larg) if frente in "OL" else (larg, prof)
    P["moveis"][nome] = {"rotulo": base.upper() if rotulo is None else rotulo, "x": x, "y": y, "w": w, "d": d}
    P["grupo"] = nome
    return _em((x, y, larg, prof, frente))


def parte(nome, larg, alt, prof, qtd=1):
    """anota a medida de uma parte do móvel aberto (porta, nicho, tampo...) para o documento do projeto"""
    P["partes"].setdefault(P["grupo"], []).append([nome, round(larg, 3), round(alt, 3), round(prof, 3), qtd])


# ------------------------------------------------------------------ arquitetura
def parede(x0, y0, x1, y1):
    P["paredes"].append((x0, y0, x1, y1))


def comodo(nome, x0, y0, x1, y1, piso="porcelanato"):
    """retângulo INTERNO do cômodo (face a face das paredes): é daqui que saem as metragens"""
    P["comodos"].append({"nome": nome, "r": (x0, y0, x1, y1), "piso": piso})


def painel(x0, y0, x1, y1, acabamento, z1=None):
    """revestimento fino (uns 5 mm) colado na face de uma parede; respeita portas e janelas"""
    P["paineis"].append(((x0, y0, x1, y1), ACABAMENTOS.get(acabamento, acabamento), z1))


def porta(x0, y0, x1, y1, tipo="abrir", abre="N", dobradica="inicio", cor=None, folhas=8):
    """retângulo do vão dentro da parede. tipo: abrir, correr, vidro, sanfona, vao (sem folha).
    abre: lado para onde a folha gira (na de correr, o lado da parede em que fica o trilho).
    dobradica: "inicio" (menor x ou y) ou "fim" (na de correr, para onde a folha corre). folhas: só na sanfona."""
    P["vaos"].append((x0, y0, x1, y1, 0, P["HP"]))
    P["portas"].append({"r": (x0, y0, x1, y1), "tipo": tipo, "abre": abre, "dobradica": dobradica, "cor": cor, "folhas": folhas})


def janela(x0, y0, x1, y1, peitoril=.95, verga=None, folhas=3):
    verga = P["HP"] if verga is None else verga
    P["vaos"].append((x0, y0, x1, y1, peitoril, verga))
    P["janelas"].append({"r": (x0, y0, x1, y1), "peitoril": peitoril, "verga": verga, "folhas": folhas})


def guarda_corpo(x0, y0, x1, y1, alt=1.10, vao=.11, cor=GRAFITE):
    """gradil metálico de varanda, em linha reta de (x0, y0) a (x1, y1): travessa na cintura,
    travessa perto do piso e barras verticais igualmente espaçadas (no máximo `vao` entre eixos)"""
    anterior, P["grupo"] = P["grupo"], "Guarda-corpo"
    deitado = abs(x1 - x0) >= abs(y1 - y0)
    a, b = sorted((x0, x1) if deitado else (y0, y1))
    c = y0 if deitado else x0

    def peca(u0, u1, t, za, zb):
        if deitado:
            box(u0, c - t, za, u1, c + t, zb, cor)
        else:
            box(c - t, u0, za, c + t, u1, zb, cor)

    peca(a, b, .025, alt - .05, alt)                           # corrimão
    peca(a, b, .015, .08, .11)                                 # travessa de baixo
    for u in (a, b - .04):                                     # montantes das pontas, até o piso
        peca(u, u + .04, .02, 0, alt - .05)
    n = int((b - a) / vao) + 1
    for k in range(1, n):
        u = a + (b - a) * k / n
        peca(u - .008, u + .008, .008, .11, alt - .05)
    P["grupo"] = anterior


def pendente(x, y, base=1.62, d=.20):
    """luminária pendente centrada em (x, y), com a borda de baixo a `base` m do piso"""
    with movel("Pendente", x - d / 2, y - d / 2, d, d, "S", rotulo=""):
        cil((d / 2, d / 2, P["H"]), (d / 2, d / 2, base + .10), .008, PRETO)
        disco(d / 2, d / 2, base, base + .10, d, PRETO)


def foto(nome, olho, alvo, fov=1.3, maquete=False):
    """câmera em metros. maquete=True fotografa o modelo com as paredes cortadas"""
    nome = "".join(c if c.isalnum() or c in "_- " else "_" for c in str(nome))   # vira nome de arquivo
    P["fotos"].append({"nome": nome, "olho": olho, "alvo": alvo, "fov": fov, "maquete": maquete})


def _com_vaos(r, cor, altura):
    """sobe um bloco respeitando os vãos (junta células vizinhas da mesma faixa)"""
    cortes = P["vaos"]
    xs = sorted({round(v, 4) for q in [r] + cortes for v in (q[0], q[2]) if r[0] <= v <= r[2]})
    ys = sorted({round(v, 4) for q in [r] + cortes for v in (q[1], q[3]) if r[1] <= v <= r[3]})
    faixas = {}
    for y0, y1 in zip(ys, ys[1:]):
        for x0, x1 in zip(xs, xs[1:]):
            xm, ym = (x0 + x1) / 2, (y0 + y1) / 2
            # acabamento fino (5 mm) fica do lado de dentro da parede, fora do vão: a folga de 2 cm pega esse caso
            v = next((v for v in cortes if v[0] - .02 < xm < v[2] + .02 and v[1] - .02 < ym < v[3] + .02), None)
            for z0, z1 in ((0, altura),) if v is None else ((0, min(v[4], altura)), (v[5], altura)):
                if z1 - z0 < .01:
                    continue
                f = faixas.setdefault((y0, y1, z0, z1), [])
                if f and abs(f[-1][1] - x0) < 1e-6:
                    f[-1][1] = x1
                else:
                    f.append([x0, x1])
    for (y0, y1, z0, z1), trechos in faixas.items():
        for x0, x1 in trechos:
            box(x0, y0, z0, x1, y1, z1, cor)


class Arquitetura:
    """desenha o que não é móvel, a partir de P. É a interface que uma extensão herda (references/extensoes.md):
    troque só o método que precisar e chame super() para manter o resto."""

    def desenhar(self):
        self.paredes()
        self.pisos()
        self.rodapes()
        self.janelas()
        self.portas()

    def paredes(self):
        """paredes pintadas e revestimentos, já com os vãos"""
        H, HP = P["H"], P["HP"]
        P["grupo"] = "Paredes"
        for r in P["paredes"]:
            _com_vaos(r, P["cor_parede"], H)
        for r, cor, z1 in P["paineis"]:
            _com_vaos(r, cor, H if z1 is None else z1)

    def pisos(self):
        """pisos dos cômodos, juntas do porcelanato e soleiras"""
        P["grupo"] = "Pisos"
        for r in P["paredes"]:                                     # base sob as paredes
            box(r[0], r[1], -.12, r[2], r[3], -.012, TOPO)
        for c in P["comodos"]:
            x0, y0, x1, y1 = c["r"]
            box(x0, y0, -.12, x1, y1, -.012, TOPO)
            box(x0, y0, -.012, x1, y1, 0, PISOS[c["piso"]])
            if c["piso"] == "porcelanato":
                m = .60
                for k in range(1, int((x1 - x0) / m - .01) + 1):
                    box(x0 + k * m, y0, 0, x0 + k * m + .003, y1, .0004, "#8f8b83")
                for k in range(1, int((y1 - y0) / m - .01) + 1):
                    box(x0, y0 + k * m, 0, x1, y0 + k * m + .003, .0004, "#8f8b83")
        for v in P["vaos"]:                                        # soleiras
            if v[4] == 0:
                box(v[0], v[1], -.012, v[2], v[3], .002, GRANITO)

    def rodapes(self):
        """rodapés, interrompidos nas portas"""
        P["grupo"] = "Rodapes"
        for c in P["comodos"]:
            x0, y0, x1, y1 = c["r"]
            for r in ((x0, y0, x1, y0 + .012), (x0, y1 - .012, x1, y1), (x0, y0, x0 + .012, y1), (x1 - .012, y0, x1, y1)):
                deitado = r[2] - r[0] > r[3] - r[1]
                trechos = [(r[0], r[2]) if deitado else (r[1], r[3])]
                for v in P["vaos"]:
                    encosta = (v[1] - .02 <= r[3] and v[3] + .02 >= r[1]) if deitado else \
                              (v[0] - .02 <= r[2] and v[2] + .02 >= r[0])
                    if v[4] > 0 or not encosta:
                        continue
                    a, b = (v[0], v[2]) if deitado else (v[1], v[3])
                    trechos = [t for p, q in trechos for t in ((p, min(q, a)), (max(p, b), q)) if t[1] - t[0] > .02]
                for a, b in trechos:
                    if deitado:
                        box(a, r[1], 0, b, r[3], .07, RODAPE)
                    else:
                        box(r[0], a, 0, r[2], b, .07, RODAPE)

    def janelas(self):
        P["grupo"] = "Janelas"
        for j in P["janelas"]:
            self.janela(j)

    def janela(self, j):
        """uma janela: j = {"r", "peitoril", "verga", "folhas"}"""
        x0, y0, x1, y1 = j["r"]
        z0, z1, n = j["peitoril"], j["verga"], j["folhas"]
        deitada = x1 - x0 > y1 - y0
        c = (y0 + y1) / 2 if deitada else (x0 + x1) / 2
        a, b = (x0, x1) if deitada else (y0, y1)

        def peca(u0, u1, t, za, zb, cor, op=1.0):
            if deitada:
                box(u0, c - t, za, u1, c + t, zb, cor, op)
            else:
                box(c - t, u0, za, c + t, u1, zb, cor, op)
        peca(a, b, .006, z0, z1, VIDRO, .30)
        for k in range(n + 1):
            u = a + (b - a - .03) * k / n
            peca(u, u + .03, .025, z0, z1, PRETO)
        for z in (z0, z1 - .03):
            peca(a, b, .025, z, z + .03, PRETO)

    def portas(self):
        for i, d in enumerate(P["portas"]):
            if d["tipo"] != "vao":
                self.porta(i + 1, d)

    def porta(self, numero, d):
        """uma porta: d = {"r", "tipo", "abre", "dobradica", "cor", "folhas"}"""
        H, HP = P["H"], P["HP"]
        P["grupo"] = f"Porta {numero}"
        x0, y0, x1, y1 = d["r"]
        deitada = x1 - x0 > y1 - y0
        c = (y0 + y1) / 2 if deitada else (x0 + x1) / 2
        a, b = (x0, x1) if deitada else (y0, y1)

        def folha(u0, u1, t, za, zb, cor, op=1.0):
            if deitada:
                box(u0, c - t, za, u1, c + t, zb, cor, op)
            else:
                box(c - t, u0, za, c + t, u1, zb, cor, op)
        if d["tipo"] == "vidro":
            folha(a, b, .006, .03, HP - .03, VIDRO, .30)
            for u in (a, (a + b) / 2 - .015, b - .03):
                folha(u, u + .03, .02, 0, HP, PRETO)
        elif d["tipo"] == "sanfona":
            n = max(2, int(d.get("folhas") or 8))
            meia = (y1 - y0 if deitada else x1 - x0) / 2
            for k in range(n):                                  # folhas alternadas, como a sanfona dobra
                u0, u1 = a + (b - a) * k / n + .004, a + (b - a) * (k + 1) / n - .004
                desvio = .014 if k % 2 else -.014
                if deitada:
                    box(u0, c + desvio - .012, .02, u1, c + desvio + .012, HP - .02, d["cor"] or OFFWHITE)
                else:
                    box(c + desvio - .012, u0, .02, c + desvio + .012, u1, HP - .02, d["cor"] or OFFWHITE)
            folha(a, b, min(meia, .03), HP - .02, HP, PRETO)    # trilho de cima
        elif d["tipo"] == "correr":
            self.porta_de_correr(d, deitada)
        else:
            folha(a, b, .02, 0, HP, d["cor"] or MADEIRA)

    def porta_de_correr(self, d, deitada):
        """folha por fora da parede, maior que o vão, pendurada num trilho que segue para o lado onde ela corre"""
        x0, y0, x1, y1 = d["r"]
        HP = P["HP"]
        a, b = (x0, x1) if deitada else (y0, y1)
        menor = d["abre"] in ("S", "O")                          # face de menor y (parede deitada) ou menor x
        face = (y0 if menor else y1) if deitada else (x0 if menor else x1)
        fora = -1 if menor else 1

        def peca(u0, u1, v0, v1, za, zb, cor):                   # v = distância da face da parede para fora
            p, q = sorted((face + fora * v0, face + fora * v1))
            if deitada:
                box(u0, p, za, u1, q, zb, cor)
            else:
                box(p, u0, za, q, u1, zb, cor)
        cor = d["cor"] or MADEIRA
        peca(a - .03, b + .03, .008, .045, .012, HP + .03, cor)
        para_fim = d["dobradica"] == "fim"
        curso = (b - a)
        peca(a - .04 if para_fim else a - .04 - curso, b + .04 + curso if para_fim else b + .04,
             0, .03, HP + .05, HP + .09, PRETO)
        for u in (a + .08, b - .12):                             # roldanas
            peca(u, u + .04, .045, .052, HP - .06, HP + .08, PRETO)
        puxador = a + .06 if para_fim else b - .085
        peca(puxador, puxador + .025, .045, .075, .90, 1.25, PRETO)
        peca(puxador, puxador + .025, -.004, .008, .90, 1.25, PRETO)


classe_arquitetura = Arquitetura              # uma extensão troca por uma subclasse (apto_api.py)


def _arquitetura():
    classe_arquitetura().desenhar()


# ------------------------------------------------------------------ catálogo de móveis
def cama(x, y, frente="S", larg=1.40, prof=1.90, rotulo="CAMA"):
    """cabeceira no fundo (lado oposto da frente)"""
    with movel("Cama", x, y, larg, prof, frente, rotulo):
        for px in (.03, larg - .09):
            for py in (.05, prof - .11):
                box(px, py, 0, px + .06, py + .06, .18, PRETO)
        box(0, 0, .18, larg, prof, .22, MADEIRA)
        parte("Estrado", larg, .04, prof)
        parte("Colchão", larg - .04, .22, prof - .08)
        parte("Altura para sentar", larg, .44, prof)
        parte("Cabeceira", larg, 1.0, .04)
        arred(.02, .02, .22, larg - .02, prof - .06, .44, ROUPA, .05)
        arred(0, 0, .30, larg, prof * .68, .48, LINHO, .045)
        arred(0, .18, .475, larg, .46, .50, MOSTARDA, .01)
        for px in (.06, larg / 2 + .05):
            arred(px, prof - .45, .435, px + larg / 2 - .11, prof - .09, .57, ROUPA, .06)
        for px in (.02, larg - .02):
            cil((px, prof - .02, 0), (px, prof - .02, 1.0), .04, PRETO)
        for z in (.68, .98):
            cil((.02, prof - .02, z), (larg - .02, prof - .02, z), .035, PRETO)


def criado_mudo(x, y, frente="S", larg=.40, prof=.40, rotulo="CRIADO"):
    with movel("Criado-mudo", x, y, larg, prof, frente, rotulo):
        for px in (.01, larg - .035):
            for py in (.01, prof - .035):
                box(px, py, 0, px + .025, py + .025, .48, PRETO)
        box(0, 0, .48, larg, prof, .51, MADEIRA)
        box(.03, .02, .32, larg - .03, prof - .02, .45, GRAFITE)
        disco(larg / 2, prof / 2, .51, .72, .018, PRETO)
        disco(larg / 2, prof / 2, .72, .86, .17, LUZ)


def _portas_de_frente(larg, z0, z1, cor, puxador_z):
    n = max(1, round(larg / .48))
    w = larg / n
    for k in range(n):
        box(k * w + .004, 0, z0, (k + 1) * w - .004, .018, z1, cor)
        parte("Porta de abrir", w - .008, z1 - z0, .018)
        px = k * w + (w - .045 if k % 2 == 0 else .033)
        box(px, -.012, puxador_z, px + .012, 0, puxador_z + .2, PRETO)


def armario(x, y, frente="S", larg=1.60, prof=.60, alt=None, cor=CASTANHO, rotulo="ARMÁRIO", nome="Armario"):
    """guarda-roupa ou armário, até o teto por padrão"""
    alt = P["H"] if alt is None else alt
    with movel(nome, x, y, larg, prof, frente, rotulo):
        box(0, .03, 0, larg, prof, .08, PRETO)
        box(0, .018, .08, larg, prof, alt, cor)
        parte("Rodapé", larg, .08, prof - .03)
        parte("Caixa interna", larg, alt - .08, prof - .018)
        _portas_de_frente(larg, .085, min(alt, 1.78) - .005, cor, .95)
        if alt > 1.85:
            _portas_de_frente(larg, 1.785, alt - .005, cor, 1.86)


def armario_correr(x, y, frente="S", larg=1.90, prof=.18, alt=None, cor=CASTANHO, modulos=4, prateleiras=4,
                   rotulo="ARMÁRIO", nome="Armario"):
    """armário raso que alterna um vão de prateleiras aberto e um com porta de correr, que abre para o vão ao lado"""
    alt = P["H"] if alt is None else alt
    w = larg / modulos
    with movel(nome, x, y, larg, prof, frente, rotulo):
        box(0, .03, 0, larg, prof, .08, PRETO)
        parte("Rodapé", larg, .08, prof - .03)
        parte("Vão entre prateleiras", w - .018, (alt - .102) / (prateleiras + 1) - .022, prof - .038, modulos * (prateleiras + 1))
        parte("Porta de correr", w + .012, alt - .12, .018, modulos // 2)
        box(0, prof - .012, .08, larg, prof, alt, cor)                          # fundo
        for k in range(modulos + 1):                                            # divisórias
            u = min(max(k * w - .009, 0), larg - .018)
            box(u, .026, .08, u + .018, prof - .012, alt, cor)
        for k in range(prateleiras + 2):                                        # base, prateleiras e tampo
            z = .08 + (alt - .08 - .022) * k / (prateleiras + 1)
            box(0, .026, z, larg, prof - .012, z + .022, cor)
        for z in (.08, alt - .02):                                              # trilhos
            box(0, 0, z, larg, .026, z + .02, PRETO)
        for k in range(1, modulos, 2):
            box(k * w - .012, .004, .10, (k + 1) * w, .022, alt - .02, cor)
            u = k * w + .03
            box(u, -.008, .95, u + .016, .004, 1.30, PRETO)


def estante_mosaico(x, y, frente="S", larg=1.90, prof=.18, alt=None, cor=CASTANHO, portas=(2, 4),
                    padrao=((1, 2, 3), (3, 1, 2), (2, 3, 1), (1, 2, 3)), rotulo="ARMÁRIO", nome="Armario"):
    """estante rasa com nichos de alturas variadas. padrao: um grupo por módulo (da esquerda para a direita de quem
    olha); em cada grupo, de cima para baixo, em quantas partes iguais cada bloco é dividido. portas: os módulos
    (contando de 1) que têm porta de abrir; as prateleiras existem atrás delas também"""
    alt = P["H"] if alt is None else alt
    n = len(padrao)
    w = larg / n
    with movel(nome, x, y, larg, prof, frente, rotulo):
        box(0, .03, 0, larg, prof, .08, PRETO)
        box(0, prof - .012, .08, larg, prof, alt, cor)                          # fundo
        for k in range(n + 1):                                                  # divisórias
            u = min(max(k * w - .009, 0), larg - .018)
            box(u, .022, .08, u + .018, prof - .012, alt, cor)
        parte("Rodapé", larg, .08, prof - .03)
        for k, blocos in enumerate(padrao):
            for partes_ in blocos:
                parte(f"Nicho do módulo {k + 1}", w - .018, (alt - .102) / len(blocos) / partes_ - .02, prof - .034, partes_)
            if k + 1 in portas:
                parte("Porta de abrir", w - .008, alt - .084, .018)
            porta = k + 1 in portas
            frente_y = .022 if porta else 0
            bloco = (alt - .08 - .022) / len(blocos)
            for i, partes in enumerate(blocos):
                base = .08 + bloco * (len(blocos) - 1 - i)
                box(k * w, frente_y, base, (k + 1) * w, prof - .012, base + .022, cor)            # piso do bloco
                for j in range(1, partes):
                    z = base + bloco * j / partes
                    box(k * w, frente_y, z, (k + 1) * w, prof - .012, z + .018, cor)
            box(k * w, frente_y, alt - .022, (k + 1) * w, prof - .012, alt, cor)                  # tampo
            if porta:
                box(k * w + .004, .002, .08, (k + 1) * w - .004, .02, alt - .004, cor)
                u = k * w + (w - .05 if k % 2 == 0 else .038)
                box(u, -.01, .95, u + .012, .002, 1.30, PRETO)


def guarda_roupa(x, y, frente="S", larg=1.60, prof=.60, alt=None, cor=MADEIRA, rotulo="GUARDA-ROUPA"):
    armario(x, y, frente, larg, prof, alt, cor, rotulo, "Guarda-roupa")


def armario_aereo(x, y, frente="S", larg=1.20, prof=.35, z0=1.50, cor=MAD_CLARA, nome="Armario aereo", corpo=OFFWHITE):
    with movel(nome, x, y, larg, prof, frente, ""):
        box(0, .018, z0, larg, prof, P["H"], corpo)
        parte("Caixa", larg, P["H"] - z0, prof - .018)
        _portas_de_frente(larg, z0 + .005, P["H"] - .005, cor, z0 + .05)


def sofa(x, y, frente="S", larg=1.60, prof=.85, rotulo="SOFÁ"):
    with movel("Sofa", x, y, larg, prof, frente, rotulo):
        for px in (.05, larg - .05):
            for py in (.05, prof - .05):
                disco(px, py, 0, .12, .04, PRETO)
        parte("Assento (almofada)", (larg - .28) / 2, .16, prof - .21, 2)
        parte("Altura do assento", larg, .44, prof)
        parte("Encosto", larg, .53, .20)
        parte("Braço", .14, .33, prof - .18, 2)
        parte("Pés", .04, .12, .04, 4)
        arred(0, 0, .12, larg, prof, .29, ESTOFADO, .025)
        arred(0, prof - .20, .27, larg, prof, .80, ESTOFADO, .06)
        for a in (0, larg - .14):
            arred(a, 0, .27, a + .14, prof - .18, .60, ESTOFADO, .055)
        w = (larg - .28) / 2
        for k in range(2):
            a = .14 + k * w
            arred(a, .01, .28, a + w, prof - .20, .44, ALMOFADA, .05)
            arred(a + .01, prof - .35, .43, a + w - .01, prof - .15, .77, ALMOFADA, .07)
        arred(.17, prof - .48, .44, .53, prof - .34, .72, MOSTARDA, .06)


def tv(x, y, frente="S", larg=.98, z=.85):
    """painel na parede; o fundo (prof 0,08) encosta na parede"""
    with movel("TV", x, y, larg, .08, frente, "TV"):
        alt = larg * .58
        box(0, .004, z, larg, .05, z + alt, PRETO)
        box(.008, 0, z + .008, larg - .008, .004, z + alt - .008, TELA)
        box(larg / 2 - .1, .05, z + .15, larg / 2 + .1, .08, z + .35, ACO)


def suporte_tv(x, y):
    """braço articulado: placa na parede à direita (+x) e braço até as costas da TV (ocupa 0,75 x 0,32)"""
    with movel("Suporte de TV", x, y, .746, .32, "S", ""):
        box(.72, .17, 1.00, .746, .32, 1.28, ACO)                  # placa na parede
        cil((.73, .24, 1.14), (.48, 0, 1.14), .045, PRETO)         # primeiro braço
        cil((.48, 0, 1.14), (0, .01, 1.14), .045, PRETO)           # segundo braço, até a TV
        disco(.48, 0, 1.10, 1.18, .07, ACO)                        # articulação


def tapete(x, y, larg=1.60, prof=1.20):
    with movel("Tapete", x, y, larg, prof, "S", ""):
        arred(0, 0, 0, larg, prof, .012, TAPETE, .005)


def mesa(x, y, frente="S", larg=1.20, prof=.60, alt=.75, rotulo="MESA", cor=MADEIRA):
    with movel("Mesa", x, y, larg, prof, frente, rotulo):
        box(0, 0, alt - .03, larg, prof, alt, cor)
        parte("Tampo", larg, .03, prof)
        parte("Vão livre embaixo", larg - .16, alt - .03, prof)
        for px in (.06, larg - .06):
            for py in (.05, prof - .05):
                cil((px, py, 0), (px, py, alt - .03), .04, PRETO)
            cil((px, .05, .15), (px, prof - .05, .15), .028, PRETO)


def cadeira(x, y, frente="S", rotulo=""):
    """o encosto fica no fundo"""
    with movel("Cadeira", x, y, .40, .40, frente, rotulo):
        for px in (.025, .375):
            for py in (.025, .375):
                cil((px, py, 0), (px, py, .43), .025, PRETO)
            cil((px, .375, .43), (px, .375, .85), .025, PRETO)
        box(0, 0, .43, .40, .40, .46, MADEIRA)
        box(.02, .363, .70, .38, .387, .83, MADEIRA)


def cadeira_escritorio(x, y, frente="S", rotulo="CADEIRA"):
    with movel("Cadeira de escritorio", x, y, .50, .50, frente, rotulo):
        for k in range(5):
            a = math.radians(72 * k + 20)
            px, py = .25 + .22 * math.cos(a), .25 + .22 * math.sin(a)
            cil((.25, .25, .08), (px, py, .055), .032, PRETO)
            disco(px, py, 0, .055, .045, PRETO)
        disco(.25, .25, .08, .43, .05, INOX)
        arred(.02, .03, .43, .48, .47, .51, ESTOFADO, .03)
        box(.22, .45, .47, .28, .48, .68, PRETO)
        arred(.04, .44, .60, .46, .50, 1.05, ESTOFADO, .025)


def balcao(x, y, frente="S", larg=1.40, prof=.40, alt=1.05, rotulo="BALCÃO", cor=None):
    """o lado ripado é o fundo (o oposto de `frente`): vire-o para a sala e ponha os bancos do lado aberto"""
    with movel("Balcao", x, y, larg, prof, frente, rotulo):
        box(0, 0, alt - .04, larg, prof, alt, cor or MADEIRA)
        parte("Tampo", larg, .04, prof)
        parte("Painel ripado", larg - .11, alt - .18, .02)
        parte("Pés", .035, alt - .04, .035, 4)
        for px in (.02, larg - .055):
            for py in (.01, prof - .045):
                box(px, py, 0, px + .035, py + .035, alt - .04, PRETO)
        box(.055, prof - .03, .10, larg - .055, prof - .01, alt - .08, cor or GRAFITE)
        u = .07
        while u < larg - .06:
            cil((u, prof - .033, .10), (u, prof - .033, alt - .08), .022, cor or GRAFITE)
            u += .055


def banqueta(x, y, rotulo="BANCO"):
    with movel("Banqueta", x, y, .34, .34, "S", rotulo):
        for dx in (-.11, .11):
            for dy in (-.11, .11):
                cil((.17 + dx * 1.2, .17 + dy * 1.2, 0), (.17 + dx * .8, .17 + dy * .8, .72), .025, PRETO)
        disco(.17, .17, .72, .76, .34, MADEIRA)


def geladeira(x, y, frente="S", larg=.60, prof=.68, alt=1.70):
    with movel("Geladeira", x, y, larg, prof, frente, "GELADEIRA"):
        arred(0, .06, .05, larg, prof, alt, "#aeb3b8", .012)
        arred(0, .02, .07, larg, .06, alt * .70, INOX, .012)
        arred(0, .02, alt * .71, larg, .06, alt - .01, INOX, .012)
        for z0, z1 in ((.72, 1.12), (alt * .75, alt * .91)):
            cil((larg - .06, .006, z0), (larg - .06, .006, z1), .012, ACO)


def bancada_cozinha(x, y, frente="S", larg=1.80, prof=.56, cuba=True, cooktop=True, azulejo=True, cor=None):
    """cuba à esquerda e cooktop à direita, olhando de frente"""
    with movel("Bancada", x, y, larg, prof, frente, "BANCADA"):
        portas_ = max(1, round(larg / .47))
        parte("Porta do gabinete", larg / portas_ - .008, .745, .018, portas_)
        parte("Puxador", .20, .015, .022, portas_)
        parte("Rodapé", larg, .10, prof - .07)
        parte("Gabinete (sem o tampo)", larg, .87, prof - .02)
        parte("Tampo de granito", larg, .03, prof)
        parte("Rodabanca", larg, .08, .012)
        if azulejo:
            parte("Azulejo acima da rodabanca", larg, .52, .006)
        if cuba:
            parte("Cuba", .48, .01, .38)
        if cooktop:
            parte("Cooktop", .58, .01, prof - .08)
        box(0, .05, 0, larg, prof - .02, .10, PRETO)
        box(0, .02, .10, larg, prof, .86, cor or GRAFITE)
        n = max(1, round(larg / .47))
        for k in range(n):
            a = k * larg / n
            box(a + .004, 0, .11, a + larg / n - .004, .02, .855, cor or "#54575d")
            box(a + larg / n / 2 - .1, -.022, .77, a + larg / n / 2 + .1, 0, .785, INOX)
        box(0, 0, .87, larg, prof, .90, GRANITO)
        box(0, prof - .012, .90, larg, prof, .98, GRANITO)
        if azulejo:
            box(0, prof - .006, .98, larg, prof, 1.50, ACABAMENTOS["azulejo"])
        if cuba:
            box(.12, .09, .90, .60, .47, .908, INOX)
            box(.15, .12, .908, .57, .39, .910, "#83898f")
            disco(.36, prof - .08, .91, 1.18, .035, PRETO)
            cil((.36, prof - .08, 1.17), (.36, prof - .25, 1.17), .028, PRETO)
        if cooktop:
            box(larg - .66, .05, .90, larg - .08, prof - .03, .908, VITRO)
            for a in (larg - .52, larg - .22):
                for b in (.17, .38):
                    disco(a, b, .908, .918, .13, ACO)
                    disco(a, b, .918, .928, .07, PRETO)


def vaso_sanitario(x, y, frente="S", rotulo="VASO"):
    """caixa acoplada no fundo"""
    with movel("Vaso sanitario", x, y, .38, .64, frente, rotulo):
        arred(0, .45, .38, .38, .64, .78, BRANCO, .025)
        arred(.09, .22, 0, .29, .48, .27, BRANCO, .05)
        arred(.07, .18, .26, .31, .46, .39, BRANCO, .05)
        disco(.19, .17, .26, .39, .34, BRANCO)
        disco(.19, .19, .39, .41, .34, OFFWHITE)


def lavatorio(x, y, frente="S", larg=.45, prof=.35, rotulo="LAVAT."):
    with movel("Lavatorio", x, y, larg, prof, frente, rotulo):
        for px in (.02, larg - .045):
            for py in (.02, prof - .045):
                box(px, py, 0, px + .025, py + .025, .78, PRETO)
        box(0, 0, .78, larg, prof, .82, MADEIRA)
        parte("Bancada", larg, .04, prof)
        parte("Prateleira inferior", larg - .04, .03, prof - .04)
        parte("Cuba de apoio (diâmetro)", .28, .10, .28)
        parte("Espelho redondo (diâmetro)", .50, .50, .024)
        box(.02, .02, .30, larg - .02, prof - .02, .33, MADEIRA)
        disco(larg / 2, prof / 2, .82, .92, .28, BRANCO)
        disco(larg / 2, prof / 2, .92, .922, .23, VIDRO)
        cil((larg / 2, prof - .05, .82), (larg / 2, prof - .05, 1.08), .025, PRETO)
        cil((larg / 2, prof - .05, 1.07), (larg / 2, prof - .15, 1.07), .022, PRETO)
        cil((larg / 2, prof, 1.50), (larg / 2, prof - .02, 1.50), .50, PRETO)
        cil((larg / 2, prof - .02, 1.50), (larg / 2, prof - .024, 1.50), .46, ESPELHO)


def box_chuveiro(x, y, frente="S", larg=.90, prof=.80):
    """vidro na frente, chuveiro no fundo"""
    with movel("Box", x, y, larg, prof, frente, "BOX"):
        box(0, 0, 0, larg, .03, .04, PRETO)
        parte("Folha de vidro", larg / 2, 1.91, .012, 2)
        parte("Altura do chuveiro", .20, 2.15, .33)
        box(.02, .009, .04, larg - .02, .021, 1.95, VIDRO, .28)
        for a in (0, larg / 2, larg - .03):
            box(a, 0, 0, a + .03, .03, 1.95, PRETO)
        box(0, 0, 1.92, larg, .03, 1.95, PRETO)
        disco(larg / 2, prof / 2, 0, .006, .10, INOX)
        cil((larg / 2, prof - .03, 1.05), (larg / 2, prof - .03, 2.15), .022, PRETO)
        cil((larg / 2, prof - .03, 2.15), (larg / 2, prof - .33, 2.15), .020, PRETO)
        disco(larg / 2, prof - .33, 2.11, 2.14, .20, PRETO)


def lavadora(x, y, frente="S"):
    with movel("Lavadora", x, y, .60, .65, frente, "LAVADORA"):
        arred(0, .02, 0, .60, .65, .90, OFFWHITE, .02)
        cil((.30, .02, .42), (.30, .005, .42), .40, ACO)
        cil((.30, .005, .42), (.30, 0, .42), .30, "#6f8797")
        box(.04, .01, .77, .56, .02, .87, GRAFITE)


def tanque(x, y, frente="S", larg=.50, prof=.45):
    with movel("Tanque", x, y, larg, prof, frente, "TANQUE"):
        box(.02, .02, 0, larg - .02, prof - .02, .66, OFFWHITE)
        arred(0, 0, .66, larg, prof, .86, BRANCO, .02)
        box(.05, .05, .86, larg - .05, prof - .09, .862, "#b7cad2")
        disco(larg / 2, prof - .04, .86, 1.05, .03, PRETO)
        cil((larg / 2, prof - .04, 1.04), (larg / 2, prof - .17, 1.04), .025, PRETO)


def calistenia(x, y):
    """torre com barra fixa, escada de parede e paralelas de mergulho (ocupa 0,50 x 1,10, 2,15 de altura)"""
    with movel("Torre de calistenia", x, y, .50, 1.10, "S", "CALISTENIA"):
        for py in (.05, 1.05):
            box(0, py - .025, 0, .05, py + .025, 2.15, PRETO)                # coluna
            box(0, py - .03, 0, .50, py + .03, .04, PRETO)                   # pé
            cil((.05, py, 2.10), (.50, py, 2.10), .045, PRETO)               # braço da barra fixa
            cil((.05, py, 1.80), (.44, py, 2.10), .030, PRETO)               # mão francesa
        cil((.50, 0, 2.10), (.50, 1.10, 2.10), .035, INOX)                   # barra fixa
        for py in (.22, .88):                                                # paralelas
            cil((.03, py, 1.15), (.47, py, 1.15), .042, PRETO)
            cil((.23, py, 1.15), (.47, py, 1.15), .048, MAD_ESC)             # pegada
            cil((.03, py, .85), (.30, py, 1.14), .028, PRETO)
        for z in (.45, 1.15, 1.55, 2.00):
            cil((.025, .05, z), (.025, 1.05, z), .035, PRETO)


def barras_apoio(x, y):
    """par de barras baixas para flexão (ocupa 0,32 x 0,44)"""
    with movel("Barras de apoio", x, y, .32, .44, "S", "APOIOS"):
        for py in (.07, .37):
            cil((0, py, .14), (.32, py, .14), .032, INOX)
            for px in (.03, .29):
                cil((px, py, .005), (px, py, .14), .028, PRETO)
                cil((px, py - .07, .02), (px, py + .07, .02), .028, PRETO)


def remo(x, y):
    """remo ergométrico: trilho, assento, pedaleiras, volante, monitor e puxador (ocupa 2,00 x 0,48)"""
    with movel("Remo", x, y, 2.00, .48, "S", "REMO"):
        c = .24                                                              # eixo do aparelho
        for px in (.02, 1.92):
            cil((px, c - .24, .04), (px, c + .24, .04), .06, PRETO)          # pés
        box(.02, c - .045, .28, 1.49, c + .045, .34, INOX)                   # trilho
        box(0, c - .04, .04, .06, c + .04, .28, PRETO)
        box(.59, c - .14, .37, .87, c + .14, .45, PRETO)                     # assento
        box(.64, c - .09, .34, .82, c + .09, .37, ACO)
        box(1.44, c - .06, .04, 1.56, c + .06, .55, PRETO)
        for lado in (-1, 1):                                                 # pedaleiras
            box(1.32, c + lado * .08 - .065, .22, 1.46, c + lado * .08 + .065, .42, ACO)
        cil((1.72, c - .10, .40), (1.72, c + .10, .40), .54, PRETO)          # volante
        cil((1.72, c - .112, .40), (1.72, c + .112, .40), .22, ACO)
        cil((1.56, c, .20), (1.92, c, .08), .05, PRETO)
        cil((1.59, c, .62), (1.36, c, .88), .035, PRETO)                     # haste do monitor
        box(1.31, c - .09, .86, 1.35, c + .09, 1.02, GRAFITE)                # monitor
        cil((1.34, c - .22, .60), (1.34, c + .22, .60), .030, PRETO)         # puxador
        cil((1.34, c, .60), (1.59, c, .52), .008, PRETO)                     # corrente


def planta_vaso(x, y):
    with movel("Vaso de planta", x, y, .32, .32, "S", ""):
        disco(.16, .16, 0, .34, .28, GRAFITE)
        disco(.16, .16, .34, .36, .25, MAD_ESC)
        rnd = random.Random(11)
        for _ in range(9):
            ang, alc = rnd.uniform(0, 6.283), rnd.uniform(.03, .15)
            topo = (.16 + alc * math.cos(ang), .16 + alc * math.sin(ang), rnd.uniform(.62, 1.15))
            cil((.16, .16, .36), topo, .008, "#3f5a35")
            for _ in range(5):
                t = rnd.uniform(.45, 1.05)
                c = [.16 + (topo[0] - .16) * t + rnd.uniform(-.04, .04),
                     .16 + (topo[1] - .16) * t + rnd.uniform(-.04, .04), .36 + (topo[2] - .36) * t]
                n = [rnd.uniform(-.8, .8), rnd.uniform(-.8, .8), rnd.uniform(.3, 1)]
                m = math.sqrt(sum(v * v for v in n))
                cil(c, [c[i] + n[i] / m * .002 for i in range(3)], rnd.uniform(.065, .11),
                    rnd.choice(["#4a7040", "#3c5f36", "#5c8250"]))


def bloco(nome, x, y, larg, prof, alt, frente="S", cor=MADEIRA, z0=0, rotulo=None):
    """qualquer coisa que não esteja no catálogo"""
    with movel(nome, x, y, larg, prof, frente, rotulo):
        box(0, 0, z0, larg, prof, z0 + alt, cor)


# ------------------------------------------------------------------ saída
def _encoberto(olho, alvo, folga=.1):
    """quantas peças altas (do chão até perto do teto) estão coladas na câmera ou entre ela e o alvo"""
    n = 0
    for c in P["corpos"]:
        if c["op"] < 1 or c["z1"] - c["z0"] < 1.8:
            continue
        g = c["geo"]
        xs, ys = (([g[0] - g[2], g[0] + g[2]], [g[1] - g[2], g[1] + g[2]]) if c["forma"] == "circ"
                  else ([q[0] for q in g], [q[1] for q in g]))
        entra, sai = 0.0, 1.0
        for a, b, mn, mx in ((olho[0], alvo[0], min(xs), max(xs)), (olho[1], alvo[1], min(ys), max(ys)),
                             (olho[2], alvo[2], c["z0"], c["z1"])):
            mn, mx, d = mn - folga, mx + folga, b - a
            if abs(d) < 1e-9:
                if not mn <= a <= mx:
                    break
                continue
            u, v = sorted(((mn - a) / d, (mx - a) / d))
            entra, sai = max(entra, u), min(sai, v)
            if entra >= sai:
                break
        else:
            n += 1
    return n


def _fotos_padrao():
    xs = [v for r in P["paredes"] for v in (r[0], r[2])]
    ys = [v for r in P["paredes"] for v in (r[1], r[3])]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    t = max(max(xs) - min(xs), max(ys) - min(ys))
    foto("geral", (cx - t * .6, cy - t * 1.0, t * 1.5), (cx, cy, .3), .6, True)
    foto("geral_2", (cx + t * .6, cy + t * 1.0, t * 1.5), (cx, cy, .3), .6, True)
    foto("geral_topo", (cx, cy - .01, t * 2.1), (cx, cy, 0), .6, True)
    altos = [(m["x"], m["y"], m["x"] + m["w"], m["y"] + m["d"]) for n, m in P["moveis"].items()
             if not n.startswith("Tapete")]
    usados = set()
    for c in P["comodos"]:
        x0, y0, x1, y1 = c["r"]
        cantos = [(x0 + .2, y0 + .2), (x1 - .2, y1 - .2), (x1 - .2, y0 + .2), (x0 + .2, y1 - .2)]
        # o melhor canto: sem parede (ou armário alto) na frente da câmera e, depois, fora de cima dos móveis
        alvo = ((x0 + x1) / 2, (y0 + y1) / 2, .75)
        ex, ey = min(cantos, key=lambda p: (_encoberto((*p, 1.95), alvo),
                                            sum(r[0] < p[0] < r[2] and r[1] < p[1] < r[3] for r in altos)))
        nome = "dentro_" + "".join(ch if ch.isascii() and ch.isalnum() else "_" for ch in c["nome"].lower())
        base, k = nome, 2
        while nome in usados:                  # dois "Quarto": dentro_quarto e dentro_quarto_2
            nome, k = f"{base}_{k}", k + 1
        usados.add(nome)
        foto(nome, (ex, ey, 1.95), alvo, 1.35)


def gerar(saida):
    """monta a arquitetura e grava projeto.json (ou maquete.json quando CORTE estiver definido)"""
    _arquitetura()
    if not P["fotos"]:
        _fotos_padrao()
    cmds = P["commands"]
    for (cor, op), corpos in P["cores"].items():
        p = {"bodies": corpos, "color": cor}
        if op < 1:
            p["opacity"] = op
        pbr = {INOX: (.9, .28), ACO: (.85, .35), "#aeb3b8": (.9, .35), ESPELHO: (1.0, .045), TELA: (0, .08),
               VITRO: (0, .05), PRETO: (.3, .4), BRANCO: (0, .18), GRAFITE: (0, .5), OFFWHITE: (0, .45)}.get(cor)
        if cor == ESPELHO:
            p["color"] = "#e8eef0"
        if pbr and op >= 1:
            p["pbr"] = {"metallic": pbr[0], "roughness": pbr[1], "dielectric_ior": 1.5}
        cmds.append({"command": "appearance.assign", "params": p})
    for nome, corpos in P["grupos"].items():
        fixo = nome in ("Paredes", "Pisos", "Janelas", "Rodapes") or nome.startswith("Porta ")
        cmds.append({"command": "component.create", "params": {"name": nome, "grounded": fixo, "activate": False}})
        cmds.append({"command": "component.move_bodies", "params": {"bodies": corpos, "component": nome}})
    arq = "maquete.json" if P["corte"] < 99 else "projeto.json"
    dados = {k: P[k] for k in ("nome", "H", "HP", "paredes", "vaos", "comodos", "paineis", "portas", "janelas", "fotos",
                               "corpos", "moveis", "partes", "commands")}
    Path(saida).mkdir(parents=True, exist_ok=True)
    (Path(saida) / arq).write_text(json.dumps(dados), encoding="utf-8")
    return len(cmds), P["n"]
