"""Modelo 3D (.sc) e fotos realistas (path tracing na placa de vídeo) no SolidCraft.
Uso: python render.py <pasta_saida> [--rapido] [--qualidade rascunho|normal|alta] [--tam 1200,900,96] [--lote N] [--limite SEG] [--refazer] [--max N] [--intervalo SEG] [nome ...]
--lote N: no máximo N fotos por execução (rode de novo para continuar); as que já existem são puladas.
--limite SEG: tempo máximo por foto antes de tentar de novo (padrão 900). --refazer: gera de novo mesmo as prontas.
--qualidade: rascunho (mais rápido), normal (padrão) ou alta (maior e bem mais demorada). --tam tem prioridade sobre ela.
As fotos saem em paralelo: começa com um processo e, a cada --intervalo (30 s), liga mais um se houver folga de
memória, processador e placa de vídeo, até --max (4). --max 1 faz uma de cada vez.
Se for interrompido, rode de novo: continua de onde parou, inclusive um --refazer pela metade.
--rapido: sem texturas e sem placa de vídeo (snapshot simples), bom para conferir posições."""
import itertools, json, math, os, platform, subprocess, sys, time
from pathlib import Path
from ferramentas import MCP, comando
import fila

TEXTURAS = Path(__file__).resolve().parent.parent / "assets" / "texturas"
# tabela cor -> textura, a mesma que a visita virtual usa
MATERIAIS = {k: v for k, v in json.loads((TEXTURAS.parent / "materiais.json").read_text(encoding="utf-8")).items()
             if k.startswith("#")}


# largura, altura, amostras
QUALIDADES = {"rascunho": "960,720,48", "normal": "1200,900,96", "alta": "1920,1440,128"}


class SolidCraft(MCP):
    def __init__(self, pasta):
        super().__init__("solidcraft", "--headless", "--render-gpu", "--allow-path", str(pasta),
                         "--allow-path", str(TEXTURAS))

    def um(self, comando, **params):
        texto = self.tool("batch", commands=[{"command": comando, "params": params}], verbose=False, rollback=False)
        return json.JSONDecoder().raw_decode(texto)[0]["results"][0]


def montar_sc(pasta, nome):
    """nome.json (lista de comandos) -> nome.sc"""
    subprocess.run(comando("solidcraft", ["run", pasta / f"{nome}.json", "--save", pasta / f"{nome}.sc",
                                          "--quiet"]), check=True, stdout=subprocess.DEVNULL)


def quadro(corpo, passo, veio, n):
    """plano de projeção da textura: perpendicular à menor dimensão da peça (mm)"""
    if corpo["forma"] == "circ":
        x, y, r = corpo["geo"]
        xs, ys = [x - r, x + r], [y - r, y + r]
    else:
        xs, ys = [p[0] for p in corpo["geo"]], [p[1] for p in corpo["geo"]]
    mn = [min(xs) * 1000, min(ys) * 1000, corpo["z0"] * 1000]
    mx = [max(xs) * 1000, max(ys) * 1000, corpo["z1"] * 1000]
    tam = [mx[i] - mn[i] for i in range(3)]
    fino = tam.index(min(tam))
    if fino == 2:
        u, v = (0, 1) if (veio == "" or tam[0] >= tam[1]) else (1, 0)
    else:
        h = 1 if fino == 0 else 0
        u, v = (2, h) if veio == "v" else (h, 2)
    origem = [0.0, 0.0, 0.0]
    origem[fino] = mx[fino]
    if veio == "v":
        origem[v] = n * 137.0
    eixo = lambda i: [passo if k == i else 0 for k in range(3)]
    return {"origin": origem, "u": eixo(u), "v": eixo(v)}


# o SolidCraft guarda no máximo 128 texturas por modelo: havendo mais peças, ficam as que mais aparecem na foto
LIMITE_TEXTURAS = 128


def caixa(c):
    """(mínimo, máximo) da peça, em metros"""
    if c["forma"] == "circ":
        x, y, r = c["geo"]
        return (x - r, y - r, c["z0"]), (x + r, y + r, c["z1"])
    xs, ys = [p[0] for p in c["geo"]], [p[1] for p in c["geo"]]
    return (min(xs), min(ys), c["z0"]), (max(xs), max(ys), c["z1"])


def tapado(olho, ponto, blocos):
    """o segmento do olho até o ponto atravessa algum bloco?"""
    d = [ponto[i] - olho[i] for i in range(3)]
    for mn, mx in blocos:
        entra, sai = 0.0, 0.97
        for i in range(3):
            if abs(d[i]) < 1e-9:
                if not mn[i] <= olho[i] <= mx[i]:
                    break
                continue
            a, b = (mn[i] - olho[i]) / d[i], (mx[i] - olho[i]) / d[i]
            entra, sai = max(entra, min(a, b)), min(sai, max(a, b))
            if entra >= sai:
                break
        else:
            return True
    return False


