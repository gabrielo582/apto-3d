"""Custo de energia e circulação de ar (aba Ambientes).

Consumo por mês = potência (W) x horas ligado por semana x 4,345 x fator de uso / 1000. As horas por semana são
(horas por dia de segunda a sexta x dias) + (horas por dia no sábado e domingo x dias). O fator é a parte do tempo em
que o aparelho puxa a potência cheia (geladeira liga e desliga). Tensão e corrente não entram no consumo: servem
para ver se a tomada aguenta. Quando o produto escolhido informa potência ou consumo, vale o do produto.

Os tempos de uso partem de quantas pessoas moram e de quantas horas a casa fica vazia. Cada aparelho tem três
níveis (econômico, intermediário, básico) com potência e preço de compra estimados, não cotados.

Uso: python energia.py <projeto> [listar]
     python energia.py <projeto> casa [--pessoas 1] [--fora 9] [--nivel 0|1|2] [--agua 0|1|2] [--preco-gas R$] [--banho MIN]
       (nivel: 0 econômicos, 1 intermediários, 2 básicos; agua: 0 chuveiro elétrico, 1 gás encanado, 2 botijão)
     python energia.py <projeto> tarifa --kwh 0.95 [--impostos 23]
     python energia.py <projeto> consumo <chave> [--semana H] [--dias-semana 0..5] [--fds H] [--dias-fds 0..2]
                                              [--potencia W] [--fator F] [--nivel 0|1|2]
     python energia.py <projeto> fluxo arquivo.json     [{"cenario": "sem"|"com", "comodo": "...",
                                                          "caminhos": [[[x, y], [x, y]], ...], "descricao": "..."}]
"""
import json
import re
import sys
from html import escape as e

# chave: (nome, o que procurar nos nomes, W, horas por dia, dias por mês, fator de uso), para uma pessoa que passa
# 9 horas por dia fora. Médias de mercado, não medidas.
APARELHOS = {
    "geladeira": ("Geladeira", r"geladeira|refrigerador", 130, 24, 30, .4),
    "lavadora": ("Máquina de lavar", r"lavadora|lava e seca|m[áa]quina de lavar", 500, 1.5, 8.7, .3),
    "lava_loucas": ("Lava-louças", r"lava.?lou[çc]a", 1500, 1, 12, .6),
    "secadora": ("Secadora", r"secadora", 2000, 1, 8, .8),
    "micro_ondas": ("Micro-ondas", r"micro.?ondas", 1200, .17, 30, 1),
    "forno": ("Forno elétrico", r"\bforno\b", 1500, .75, 6, .7),
    "cooktop": ("Cooktop elétrico", r"cooktop (el[ée]trico|de indu[çc][ãa]o|por indu[çc][ãa]o)", 2000, .7, 30, .6),
    "fritadeira": ("Fritadeira sem óleo", r"air ?fryer|fritadeira", 1500, .33, 12, .8),
    "cafeteira": ("Cafeteira", r"cafeteira", 900, .2, 30, 1),
    "tv": ("TV", r"^(smart )?tv\b|televis", 90, 3, 30, 1),
    "monitor": ("Monitor", r"^monitor", 25, 3, 22, 1),
    "computador": ("Computador", r"computador|notebook", 90, 3, 22, 1),
    "depurador": ("Depurador ou coifa", r"depurador|coifa", 130, .5, 30, 1),
    "ferro": ("Ferro de passar", r"ferro de passar", 1200, .5, 4, .6),
    "aspirador": ("Aspirador", r"aspirador", 1200, .33, 8, 1),
    "purificador": ("Purificador de água", r"purificador", 80, 24, 30, .25),
    "chuveiro": ("Chuveiro elétrico", r"chuveiro el[ée]trico", 5500, .13, 30, .8),
    "roteador": ("Roteador", r"roteador", 10, 24, 30, 1),
}
# W e preço de compra estimado (R$) nos três níveis: econômico, intermediário, básico
NIVEIS = ("Econômico", "Intermediário", "Básico")
FAIXAS = {
    "geladeira": ((90, 130, 180), (4800, 3200, 2200)), "lavadora": ((350, 500, 700), (3200, 2000, 1300)),
    "tv": ((60, 90, 130), (3500, 2200, 1600)), "monitor": ((18, 25, 40), (1200, 800, 500)),
    "computador": ((45, 90, 200), (5000, 3500, 2500)), "micro_ondas": ((1000, 1200, 1400), (1200, 700, 500)),
    "forno": ((1300, 1500, 1800), (1500, 700, 350)), "depurador": ((90, 130, 180), (1100, 600, 300)),
    "ventilador": ((40, 60, 90), (450, 220, 120)), "ventilador_teto": ((35, 70, 120), (900, 450, 250)),
    "climatizador": ((60, 110, 180), (1200, 600, 350)), "ar_split": ((650, 900, 1200), (3200, 2400, 1800)),
}
# tipo: (W, horas, dias, fator)
CLIMA = {"ventilador": (60, 3, 30, 1), "ventilador_teto": (70, 3, 30, 1), "climatizador": (110, 3, 30, 1),
         "ar_split": (900, 6, 30, .6), "exaustor": (30, 1, 30, 1), "outro": (60, 3, 30, 1)}
