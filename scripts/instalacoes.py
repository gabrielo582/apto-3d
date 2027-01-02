"""Planos de iluminação, elétrica e climatização: pontos no banco e o desenho de cada planta (aba Ambientes).

Uso: python instalacoes.py listar <saida> [plano]
     python instalacoes.py propor <saida> <iluminacao|eletrica>     sugestão inicial, só se o plano estiver vazio
     python instalacoes.py gravar <saida> pontos.json               [{"plano","tipo","comodo","x","y",...}]
     python instalacoes.py remover <saida> <id> [<id> ...]
     python instalacoes.py conforto <saida> conforto.json          [{"comodo","temp_min","temp_max","funcionamento"}]
     python instalacoes.py tensao <saida> 127|220                  em todas as tomadas ainda sem tensão
x e y são metros na planta (os mesmos da descrição). situacao: "existente" (a construtora entrega) ou "novo"."""
import html, json, sys, unicodedata
from datetime import datetime
from pathlib import Path

import banco

e = html.escape
PLANOS = {"iluminacao": "Iluminação", "eletrica": "Elétrica", "climatizacao": "Climatização"}
# plano -> tipo -> (rótulo, símbolo, cor, altura sugerida em m)
TIPOS = {
    "iluminacao": {"plafon": ("Plafon", "plafon", "#f2c14e", None), "pendente": ("Pendente", "pendente", "#f2c14e", 1.62),
                   "spot": ("Spot", "spot", "#ffffff", None), "fita": ("Fita de LED", "fita", "#e8a016", 1.5),
                   "arandela": ("Arandela", "meio", "#c5a15a", 1.75), "abajur": ("Abajur", "quadrado", "#c27a5b", 0.75),
                   "outro": ("Outra luz", "spot", "#c9c4b8", None)},
    "eletrica": {"tomada": ("Tomada", "tomada", "#2f6f9f", .3),
                 "interruptor": ("Interruptor", "interruptor", "#3f7d4e", 1.1), "chuveiro": ("Chuveiro", "raio", "#b23b3b", 2.1),
                 "rede": ("Rede ou TV", "rede", "#7a5aa6", .3), "quadro": ("Quadro de luz", "quadro", "#555555", 1.6),
                 "outro": ("Outro ponto", "spot", "#c9c4b8", None)},
    "climatizacao": {"ar_split": ("Ar-condicionado", "split", "#3a8fb7", 2.15), "condensadora": ("Condensadora", "quadrado", "#3a8fb7", .3),
                     "ventilador_teto": ("Ventilador de teto", "ventilador", "#4c8c6b", None),
                     "ventilador": ("Ventilador", "ventilador", "#8bbf9f", None),
                     "climatizador": ("Climatizador", "quadrado", "#5fb3b3", None), "exaustor": ("Exaustor", "ventilador", "#8a8a8a", 2.2),
                     "outro": ("Outro", "spot", "#c9c4b8", None)},
}
CAMPOS = ("plano", "tipo", "comodo", "x", "y", "altura", "comprimento", "orientacao", "quantidade", "descricao",
          "potencia_w", "fluxo_lm", "temperatura_k", "corrente_a", "tensao_v", "situacao", "comando", "origem")
CORRENTES, TENSOES = (10, 20, 32), (127, 220)
NUMEROS = {"x": (-50, 100), "y": (-50, 100), "altura": (0, 10), "comprimento": (0, 50), "quantidade": (1, 60),
           "potencia_w": (0, 20000), "fluxo_lm": (0, 100000), "temperatura_k": (1000, 10000)}


def slug(t):
    t = unicodedata.normalize("NFD", str(t)).encode("ascii", "ignore").decode().lower()
    return "_".join("".join(c if c.isalnum() else " " for c in t).split())


def m(v):
    return f"{v:.2f}".replace(".", ",")


def listar(con, versao, plano=None):
    sql = "SELECT * FROM ponto_instalacao WHERE versao = ? AND removido = 0"
    linhas = con.execute(sql + (" AND plano = ?" if plano else "") + " ORDER BY plano, comodo, tipo, id",
                         (versao, plano) if plano else (versao,))
    return [dict(l) for l in linhas]


def comodo_de(dados, x, y):
    for c in dados.get("comodos", []):
        x0, y0, x1, y1 = c["r"]
        if x0 - .16 <= x <= x1 + .16 and y0 - .16 <= y <= y1 + .16:
            return c["nome"]
    return ""


