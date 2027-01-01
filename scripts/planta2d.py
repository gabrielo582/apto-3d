"""Desenha as plantas 2D no CADCraft a partir de projeto.json.
Uso: python planta2d.py <pasta_saida> mobiliada|medidas
mobiliada -> planta_mobiliada          (móveis com nomes, sem medidas)
medidas   -> planta_medidas_paredes    (só paredes, com cotas e área de cada cômodo)
             planta_medidas_moveis     (móveis com largura x profundidade)"""
import json, sys
from pathlib import Path
from ferramentas import MCP


class Desenho:
    def __init__(self, dados, saida):
        self.d = dados
        self.cad = MCP("cadcraft", pastas=[saida])
        self.cad.tool("new_drawing")

    def ex(self, comando, **params):
        t = self.cad.tool("execute", command=comando, params=params)
        return json.loads(t) if t.startswith(("{", "[")) else t

    def ultimo(self, r):
        return r.get("handle") or (r.get("handles") or r.get("created"))[-1]

    def camada(self, nome):
        self.ex("layer.new", name=nome)
        self.ex("layer.current", name=nome)

    def cor(self, hexa):
        self.ex("color", color=",".join(str(int(hexa[i:i + 2], 16)) for i in (1, 3, 5)))

    def linha(self, pontos, fechada=False):
        return self.ultimo(self.ex("pline", vertices=[list(p) for p in pontos], closed=fechada, width=0))

    def texto(self, x, y, t, h, giro=0, justify="MC"):
        self.ex("text", at=[x, y], text=t, height=h, rotation=giro, justify=justify)

    def preenchido(self, forma, geo, cor, borda=True):
        self.cor(cor)

        def contorno():
            if forma == "circ":
                return self.ultimo(self.ex("circle", center=geo[:2], radius=geo[2]))
            return self.linha(geo, True)
        h = contorno()
        pintado = self.ex("hatch", handles=[h], pattern="SOLID")
        # o CADCraft cria hachuras atrás do que já existe: trazer para a frente ou o preenchimento some
        self.ex("draworder", handles=[self.ultimo(pintado)], order="front")
        if borda:
            self.cor("#" + "".join(f"{int(int(cor[i:i + 2], 16) * .5):02x}" for i in (1, 3, 5)))
            contorno()
        self.ex("erase", handles=[h])

    def ret(self, x0, y0, x1, y1, cor, borda=False):
        self.preenchido("pol", [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], cor, borda)

    # -------------------------------------------------------------- partes da planta
    def pisos(self):
        self.camada("Pisos")
        tons = {"madeira": "#e8d8c4", "porcelanato": "#e6e4df", "borracha": "#c9cacd"}
        for c in self.d["comodos"]:
            self.ret(*c["r"], tons[c["piso"]])

    def paredes(self):
        self.camada("Paredes")
        vaos = self.d["vaos"]
        for r in self.d["paredes"]:
            xs = sorted({round(v, 4) for q in [r] + vaos for v in (q[0], q[2]) if r[0] <= v <= r[2]})
            ys = sorted({round(v, 4) for q in [r] + vaos for v in (q[1], q[3]) if r[1] <= v <= r[3]})
            for y0, y1 in zip(ys, ys[1:]):
                for x0, x1 in zip(xs, xs[1:]):
                    xm, ym = (x0 + x1) / 2, (y0 + y1) / 2
                    if not any(v[0] < xm < v[2] and v[1] < ym < v[3] for v in vaos):
                        self.ret(x0, y0, x1, y1, "#4a4a4a")

    def janelas(self):
        self.camada("Janelas")
        self.cor("#1f6fa5")
        for j in self.d["janelas"]:
            x0, y0, x1, y1 = j["r"]
            self.linha([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], True)
            if x1 - x0 > y1 - y0:
                self.linha([(x0, (y0 + y1) / 2), (x1, (y0 + y1) / 2)])
            else:
                self.linha([((x0 + x1) / 2, y0), ((x0 + x1) / 2, y1)])

    def portas(self):
        self.camada("Portas")
        for p in self.d["portas"]:
            x0, y0, x1, y1 = p["r"]
            deitada = x1 - x0 > y1 - y0
            a, b = (x0, x1) if deitada else (y0, y1)
            larg = b - a
            pt = (lambda u, v: (u, v)) if deitada else (lambda u, v: (v, u))
            meio = (y0 + y1) / 2 if deitada else (x0 + x1) / 2
            self.cor("#8a5a36")
            if p["tipo"] == "abrir":
                sinal = 1 if p["abre"] in ("N", "L") else -1
                face = (y1 if sinal > 0 else y0) if deitada else (x1 if sinal > 0 else x0)
                eixo, ponta = (a, b) if p["dobradica"] == "inicio" else (b, a)
                self.linha([pt(eixo, face), pt(eixo, face + sinal * larg)])
                c = pt(eixo, face)
                p1, p2 = pt(ponta, face), pt(eixo, face + sinal * larg)
                # o arco do CADCraft vai no sentido anti-horário: ordenar as duas pontas
                cruz = (p1[0] - c[0]) * (p2[1] - c[1]) - (p1[1] - c[1]) * (p2[0] - c[0])
                ini, fim = (p1, p2) if cruz > 0 else (p2, p1)
                self.ex("arc", start=list(ini), center=list(c), end=list(fim))
            elif p["tipo"] in ("correr", "vidro"):
                m = (a + b) / 2
                self.linha([pt(a, meio - .015), pt(m + .05, meio - .015)])
                self.linha([pt(m - .05, meio + .015), pt(b, meio + .015)])
            elif p["tipo"] == "sanfona":
                self.linha([pt(a + larg * k / 8, meio + (.05 if k % 2 else -.05)) for k in range(9)])

    def moveis(self):
        self.camada("Moveis")
        grupos = self.d["moveis"]
        # visto de cima, de baixo para cima; itens suspensos (z0 >= 1,35 m) ficam de fora
        for c in sorted((c for c in self.d["corpos"] if c["grupo"] in grupos and c["z0"] < 1.35),
                        key=lambda c: c["z1"]):
            self.preenchido(c["forma"], c["geo"], c["cor"])

    def rotulo(self, x, y, linhas, larg, prof):
        """texto com fundo claro, do tamanho que couber no móvel; gira se o móvel for comprido em y"""
        giro = 90 if prof > larg * 1.3 else 0
        comp, alt_disp = (prof, larg) if giro else (larg, prof)
        maior = max(map(len, linhas))
        h = max(.045, min(.085, comp / (maior * .8 + .5), alt_disp / (len(linhas) * 1.45 + .4)))
        w, a = maior * h * .8 + .04, len(linhas) * h * 1.45 + .02
        if giro:
            w, a = a, w
        self.ret(x - w / 2, y - a / 2, x + w / 2, y + a / 2, "#faf9f6")
        self.cor("#1e1e1e")
        for i, t in enumerate(linhas):
            d = ((len(linhas) - 1) / 2 - i) * h * 1.45
            self.texto(x - d if giro else x, y if giro else y + d, t, h, giro)

    def rotulos_moveis(self, com_medidas):
        self.camada("Textos")
        for m in self.d["moveis"].values():
            if not m["rotulo"]:
                continue
            linhas = [m["rotulo"]]
            if com_medidas:
                linhas.append(f"{m['w']:.2f} x {m['d']:.2f}".replace(".", ","))
            self.rotulo(m["x"] + m["w"] / 2, m["y"] + m["d"] / 2, linhas, m["w"], m["d"])

    def nomes_comodos(self, com_area):
        self.camada("Comodos")
        for c in self.d["comodos"]:
            x0, y0, x1, y1 = c["r"]
            w, d = x1 - x0, y1 - y0
            h = max(.06, min(.13, w / (len(c["nome"]) * .8 + 1)))
            linhas = [c["nome"].upper()]
            if com_area:
                linhas += [f"{w:.2f} x {d:.2f} m".replace(".", ","), f"{w * d:.2f} m²".replace(".", ",")]
            x, y = (x0 + x1) / 2, (y0 + y1) / 2
            self.cor("#1e1e1e")
            for i, t in enumerate(linhas):
                self.texto(x, y + ((len(linhas) - 1) / 2 - i) * h * 1.5, t, h if i == 0 else h * .8)

    def limites(self):
        xs = [v for r in self.d["paredes"] for v in (r[0], r[2])]
        ys = [v for r in self.d["paredes"] for v in (r[1], r[3])]
        return min(xs), min(ys), max(xs), max(ys)

    def cota(self, p1, p2, at):
        h = self.ultimo(self.ex("dimlinear", p1=list(p1), p2=list(p2), at=list(at)))
        self.ex("dimoverride", handles=[h], DIMTXT=.11, DIMASZ=.09, DIMEXE=.05, DIMEXO=.04, DIMGAP=.03,
                DIMDEC=2, DIMDSEP=",", DIMSCALE=1, DIMTAD=1)

    def cotas(self):
        """cadeia de cotas internas por fora (embaixo e à esquerda) e totais"""
        self.camada("Cotas")
        self.cor("#b23b2e")
        x0, y0, x1, y1 = self.limites()
        xs = sorted({round(v, 3) for c in self.d["comodos"] for v in (c["r"][0], c["r"][2])} | {x0, x1})
        ys = sorted({round(v, 3) for c in self.d["comodos"] for v in (c["r"][1], c["r"][3])} | {y0, y1})
        for a, b in zip(xs, xs[1:]):
            if b - a > .25:
                self.cota((a, y0), (b, y0), ((a + b) / 2, y0 - .35))
        for a, b in zip(ys, ys[1:]):
            if b - a > .25:
                self.cota((x0, a), (x0, b), (x0 - .35, (a + b) / 2))
        self.cota((x0, y0), (x1, y0), ((x0 + x1) / 2, y0 - .75))
        self.cota((x0, y0), (x0, y1), (x0 - .75, (y0 + y1) / 2))
        # largura das portas e janelas
        self.cor("#1f6fa5")
        for r in [p["r"] for p in self.d["portas"]] + [j["r"] for j in self.d["janelas"]]:
            a, b, c, d = r
            if c - a > d - b:
                self.texto((a + c) / 2, d + .08, f"{c - a:.2f}".replace(".", ","), .08)
            else:
                self.texto(c + .08, (b + d) / 2, f"{d - b:.2f}".replace(".", ","), .08, 90)

    def salvar(self, base, titulo):
        x0, y0, x1, y1 = self.limites()
        self.camada("Titulo")
        self.cor("#1e1e1e")
        self.texto((x0 + x1) / 2, y1 + .45, titulo, .16)
        janela = [[x0 - 1.35, y0 - 1.1], [x1 + .5, y1 + .8]]
        largura = 1600
        self.ex("color", color="ByLayer")
        self.cad.tool("save", path=str(base) + ".dxf")
        self.cad.tool("render", path=str(base) + ".png", window=janela, width=largura, background="white")
        self.cad.fechar()
        print("ok", Path(base).name)


def main(saida, modo):
    saida = Path(saida).resolve()
    dados = json.loads((saida / "projeto.json").read_text(encoding="utf-8"))
    nome = dados["nome"]
    import apto_api, banco
    apto_api.carregar(banco.localizar(saida)[0])
    Classe = apto_api.PLANTA2D or Desenho
    if modo == "mobiliada":
        d = Classe(dados, saida)
        d.pisos(); d.moveis(); d.paredes(); d.janelas(); d.portas(); d.nomes_comodos(False); d.rotulos_moveis(False)
        d.salvar(saida / "planta_mobiliada", f"{nome} - planta mobiliada")
    elif modo == "medidas":
        d = Classe(dados, saida)
        d.pisos(); d.paredes(); d.janelas(); d.portas(); d.nomes_comodos(True); d.cotas()
        d.salvar(saida / "planta_medidas_paredes", f"{nome} - medidas (m)")
        d = Classe(dados, saida)
        d.pisos(); d.moveis(); d.paredes(); d.janelas(); d.portas(); d.rotulos_moveis(True); d.cotas()
        d.salvar(saida / "planta_medidas_moveis", f"{nome} - móveis e medidas (m)")
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main(*sys.argv[1:3])
