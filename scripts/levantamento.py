"""Levanta, a partir da planta, a lista do que comprar e contratar, e grava no banco do projeto.
  python levantamento.py <versao>/saida/projeto.json <versao> [--modulares]
Refazer o levantamento preserva preços, produtos escolhidos, quantidades editadas e itens acrescentados à mão."""
import json, math, re, sys
from pathlib import Path

import banco
import quiz

PERDA = 1.10
CONSTRUTORA = "conferir se a construtora já entrega"


def cruza(a0, a1, b0, b1):
    return max(0.0, min(a1, b1) - max(a0, b0))


def lados(comodo):
    """os quatro lados de um cômodo: (eixo que corre, posição, início, fim)"""
    x0, y0, x1, y1 = comodo["r"]
    return (("x", y0, x0, x1), ("x", y1, x0, x1), ("y", x0, y0, y1), ("y", x1, y0, y1))


def encosta(r, eixo, pos):
    a, b = (r[1], r[3]) if eixo == "x" else (r[0], r[2])
    return a - .02 <= pos <= b + .02


def faces(dados, comodo):
    """(metros de parede, m² de parede já sem os vãos, metros de rodapé)"""
    comprimento = area = rodape = 0.0
    for eixo, pos, ini, fim in lados(comodo):
        for p in dados["paredes"]:
            if not encosta(p, eixo, pos):
                continue
            a, b = (p[0], p[2]) if eixo == "x" else (p[1], p[3])
            trecho = cruza(ini, fim, a, b)
            if trecho < .02:
                continue
            comprimento += trecho
            area += trecho * dados["H"]
            rodape += trecho
        for v in dados["vaos"]:
            if not encosta(v, eixo, pos):
                continue
            a, b = (v[0], v[2]) if eixo == "x" else (v[1], v[3])
            largura = cruza(ini, fim, a, b)
            area -= largura * max(0.0, min(v[5], dados["H"]) - v[4])
            if v[4] == 0:
                rodape -= largura
    return comprimento, max(area, 0.0), max(rodape, 0.0)


def revestido(dados, comodo, cor):
    """m² de parede do cômodo coberta por painéis da cor dada"""
    total = 0.0
    for r, c, z1 in dados.get("paineis", []):
        if c != cor:
            continue
        for eixo, pos, ini, fim in lados(comodo):
            fino = (r[3] - r[1]) if eixo == "x" else (r[2] - r[0])
            if fino > .05 or not encosta(r, eixo, pos):
                continue
            a, b = (r[0], r[2]) if eixo == "x" else (r[1], r[3])
            alto = dados["H"] if z1 is None else z1
            area = cruza(ini, fim, a, b) * alto
            for v in dados["vaos"]:
                if encosta(v, eixo, pos):
                    va, vb = (v[0], v[2]) if eixo == "x" else (v[1], v[3])
                    area -= cruza(max(ini, a), min(fim, b), va, vb) * max(0.0, min(v[5], alto) - v[4])
            total += max(area, 0.0)
    return total


class Lista:
    def __init__(self):
        self.itens = {}

    def add(self, categoria, grupo, nome, qtd, unidade="un", origem="", busca=None, confirmar=""):
        if qtd <= 0:
            return
        it = self.itens.get((categoria, nome))
        if it:
            it["quantidade"] = round(it["quantidade"] + qtd, 2)
            if origem and origem not in it["origem"]:
                it["origem"] += "; " + origem
            return
        it = {"categoria": categoria, "grupo": grupo, "nome": nome, "quantidade": qtd, "unidade": unidade,
              "origem": origem}
        if categoria != "servicos":
            it["busca"] = busca or nome
            it["cotacoes"] = []
        if confirmar:
            it["confirmar"] = confirmar
        self.itens[(categoria, nome)] = it


def arred(v, casas=1):
    return round(math.ceil(v * 10 ** casas - 1e-6) / 10 ** casas, casas)