def gravar(con, versao, ponto, dados=None):
    """insere, ou altera quando vem "id". Só os campos enviados mudam. Devolve o id."""
    ident = ponto.get("id")
    atual = {}
    if ident:
        linha = con.execute("SELECT * FROM ponto_instalacao WHERE id = ? AND versao = ?", (ident, versao)).fetchone()
        if not linha:
            raise ValueError("ponto desconhecido")
        atual = dict(linha)
    novo = {**{k: atual.get(k) for k in CAMPOS}, **{k: v for k, v in ponto.items() if k in CAMPOS}}
    if novo["plano"] not in PLANOS or novo["tipo"] not in TIPOS[novo["plano"]]:
        raise ValueError(f"plano ou tipo desconhecido: {novo['plano']}/{novo['tipo']}")
    for chave, (minimo, maximo) in NUMEROS.items():
        v = novo.get(chave)
        if v in (None, ""):
            novo[chave] = None
            continue
        v = float(str(v).replace(",", "."))
        if not minimo <= v <= maximo:
            raise ValueError(f"{chave} fora do intervalo ({minimo} a {maximo})")
        novo[chave] = int(v) if chave in ("quantidade", "temperatura_k") else round(v, 3)
    for chave, aceitos in (("corrente_a", CORRENTES), ("tensao_v", TENSOES)):
        v = novo.get(chave)
        if v in (None, ""):
            novo[chave] = None
            continue
        v = int(float(str(v)))
        v = 127 if chave == "tensao_v" and v in (110, 115, 120) else v
        if v not in aceitos:
            raise ValueError(f"{chave}: use um destes valores: {', '.join(map(str, aceitos))}")
        novo[chave] = v
    if novo["x"] is None or novo["y"] is None:
        raise ValueError("falta a posição do ponto")
    novo["quantidade"] = novo["quantidade"] or 1
    novo["orientacao"] = "v" if novo.get("orientacao") == "v" else "h"
    novo["situacao"] = "existente" if novo.get("situacao") == "existente" else "novo"
    novo["origem"] = novo.get("origem") or "pessoa"
    for chave, limite in (("descricao", 200), ("comando", 60), ("comodo", 60)):
        novo[chave] = str(novo.get(chave) or "").strip()[:limite]
    if dados and ("x" in ponto or not novo["comodo"]):
        novo["comodo"] = comodo_de(dados, novo["x"], novo["y"]) or novo["comodo"]
    novo["atualizado_em"] = datetime.now().isoformat(timespec="seconds")
    if ident:
        con.execute(f"UPDATE ponto_instalacao SET {', '.join(k + ' = ?' for k in novo)} WHERE id = ?", (*novo.values(), ident))
        return ident
    return con.execute(f"INSERT INTO ponto_instalacao (versao, {', '.join(novo)}) VALUES ({', '.join('?' * (len(novo) + 1))})",
                       (versao, *novo.values())).lastrowid


def remover(con, versao, ids):
    con.executemany("UPDATE ponto_instalacao SET removido = 1, atualizado_em = ? WHERE id = ? AND versao = ?",
                    [(datetime.now().isoformat(timespec="seconds"), i, versao) for i in ids])


def tensao_do_imovel(con, versao, volts):
    """põe a mesma tensão em todas as tomadas que ainda não têm uma"""
    if int(volts) not in TENSOES:
        raise ValueError("a tensão é 127 ou 220 V")
    return con.execute("UPDATE ponto_instalacao SET tensao_v = ?, atualizado_em = ? WHERE versao = ? AND plano = 'eletrica' "
                       "AND tipo = 'tomada' AND tensao_v IS NULL AND removido = 0",
                       (int(volts), datetime.now().isoformat(timespec="seconds"), versao)).rowcount


# ------------------------------------------------------------------ produtos do catálogo em cada ponto
def produtos_dos_pontos(con, versao):
    """{id do ponto: [{"produto", "escolhido"}]}"""
    saida = {}
    for r in con.execute("SELECT pp.* FROM ponto_produto pp JOIN ponto_instalacao p ON p.id = pp.ponto_id "
                         "WHERE p.versao = ? AND p.removido = 0", (versao,)):
        saida.setdefault(r["ponto_id"], []).append({"produto": r["produto_id"], "escolhido": bool(r["escolhido"])})
    return saida


