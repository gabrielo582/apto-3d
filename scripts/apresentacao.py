"""O documento do projeto (aba Projeto da página): capa, plantas, cômodo a cômodo com foto, medidas e vista das
paredes, paleta de cores, materiais, lista de compras e o que conferir. Vira PDF pelo botão da própria página.
Os desenhos e as medidas saem do projeto.json; os textos a IA escreve por partes e a pessoa pode editar.

Uso: python apresentacao.py roteiro <pasta_saida> [parte]      (o que escrever: abertura, um cômodo ou fechamento)
     python apresentacao.py gravar <pasta_saida> textos.json [--sobrescrever]      ({"chave": "texto", ...})
Depois de gravar, rode o galeria.py. O que a pessoa editou não é trocado sem --sobrescrever."""
import colorsys, html, json, re, sys, unicodedata
from datetime import date
from pathlib import Path

import banco, instalacoes
import pecas

e = html.escape
MESES = "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro".split()

# chave: (limite de caracteres, o que escrever)
ABERTURA = {
    "capa.subtitulo": (140, "uma ou duas linhas abaixo do nome: o que é o projeto, prédio, bairro"),
    "conceito.titulo": (60, "o estilo em poucas palavras"),
    "conceito.texto": (420, "a ideia geral: base, madeiras, cor de destaque e por quê"),
    "planta.texto": (420, "como ler a planta: onde fica cada cômodo e a entrada, e o que não muda"),
}
COMODO = {
    "titulo": (40, "nome do cômodo, com acento"),
    "resumo": (220, "uma frase: o que acontece neste cômodo"),
    "porques": (600, "de 3 a 4 motivos das escolhas, um por linha, sem marcador"),
}
ILUMINACAO = {
    "iluminacao.texto": (320, "a ideia da luz: temperatura de cor e camadas (geral, de trabalho, de clima)"),
    "iluminacao.comandos": (600, "interruptores, circuitos e o que o eletricista define, um por linha (até 6)"),
}
FECHAMENTO = {
    "materiais": (1800, "uma linha por material: Uso | Material | Acabamento e cor | Onde (até 10 linhas)"),
    "ordem": (1600, "ordem de execução, um passo por linha, na ordem em que acontece: Passo: o que fazer (até 12)"),
    "cuidados": (900, "riscos e regras de segurança deste imóvel, um por linha: Tema: o cuidado (até 5)"),
    "conferir": (900, "o que medir ou confirmar antes de comprar, um por linha (até 10)"),
}
MAX_COR = 60


def slug(nome):
    sem = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", sem.lower()).strip("_")


def limite(chave):
    if chave in ABERTURA:
        return ABERTURA[chave][0]
    if chave in FECHAMENTO:
        return FECHAMENTO[chave][0]
    if chave in ILUMINACAO:
        return ILUMINACAO[chave][0]
    m = re.fullmatch(r"comodo\.[a-z0-9_]{1,60}\.(titulo|resumo|porques)", chave)
    if m:
        return COMODO[m[1]][0]
    if re.fullmatch(r"cor\.[0-9a-f]{6}\.(nome|uso)", chave):
        return MAX_COR
    raise ValueError(f"não existe o texto {chave!r}")


# ------------------------------------------------------------------ banco
def ler(con, versao):
    return {r["chave"]: r["texto"] for r in con.execute("SELECT chave, texto FROM texto WHERE versao = ?", (versao,))}


def gravar(con, versao, textos, autor, sobrescrever=False):
    """texto vazio apaga. A IA não passa por cima do que a pessoa escreveu."""
    if not isinstance(textos, dict):
        raise ValueError("os textos vêm como {chave: texto}")
    feitos, mantidos = 0, []
    for chave, texto in textos.items():
        maximo = limite(str(chave))
        texto = "\n".join(l.strip() for l in str(texto or "").replace("\r", "").split("\n") if l.strip())
        if len(texto) > maximo:
            raise ValueError(f"{chave}: {len(texto)} caracteres; o limite é {maximo}, para caber na folha")
        atual = con.execute("SELECT texto, autor FROM texto WHERE versao = ? AND chave = ?", (versao, chave)).fetchone()
        if atual and atual["autor"] == "pessoa" and autor != "pessoa" and not sobrescrever:
            mantidos.append(chave)
            continue
        if not texto:
            con.execute("DELETE FROM texto WHERE versao = ? AND chave = ?", (versao, chave))
        elif not atual or atual["texto"] != texto:
            con.execute("INSERT OR REPLACE INTO texto VALUES (?, ?, ?, ?, ?)", (versao, chave, texto, autor, banco.agora()))
        else:
            continue
        feitos += 1
    return feitos, mantidos


# ------------------------------------------------------------------ medidas e cores, do projeto.json
def m(v):
    return f"{v:.2f}".replace(".", ",")