LUZ_HORAS = {"abajur": 1, "fita": 2, "arandela": 2, "pendente": 2}
LUZ_DO_COMODO = (("banheiro", 1), ("quarto", 2), ("escrit", 2), ("academia", 1), ("varanda", 1), ("servi", 1), ("sala", 4))
CASA = {"pessoas": 1, "fora": 9, "nivel": 1, "agua": 0, "banho": 8, "preco_gas": 0}
GAS = {1: ("gás encanado", "m³", 39.0, 8.0), 2: ("botijão (GLP)", "kg", 46.0, 8.5)}    # nome, unidade, MJ por unidade, R$
SEMANAS = 4.345                   # por mês
TARIFA = {"kwh": 1.00, "impostos": 23.0}          # R$/kWh já com impostos; estimativa para São Paulo em 2026
# acréscimo por kWh, antes dos impostos (ANEEL; conferir o valor e a bandeira do mês no site da agência)
BANDEIRAS = (("Verde", 0.0), ("Amarela", 0.01885), ("Vermelha 1", 0.04463), ("Vermelha 2", 0.07877))


def _linhas(con, sql, args=()):
    return [dict(r) for r in con.execute(sql, args).fetchall()]


def _tipo_de(nome):
    for chave, a in APARELHOS.items():
        if re.search(a[1], nome.strip(), re.I) and "suporte" not in nome.lower():
            return chave
    return None


def _perto(ponto_xy, comodo, tomadas):
    mesmas = [t for t in tomadas if t["comodo"] == comodo]
    if not mesmas or not ponto_xy:
        return mesmas[0]["id"] if mesmas else None
    return min(mesmas, key=lambda t: (t["x"] - ponto_xy[0]) ** 2 + (t["y"] - ponto_xy[1]) ** 2)["id"]


def _comodo_de(xy, comodos):
    for c in comodos:
        a, b, cc, d = c["r"]
        if a - .1 <= xy[0] <= cc + .1 and b - .1 <= xy[1] <= d + .1:
            return c["nome"]
    return ""


def tarifa(con, versao):
    return {**TARIFA, **{r["chave"]: r["valor"] for r in _linhas(con, "SELECT * FROM energia_config WHERE versao = ?", (versao,))}}


def casa(con, versao):
    gravado = tarifa(con, versao)
    c = {k: gravado.get(k, v) for k, v in CASA.items()}
    for k in ("pessoas", "nivel", "agua"):
        c[k] = int(c[k])
    return c