def _do_projeto(con, versao, ponto):
    if not con.execute("SELECT 1 FROM ponto_instalacao WHERE id = ? AND versao = ? AND removido = 0", (ponto, versao)).fetchone():
        raise ValueError("ponto desconhecido")


def ligar_produto(con, versao, ponto, produto):
    _do_projeto(con, versao, ponto)
    if not con.execute("SELECT 1 FROM produto WHERE id = ?", (produto,)).fetchone():
        raise ValueError("produto desconhecido")
    primeiro = not con.execute("SELECT 1 FROM ponto_produto WHERE ponto_id = ?", (ponto,)).fetchone()
    con.execute("INSERT OR IGNORE INTO ponto_produto VALUES (?, ?, ?)", (ponto, produto, int(primeiro)))


def desligar_produto(con, versao, ponto, produto):
    _do_projeto(con, versao, ponto)
    con.execute("DELETE FROM ponto_produto WHERE ponto_id = ? AND produto_id = ?", (ponto, produto))


def escolher_produto(con, versao, ponto, produto):
    _do_projeto(con, versao, ponto)
    con.execute("UPDATE ponto_produto SET escolhido = (produto_id = ?) WHERE ponto_id = ?", (produto, ponto))


# ------------------------------------------------------------------ conforto térmico por cômodo
def conforto(con, versao):
    return {l["comodo"]: dict(l) for l in con.execute("SELECT * FROM conforto WHERE versao = ?", (versao,))}


def gravar_conforto(con, versao, dado):
    """tudo vazio apaga o registro do cômodo"""
    comodo = str(dado.get("comodo") or "").strip()[:60]
    if not comodo:
        raise ValueError("falta o cômodo")
    temps = []
    for chave in ("temp_min", "temp_max"):
        v = dado.get(chave)
        v = None if v in (None, "") else float(str(v).replace(",", "."))
        if v is not None and not 10 <= v <= 40:
            raise ValueError("temperatura fora do intervalo (10 a 40 °C)")
        temps.append(v)
    if None not in temps and temps[0] > temps[1]:
        raise ValueError("a temperatura mínima está acima da máxima")
    texto = str(dado.get("funcionamento") or "").strip()[:300]
    if temps == [None, None] and not texto:
        con.execute("DELETE FROM conforto WHERE versao = ? AND comodo = ?", (versao, comodo))
        return
    con.execute("INSERT OR REPLACE INTO conforto VALUES (?, ?, ?, ?, ?, ?, ?)",
                (versao, comodo, *temps, texto, str(dado.get("origem") or "pessoa")[:20],
                 datetime.now().isoformat(timespec="seconds")))


def linhas_de_conforto(dados, registros, titulos=None):
    """[cômodo, mínima, máxima, como vai refrescar] para todos os cômodos"""
    titulos = titulos or {}
    graus = lambda v: "—" if v is None else f"{v:g} °C".replace(".", ",")
    saida = []
    for c in dados.get("comodos", []):
        r = registros.get(c["nome"], {})
        saida.append([e(titulos.get(c["nome"], c["nome"])), graus(r.get("temp_min")), graus(r.get("temp_max")),
                      e(r.get("funcionamento", "")) or "a definir"])
    return saida


COLUNAS_CONFORTO = ["Cômodo", "Mínima", "Máxima", "Como vai refrescar"]


# ------------------------------------------------------------------ sugestão inicial
def _encostado(comodo, p, recuo=.05):
    """o ponto na parede mais perto da peça: (x, y, orientação da parede)"""
    x0, y0, x1, y1 = comodo["r"]
    cx, cy = p["x"] + p["w"] / 2, p["y"] + p["d"] / 2
    lados = [(cy - y0, (cx, y0 + recuo, "h")), (y1 - cy, (cx, y1 - recuo, "h")),
             (cx - x0, (x0 + recuo, cy, "v")), (x1 - cx, (x1 - recuo, cy, "v"))]
    return min(lados)[1]