def caixa(c):
    if c["forma"] == "circ":
        x, y, r = c["geo"]
        return x - r, y - r, x + r, y + r
    xs, ys = [p[0] for p in c["geo"]], [p[1] for p in c["geo"]]
    return min(xs), min(ys), max(xs), max(ys)


def corpos_das_pecas(dados):
    saida = {}
    for c in dados.get("corpos", []):
        saida.setdefault(c["grupo"], []).append(c)
    return saida


def nome_da_cor(cor):
    r, g, b = (int(cor[i:i + 2], 16) / 255 for i in (1, 3, 5))
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    h *= 360
    if l < .16:
        return "Preto fosco"
    if l > .87:
        return "Branco" if s < .25 or l > .95 else "Off-white"
    if s < .12 or max(r, g, b) - min(r, g, b) < .06:
        return "Grafite" if l < .35 else "Cinza" if l < .65 else "Cinza claro"
    if h < 45 or h >= 345:
        if l < .28:
            return "Madeira escura"
        if s < .35 and l > .65:
            return "Bege"
        return "Madeira" if 18 <= h < 45 and l < .52 else "Terracota" if h < 28 or h >= 345 else "Caramelo"
    if h < 70:
        return "Mostarda" if l < .6 else "Areia"
    if h < 165:
        return "Verde-oliva" if h < 100 else "Verde"
    if h < 255:
        return "Azul-marinho" if l < .35 else "Azul" if l < .65 else "Azul claro"
    return "Roxo" if h < 300 else "Rosa"


def paleta(dados, maximo=12):
    """as cores que mais aparecem, juntando as quase iguais: [{cor, nome, onde}]"""
    pesos = []
    for c in dados.get("corpos", []):
        if c.get("op", 1) < 1:
            continue
        x0, y0, x1, y1 = caixa(c)
        dx, dy, dz = x1 - x0, y1 - y0, c["z1"] - c["z0"]
        pesos.append((c["cor"].lower(), dx * dy + dx * dz + dy * dz, c["grupo"]))
    for r, cor, _ in dados.get("paineis", []):
        pesos.append((cor.lower(), (r[2] - r[0] + r[3] - r[1]) * dados.get("H", 2.4), "Parede"))
    total = {}
    for cor, peso, grupo in pesos:
        item = total.setdefault(cor, [0, {}])
        item[0] += peso
        item[1][grupo] = item[1].get(grupo, 0) + peso
    juntas = []
    for cor, (peso, grupos) in sorted(total.items(), key=lambda kv: -kv[1][0]):
        if not re.fullmatch(r"#[0-9a-f]{6}", cor):
            continue
        rgb = [int(cor[i:i + 2], 16) for i in (1, 3, 5)]
        perto = next((j for j in juntas if sum((a - b) ** 2 for a, b in zip(rgb, j["rgb"])) < 26 ** 2), None)
        if perto:
            perto["peso"] += peso
            for g, p in grupos.items():
                perto["grupos"][g] = perto["grupos"].get(g, 0) + p
        else:
            juntas.append({"cor": cor, "rgb": rgb, "peso": peso, "grupos": dict(grupos)})
    for j in juntas:
        j["nome"] = nome_da_cor(j["cor"])
        onde = []
        for g, _ in sorted(j["grupos"].items(), key=lambda kv: -kv[1]):
            base = re.sub(r" \d+$", "", g)
            rotulo = pecas.NOMES.get(base, base)
            if rotulo not in onde:
                onde.append(rotulo)
        j["onde"] = ", ".join(onde[:3])
    return sorted(juntas, key=lambda j: -j["peso"])[:maximo]


def nome_da_peca(p):
    return pecas.NOMES.get(p["tipo"], p["tipo"])


def medidas(dados, lista_pecas):
    """{cômodo: [linhas]}: largura, profundidade e altura de cada peça, e a que altura do piso ela começa"""
    corpos = corpos_das_pecas(dados)
    saida = {}
    for p in lista_pecas:
        cs = corpos.get(p["nome"])
        if not cs or p.get("manual"):
            continue
        base = max(min(c["z0"] for c in cs), 0)
        topo = max(c["z1"] for c in cs)
        cores = {}
        for c in cs:
            x0, y0, x1, y1 = caixa(c)
            if c.get("op", 1) == 1:
                cores[c["cor"].lower()] = cores.get(c["cor"].lower(), 0) + (x1 - x0) * (y1 - y0) + (x1 - x0 + y1 - y0) * (c["z1"] - c["z0"])
        acabamento = []
        for cor, _ in sorted(cores.items(), key=lambda kv: -kv[1]):
            if re.fullmatch(r"#[0-9a-f]{6}", cor) and nome_da_cor(cor) not in [n for n, _ in acabamento]:
                acabamento.append((nome_da_cor(cor), cor))
        saida.setdefault(p["ambiente"], []).append({
            "codigo": p["codigo"], "nome": nome_da_peca(p), "l": max(p["w"], p["d"]), "p": min(p["w"], p["d"]),
            "a": max(topo - base, .01), "base": base, "cores": acabamento[:2]})
    return saida