def agua_quente(c):
    """banho no mês: 8 L/min aquecidos em 18 °C, um banho por pessoa por dia"""
    mj = c["pessoas"] * c["banho"] * 8 * 18 * 4.186 / 1000 * 30
    saida = {"eletrico_kwh": round(mj / 3.6 / .95, 1)}
    if c["agua"] in GAS:
        nome, unidade, poder, preco = GAS[c["agua"]]
        preco = c["preco_gas"] or preco
        quanto = mj / .84 / poder
        saida.update(gas=nome, unidade=unidade, quantidade=round(quanto, 1), preco=preco, custo=round(quanto * preco, 2))
    return saida


def por_semana(dias_mes):
    """dias por mês em (dias de segunda a sexta, dias de fim de semana)"""
    semana = min(7, dias_mes / SEMANAS)
    if semana >= 6.8:
        return 5, 2
    if dias_mes == 22:                                  # dias úteis
        return 5, 0
    fds = min(2, round(semana, 1))                      # o que é semanal costuma ficar para o fim de semana
    return round(max(0, semana - 2), 1), fds


def equipamentos(con, versao, dados, lista_pecas, forcar_nivel=None):
    """tudo que gasta energia, com os ajustes aplicados. `chave` identifica o aparelho entre uma geração e outra."""
    comodos = dados.get("comodos", [])
    pontos = _linhas(con, "SELECT * FROM ponto_instalacao WHERE versao = ? AND removido = 0 ORDER BY id", (versao,))
    tomadas = [p for p in pontos if p["plano"] == "eletrica" and p["tipo"] in ("tomada", "chuveiro")]
    produtos = {p["id"]: p for p in _linhas(con, "SELECT * FROM produto")}
    dos_pontos = dict(con.execute("SELECT ponto_id, produto_id FROM ponto_produto WHERE escolhido = 1").fetchall())
    itens = _linhas(con, "SELECT i.id, i.nome, i.categoria, ip.produto_id FROM item i LEFT JOIN item_produto ip "
                         "ON ip.item_id = i.id AND ip.escolhido = 1 WHERE i.versao = ? AND i.removido = 0 AND i.fora_da_planta = 0", (versao,))
    saida = {}
    c = casa(con, versao)
    gente = c["pessoas"] - 1
    em_casa = max(0.0, (24 - c["fora"]) / 15)              # 1 = fora 9 horas por dia

    def uso(tipo, horas, dias):
        if tipo in ("tv", "monitor", "computador"):
            horas *= em_casa
        if tipo in ("tv", "micro_ondas", "forno", "cafeteira", "fritadeira", "ferro", "cooktop"):
            horas *= 1 + .2 * gente
        if tipo == "lavadora":                             # duas lavagens por semana, mais uma por pessoa a mais
            dias = min(30, dias + 4.35 * gente)
        if tipo == "chuveiro":
            horas = c["pessoas"] * c["banho"] / 60
        return round(min(horas, 24), 2), round(dias, 1)

    def novo(chave, nome, comodo, watts, horas, dias, fator, quantidade=1, produto=None, tomada=None, grupo="Aparelhos"):
        saida[chave] = {"chave": chave, "nome": nome, "comodo": comodo, "potencia_w": watts, "horas_dia": horas,
                        "dias_mes": dias, "fator": fator, "quantidade": quantidade, "produto_id": produto,
                        "ponto_id": tomada, "grupo": grupo}

    # aparelhos: os desenhados na planta e os da lista de compras
    achados = {}
    for p in lista_pecas:
        nome = re.sub(r"\s+\d+$", "", p["nome"])
        tipo = _tipo_de(nome)
        if tipo:
            achados.setdefault(tipo, []).append((p["x"] + p["w"] / 2, p["y"] + p["d"] / 2))
    for it in itens:
        tipo = _tipo_de(it["nome"]) if it["categoria"] in ("eletrodomesticos", "moveis") else None
        if tipo:
            achados.setdefault(tipo, [])
    for p in pontos:
        if p["plano"] == "eletrica" and p["tipo"] in ("chuveiro", "rede"):
            achados.setdefault("chuveiro" if p["tipo"] == "chuveiro" else "roteador", []).append((p["x"], p["y"]))
    for tipo, lugares in achados.items():
        if tipo == "chuveiro" and c["agua"]:               # água aquecida a gás não entra na conta de luz
            continue
        nome, _, watts, horas, dias, fator = APARELHOS[tipo]
        horas, dias = uso(tipo, horas, dias)
        if tipo == "geladeira":
            fator = round(min(.6, fator * (1 + .08 * gente)), 2)
        comodo = _comodo_de(lugares[0], comodos) if lugares else ""
        produto = next((i["produto_id"] for i in itens if i["produto_id"] and _tipo_de(i["nome"]) == tipo), None)
        novo("ap:" + tipo, nome, comodo, watts, horas, dias, fator, max(1, len(lugares)) if tipo == "monitor" else 1,
             produto, _perto(lugares[0] if lugares else None, comodo, tomadas))
        saida["ap:" + tipo]["tipo"] = tipo
    for p in pontos:
        if p["plano"] == "iluminacao" and p["tipo"] != "interruptor":
            do_comodo = next((h for trecho, h in LUZ_DO_COMODO if trecho in p["comodo"].lower()), 2)
            horas = min(24, round(LUZ_HORAS.get(p["tipo"], do_comodo) * em_casa * (1 + .15 * gente), 2))
            novo(f"ponto:{p['id']}", "Luz: " + p["tipo"].replace("_", " "), p["comodo"], p["potencia_w"] or 12, horas, 30, 1,
                 p["quantidade"] or 1, dos_pontos.get(p["id"]), grupo="Iluminação")
        elif p["plano"] == "climatizacao" and p["tipo"] != "condensadora":
            watts, horas, dias, fator = CLIMA.get(p["tipo"], CLIMA["outro"])
            onde = p["comodo"].lower()
            if "quarto" in onde:                           # dormindo, com a casa ocupada
                horas = 7
            else:
                horas = round(min(24, horas * em_casa * (1 + .1 * gente)), 2)
                if "academia" in onde:
                    horas, dias = 1, 12
            nome = {"ar_split": "Ar-condicionado", "ventilador_teto": "Ventilador de teto"}.get(p["tipo"], p["tipo"].capitalize())
            novo(f"ponto:{p['id']}", nome, p["comodo"], p["potencia_w"] or watts, horas, dias, fator, p["quantidade"] or 1,
                 dos_pontos.get(p["id"]), _perto((p["x"], p["y"]), p["comodo"], tomadas), grupo="Climatização")
            saida[f"ponto:{p['id']}"]["tipo"] = p["tipo"]

    ajustes = _linhas(con, "SELECT * FROM consumo WHERE versao = ?", (versao,))
    ajustado = {a["chave"]: a for a in ajustes}
    for a in ajustes:                                       # acrescentados à mão
        if a["chave"].startswith("extra:") and not a["removido"]:
            novo(a["chave"], a["nome"], a["comodo"], 100, 1, 30, 1)
    for chave, x in list(saida.items()):
        a = ajustado.get(chave, {})
        if a.get("removido"):
            del saida[chave]
            continue
        produto = produtos.get(a.get("produto_id") or x["produto_id"])
        x["origem"] = "estimativa"
        # o nível muda a potência e o preço de compra; produto escolhido ou ajuste manual valem mais
        faixa = FAIXAS.get(x.get("tipo"))
        x["nivel_proprio"] = a.get("nivel")
        x["nivel"] = forcar_nivel if forcar_nivel is not None else a.get("nivel") if a.get("nivel") is not None else c["nivel"]
        x["faixa_w"], x["faixa_preco"], x["preco"] = None, None, None
        if faixa:
            x["faixa_w"], x["faixa_preco"] = list(faixa[0]), list(faixa[1])
            x["potencia_w"], x["preco"] = faixa[0][x["nivel"]], faixa[1][x["nivel"]]
        x["kwh_produto"] = None
        if produto:
            x["produto_id"] = produto["id"]
            x["preco"] = None                              # o preço dele já está no orçamento
            if produto.get("potencia_w"):
                x["potencia_w"], x["origem"] = produto["potencia_w"], "do produto"
            if produto.get("consumo_kwh_mes"):
                x["kwh_produto"], x["origem"] = produto["consumo_kwh_mes"], "do produto"
        for campo in ("potencia_w", "fator", "ponto_id", "nome", "comodo"):
            if a.get(campo) not in (None, ""):
                x[campo] = a[campo]
                if campo in ("potencia_w", "fator"):
                    x["origem"] = "ajustado"
        # tempo de uso: o padrão (ou o ajuste antigo por dia/mês) vale para os dois períodos até ser separado
        horas = a.get("horas_dia") if a.get("horas_dia") is not None else x.pop("horas_dia")
        dias = a.get("dias_mes") if a.get("dias_mes") is not None else x.pop("dias_mes")
        x.pop("horas_dia", None), x.pop("dias_mes", None)
        x["horas_util"] = x["horas_fds"] = horas
        x["dias_util"], x["dias_fds"] = por_semana(dias)
        for campo in ("horas_util", "dias_util", "horas_fds", "dias_fds"):
            if a.get(campo) is not None:
                x[campo] = a[campo]
        mexeu = any(a.get(k) is not None for k in ("potencia_w", "fator", "horas_dia", "dias_mes",
                                                   "horas_util", "dias_util", "horas_fds", "dias_fds"))
        horas_semana = x["horas_util"] * x["dias_util"] + x["horas_fds"] * x["dias_fds"]
        kwh = x["potencia_w"] * horas_semana * SEMANAS * x["fator"] / 1000
        x["do_rotulo"] = bool(x["kwh_produto"] and not mexeu)
        if x["kwh_produto"] and not mexeu:
            kwh = x["kwh_produto"]
        x["kwh_mes"] = round(kwh * x["quantidade"], 2)
    return sorted(saida.values(), key=lambda x: -x["kwh_mes"])