def sugestao(dados, lista_pecas, plano):
    """uma primeira proposta a partir da planta. É para a pessoa e o profissional revisarem."""
    saida = []

    def ponto(tipo, x, y, **extra):
        rotulo, _, _, altura = TIPOS[plano][tipo]
        saida.append({"plano": plano, "tipo": tipo, "x": round(x, 2), "y": round(y, 2), "altura": altura,
                      "origem": "proposta", **extra})       # extra pode trocar a altura sugerida

    for c in dados.get("comodos", []):
        x0, y0, x1, y1 = c["r"]
        meio = ((x0 + x1) / 2, (y0 + y1) / 2)
        nela = [p for p in lista_pecas if p["ambiente"] == c["nome"] and not p.get("manual")]
        tipo = lambda *t: [p for p in nela if p["tipo"].startswith(t)]
        if plano == "iluminacao":
            pendentes = tipo("Pendente")
            ponto("plafon", *meio, potencia_w=18, fluxo_lm=1600, temperatura_k=3000, descricao="Luz geral", comando="Geral")
            for p in pendentes:
                ponto("pendente", p["x"] + p["w"] / 2, p["y"] + p["d"] / 2, potencia_w=9, fluxo_lm=800, temperatura_k=2700,
                      descricao="Sobre o balcão ou a mesa", comando="Clima", altura=1.62)
            for p in tipo("Armario aereo"):
                x, y, o = _encostado(c, p, max(min(p["w"], p["d"]) - .03, .05))
                ponto("fita", x, y, comprimento=round(max(p["w"], p["d"]), 2), orientacao=o, potencia_w=10, fluxo_lm=900,
                      temperatura_k=3000, descricao="Sob o armário aéreo", comando="Bancada")
            for p in tipo("Cama", "Mesa")[:1]:
                x, y, _ = _encostado(c, p, .18)
                ponto("abajur", x, y, potencia_w=7, fluxo_lm=500, temperatura_k=2700, descricao="Luz de apoio", comando="Clima")
        elif plano == "eletrica":
            for nomes, altura, corrente, qtd, texto in (("Geladeira",), 2.0, 10, 1, "Geladeira"), \
                                        (("Lavadora",), 1.1, 20, 1, "Máquina de lavar"), \
                                        (("TV",), 1.1, 10, 2, "TV e aparelhos"), \
                                        (("Bancada",), 1.1, 20, 3, "Bancada da cozinha"), \
                                        (("Cama",), .3, 10, 2, "Cabeceira"), (("Mesa",), 1.1, 10, 2, "Mesa"), \
                                        (("Lavatorio",), 1.1, 20, 1, "Bancada do banheiro"):
                for p in tipo(*nomes)[:1]:
                    x, y, o = _encostado(c, p)
                    ponto("tomada", x, y, quantidade=qtd, descricao=texto, orientacao=o, altura=altura, corrente_a=corrente)
            ponto("tomada", x0 + .05, y0 + .3, quantidade=1, descricao="Uso geral", orientacao="v", corrente_a=10)
            ponto("interruptor", x0 + .25, y1 - .05, descricao="Conferir o lado da porta")
            if tipo("Box"):
                p = tipo("Box")[0]
                x, y, _ = _encostado(c, p)
                ponto("chuveiro", x, y, potencia_w=5500, descricao="Circuito próprio")
    return saida


def propor(con, versao, dados, lista_pecas, plano):
    if plano not in ("iluminacao", "eletrica"):
        raise ValueError("só há sugestão para iluminação e elétrica; a climatização é escolha da pessoa")
    if listar(con, versao, plano):
        return 0
    novos = sugestao(dados, lista_pecas, plano)
    for p in novos:
        gravar(con, versao, p, dados)
    return len(novos)


# ------------------------------------------------------------------ o desenho
def limites(dados):
    comodos = dados["comodos"]
    return (min(c["r"][0] for c in comodos), min(c["r"][1] for c in comodos),
            max(c["r"][2] for c in comodos), max(c["r"][3] for c in comodos))


def _caixa(c):
    if c["forma"] == "circ":
        x, y, r = c["geo"]
        return x - r, y - r, x + r, y + r
    xs, ys = [p[0] for p in c["geo"]], [p[1] for p in c["geo"]]
    return min(xs), min(ys), max(xs), max(ys)