def pecas_com_textura(corpos, f=None, limite=LIMITE_TEXTURAS):
    """nomes das peças que recebem textura. Sem foto: as maiores. Com foto: as que mais ocupam a imagem,
    contando o tamanho, a distância, o campo de visão e o que está atrás de parede ou móvel."""
    servem = [c for c in corpos if c["cor"] in MATERIAIS]
    if len(servem) <= limite:
        return {c["nome"] for c in servem}
    caixas = {c["nome"]: caixa(c) for c in servem}

    def area(nome):
        lados = sorted(b - a for a, b in zip(*caixas[nome]))
        return lados[1] * lados[2]
    if not f:
        return set(sorted(caixas, key=area, reverse=True)[:limite])
    olho = f["olho"]
    frente = [a - o for a, o in zip(f["alvo"], olho)]
    norma = math.sqrt(sum(v * v for v in frente)) or 1
    cosseno = math.cos(min(f["fov"] * .75, 3.0))
    grandes = [n for n in caixas if area(n) > .8]            # só parede e móvel grande escondem

    def nota(nome):
        mn, mx = caixas[nome]
        blocos = [caixas[n] for n in grandes if n != nome]
        vistos, perto = 0, None
        for ponto in itertools.product(*[(a + (b - a) * .1, (a + b) / 2, b - (b - a) * .1) for a, b in zip(mn, mx)]):
            v = [p - o for p, o in zip(ponto, olho)]
            d = math.sqrt(sum(x * x for x in v)) or 1e-6
            if sum(x * y for x, y in zip(v, frente)) / (d * norma) >= cosseno and not tapado(olho, ponto, blocos):
                vistos += 1
                perto = d if perto is None else min(perto, d)
        tamanho = area(nome)
        return (1, tamanho * vistos / 27 / max(perto, .5) ** 2) if vistos else (0, tamanho)
    return set(sorted(caixas, key=nota, reverse=True)[:limite])


def aplicar_materiais(sc, dados, largura, altura, amostras, f=None, calado=False):
    ceu = {"kind": "sky", "rotation_rad": 0, "intensity": 1.0,
           "gradient": {"zenith": [1, 1, 1], "horizon": [1, .96, .91], "ground": [.55, .5, .45]}}
    sc.um("render.settings.set", name="fotos", set={
        "width": largura, "height": altura, "exposure_ev": 0.45,
        "job": {"method": "gpu_path", "options": {
            "samples": amostras, "max_depth": 5, "denoise": True, "tone_map": "aces_fitted",
            "denoise_settings": {"passes": 1, "strength": 0.3, "firefly_suppression": True},
            "texture_filtering": False, "supersampling": 1, "environment": ceu}}})
    info = {c["nome"]: c for c in dados["corpos"]}
    alvos, pos = [], 0
    while pos is not None:
        r = sc.um("render.library.targets", offset=pos)
        alvos += r["items"]
        pos = r.get("next_offset")
    n, falhas, vidros = 0, [], 0
    escolhidas = pecas_com_textura(dados["corpos"], f)
    lisas = sum(c["cor"] in MATERIAIS for c in dados["corpos"]) - len(escolhidas)
    for a in alvos:
        c = info.get(a["name"])
        if not c or a["name"] not in escolhidas:
            continue
        arq, passo, veio = MATERIAIS[c["cor"]]
        try:
            sc.um("render.surface.import", replace=True, name="fotos", body_index=a["ordinal"], body_name=a["name"],
                  frame=quadro(c, passo, veio, n), maps={"base_color_srgb": {"path": str(TEXTURAS / arq)}},
                  provenance={"author": "ambientCG", "source": "ambientcg.com", "license": "CC0-1.0"})
            n += 1
        except RuntimeError as e:
            falhas.append((a["name"], str(e)[:300]))
    for a in alvos:
        if a["opacity"] < 1:
            rev = sc.um("render.library.targets")["revision"]
            sc.um("render.optics.bind", expected_revision=rev, name="fotos", body_index=a["ordinal"],
                  body_name=a["name"],
                  optics={"ior": 1.5, "boundary": "thin_sheet", "thickness_mm": 6, "shadow_transmission": True})
            vidros += 1
    if calado and not falhas:
        return
    print(f"texturas em {n} peças" + (f" ({lisas} com cor lisa, as que menos aparecem)" if lisas else "")
          + f", {vidros} vidros, {len(falhas)} falhas", falhas[:2], flush=True)