def resumo(con, versao, dados, lista_pecas):
    """o que a página leva: aparelhos, tomadas e tarifa. Nunca o nome do produto."""
    itens = equipamentos(con, versao, dados, lista_pecas)
    tomadas = []
    for p in _linhas(con, "SELECT * FROM ponto_instalacao WHERE versao = ? AND removido = 0 AND plano = 'eletrica' "
                          "ORDER BY id", (versao,)):
        if p["tipo"] not in ("tomada", "chuveiro"):
            continue
        ligados = [x for x in itens if x["ponto_id"] == p["id"]]
        cabe = p["tensao_v"] * p["corrente_a"] if p["tensao_v"] and p["corrente_a"] else None
        watts = sum(x["potencia_w"] * x["quantidade"] for x in ligados)
        tomadas.append({"id": p["id"], "comodo": p["comodo"], "altura": p["altura"], "tensao_v": p["tensao_v"],
                        "corrente_a": p["corrente_a"], "descricao": p["descricao"], "watts": watts, "cabe_w": cabe,
                        "ligados": [x["nome"] for x in ligados]})
    c = casa(con, versao)
    cenarios = []
    for n, nome in enumerate(NIVEIS):
        lote = equipamentos(con, versao, dados, lista_pecas, forcar_nivel=n)
        cenarios.append({"nome": nome, "compra": sum(x["preco"] * x["quantidade"] for x in lote if x["preco"]),
                         "kwh": round(sum(x["kwh_mes"] for x in lote), 1)})
    return {"itens": itens, "tomadas": tomadas, "tarifa": tarifa(con, versao), "casa": c, "agua": agua_quente(c),
            "niveis": list(NIVEIS), "cenarios": cenarios,
            "bandeiras": [{"nome": n, "valor": v} for n, v in BANDEIRAS]}