def obra(dados, L):
    comodos = dados["comodos"]
    areas = {}
    for c in comodos:
        x0, y0, x1, y1 = c["r"]
        areas.setdefault(c["piso"], []).append((c["nome"], (x1 - x0) * (y1 - y0)))
    soma = lambda piso: sum(a for _, a in areas.get(piso, []))
    onde = lambda piso: "piso de " + ", ".join(f"{n} ({a:.2f} m²)" for n, a in areas.get(piso, []))

    porc = soma("porcelanato")
    L.add("materiais", "Pisos e paredes", "Porcelanato cinza para piso", arred(porc * PERDA), "m²",
          onde("porcelanato") + " + 10% de perda", "porcelanato 60x60 cinza acetinado", CONSTRUTORA)
    L.add("materiais", "Pisos e paredes", "Piso vinílico amadeirado", arred(soma("madeira") * PERDA), "m²",
          onde("madeira") + " + 10%", "piso vinílico amadeirado régua m²", CONSTRUTORA)
    L.add("materiais", "Pisos e paredes", "Piso de borracha para academia", arred(soma("borracha") * PERDA), "m²",
          onde("borracha") + " + 10%", "piso de borracha academia placa m²")

    pintura = azulejo = tijolo = rodape = teto = cimento = azul = 0.0
    for c in comodos:
        x0, y0, x1, y1 = c["r"]
        _, area, rod = faces(dados, c)
        az = revestido(dados, c, "#f0f1ee")
        tj = revestido(dados, c, "#9d5541")
        azulejo += az
        tijolo += tj
        ci = revestido(dados, c, "#92908c")
        az_ = revestido(dados, c, "#2f4d68")
        cimento += ci
        azul += az_
        pintura += max(area - az - tj - ci - az_, 0)
        teto += (x1 - x0) * (y1 - y0)
        if az < area * .5:
            rodape += rod
    molhado = porc and azulejo
    L.add("materiais", "Pisos e paredes", "Revestimento cerâmico branco de parede", arred(azulejo * PERDA), "m²",
          "paredes azulejadas na planta, já sem portas e janelas, + 10%", "revestimento de parede branco 30x60",
          CONSTRUTORA)
    L.add("materiais", "Pisos e paredes", "Tijolinho aparente (plaqueta)", arred(tijolo * PERDA), "m²",
          "parede de tijolo aparente na planta + 10%", "plaqueta tijolinho aparente m²")
    assentar = porc + azulejo
    L.add("materiais", "Pisos e paredes", "Argamassa AC-II (saco 20 kg)", math.ceil((porc + azulejo + tijolo) * PERDA * 5 / 20),
          "saco", "5 kg por m² de porcelanato, revestimento e tijolinho", "argamassa AC II 20kg")
    L.add("materiais", "Pisos e paredes", "Rejunte (saco 5 kg)", math.ceil(assentar * .5 / 5), "saco",
          "0,5 kg por m² de porcelanato e revestimento", "rejunte cinza 5kg")
    L.add("materiais", "Pisos e paredes", "Rodapé 7 cm branco (m)", math.ceil(rodape * PERDA), "m",
          "paredes dos cômodos sem azulejo, sem as portas, + 10%", "rodapé poliestireno branco 7cm", CONSTRUTORA)
    soleiras = sum(max(v[2] - v[0], v[3] - v[1]) for v in dados["vaos"] if v[4] == 0)
    L.add("materiais", "Pisos e paredes", "Soleira de granito (m)", arred(soleiras), "m",
          "vãos de porta da planta", "soleira de granito metro", CONSTRUTORA)

    litros_parede, litros_teto = pintura * 2 / 10, teto * 2 / 10
    L.add("materiais", "Pintura", "Tinta acrílica fosca para parede (18 L)", math.ceil(litros_parede / 18), "lata",
          f"{pintura:.1f} m² de parede, 2 demãos, 10 m²/L ({litros_parede:.1f} L)", "tinta acrílica fosca 18 litros")
    L.add("materiais", "Pintura", "Tinta para teto (18 L)", math.ceil(litros_teto / 18), "lata",
          f"{teto:.1f} m² de teto, 2 demãos ({litros_teto:.1f} L)", "tinta acrílica teto branco 18 litros")
    L.add("materiais", "Pintura", "Massa corrida PVA (25 kg)", math.ceil((pintura + teto) * .7 / 25), "balde",
          "0,7 kg por m² de parede e teto", "massa corrida PVA 25kg", CONSTRUTORA)
    L.add("materiais", "Pintura", "Selador acrílico (18 L)", math.ceil((pintura + teto) / 8 / 18), "lata",
          "1 demão antes da massa/tinta", "selador acrílico 18 litros")
    L.add("materiais", "Pintura", "Kit de pintura (rolo, pincel, lona, fita)", 1, "kit", "serviço de pintura",
          "kit pintura rolo bandeja pincel fita")
    L.add("materiais", "Pintura", "Efeito cimento queimado (balde 5 kg)", math.ceil(cimento * 1.0 / 5), "balde",
          f"{cimento:.1f} m² de parede em cimento queimado, cerca de 1 kg/m²", "efeito cimento queimado parede 5kg",
          "conferir o rendimento na embalagem")
    L.add("materiais", "Pintura", "Tinta azul para parede (3,6 L)", math.ceil(azul * 2 / 10 / 3.6), "galão",
          f"{azul:.1f} m² de parede azul, 2 demãos", "tinta acrílica fosca azul petróleo 3,6L")
    veludo = sum(max(r[2] - r[0], r[3] - r[1]) * (dados["H"] if z1 is None else z1)
                 for r, c, z1 in dados.get("paineis", []) if c == "#4d3b3f")
    L.add("materiais", "Pisos e paredes", "Painel estofado de veludo (cabeceira modular)", arred(veludo), "m²",
          "encosto de veludo desenhado na planta", "cabeceira modular placa estofada veludo")
    return {"cimento": cimento, "azul": azul, "porcelanato": porc, "vinilico": soma("madeira"), "borracha": soma("borracha"), "azulejo": azulejo,
            "tijolo": tijolo, "pintura": pintura, "teto": teto, "molhado": molhado}