def camera(f):
    olho, alvo = f["olho"], f["alvo"]
    v = [(o - a) * 1000 for o, a in zip(olho, alvo)]
    d = math.sqrt(sum(c * c for c in v))
    return {"target": [a * 1000 for a in alvo], "distance": d, "fov": f["fov"], "up": "z", "roll": 0,
            "yaw": math.atan2(-v[0], -v[1]), "pitch": math.asin(v[2] / d)}


def opcao(args, nome, padrao):
    """tira "--nome valor" da lista e devolve o valor (ou o padrão)"""
    if nome not in args:
        return padrao
    i = args.index(nome)
    valor = args[i + 1]
    del args[i:i + 2]
    return valor


def render_uma(sc, f, pasta, limite, ativos=lambda: 1):
    """uma foto por path tracing; se passar do limite de tempo, levanta erro (quem chama tenta de novo).
    O limite cresce com o número de processos, que dividem a mesma placa."""
    t = time.time()
    sc.um("render.settings.set", name="fotos", set={"camera": camera(f)})
    job = sc.um("render.start", setup="fotos", replace=True)["job"]
    final = pasta / "fotos" / f"{f['nome']}.png"
    parcial = pasta / "fotos" / ".parcial" / final.name       # só vira a foto quando está inteira
    parcial.parent.mkdir(exist_ok=True)
    while True:
        r = sc.um("render.status", job=job)
        if r.get("error"):
            raise RuntimeError(r["error"])
        try:
            sc.um("render.export", job=job, path=str(parcial), overwrite=True)
            os.replace(parcial, final)
            return time.time() - t
        except RuntimeError as e:
            if time.time() - t > limite * max(ativos(), 1):
                raise RuntimeError(f"tempo esgotado: {e} {json.dumps(r)[:300]}")
            time.sleep(3)


class Fotografo:
    """um processo do SolidCraft; abre o modelo da foto pedida e o reaproveita nas seguintes"""

    def __init__(self, pasta, fotos, dados, tamanho, limite):
        self.pasta, self.fotos, self.dados, self.tamanho, self.limite = pasta, fotos, dados, tamanho, limite
        self.sc = self.modelo = None

    def fazer(self, item, ativos):
        modelo, nome = item
        # havendo mais peças que texturas, a escolha muda a cada foto: reabre o modelo
        muitas = sum(c["cor"] in MATERIAIS for c in self.dados[modelo]["corpos"]) > LIMITE_TEXTURAS
        if self.modelo != modelo or muitas:
            self.fechar()
            self.sc = SolidCraft(self.pasta)
            self.sc.um("open", path=str(self.pasta / f"{modelo}.sc"))
            aplicar_materiais(self.sc, self.dados[modelo], *self.tamanho, f=self.fotos[nome], calado=True)
            self.modelo = modelo
        render_uma(self.sc, self.fotos[nome], self.pasta, self.limite, ativos)

    def matar(self):
        if self.sc:
            self.sc.p.kill()

    def fechar(self):
        if self.sc:
            self.sc.fechar()
        self.sc = self.modelo = None


def retomar(pasta, tam, pedidas, refazer):
    """desde quando uma foto conta como pronta. 0 = qualquer foto existente serve.
    Um --refazer anota a hora em fotos/fila.json; se parar no meio, a próxima execução continua dele."""
    arq = pasta / "fotos" / "fila.json"
    planta = (pasta / "projeto.json").stat().st_mtime
    try:
        antes = json.loads(arq.read_text(encoding="utf-8"))
        if antes["tam"] == tam and antes["pedidas"] == sorted(pedidas) and antes["desde"] >= planta:
            print("continuando o que ficou pela metade", flush=True)
            return antes["desde"]
    except (OSError, ValueError, KeyError):
        pass
    if not refazer:
        return 0
    desde = time.time()
    arq.write_text(json.dumps({"desde": desde, "tam": tam, "pedidas": sorted(pedidas)}), encoding="utf-8")
    return desde