def gravar_consumo(con, versao, chave, dados):
    limites = {"potencia_w": (0, 20000), "horas_dia": (0, 24), "dias_mes": (0, 31), "fator": (0, 1),
               "horas_util": (0, 24), "dias_util": (0, 5), "horas_fds": (0, 24), "dias_fds": (0, 2)}
    if chave == "extra:novo":
        if not str(dados.get("nome") or "").strip():
            raise ValueError("dê um nome ao aparelho")
        n = con.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM consumo").fetchone()[0]
        chave = f"extra:{n}"
    if not re.fullmatch(r"(ap:[a-z_]+|ponto:\d+|extra:\d+)", chave):
        raise ValueError("aparelho desconhecido")
    novos = {}
    limites["nivel"] = (0, 2)
    for campo in (*limites, "ponto_id", "produto_id", "nome", "comodo", "removido"):
        if campo not in dados:
            continue
        v = dados[campo]
        if v in (None, ""):
            v = None
        elif campo in limites:
            v = float(str(v).replace(",", "."))
            if not limites[campo][0] <= v <= limites[campo][1]:
                raise ValueError(f"{campo} fora do intervalo {limites[campo]}")
            v = int(v) if campo == "nivel" else v
        elif campo in ("ponto_id", "produto_id", "removido"):
            v = int(v)
        else:
            v = str(v).strip()[:80]
        novos[campo] = v
    if "nome" in novos and novos["nome"] is None:
        novos["nome"] = ""
    if "comodo" in novos and novos["comodo"] is None:
        novos["comodo"] = ""
    novos.setdefault("removido", 0)
    con.execute("INSERT OR IGNORE INTO consumo (versao, chave) VALUES (?, ?)", (versao, chave))
    con.execute(f"UPDATE consumo SET {', '.join(k + ' = ?' for k in novos)} WHERE versao = ? AND chave = ?",
                (*novos.values(), versao, chave))
    return chave