# base do nome do móvel -> [(categoria, grupo, item, quantidade, busca, aviso)]
# pelo começo do nome, o que tem categoria própria (a mesma regra da migration que move os itens antigos)
POR_NOME = (("iluminacao", ("Plafon", "Pendente", "Abajur")), ("decoracao", ("Tapete", "Vaso com planta")),
            ("enxoval", ("Travesseiro", "Jogo de cama")))


def categoria_de(nome, cat):
    if cat not in ("moveis", "materiais"):
        return cat
    if "planejado" in nome.lower():
        return "marcenaria"
    return next((c for c, inicios in POR_NOME if nome.startswith(inicios)), cat)


def M(grupo, nome, busca, qtd=1, aviso="", cat="moveis"):
    return (categoria_de(nome, cat), grupo, nome, qtd, busca, aviso)


def E(grupo, nome, busca, qtd=1, aviso=""):
    return M(grupo, nome, busca, qtd, aviso, "eletrodomesticos")


def MT(grupo, nome, busca, qtd=1, aviso=""):
    return M(grupo, nome, busca, qtd, aviso, "materiais")


CATALOGO = {
    "Cama": [M("Quarto", "Cama de casal (estrutura) {w}x{d}", "cama casal estrutura metal industrial preta"),
             M("Quarto", "Colchão de casal 138x188", "colchão casal 138x188"),
             M("Quarto", "Travesseiro", "travesseiro", 2), M("Quarto", "Jogo de cama casal", "jogo de cama casal", 1)],
    "Criado-mudo": [M("Quarto", "Criado-mudo", "criado mudo industrial"),
                    M("Quarto", "Abajur de mesa", "abajur de mesa")],
    "Guarda-roupa": [M("Marcenaria", "Guarda-roupa planejado até o teto, portas de correr ({maior} m)",
                       "guarda roupa casal portas de correr até o teto", aviso="planejado: pedir orçamento ao marceneiro")],
    "Armario": [M("Marcenaria", "Armário raso planejado até o teto ({maior} x {menor} m)", "armário multiuso estreito",
                  aviso="planejado: pedir orçamento ao marceneiro")],
    "Armario aereo": [M("Marcenaria", "Armário aéreo de cozinha ({maior} m)", "armário aéreo cozinha",
                        aviso="planejado ou modulado")],
    "Armario sobre a geladeira": [M("Marcenaria", "Armário sobre a geladeira", "armário aéreo geladeira 60cm")],
    "Sofa": [M("Sala", "Sofá 2 lugares ({maior} x {menor} m)", "sofá 2 lugares cinza 150cm")],
    "Tapete": [M("Decoração", "Tapete {maior}x{menor} m", "tapete sala {maior}x{menor}")],
    "TV": [E("Eletrônicos", "Smart TV 43 polegadas", "smart tv 43 polegadas")],
    "Suporte de TV": [M("Sala", "Suporte articulado de TV", "suporte articulado tv 43")],
    "Balcao": [M("Marcenaria", "Balcão ripado {maior}x{menor} m", "balcão bancada madeira industrial cozinha")],
    "Banqueta": [M("Sala", "Banqueta alta", "banqueta alta industrial madeira 76cm")],
    "Pendente": [MT("Elétrica", "Pendente preto sobre o balcão", "pendente industrial preto cozinha")],
    "Vaso de planta": [M("Decoração", "Vaso com planta grande", "vaso grande com planta natural")],
    "Geladeira": [E("Cozinha", "Geladeira (até {maior} m de largura x {menor} m)", "geladeira duplex frost free inox 60cm")],
    "Bancada": [M("Marmoraria", "Bancada de granito {maior}x{menor} m com rodabanca", "bancada granito cozinha",
                  aviso="sob medida: orçamento na marmoraria"),
                M("Marcenaria", "Gabinete de cozinha sob a pia ({maior} m)", "gabinete cozinha balcão pia"),
                MT("Hidráulica", "Cuba de inox de embutir", "cuba inox embutir cozinha"),
                MT("Hidráulica", "Torneira de cozinha preta", "torneira cozinha preta bica alta"),
                E("Cozinha", "Cooktop 4 bocas", "cooktop 4 bocas")],
    "Depurador": [E("Cozinha", "Depurador de ar 60 cm", "depurador de ar 60cm inox")],
    "Vaso sanitario": [MT("Hidráulica", "Vaso sanitário com caixa acoplada", "vaso sanitário com caixa acoplada", aviso=CONSTRUTORA),
                       MT("Hidráulica", "Assento sanitário", "assento sanitário"),
                       MT("Hidráulica", "Ducha higiênica", "ducha higiênica preta")],
    "Lavatorio": [M("Banheiro", "Gabinete/lavatório {maior}x{menor} m", "gabinete banheiro 45cm com cuba"),
                  MT("Hidráulica", "Torneira de lavatório preta", "torneira banheiro preta"),
                  M("Banheiro", "Espelho redondo 50 cm", "espelho redondo 50cm moldura preta"),
                  MT("Hidráulica", "Kit de acessórios de banheiro", "kit acessórios banheiro preto")],
    "Box": [MT("Vidraçaria", "Box de vidro ({maior} m)", "box de vidro temperado banheiro 90cm",
               aviso="sob medida: orçamento na vidraçaria"),
            E("Banheiro", "Chuveiro elétrico preto", "chuveiro elétrico preto")],
    "Lavadora": [E("Área de serviço", "Lavadora de roupas (até {maior} x {menor} m)", "lavadora de roupas 11kg")],
    "Tanque": [MT("Hidráulica", "Tanque com gabinete {maior}x{menor} m", "tanque de louça com gabinete 50cm", aviso=CONSTRUTORA),
               MT("Hidráulica", "Torneira de tanque", "torneira para tanque")],
    "Mesa": [M("Móveis", "Mesa {maior}x{menor} m", "mesa {maior}x{menor} madeira industrial")],
    "Cadeira": [M("Móveis", "Cadeira", "cadeira madeira industrial preta")],
    "Cadeira de escritorio": [M("Escritório", "Cadeira de escritório", "cadeira de escritório ergonômica")],
    "Monitor": [E("Eletrônicos", "Monitor 24 polegadas", "monitor 24 polegadas", aviso="tirar se você já tem")],
    "Prateleira": [M("Escritório", "Prateleira {maior} m", "prateleira madeira industrial mão francesa 150cm")],
    "Torre de calistenia": [M("Academia", "Torre de calistenia com barra fixa e paralelas", "estação de calistenia barra fixa paralelas",
                              aviso="pode ser sob medida no serralheiro")],
    "Barras de apoio": [M("Academia", "Par de barras de apoio para flexão", "barra de apoio flexão par")],
    "Remo": [M("Academia", "Remo ergométrico", "remo ergométrico")],
}