# ------------------------------------------------------------------ vista de frente das paredes
def paredes_do_comodo(dados, comodo, lista_pecas):
    """as paredes com móveis encostados, da mais ocupada para a menos: [(nome da parede, [peças])]"""
    x0, y0, x1, y1 = comodo["r"]
    lados = {"s": [], "n": [], "o": [], "l": []}
    for p in lista_pecas:
        if p["ambiente"] != comodo["nome"] or p.get("manual"):
            continue
        dist = {"s": p["y"] - y0, "n": y1 - (p["y"] + p["d"]), "o": p["x"] - x0, "l": x1 - (p["x"] + p["w"])}
        for lado, d in dist.items():
            comprido = p["w"] if lado in "sn" else p["d"]
            if d <= .12 and comprido >= .2:
                lados[lado].append(p)
    peso = lambda lado: sum(p["w"] if lado in "sn" else p["d"] for p in lados[lado])
    return [(lado, lados[lado]) for lado in sorted(lados, key=lambda k: -peso(k)) if peso(lado) >= .5]


def elevacao(dados, comodo, lado, encostadas):
    """SVG da parede vista de dentro do cômodo, com as cotas"""
    x0, y0, x1, y1 = comodo["r"]
    H = dados.get("H", 2.4)
    largura = x1 - x0 if lado in "sn" else y1 - y0

    def trecho(ax0, ay0, ax1, ay1):
        """onde o retângulo aparece na parede, olhando para ela"""
        a, b = {"n": (ax0 - x0, ax1 - x0), "s": (x1 - ax1, x1 - ax0),
                "l": (y1 - ay1, y1 - ay0), "o": (ay0 - y0, ay1 - y0)}[lado]
        return max(a, 0), min(b, largura)

    def fundo(c):
        ax0, ay0, ax1, ay1 = caixa(c)
        return {"n": y1 - ay0, "s": ay1 - y0, "l": x1 - ax0, "o": ax1 - x0}[lado]

    k, mx, my = 200, 70, 60                 # pixels por metro e margens
    W, Hpx = largura * k, H * k
    y = lambda z: my + Hpx - z * k
    s = [f'<svg viewBox="0 0 {W + 2 * mx:.0f} {Hpx + 2 * my + 20:.0f}" class="elevacao" role="img" '
         'aria-label="Vista de frente da parede">',
         f'<rect x="{mx}" y="{my}" width="{W:.0f}" height="{Hpx:.0f}" fill="#f3ede2" stroke="#3a332a" stroke-width="2"/>']
    for ax0, ay0, ax1, ay1, z0, z1 in dados.get("vaos", []):
        borda = {"n": abs(ay0 - y1), "s": abs(ay1 - y0), "l": abs(ax0 - x1), "o": abs(ax1 - x0)}[lado]
        a, b = trecho(ax0, ay0, ax1, ay1)
        if borda <= .16 and b - a > .2:
            s.append(f'<rect x="{mx + a * k:.1f}" y="{y(min(z1, H)):.1f}" width="{(b - a) * k:.1f}" height="{(min(z1, H) - z0) * k:.1f}" '
                     'fill="#dfe8ee" stroke="#6d7f8c" stroke-dasharray="6 4"/>'
                     f'<text x="{mx + (a + b) / 2 * k:.1f}" y="{y(min(z1, H)) + 18:.1f}" class="rot">{"janela" if z0 > .3 else "porta"} {m(b - a)}</text>')
    corpos = corpos_das_pecas(dados)
    itens = [(c, p) for p in encostadas for c in corpos.get(p["nome"], [])]
    for c, _ in sorted(itens, key=lambda cp: fundo(cp[0])):             # o que está mais perto de quem olha, por cima
        a, b = trecho(*caixa(c))
        z0, z1 = max(c["z0"], 0), min(c["z1"], H)
        if b - a <= 0 or z1 <= z0:
            continue
        s.append(f'<rect x="{mx + a * k:.1f}" y="{y(z1):.1f}" width="{(b - a) * k:.1f}" height="{max((z1 - z0) * k, 1):.1f}" '
                 f'fill="{e(c["cor"])}" fill-opacity="{c.get("op", 1)}" stroke="#3a332a" stroke-opacity=".45" stroke-width=".8"/>')
    blocos = []
    for p in encostadas:
        cs = corpos.get(p["nome"])
        if not cs:
            continue
        a, b = trecho(p["x"], p["y"], p["x"] + p["w"], p["y"] + p["d"])
        blocos.append((a, b, max(min(c["z0"] for c in cs), 0), min(max(c["z1"] for c in cs), H), nome_da_peca(p)))
    usados = []                                     # rótulos sem cair um em cima do outro
    for a, b, z0, z1, nome in sorted(blocos, key=lambda t: -t[3]):
        cx, cy = mx + (a + b) / 2 * k, y(z1) - 5
        while any(abs(cy - uy) < 15 and abs(cx - ux) < (len(nome) + len(u)) * 3.6 for ux, uy, u in usados):
            cy -= 15
        usados.append((cx, cy, nome))
        s.append(f'<text x="{cx:.1f}" y="{cy:.1f}" class="rot">{e(nome)}</text>')

    def cota(a, b, linha, texto):
        xa, xb = mx + a * k, mx + b * k
        return (f'<path d="M{xa:.1f} {linha}H{xb:.1f}M{xa:.1f} {linha - 5}v10M{xb:.1f} {linha - 5}v10" class="cota"/>'
                f'<text x="{(xa + xb) / 2:.1f}" y="{linha + 16}" class="num">{texto}</text>')

    # embaixo: a cadeia do que se apoia no chão, com as folgas; em cima: a parede toda
    linha, fim = my + Hpx + 14, 0.0
    for a, b, z0, _, _ in sorted(blocos):
        if z0 > .3 or a < fim - .02:
            continue
        if a - fim > .05:
            s.append(cota(fim, a, linha, m(a - fim)))
        s.append(cota(a, b, linha, m(b - a)))
        fim = b
    if largura - fim > .05:
        s.append(cota(fim, largura, linha, m(largura - fim)))
    s.append(cota(0, largura, 18, f"parede {m(largura)}"))
    niveis = sorted({round(v, 2) for _, _, z0, z1, _ in blocos for v in (z0, z1)} | {0, H})
    anterior = 0
    for z in niveis[1:]:
        if z - anterior < .12 and z != H:
            continue
        xa = mx + W + 16
        s.append(f'<path d="M{xa} {y(anterior):.1f}V{y(z):.1f}M{xa - 5} {y(anterior):.1f}h10M{xa - 5} {y(z):.1f}h10" class="cota"/>'
                 f'<text x="{xa + 8}" y="{(y(anterior) + y(z)) / 2 + 4:.1f}" class="num lado">{m(z - anterior)}</text>')
        anterior = z
    return "".join(s) + "</svg>"