def gravar_tarifa(con, versao, dados):
    for chave, (minimo, maximo) in {"kwh": (.05, 10), "impostos": (0, 60), "pessoas": (1, 12), "fora": (0, 20),
                                    "nivel": (0, 2), "agua": (0, 2), "banho": (1, 40), "preco_gas": (0, 60)}.items():
        if dados.get(chave) in (None, ""):
            continue
        v = float(str(dados[chave]).replace(",", "."))
        if not minimo <= v <= maximo:
            raise ValueError(f"{chave} fora do intervalo ({minimo} a {maximo})")
        con.execute("INSERT OR REPLACE INTO energia_config VALUES (?, ?, ?)", (versao, chave, v))


# ------------------------------------------------------------------ circulação de ar (ilustrativa, não é simulação)
def _centro(r):
    return [round((r[0] + r[2]) / 2, 2), round((r[1] + r[3]) / 2, 2)]


def _junto(abertura, comodo):
    x, y = _centro(abertura)
    a, b, c, d = comodo
    return a - .2 <= x <= c + .2 and b - .2 <= y <= d + .2


def fluxo_padrao(dados, pontos):
    """ponto de partida pelas janelas, portas e aparelhos; a IA ou a pessoa pode gravar por cima"""
    saida = {"sem": {}, "com": {}}
    for c in dados.get("comodos", []):
        r, nome = c["r"], c["nome"]
        meio = _centro(r)
        janelas = [_centro(j["r"]) for j in dados.get("janelas", []) if _junto(j["r"], r)]
        portas = [_centro(p["r"]) for p in dados.get("portas", []) if _junto(p["r"], r)]
        caminhos = [[j, meio, portas[0]] if portas else [j, meio] for j in janelas]
        texto = ("Entra pela janela e sai pela porta; depende do vento." if janelas and portas else
                 "Só a janela renova o ar; depende do vento." if janelas else
                 "Sem janela: o ar quase não se renova.")
        saida["sem"][nome] = {"caminhos": caminhos, "descricao": texto}
        com, frases = list(caminhos), []
        for p in pontos:
            if p["plano"] != "climatizacao" or p["comodo"] != nome or p["tipo"] == "condensadora":
                continue
            o = [p["x"], p["y"]]
            if p["tipo"] == "ventilador_teto":
                for fx, fy in ((.15, .5), (.85, .5), (.5, .15), (.5, .85)):
                    com.append([o, [round(r[0] + (r[2] - r[0]) * fx, 2), round(r[1] + (r[3] - r[1]) * fy, 2)]])
                frases.append("o ventilador de teto espalha o ar para os lados")
            elif p["tipo"] == "exaustor":
                com.append([meio, o])
                frases.append("o exaustor puxa o ar para fora")
            else:
                alvo = [round(min(max(2 * meio[0] - o[0], r[0] + .2), r[2] - .2), 2),
                        round(min(max(2 * meio[1] - o[1], r[1] + .2), r[3] - .2), 2)]
                for giro in (-.25, 0, .25):
                    dx, dy = alvo[0] - o[0], alvo[1] - o[1]
                    com.append([o, [round(min(max(o[0] + dx - dy * giro, r[0] + .1), r[2] - .1), 2),
                                    round(min(max(o[1] + dy + dx * giro, r[1] + .1), r[3] - .1), 2)]])
                frases.append(f"o {'ar-condicionado' if p['tipo'] == 'ar_split' else p['tipo']} empurra o ar através do cômodo")
        saida["com"][nome] = {"caminhos": com, "descricao": (texto + " Com os aparelhos, " + " e ".join(frases) + ".") if frases else texto}
    return saida