# com --modulares: o que muda em relação ao catálogo acima
MODULARES = {
    "Cama": [M("Quarto", "Cama box de casal com colchão 138x188", "cama box casal com colchão 138x188"),
             M("Quarto", "Travesseiro", "travesseiro", 2), M("Quarto", "Jogo de cama casal", "jogo de cama casal", 1)],
    "Guarda-roupa": [M("Quarto", "Guarda-roupa modular de casal, 3 portas ({maior} m)", "guarda roupa casal 3 portas {maior}")],
    "Armario": [M("Sala", "Armário modular raso ({maior} x {menor} m)", "sapateira armário estreito porta",
                  aviso="pronto com essa profundidade é raro: somar módulos e conferir a medida")],
    "Armario aereo": [M("Cozinha", "Armário aéreo de cozinha modulado ({maior} m)", "armário aéreo cozinha {maior}")],
    "Armario sobre a geladeira": [M("Cozinha", "Módulo aéreo sobre a geladeira", "armário aéreo geladeira 70cm")],
    "Balcao": [M("Sala", "Balcão modular ({maior}x{menor} m)", "balcão bancada industrial {maior}")],
    "Bancada": [M("Cozinha", "Balcão de cozinha modulado ({maior} m)", "balcão de cozinha pia {maior}"),
                MT("Hidráulica", "Pia com cuba inox ({maior} m)", "pia de cozinha {maior} cuba inox"),
                MT("Hidráulica", "Torneira de cozinha preta", "torneira cozinha preta bica alta"),
                E("Cozinha", "Cooktop 4 bocas", "cooktop 4 bocas")],
}
SEM_COMPRA = ("Soleira da varanda",)          # já faz parte do prédio