def colunas_do_texto(textos, chave, n):
    return [[v.strip() for v in (l.split("|") + [""] * n)[:n]] for l in textos.get(chave, "").split("\n") if l.strip()]


# ------------------------------------------------------------------ lista de compras por categoria
ORDEM_CATEGORIAS = ("marcenaria", "moveis", "eletrodomesticos", "iluminacao", "materiais", "servicos", "decoracao", "enxoval")


def paginas_da_lista(linhas, nomes, faixa, por_folha=20):
    """cada categoria com seu subtotal; várias numa folha, sem separar o título dos primeiros itens"""
    chaves = sorted(dict.fromkeys(l["categoria"] for l in linhas),
                    key=lambda k: ORDEM_CATEGORIAS.index(k) if k in ORDEM_CATEGORIAS else len(ORDEM_CATEGORIAS))
    paginas, atual = [], []
    for k in chaves:
        ls = [l for l in linhas if l["categoria"] == k]
        com = [l for l in ls if l["total_min"] is not None]
        total = faixa(sum(l["total_min"] for l in com), sum(l["total_max"] for l in com)) if com else "sem preço"
        if len(atual) + 3 > por_folha:
            paginas.append(atual)
            atual = []
        nome = nomes.get(k, k.title())
        atual.append(f'<tr class="grupo"><td colspan="2">{e(nome)}</td><td>{e(total)}</td></tr>')
        for l in ls:
            if len(atual) >= por_folha:
                paginas.append(atual)
                atual = [f'<tr class="grupo"><td colspan="3">{e(nome)} (continuação)</td></tr>']
            atual.append(f'<tr><td>{e(l["nome"])}</td><td>{e(str(l["quantidade"]))} {e(l["unidade"])}</td>'
                         f'<td>{e(faixa(l["total_min"], l["total_max"]))}</td></tr>')
    return paginas + ([atual] if atual else [])


def passos(textos, chave, marca):
    """cada linha "Título: explicação" vira um quadro"""
    quadros = []
    for n, linha in enumerate((l for l in textos.get(chave, "").split("\n") if l.strip()), 1):
        titulo, _, resto = linha.partition(":")
        numero = f"{n}. " if marca else ""
        quadros.append(f'<div class="passo"><b>{numero}{e(titulo.strip())}</b><span>{e(resto.strip())}</span></div>')
    return f'<div class="passos-doc gerado">{"".join(quadros)}</div>' if quadros else ""


# ------------------------------------------------------------------ a página
def texto(textos, chave, dica, marca="p", classe=""):
    return (f'<{marca} class="livre {classe}" data-texto="{e(chave)}" data-dica="{e(dica)}">'
            f'{e(textos.get(chave, ""))}</{marca}>')