def fluxo(con, versao, dados):
    pontos = _linhas(con, "SELECT * FROM ponto_instalacao WHERE versao = ? AND removido = 0", (versao,))
    saida = fluxo_padrao(dados, pontos)
    for r in _linhas(con, "SELECT * FROM fluxo_ar WHERE versao = ?", (versao,)):
        saida[r["cenario"]][r["comodo"]] = {"caminhos": json.loads(r["caminhos"]), "descricao": r["descricao"]}
    return saida


def gravar_fluxo(con, versao, linhas, origem="ia"):
    import banco
    for l in linhas:
        if l["cenario"] not in ("sem", "com"):
            raise ValueError("cenario deve ser 'sem' ou 'com'")
        caminhos = [[[float(x), float(y)] for x, y in c] for c in l.get("caminhos", [])]
        con.execute("INSERT OR REPLACE INTO fluxo_ar (versao, cenario, comodo, caminhos, descricao, origem, atualizado_em) "
                    "VALUES (?,?,?,?,?,?,?)", (versao, l["cenario"], str(l["comodo"])[:80], json.dumps(caminhos),
                                               str(l.get("descricao") or "")[:400], origem, banco.agora()))


def setas(fluxos, px, py):
    """os dois cenários, como grupos do SVG da planta de climatização"""
    grupos = []
    for cenario, cor in (("sem", "#7a8a99"), ("com", "#1f7a8c")):
        g = [f'<g class="ar ar-{cenario}"{" display=\"none\"" if cenario == "sem" else ""} fill="none" stroke="{cor}" '
             f'stroke-width="5" stroke-linecap="round" stroke-dasharray="14 10" opacity=".85" pointer-events="none">']
        for item in fluxos[cenario].values():
            for c in item["caminhos"]:
                if len(c) < 2:
                    continue
                pts = [(px(x), py(y)) for x, y in c]
                g.append('<path d="M' + "L".join(f"{x} {y}" for x, y in pts) + '"/>')
                (x0, y0), (x1, y1) = pts[-2], pts[-1]
                n = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** .5 or 1
                ux, uy = (x1 - x0) / n, (y1 - y0) / n
                g.append(f'<path stroke-dasharray="none" d="M{x1 - 18 * ux + 11 * uy:.1f} {y1 - 18 * uy - 11 * ux:.1f}'
                         f'L{x1} {y1}L{x1 - 18 * ux - 11 * uy:.1f} {y1 - 18 * uy + 11 * ux:.1f}"/>')
        grupos.append("".join(g) + "</g>")
    return "".join(grupos)