# pontos por móvel: (tomadas, circuito dedicado, água, esgoto)
PONTOS = {"Cama": (2, 0, 0, 0), "TV": (2, 0, 0, 0), "Geladeira": (1, 0, 0, 0), "Bancada": (3, 1, 1, 1),
          "Depurador": (1, 0, 0, 0), "Vaso sanitario": (0, 0, 1, 1), "Lavatorio": (1, 0, 1, 1), "Box": (0, 1, 1, 1),
          "Lavadora": (1, 0, 1, 1), "Tanque": (0, 0, 1, 1), "Monitor": (4, 0, 0, 0), "Remo": (1, 0, 0, 0)}


COLCHOES = ((1.15, "solteiro", "88x188", 1), (1.50, "casal", "138x188", 2), (1.75, "queen", "158x198", 2),
            (9, "king", "193x203", 2))


def camas(largura, modulares=False):
    """as compras de uma cama dependem da largura dela"""
    tipo, medida, travesseiros = next((t, m, n) for limite, t, m, n in COLCHOES if largura < limite)
    if modulares:
        cama = [M("Quarto", f"Cama box de {tipo} com colchão {medida}", f"cama box {tipo} com colchão {medida}")]
    else:
        cama = [M("Quarto", "Cama de " + tipo + " (estrutura) {w}x{d}", f"cama {tipo} estrutura metal industrial preta"),
                M("Quarto", f"Colchão de {tipo} {medida}", f"colchão {tipo} {medida}")]
    return cama + [M("Quarto", "Travesseiro", "travesseiro", travesseiros),
                   M("Quarto", f"Jogo de cama {tipo}", f"jogo de cama {tipo}", 1)]


def base_de(nome):
    return re.sub(r" \d+$", "", nome)


def moveis(dados, L, modulares=False):
    pontos = [0, 0, 0, 0]
    onde = {}
    for nome, m in dados["moveis"].items():
        base = base_de(nome)
        maior, menor = max(m["w"], m["d"]), min(m["w"], m["d"])
        medidas = {"maior": f"{maior:.2f}", "menor": f"{menor:.2f}", "w": f"{m['w']:.2f}", "d": f"{m['d']:.2f}"}
        if base in SEM_COMPRA:
            continue
        regras = (modulares and MODULARES.get(base)) or CATALOGO.get(base) or [M("Outros", "{nome} {maior}x{menor} m", "{nome}", aviso="item fora do catálogo")]
        if base == "Cama":
            regras = camas(min(m["w"], m["d"]), modulares)
        import apto_api                                          # aqui para não criar ciclo de importação
        da_extensao = apto_api.regras(base, m, modulares)
        if da_extensao is not None:
            regras = da_extensao
        for cat, grupo, item, qtd, busca, aviso in regras:
            medidas["nome"] = base
            L.add(cat, grupo, item.format(**medidas), qtd, "un", "planta: " + base, busca.format(**medidas), aviso)
        for k, v in enumerate(PONTOS.get(base, (0, 0, 0, 0))):
            pontos[k] += v
        onde[base] = onde.get(base, 0) + 1
    return pontos, onde