def _simbolo(simbolo, cor, x, y, p, k):
    traco = 'stroke="#3a332a" stroke-width="2"'
    if simbolo == "pendente":
        return (f'<circle cx="{x}" cy="{y}" r="26" fill="{cor}" opacity=".28"/><circle cx="{x}" cy="{y}" r="15" fill="{cor}" {traco}/>'
                f'<circle cx="{x}" cy="{y}" r="4" fill="#3a332a"/>')
    if simbolo == "plafon":
        return (f'<circle cx="{x}" cy="{y}" r="30" fill="{cor}" opacity=".22"/><circle cx="{x}" cy="{y}" r="13" fill="{cor}" {traco}/>'
                f'<path d="M{x - 9} {y - 9}l18 18M{x + 9} {y - 9}l-18 18" {traco}/>')
    if simbolo == "spot":
        return f'<circle cx="{x}" cy="{y}" r="8" fill="{cor}" {traco}/>'
    if simbolo == "fita":
        meio = (p.get("comprimento") or 1) * k / 2
        a, b = ((x - meio, y), (x + meio, y)) if p.get("orientacao") != "v" else ((x, y - meio), (x, y + meio))
        return (f'<path d="M{a[0]:.1f} {a[1]:.1f}L{b[0]:.1f} {b[1]:.1f}" stroke="{cor}" stroke-width="14" opacity=".25"/>'
                f'<path d="M{a[0]:.1f} {a[1]:.1f}L{b[0]:.1f} {b[1]:.1f}" stroke="{cor}" stroke-width="6" stroke-linecap="round"/>')
    if simbolo == "meio":
        return f'<path d="M{x - 12} {y}a12 12 0 0 1 24 0z" fill="{cor}" {traco}/>'
    if simbolo == "quadrado":
        return f'<rect x="{x - 10}" y="{y - 10}" width="20" height="20" fill="{cor}" {traco}/>'
    if simbolo == "tomada":
        return (f'<circle cx="{x}" cy="{y}" r="11" fill="#fff" stroke="{cor}" stroke-width="3"/>'
                f'<circle cx="{x - 4}" cy="{y}" r="2.2" fill="{cor}"/><circle cx="{x + 4}" cy="{y}" r="2.2" fill="{cor}"/>')
    if simbolo in ("interruptor", "rede", "raio", "quadro"):
        letra = {"interruptor": "S", "rede": "R", "raio": "C", "quadro": "Q"}[simbolo]
        return (f'<rect x="{x - 11}" y="{y - 11}" width="22" height="22" rx="4" fill="{cor}"/>'
                f'<text x="{x}" y="{y + 5}" style="font:700 14px system-ui;fill:#fff;text-anchor:middle">{letra}</text>')
    if simbolo == "split":
        a, b = (52, 14) if p.get("orientacao") != "v" else (14, 52)
        return f'<rect x="{x - a / 2}" y="{y - b / 2}" width="{a}" height="{b}" rx="4" fill="{cor}" {traco}/>'
    pas = "".join(f'<ellipse cx="{x}" cy="{y - 13}" rx="6" ry="13" fill="{cor}" stroke="#3a332a" transform="rotate({g} {x} {y})"/>'
                  for g in (0, 120, 240))
    return pas + f'<circle cx="{x}" cy="{y}" r="5" fill="#3a332a"/>'


def rotulo_do_ponto(p):
    nome = TIPOS[p["plano"]][p["tipo"]][0]
    if p["tipo"] == "fita" and p.get("comprimento"):
        return f"{nome} {m(p['comprimento'])} m"
    return f"{p['quantidade']} × {nome}" if p["quantidade"] > 1 else nome