def foto(ref, legenda, classe="foto"):
    return f'<img class="{classe}" data-ref="{e(ref)}" alt="{e(legenda)}">'


def folha(corpo, classe="", sec=None):
    """sec: título que entra no sumário (a folha abre essa seção)"""
    marca = f' data-sec="{e(sec)}"' if sec else ""
    return f'<article class="folha {classe}"{marca}>{corpo}</article>'


def blocos(lista, tamanho):
    return [lista[i:i + tamanho] for i in range(0, len(lista), tamanho)]


def tabela(cabecalho, linhas, classe=""):
    return (f'<table class="{classe}"><thead><tr>' + "".join(f"<th>{e(c)}</th>" for c in cabecalho) + "</tr></thead><tbody>"
            + "".join("<tr>" + "".join(f"<td>{v}</td>" for v in l) + "</tr>" for l in linhas) + "</tbody></table>")


def pagina(saida, nome, dados, lista_pecas, linhas, categorias, plantas, fotos, textos, faixa, pontos=(), conforto=None):
    """o HTML da aba Projeto. plantas e fotos: nomes (sem extensão) das imagens que a página já leva"""
    if not dados.get("comodos"):
        return '<p class="nota">O documento do projeto aparece depois que a planta for gerada.</p>'
    hoje = date.today()
    titulos = {c["nome"]: textos.get(f"comodo.{slug(c['nome'])}.titulo") or c["nome"] for c in dados["comodos"]}
    por_slug = {slug(k): v for k, v in titulos.items()}
    T = lambda chave, dica, marca="p", classe="": texto(textos, chave, dica, marca, classe)
    folhas = []
    folhas.append(folha(
        f'<div class="lado-capa"><h2>{e(nome)}</h2>' + T("capa.subtitulo", "Subtítulo: prédio, bairro")
        + f'<p class="data">Projeto de interiores<br>{MESES[hoje.month - 1].title()} de {hoje.year}</p></div>'
        + (foto("geral", "Vista geral do apartamento") if "geral" in fotos else ""), "capa"))

    internas = [f for f in fotos if f.startswith("dentro_")]
    folhas.append(folha(
        T("conceito.titulo", "O estilo em poucas palavras", "h3") + T("conceito.texto", "A ideia geral do projeto")
        + '<div class="mosaico">' + "".join(
            f'<figure>{foto(f, f)}<figcaption>{e(por_slug.get(slug(f[7:]), f[7:].replace("_", " ").title()))}</figcaption></figure>' for f in internas[:6])
        + "</div>", sec="Conceito"))

    if "geral_topo" in fotos:
        folhas.append(folha(f'<div class="coluna"><h3>Planta humanizada</h3>{T("planta.texto", "Como ler a planta")}</div>'
                            + foto("geral_topo", "Planta vista de cima"), "dupla", "Planta humanizada"))

    area = lambda r: (r[2] - r[0], r[3] - r[1])
    linhas_comodo = [[e(textos.get(f"comodo.{slug(c['nome'])}.titulo") or c["nome"]),
                      f"{m(area(c['r'])[0])} × {m(area(c['r'])[1])} m",
                      f"{area(c['r'])[0] * 100:.0f} × {area(c['r'])[1] * 100:.0f} cm",
                      f"{m(area(c['r'])[0] * area(c['r'])[1])} m²"] for c in dados["comodos"]]
    total = sum(area(c["r"])[0] * area(c["r"])[1] for c in dados["comodos"])
    plano = "planta_medidas_paredes" if "planta_medidas_paredes" in plantas else None
    folhas.append(folha(f'<div class="coluna"><h3>Medidas dos cômodos</h3>'
                        + tabela(["Ambiente", "Metros", "Centímetros", "Área"], linhas_comodo)
                        + f'<p class="miudo">Área interna somada: {m(total)} m². Pé-direito: {m(dados.get("H", 2.4))} m.</p></div>'
                        + (foto(plano, "Planta com as medidas das paredes", "planta") if plano else ""), "dupla", "Medidas dos cômodos"))
    if "planta_medidas_moveis" in plantas:
        folhas.append(folha("<h3>Layout com as medidas dos móveis</h3>"
                            + foto("planta_medidas_moveis", "Planta com as medidas dos móveis", "planta cheia")))

    por_comodo = medidas(dados, lista_pecas)
    for c in dados["comodos"]:
        s = slug(c["nome"])
        titulo = textos.get(f"comodo.{s}.titulo") or c["nome"]
        w, d = area(c["r"])
        ref = next((f for f in internas if slug(f[7:]) == s), None)
        fatos = (f'<dl><dt>Comprimento × largura</dt><dd>{m(w)} × {m(d)} m</dd><dt>Área</dt><dd>{m(w * d)} m²</dd>'
                 f'<dt>Móveis e aparelhos</dt><dd>{len(por_comodo.get(c["nome"], []))}</dd></dl>')
        folhas.append(folha(
            (foto(ref, titulo) if ref else "")
            + f'<div class="coluna">{T(f"comodo.{s}.titulo", c["nome"], "h3") if textos.get(f"comodo.{s}.titulo") else f"<h3 class=livre data-texto=\"comodo.{s}.titulo\" data-dica=\"Nome do cômodo\">{e(titulo)}</h3>"}'
            + T(f"comodo.{s}.resumo", "O que acontece neste cômodo") + fatos
            + f'<div class="porques"><h4>Por que assim</h4>{T(f"comodo.{s}.porques", "Um motivo por linha", "div", "lista")}</div></div>',
            "dupla comodo", titulo))

        itens = por_comodo.get(c["nome"], [])
        for i, parte in enumerate(blocos(itens, 9)):
            cores = lambda p: " ".join(f'<i class="bolinha" style="background:{e(h)}"></i>{e(n)}' for n, h in p["cores"])
            folhas.append(folha(
                f"<h3>{e(titulo)}: medidas{' (continuação)' if i else ''}</h3>"
                + tabela(["Peça", "Largura × profundidade × altura", "Centímetros", "Base do piso", "Cores"],
                         [[f'<b>{e(p["nome"])}</b> <small>{e(p["codigo"])}</small>',
                           f'{m(p["l"])} × {m(p["p"])} × {m(p["a"])} m',
                           f'{p["l"] * 100:.0f} × {p["p"] * 100:.0f} × {p["a"] * 100:.0f} cm',
                           f'{m(p["base"])} m' if p["base"] > .02 else "no chão", cores(p)] for p in parte])))

        linhas_partes = []
        for peca_ in lista_pecas:
            if peca_["ambiente"] != c["nome"] or peca_.get("manual"):
                continue
            juntas = {}
            for nome_, larg, alt, prof, qtd in dados.get("partes", {}).get(peca_["nome"], []):
                chave = (nome_, round(larg * 100, 1), round(alt * 100, 1), round(prof * 100, 1))
                juntas[chave] = juntas.get(chave, 0) + qtd
            for i, ((nome_, larg, alt, prof), qtd) in enumerate(juntas.items()):
                dono = f'<b>{e(nome_da_peca(peca_))}</b> <small>{e(peca_["codigo"])}</small>' if not i else ""
                cm = lambda v: f"{v:.1f}".replace(".", ",").removesuffix(",0")
                linhas_partes.append([dono, e(nome_), str(qtd), f"{cm(larg)} cm", f"{cm(alt)} cm", f"{cm(prof)} cm"])
        for i, bloco in enumerate(blocos(linhas_partes, 14)):
            folhas.append(folha(f"<h3>{e(titulo)}: cada parte{' (continuação)' if i else ''}</h3>"
                                + tabela(["Peça", "Parte", "Qtd.", "Largura", "Altura", "Profundidade"], bloco, "partes")
                                + '<p class="miudo">Medidas do desenho. Confira no local e com o fabricante antes de cortar.</p>'))

        for lado, encostadas in paredes_do_comodo(dados, c, lista_pecas)[:2]:
            maiores = sorted(encostadas, key=lambda p: -p["w"] * p["d"])[:2]
            de = " e ".join(dict.fromkeys(nome_da_peca(p).lower() for p in maiores))
            folhas.append(folha(f"<h3>{e(titulo)}: parede com {e(de)}</h3>" + elevacao(dados, c, lado, encostadas)
                                + '<p class="miudo">Vista de frente, de dentro do cômodo. Medidas em metros.</p>'))

    outros = [f for f in fotos if f.startswith("geral") and f not in ("geral", "geral_topo")]
    if outros:
        folhas.append(folha("<h3>Outros ângulos</h3><div class=\"mosaico\">"
                            + "".join(f"<figure>{foto(f, f)}</figure>" for f in outros + (["geral"] if "geral" in fotos else []))
                            + "</div>", sec="Outros ângulos"))

    cores = []
    for j in paleta(dados):
        h = j["cor"][1:]
        cores.append(f'<div class="cor"><i style="background:{e(j["cor"])}"></i>'
                     f'<b class="livre" data-texto="cor.{h}.nome" data-dica="Nome da cor">{e(textos.get(f"cor.{h}.nome") or j["nome"])}</b>'
                     f'<span>{j["cor"].upper()}<br>RGB {", ".join(map(str, j["rgb"]))}</span>'
                     f'<small class="livre" data-texto="cor.{h}.uso" data-dica="Onde usar">{e(textos.get(f"cor.{h}.uso") or j["onde"])}</small></div>')
    folhas.append(folha('<h3>Paleta de cores</h3><div class="paleta">' + "".join(cores) + "</div>"
                        '<p class="miudo">As cores mudam conforme a tela e a impressão. Leve os códigos à loja e teste uma amostra.</p>', sec="Cores e materiais"))

    materiais = [[e(v) for v in l] for l in colunas_do_texto(textos, "materiais", 4)]
    folhas.append(folha("<h3>Materiais e acabamentos</h3>"
                        + (tabela(["Uso", "Material", "Acabamento e cor", "Onde"], materiais, "gerado") if materiais else "")
                        + T("materiais", "Uso | Material | Acabamento e cor | Onde (uma linha por material)", "div", "lista fonte"),
                        "" if materiais else "sem-texto"))

    for plano, titulo_plano in instalacoes.PLANOS.items():
        do_plano = [x for x in pontos if x["plano"] == plano]
        luz = plano == "iluminacao"
        clima = plano == "climatizacao" and bool(conforto)
        if not do_plano and not clima and not (luz and textos.get("iluminacao.texto")):
            continue
        lado = (f'<div class="coluna"><h3>Projeto de {titulo_plano.lower()}</h3>'
                + (T("iluminacao.texto", "A ideia da luz") + '<h4>Comandos sugeridos</h4>'
                   + T("iluminacao.comandos", "Um por linha", "div", "lista") if luz else "")
                + '<p class="miudo">Posições propostas: confira com o profissional, que define cabos, disjuntores e tubulação. '
                'Ponto tracejado já vem no imóvel.</p></div>')
        folhas.append(folha(lado + '<div class="larga">'
                            + (instalacoes.desenho(dados, lista_pecas, do_plano, plano, titulos) if do_plano else "")
                            + "</div>", "dupla instalacao", titulo_plano))
        for i, bloco in enumerate(blocos(instalacoes.linhas_da_tabela(do_plano, titulos), 10)):
            folhas.append(folha(f"<h3>{titulo_plano}: pontos{' (continuação)' if i else ''}</h3>"
                                + tabela(instalacoes.colunas(plano), bloco, "pontos")))
        if clima:
            folhas.append(folha("<h3>Conforto térmico</h3>"
                                + tabela(instalacoes.COLUNAS_CONFORTO,
                                         instalacoes.linhas_de_conforto(dados, conforto, titulos), "conforto")))

    if linhas:
        nomes = categorias or {}
        for i, parte in enumerate(paginas_da_lista(linhas, nomes, faixa)):
            folhas.append(folha(f"<h3>Lista de compras e serviços{' (continuação)' if i else ''}</h3>"
                                '<table class="compras"><thead><tr><th>Item</th><th>Qtd.</th><th>Valor</th></tr></thead><tbody>'
                                + "".join(parte) + "</tbody></table>", sec=None if i else "Lista de compras"))
        soma = lambda ls: (sum(l["total_min"] for l in ls), sum(l["total_max"] for l in ls))
        com = [l for l in linhas if l["total_min"] is not None]
        resumo = []
        for k in dict.fromkeys(l["categoria"] for l in linhas):
            ls = [l for l in com if l["categoria"] == k]
            resumo.append(f'<div class="cor"><small>{e(nomes.get(k, k.title()))}</small><b>{e(faixa(*soma(ls)) if ls else "sem preço")}</b></div>')
        folhas.append(folha(f'<h3>Orçamento estimado: {e(faixa(*soma(com)) if com else "sem preço")}</h3><div class="resumo">'
                            + "".join(resumo) + f'</div><p class="miudo">{len(linhas) - len(com)} item(ns) sem preço, fora do total. '
                            'Valores estimados, não são cotações; confira antes de fechar.</p>', sec="Orçamento"))

    folhas.append(folha("<h3>Ordem de execução</h3>" + passos(textos, "ordem", True)
                        + T("ordem", "Passo: o que fazer (um por linha, na ordem)", "div", "lista fonte")
                        + ('<h4>Cuidados importantes</h4>' if textos.get("cuidados") else "") + passos(textos, "cuidados", False)
                        + T("cuidados", "Tema: o cuidado (um por linha)", "div", "lista fonte"),
                        "" if textos.get("ordem") else "sem-texto", "Ordem de execução" if textos.get("ordem") else None))
    folhas.append(folha("<h3>Conferir antes de executar</h3>" + T("conferir", "Um item por linha", "div", "lista"),
                        "" if textos.get("conferir") else "sem-texto", "Conferir antes de executar" if textos.get("conferir") else None))
    folhas[-1] = folhas[-1].replace("</article>", '<p class="aviso">Projeto feito com apoio de inteligência artificial. Não '
                                    'substitui o arquiteto ou engenheiro responsável pela obra, nem os projetos elétrico, '
                                    'hidráulico e de gás. Confira as medidas no local antes de comprar ou cortar.</p></article>')

    numero, indice = 1, []
    for i, f in enumerate(folhas):
        abertura = f[:f.index(">")]
        numero += 1 if i != 1 else 2                                    # depois da capa vem o próprio sumário
        if i == 0:
            numero = 1
        if "sem-texto" in abertura:
            numero -= 1
            continue
        if achado := re.search(r'data-sec="([^"]*)"', abertura):
            indice.append(f"<li><span>{achado[1]}</span><b>{numero}</b></li>")
    folhas.insert(1, folha('<h3>Sumário</h3><ol class="indice">' + "".join(indice) + "</ol>", "sumario"))

    rodape = f"{e(nome)} · Projeto de interiores"
    folhas = [f.replace("</article>", f'<footer><span>{rodape}</span></footer></article>') if i else f
              for i, f in enumerate(folhas)]
    return ('<div class="barra-doc"><button type="button" class="botao forte" id="exportar-pdf">Exportar PDF</button>'
            '<button type="button" class="botao forte" id="baixar-pdf">Baixar PDF</button>'
            '<button type="button" class="botao" id="voltar-web">Voltar ao site</button>'
            '<span class="nota so-folhas">Estas são as folhas do PDF. Em "Baixar PDF", escolha "Salvar como PDF".</span></div>'
            '<div class="corpo-doc"><nav class="sumario-web" aria-label="Sumário do projeto"></nav>'
            '<div class="documento web">' + "".join(folhas) + "</div></div>")