def instalacoes(dados, L, pontos, onde):
    tomadas, dedicados, agua, esgoto = pontos
    n = len(dados["comodos"])
    tomadas += n                                              # uma de uso geral por cômodo
    luz = n + onde.get("Pendente", 0)
    interruptores = n + 2
    aviso = "estimativa: o eletricista confirma cargas, bitolas e quadro"
    orig = "pontos tirados dos móveis e cômodos da planta"
    for nome, q, un, busca in (
            ("Tomada 2P+T com placa", tomadas, "un", "tomada 10A com placa branca"),
            ("Interruptor com placa", interruptores, "un", "interruptor simples com placa branca"),
            ("Plafon/luminária de teto LED", n, "un", "plafon led sobrepor redondo"),
            ("Caixa de luz 4x2", tomadas + interruptores, "un", "caixa de luz 4x2 alvenaria"),
            ("Cabo flexível 2,5 mm² (rolo 100 m)", math.ceil(tomadas * 7 / 100), "rolo", "cabo flexível 2,5mm 100m"),
            ("Cabo flexível 1,5 mm² (rolo 100 m)", math.ceil((luz + interruptores) * 6 / 100), "rolo", "cabo flexível 1,5mm 100m"),
            ("Cabo flexível 6 mm² (m)", dedicados * 10, "m", "cabo flexível 6mm metro"),
            ("Disjuntor (circuito comum ou dedicado)", 3 + dedicados, "un", "disjuntor din monopolar"),
            ("Disjuntor DR", 1, "un", "disjuntor DR 30mA"),
            ("Eletroduto corrugado (rolo 50 m)", 1, "rolo", "eletroduto corrugado 25mm 50m")):
        L.add(categoria_de(nome, "materiais"), "Elétrica", nome, q, un, orig, busca, aviso)
    aviso_h = "estimativa: o encanador confirma o trajeto e o que o prédio já entrega"
    for nome, q, un, busca in (
            ("Tubo PVC soldável 25 mm (barra 6 m)", math.ceil(agua * 3 / 6), "barra", "tubo pvc soldável 25mm 6m"),
            ("Tubo de esgoto 50 mm (barra 6 m)", math.ceil(esgoto * 2 / 6), "barra", "tubo esgoto 50mm 6m"),
            ("Registro de gaveta", 1 + onde.get("Box", 0), "un", "registro de gaveta 3/4"),
            ("Engate flexível", agua, "un", "engate flexível 40cm"),
            ("Sifão", onde.get("Bancada", 0) + onde.get("Lavatorio", 0) + onde.get("Tanque", 0), "un", "sifão universal"),
            ("Ralo", 2 * onde.get("Box", 0) + onde.get("Tanque", 0), "un", "ralo linear inox")):
        L.add("materiais", "Hidráulica", nome, q, un, "pontos de água e esgoto da planta", busca, aviso_h)
    return {"tomadas": tomadas, "luz": luz, "interruptores": interruptores, "agua": agua, "esgoto": esgoto,
            "dedicados": dedicados}