def textos_do_fluxo(fluxos, comodos, titulos):
    linhas = "".join(f'<tr><td>{e(titulos.get(c["nome"], c["nome"]))}</td><td>{e(fluxos["sem"][c["nome"]]["descricao"])}</td>'
                     f'<td>{e(fluxos["com"][c["nome"]]["descricao"])}</td></tr>' for c in comodos)
    return ('<h3>Circulação de ar</h3><table class="ar-textos"><thead><tr><th>Cômodo</th><th>Sem aparelhos</th>'
            f'<th>Com os aparelhos</th></tr></thead><tbody>{linhas}</tbody></table>'
            '<p class="nota">Desenho ilustrativo, pelas janelas, portas e aparelhos. Não é uma simulação de vento.</p>')


def main(args):
    sys.stdout.reconfigure(encoding="utf-8")
    import banco
    import quiz
    from pathlib import Path
    if not args:
        raise SystemExit(__doc__)
    pasta, versao = banco.localizar(Path(args[0]).resolve())
    acao = args[1] if len(args) > 1 else "listar"
    opcoes = dict(zip(args[2:], args[3:]))
    with quiz.abrir(pasta) as con:
        if acao == "tarifa":
            gravar_tarifa(con, versao, {"kwh": opcoes.get("--kwh"), "impostos": opcoes.get("--impostos")})
        elif acao == "casa":
            gravar_tarifa(con, versao, {k.lstrip("-").replace("-", "_"): v for k, v in opcoes.items()})
        elif acao == "consumo":
            nomes = {"--potencia": "potencia_w", "--fator": "fator", "--nivel": "nivel", "--semana": "horas_util",
                     "--dias-semana": "dias_util", "--fds": "horas_fds", "--dias-fds": "dias_fds"}
            resto = dict(zip(args[3::2], args[4::2]))
            gravar_consumo(con, versao, args[2], {nomes[k]: v for k, v in resto.items() if k in nomes})
        elif acao == "fluxo":
            gravar_fluxo(con, versao, json.loads(Path(args[2]).read_text(encoding="utf-8")))
        else:
            arq = Path(args[0]).resolve() / "projeto.json"
            dados = json.loads(arq.read_text(encoding="utf-8"))
            import pecas
            t = tarifa(con, versao)
            itens = equipamentos(con, versao, dados, pecas.listar(con, versao))
            for x in itens:
                print(f'{x["chave"]:16} {x["nome"]:24} {x["potencia_w"]:6.0f} W  seg-sex {x["horas_util"]:4.1f} h x {x["dias_util"]:g}  '
                      f'sáb-dom {x["horas_fds"]:4.1f} h x {x["dias_fds"]:g}  {x["kwh_mes"]:6.1f} kWh  R$ {x["kwh_mes"] * t["kwh"]:7.2f}  {x["origem"]}')
            total = sum(x["kwh_mes"] for x in itens)
            agua = agua_quente(casa(con, versao))
            if "gas" in agua:
                print(f'água quente: {agua["quantidade"]} {agua["unidade"]} de {agua["gas"]}, R$ {agua["custo"]:.2f} por mês')
            print(f'total {total:.1f} kWh/mês, R$ {total * t["kwh"]:.2f} (tarifa R$ {t["kwh"]:.2f}, bandeira verde)')


if __name__ == "__main__":
    main(sys.argv[1:])