def desenho(dados, lista_pecas, pontos, plano, titulos=None, fluxos=None):
    """a planta detalhada: paredes, portas, janelas, móveis ao fundo, os pontos numerados e a legenda"""
    titulos = titulos or {}
    x0, y0, x1, y1 = limites(dados)
    k, borda = 200, 70
    W, H = (x1 - x0) * k + 2 * borda, (y1 - y0) * k + 2 * borda
    px = lambda x: round(borda + (x - x0) * k, 1)
    py = lambda y: round(borda + (y1 - y) * k, 1)

    def ret(r, extra):
        a, b, c, d = r
        return f'<rect x="{px(a)}" y="{py(d)}" width="{(c - a) * k:.1f}" height="{(d - b) * k:.1f}" {extra}/>'

    tipos = TIPOS[plano]
    usados = [t for t in tipos if any(p["tipo"] == t for p in pontos)]
    s = [f'<svg viewBox="0 0 {W:.0f} {H + 20 + 34 * ((len(usados) + 3) // 4):.0f}" class="planta-inst" data-k="{k}" '
         f'data-x0="{x0}" data-y1="{y1}" data-borda="{borda}" role="img" aria-label="Planta de {PLANOS[plano].lower()}">',
         f'<rect x="0" y="0" width="{W:.0f}" height="{H:.0f}" fill="#fff"/>']
    for c in dados["comodos"]:
        s.append(ret(c["r"], 'fill="#efe2cc"'))
    for p in dados.get("paredes", []):
        s.append(ret(p, 'fill="#6b5f57"'))
    for a in dados.get("vaos", []):
        s.append(ret(a[:4], 'fill="#fff"'))
    for j in dados.get("janelas", []):
        r = j["r"] if isinstance(j, dict) else j[:4]
        s.append(ret(r, 'fill="#bcd3da" stroke="#6d8a94"'))
    for porta in dados.get("portas", []):
        r = porta["r"] if isinstance(porta, dict) else porta[:4]
        a, b, c, d = r
        s.append(ret(r, 'fill="#c9a27a" opacity=".75"'))
        if isinstance(porta, dict) and porta.get("tipo", "abrir") == "abrir":
            deitada = c - a >= d - b
            raio = (c - a) if deitada else (d - b)
            dobra = porta.get("dobradica", "inicio") == "inicio"
            if deitada:
                sentido = 1 if porta.get("abre", "N") == "N" else -1
                hx, hy = (a if dobra else c), (d if sentido > 0 else b)
                fim, ponta = (hx, hy + sentido * raio), ((c if dobra else a), hy)
            else:
                sentido = 1 if porta.get("abre", "L") == "L" else -1
                hx, hy = (c if sentido > 0 else a), (b if dobra else d)
                fim, ponta = (hx + sentido * raio, hy), (hx, (d if dobra else b))
            giro = (fim[0] - hx) * (ponta[1] - hy) - (fim[1] - hy) * (ponta[0] - hx)
            s.append(f'<path d="M{px(hx)} {py(hy)}L{px(fim[0])} {py(fim[1])}A{raio * k:.0f} {raio * k:.0f} 0 0 '
                     f'{1 if giro < 0 else 0} {px(ponta[0])} {py(ponta[1])}" fill="none" stroke="#8d8478" stroke-dasharray="5 5"/>')
    corpos = {}
    for c in dados.get("corpos", []):
        corpos.setdefault(c["grupo"], []).append(c)
    for p in lista_pecas:
        if p.get("manual"):
            continue
        s.append(ret((p["x"], p["y"], p["x"] + p["w"], p["y"] + p["d"]), 'fill="#fff" fill-opacity=".45" stroke="#a89f91" stroke-width="1.2"'))
    for c in dados["comodos"]:
        a, b, cc, d = c["r"]
        s.append(f'<text x="{px((a + cc) / 2)}" y="{py(b) - 9}" style="font:600 16px system-ui;fill:#6b5f57;text-anchor:middle">'
                 f'{e(titulos.get(c["nome"], c["nome"]))}</text>')
    if fluxos:
        import energia
        s.append(energia.setas(fluxos, px, py))
    ocupados = []
    for i, p in enumerate(pontos, 1):
        _, simbolo, cor, _ = tipos[p["tipo"]]
        x, y = px(p["x"]), py(p["y"])
        marca = _simbolo(simbolo, cor, x, y, p, k)
        if p["situacao"] == "existente":
            marca = f'<g opacity=".55">{marca}</g><circle cx="{x}" cy="{y}" r="18" fill="none" stroke="#3a332a" stroke-dasharray="3 4"/>'
        nx, ny = x + 17, y - 14
        while any(abs(nx - ux) < 22 and abs(ny - uy) < 20 for ux, uy in ocupados):
            ny -= 20
        ocupados.append((nx, ny))
        if plano == "eletrica" and p["altura"] is not None:
            marca += (f'<text x="{x + 15}" y="{y + 15}" style="font:600 12px system-ui;fill:#2f4d68;paint-order:stroke;'
                      f'stroke:#fff;stroke-width:3px">{m(p["altura"])}</text>')
        s.append(f'<g class="ponto" data-id="{p.get("id", "")}">{marca}<circle cx="{nx}" cy="{ny}" r="10" fill="#3a332a"/>'
                 f'<text x="{nx}" y="{ny + 4}" style="font:700 12px system-ui;fill:#fff;text-anchor:middle">{i}</text>'
                 f'<title>{e(rotulo_do_ponto(p))}{" (já vem)" if p["situacao"] == "existente" else ""}</title></g>')
    for i, t in enumerate(usados):
        x, y = borda + (i % 4) * (W - borda) / 4, H + 14 + (i // 4) * 34
        _, simbolo, cor, _ = tipos[t]
        s.append(_simbolo(simbolo, cor, x, y, {"comprimento": .2, "orientacao": "h"}, k)
                 + f'<text x="{x + 30}" y="{y + 5}" style="font:600 15px system-ui;fill:#3a332a">{e(tipos[t][0])}</text>')
    return "".join(s) + "</svg>"


def colunas(plano):
    if plano == "eletrica":
        return ["Nº", "Ponto", "Cômodo", "Altura", "Tensão", "Corrente", "Situação"]
    return ["Nº", "Ponto", "Cômodo", "Altura", "Dados", "Situação"]


def linhas_da_tabela(pontos, titulos=None):
    """uma linha por ponto, nas colunas de colunas(plano)"""
    titulos = titulos or {}
    saida = []
    for i, p in enumerate(pontos, 1):
        tecnico = " · ".join(x for x in (p["potencia_w"] and f"{p['potencia_w']:g} W", p["fluxo_lm"] and f"{p['fluxo_lm']:g} lm",
                                         p["temperatura_k"] and f"{p['temperatura_k']} K", p["comando"] and f"comando: {p['comando']}") if x)
        if p["plano"] == "eletrica":
            energia = p["tipo"] in ("tomada", "chuveiro", "quadro")
            tensao = f"{p['tensao_v']} V" if p["tensao_v"] else ("a confirmar" if energia else "—")
            meio = [tensao, f"{p['corrente_a']} A" if p["corrente_a"] else ("a confirmar" if p["tipo"] == "tomada" else "—")]
        else:
            meio = [e(tecnico) or "—"]
        saida.append([str(i), e(rotulo_do_ponto(p)) + (f"<br><small>{e(p['descricao'])}</small>" if p["descricao"] else ""),
                      e(titulos.get(p["comodo"], p["comodo"])), "teto" if p["altura"] is None else "no chão" if p["altura"] == 0 else f"{m(p['altura'])} m",
                      *meio, "já vem" if p["situacao"] == "existente" else "novo"])
    return saida


def main():
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    acao, saida = sys.argv[1], Path(sys.argv[2]).resolve()
    dados = json.loads((saida / "projeto.json").read_text(encoding="utf-8"))
    pasta, versao = banco.localizar(saida)
    import historico, pecas
    mudou = acao != "listar"
    if mudou:
        historico.tentar(pasta, "antes: planos de instalação")
    with banco.abrir(pasta) as con:
        if acao == "listar":
            for p in listar(con, versao, sys.argv[3] if len(sys.argv) > 3 else None):
                print(json.dumps(p, ensure_ascii=False))
        elif acao == "propor":
            print(propor(con, versao, dados, pecas.listar(con, versao), sys.argv[3]), "ponto(s) sugerido(s)")
        elif acao == "conforto":
            lista = json.loads(Path(sys.argv[3]).read_text(encoding="utf-8-sig"))
            for c in lista:
                gravar_conforto(con, versao, {"origem": "proposta", **c})
            print(len(lista), "cômodo(s) gravado(s)")
        elif acao == "tensao":
            print(tensao_do_imovel(con, versao, sys.argv[3]), "tomada(s) em", sys.argv[3], "V")
        elif acao == "gravar":
            lista = json.loads(Path(sys.argv[3]).read_text(encoding="utf-8-sig"))
            for p in lista:
                gravar(con, versao, {"origem": "proposta", **p}, dados)
            print(len(lista), "ponto(s) gravado(s)")
        elif acao == "remover":
            remover(con, versao, [int(i) for i in sys.argv[3:]])
            print("removido")
        else:
            raise SystemExit(__doc__)
    if mudou:
        historico.tentar(pasta, "planos de instalação")


if __name__ == "__main__":
    main()