def servicos(L, q, p, onde, modulares=False):
    def s(grupo, nome, qtd, un, origem, aviso=""):
        L.add("servicos", grupo, nome, qtd, un, origem, confirmar=aviso)
    s("Construção", "Assentamento de porcelanato e revestimento (mão de obra)", arred(q["porcelanato"] + q["azulejo"]), "m²",
      "áreas de piso e parede azulejada", CONSTRUTORA)
    s("Construção", "Colocação de tijolinho aparente", arred(q["tijolo"]), "m²", "parede de tijolo")
    s("Construção", "Instalação de piso vinílico e rodapé", arred(q["vinilico"]), "m²", "quarto e escritório")
    s("Construção", "Impermeabilização do box", 1 if onde.get("Box") else 0, "serviço", "box do banheiro", CONSTRUTORA)
    s("Pintura", "Pintor: massa, selador e pintura de paredes e teto", arred(q["pintura"] + q["teto"]), "m²",
      "áreas de parede e teto")
    s("Elétrica", "Eletricista: ponto de tomada, interruptor ou luz", p["tomadas"] + p["interruptores"] + p["luz"], "ponto",
      "pontos estimados", "projeto elétrico com profissional habilitado")
    s("Elétrica", "Eletricista: circuito dedicado (chuveiro, cooktop)", p["dedicados"], "circuito", "chuveiro e cooktop")
    s("Hidráulica", "Encanador: instalação de louças, metais e pontos", p["agua"], "ponto", "pontos de água da planta")
    s("Pintura", "Pintor: efeito cimento queimado", arred(q["cimento"]), "m²", "paredes em cimento queimado")
    if modulares:
        s("Marmoraria", "Marmoraria: soleiras (medir e instalar)", 1, "serviço", "vãos de porta")
    else:
        s("Marcenaria", "Marceneiro: medição, fabricação e montagem dos planejados", 1, "serviço",
          "guarda-roupa, armários e balcão")
        s("Marmoraria", "Marmoraria: bancada e soleiras (medir e instalar)", 1 if onde.get("Bancada") else 0,
          "serviço", "cozinha")
    s("Vidraçaria", "Vidraceiro: box, porta de vidro e espelho", 1, "serviço", "box, portas de vidro, espelho")
    s("Montagem", "Montador de móveis", 1, "serviço", "móveis comprados desmontados")
    s("Gerais", "Frete e entulho", 1, "serviço", "entregas e retirada de sobras")


def portas(dados, L):
    for d in dados["portas"]:
        x0, y0, x1, y1 = d["r"]
        larg = max(x1 - x0, y1 - y0)
        if d["tipo"] == "correr":
            L.add("materiais", "Portas", f"Porta de correr de madeira com trilho aparente ({larg:.2f} m)", 1, "un",
                  "planta: porta de correr", "porta de correr madeira trilho aparente kit")
        elif d["tipo"] == "sanfona":
            L.add("materiais", "Portas", f"Porta sanfonada ({larg:.2f} m)", 1, "un", "planta: porta sanfonada",
                  f"porta sanfonada {'madeira' if d.get('cor') else 'pvc branca'} {round(larg * 100)}cm")
        elif d["tipo"] == "vidro":
            L.add("materiais", "Vidraçaria", f"Porta de vidro ({larg:.2f} x {dados['HP']:.2f} m)", 1, "un",
                  "planta: porta de vidro", "porta de vidro temperado correr", "sob medida: orçamento na vidraçaria")


def levantar(dados, modulares=False):
    L = Lista()
    q = obra(dados, L)
    pontos, onde = moveis(dados, L, modulares)
    portas(dados, L)
    p = instalacoes(dados, L, pontos, onde)
    servicos(L, q, p, onde, modulares)
    return {"projeto": dados.get("nome", "Projeto"), "itens": list(L.itens.values())}


def main(args):
    modulares = "--modulares" in args
    args = [a for a in args if a != "--modulares"]
    if len(args) != 2:
        raise SystemExit(__doc__)
    dados = json.loads(Path(args[0]).read_text(encoding="utf-8"))
    pasta, versao = banco.localizar(args[1])
    pasta.mkdir(parents=True, exist_ok=True)
    banco.importar_antigo(pasta, versao)                       # preços colhidos antes do banco não se perdem
    if (pasta / banco.NOME).is_file():
        with quiz.abrir(pasta) as con:
            preferencia = str(quiz.respostas(con).get("moveis_tipo", ""))
        if preferencia.startswith("Modulares") and not modulares:
            modulares = True
            print("quiz: a pessoa prefere móveis modulares")
    import apto_api
    apto_api.carregar(pasta)
    lista = levantar(dados, modulares)
    with banco.abrir(pasta) as con:
        banco.gravar_lista(con, versao, lista)
        if dados.get("moveis"):
            import pecas                                        # aqui para não criar ciclo de importação
            pecas.sincronizar(con, versao, dados)
        fora = con.execute("SELECT COUNT(*) FROM item WHERE versao = ? AND fora_da_planta = 1", (versao,)).fetchone()[0]
    for cat in dict.fromkeys(i["categoria"] for i in lista["itens"]):
        print(f"{cat}: {sum(i['categoria'] == cat for i in lista['itens'])} itens")
    if fora:
        print(f"{fora} item(ns) saíram da planta e foram mantidos, fora do total, por terem dados seus")
    print("Gravado:", pasta / banco.NOME, f"(versão {versao})")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main(sys.argv[1:])