# ------------------------------------------------------------------ linha de comando
def _projeto(saida):
    saida = Path(saida).resolve()
    arq = saida / "projeto.json"
    if not arq.is_file():
        raise SystemExit(f"não há projeto.json em {saida}: gere a planta antes")
    pasta, versao = banco.localizar(saida)
    return saida, pasta, versao, json.loads(arq.read_text(encoding="utf-8"))


def roteiro(saida, parte=None):
    saida, pasta, versao, dados = _projeto(saida)
    with banco.abrir(pasta) as con:
        textos = ler(con, versao)
        lista_pecas = pecas.listar(con, versao)
    item = lambda chave, maximo, o_que: {"chave": chave, "limite": maximo, "escrever": o_que, "atual": textos.get(chave, "")}
    por = medidas(dados, lista_pecas)
    partes = {"abertura": {"projeto": dados.get("nome"), "cores": [f'{j["nome"]} {j["cor"]} ({j["onde"]})' for j in paleta(dados)],
                           "textos": [item(k, *v) for k, v in ABERTURA.items()]}}
    for c in dados.get("comodos", []):
        s = slug(c["nome"])
        partes[s] = {"comodo": c["nome"], "piso": c.get("piso"), "medida": f'{m(c["r"][2] - c["r"][0])} × {m(c["r"][3] - c["r"][1])} m',
                     "pecas": [f'{p["nome"]} {m(p["l"])}×{m(p["p"])}×{m(p["a"])}, base {m(p["base"])}, '
                               f'{"/".join(n for n, _ in p["cores"])}' for p in por.get(c["nome"], [])],
                     "textos": [item(f"comodo.{s}.{k}", *v) for k, v in COMODO.items()]}
    partes["iluminacao"] = {"comodos": [c["nome"] for c in dados.get("comodos", [])],
                            "luminarias_desenhadas": [f'{p["nome"]} em {p["ambiente"]}' for p in lista_pecas
                                                      if re.match("Pendente|Arandela|Lumin|Abajur", p["tipo"])],
                            "textos": [item(k, *v) for k, v in ILUMINACAO.items()]}
    partes["fechamento"] = {"textos": [item(k, *v) for k, v in FECHAMENTO.items()]}
    if parte and parte not in partes:
        raise SystemExit(f"não há a parte {parte!r}; use uma de: {', '.join(partes)}")
    print(json.dumps(partes[parte] if parte else {"partes": list(partes), "como": "peça uma parte por vez, escreva os "
                     "textos dela a partir dos dados e das preferências, grave e só então passe à próxima"},
                     ensure_ascii=False, indent=1))


def main(args):
    sobrescrever = "--sobrescrever" in args
    args = [a for a in args if a != "--sobrescrever"]
    if len(args) in (2, 3) and args[0] == "roteiro":
        return roteiro(*args[1:])
    if len(args) != 3 or args[0] != "gravar":
        raise SystemExit(__doc__)
    import historico
    _, pasta, versao, _ = _projeto(args[1])
    novos = json.loads(Path(args[2]).read_text(encoding="utf-8-sig"))
    historico.tentar(pasta, "antes: textos do projeto")
    try:
        with banco.abrir(pasta) as con:
            feitos, mantidos = gravar(con, versao, novos, "ia", sobrescrever)
    except ValueError as erro:
        raise SystemExit(f"nada gravado: {erro}")
    historico.tentar(pasta, "textos do projeto")
    print(f"ok {feitos} texto(s) gravado(s)")
    if mantidos:
        print("mantidos os que a pessoa editou:", ", ".join(mantidos))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main(sys.argv[1:])