def main():
    args = sys.argv[1:]
    rapido = "--rapido" in args
    if rapido:
        args.remove("--rapido")
    forcar = "--forcar-gpu" in args
    if forcar:
        args.remove("--forcar-gpu")
    refazer = "--refazer" in args
    if refazer:
        args.remove("--refazer")
    if not rapido and not forcar and "microsoft" in platform.release().lower():
        raise SystemExit("WSL: o render com a placa de vídeo já derrubou o WSL inteiro em teste. Use --rapido aqui, gere "
                         "as fotos no Windows ou, sabendo do risco para o que estiver rodando no WSL, --forcar-gpu.")
    qualidade = opcao(args, "--qualidade", "normal")
    if qualidade not in QUALIDADES:
        raise SystemExit("--qualidade aceita: " + ", ".join(QUALIDADES))
    tam = opcao(args, "--tam", QUALIDADES[qualidade])
    limite = int(opcao(args, "--limite", "900"))          # segundos por foto; passou disso, tenta de novo
    restante = int(opcao(args, "--lote", "0")) or None    # fotos por execução; 0 = todas
    maximo = max(int(opcao(args, "--max", "4")), 1)
    intervalo = int(opcao(args, "--intervalo", "30"))
    pasta, pedidas = Path(args[0]).resolve(), args[1:]
    largura, altura, amostras = map(int, tam.split(","))
    (pasta / "fotos").mkdir(exist_ok=True)
    modelos = {False: "projeto", True: "maquete"}
    todas = json.loads((pasta / "projeto.json").read_text(encoding="utf-8"))["fotos"]
    desde = 0 if rapido else retomar(pasta, tam, pedidas, refazer)
    pronta = lambda f: (a := pasta / "fotos" / f"{f['nome']}.png").is_file() and a.stat().st_mtime >= desde
    na_fila, dados, sobrou = [], {}, False
    for cortada, nome in modelos.items():
        lista = [f for f in todas if f["maquete"] == cortada and (not pedidas or f["nome"] in pedidas)]
        if not lista and cortada:
            continue
        # as fotos que já existem ficam como estão: uma execução que parou continua de onde parou
        pendentes = [f for f in lista if (rapido and refazer) or not pronta(f)]
        if len(pendentes) < len(lista):
            print(f"já prontas, puladas: {len(lista) - len(pendentes)} ({nome})", flush=True)
        if restante is not None:
            sobrou = sobrou or len(pendentes) > restante
            pendentes = pendentes[:restante]
            restante -= len(pendentes)
        if not pendentes:
            sc = pasta / f"{nome}.sc"                 # a planta mudou depois do modelo: remonta, mesmo sem foto nova
            if not sc.is_file() or sc.stat().st_mtime < (pasta / f"{nome}.json").stat().st_mtime:
                montar_sc(pasta, nome)
                print("modelo", f"{nome}.sc", "atualizado; as fotos existentes são da versão anterior", flush=True)
            print(f"nada pendente em {nome}", flush=True)
            continue
        dados[nome] = json.loads((pasta / f"{nome}.json").read_text(encoding="utf-8"))
        montar_sc(pasta, nome)
        print("modelo", f"{nome}.sc", flush=True)
        if rapido:
            for f in pendentes:
                subprocess.run(comando("solidcraft", ["snapshot", str(pasta / f"{nome}.sc"), "--out",
                                str(pasta / "fotos" / f"{f['nome']}.png"), "--camera", json.dumps({k: v for k, v in camera(f).items() if k not in ("up", "roll")}),
                                "--width", str(largura), "--height", str(altura), "--no-grid", "--no-axes"]),
                               check=True, stdout=subprocess.DEVNULL)
                print("ok", f["nome"], flush=True)
            continue
        na_fila += [(nome, f["nome"]) for f in pendentes]

    falhas = []
    if na_fila:
        fotos = {f["nome"]: f for f in todas}
        tamanho = (largura, altura, amostras)
        try:
            ruins = fila.rodar(na_fila, lambda: Fotografo(pasta, fotos, dados, tamanho, limite),
                               maximo=min(maximo, len(na_fila)), intervalo=intervalo,
                               avisar=lambda m: print(m + "\n", end="", flush=True))
        except KeyboardInterrupt:
            raise SystemExit("interrompido: rode o mesmo comando para continuar de onde parou")
        falhas = [nome for _, nome in ruins]
    if "projeto" in dados and not rapido:              # .sc guardado já com as texturas
        sc = SolidCraft(pasta)
        sc.um("open", path=str(pasta / "projeto.sc"))
        aplicar_materiais(sc, dados["projeto"], largura, altura, amostras)
        sc.um("save", path=str(pasta / "projeto.sc"))
        sc.fechar()
    if not sobrou and not falhas and not rapido:
        (pasta / "fotos" / "fila.json").unlink(missing_ok=True)
    try:
        (pasta / "fotos" / ".parcial").rmdir()          # só sai se estiver vazia
    except OSError:
        pass
    feitas = sum(1 for f in todas if (pasta / "fotos" / f"{f['nome']}.png").is_file())
    print(f"fotos prontas: {feitas} de {len(todas)}", flush=True)
    if falhas:
        print("não saíram (rode de novo para tentar só estas):", ", ".join(falhas), flush=True)
        raise SystemExit(1)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
