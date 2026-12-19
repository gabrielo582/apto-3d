"""Modelo 3D (.sc) e fotos realistas (path tracing na placa de vídeo) no SolidCraft.
Uso: python render.py <pasta_saida> [--rapido] [--tam 1200,900,96] [nome_da_foto ...]
--rapido: sem texturas e sem placa de vídeo (snapshot simples), bom para conferir posições."""
import json, math, platform, subprocess, sys, time
from pathlib import Path
from ferramentas import MCP, achar

TEXTURAS = Path(__file__).resolve().parent.parent / "assets" / "texturas"
# tabela cor -> textura, a mesma que a visita virtual usa
MATERIAIS = {k: v for k, v in json.loads((TEXTURAS.parent / "materiais.json").read_text(encoding="utf-8")).items()
             if k.startswith("#")}


class SolidCraft(MCP):
    def __init__(self, pasta):
        super().__init__("solidcraft", "--headless", "--render-gpu", "--allow-path", str(pasta),
                         "--allow-path", str(TEXTURAS))

    def um(self, comando, **params):
        texto = self.tool("batch", commands=[{"command": comando, "params": params}], verbose=False, rollback=False)
        return json.JSONDecoder().raw_decode(texto)[0]["results"][0]


def montar_sc(pasta, nome):
    """nome.json (lista de comandos) -> nome.sc"""
    subprocess.run([achar("solidcraft"), "run", str(pasta / f"{nome}.json"), "--save", str(pasta / f"{nome}.sc"),
                    "--quiet"], check=True, stdout=subprocess.DEVNULL)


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


def aplicar_materiais(sc, dados, largura, altura, amostras):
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
    for a in alvos:
        c = info.get(a["name"])
        if not c or c["cor"] not in MATERIAIS:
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
    print(f"texturas em {n} peças, {vidros} vidros, {len(falhas)} falhas", falhas[:2], flush=True)


def camera(f):
    olho, alvo = f["olho"], f["alvo"]
    v = [(o - a) * 1000 for o, a in zip(olho, alvo)]
    d = math.sqrt(sum(c * c for c in v))
    return {"target": [a * 1000 for a in alvo], "distance": d, "fov": f["fov"], "up": "z", "roll": 0,
            "yaw": math.atan2(-v[0], -v[1]), "pitch": math.asin(v[2] / d)}


def main():
    args = sys.argv[1:]
    rapido = "--rapido" in args
    if rapido:
        args.remove("--rapido")
    forcar = "--forcar-gpu" in args
    if forcar:
        args.remove("--forcar-gpu")
    if not rapido and not forcar and "microsoft" in platform.release().lower():
        raise SystemExit("WSL: o render com a placa de vídeo já derrubou o WSL inteiro em teste. Use --rapido aqui, gere "
                         "as fotos no Windows ou, sabendo do risco para o que estiver rodando no WSL, --forcar-gpu.")
    tam = "1200,900,96"
    if "--tam" in args:
        i = args.index("--tam")
        tam = args[i + 1]
        del args[i:i + 2]
    pasta, pedidas = Path(args[0]).resolve(), args[1:]
    largura, altura, amostras = map(int, tam.split(","))
    (pasta / "fotos").mkdir(exist_ok=True)
    modelos = {False: "projeto", True: "maquete"}
    todas = json.loads((pasta / "projeto.json").read_text(encoding="utf-8"))["fotos"]
    for cortada, nome in modelos.items():
        lista = [f for f in todas if f["maquete"] == cortada and (not pedidas or f["nome"] in pedidas)]
        if not lista and cortada:
            continue
        dados = json.loads((pasta / f"{nome}.json").read_text(encoding="utf-8"))
        montar_sc(pasta, nome)
        print("modelo", f"{nome}.sc", flush=True)
        if rapido:
            for f in lista:
                subprocess.run([achar("solidcraft"), "snapshot", str(pasta / f"{nome}.sc"), "--out",
                                str(pasta / "fotos" / f"{f['nome']}.png"), "--camera", json.dumps({k: v for k, v in camera(f).items() if k not in ("up", "roll")}),
                                "--width", str(largura), "--height", str(altura), "--no-grid", "--no-axes"],
                               check=True, stdout=subprocess.DEVNULL)
                print("ok", f["nome"], flush=True)
            continue
        sc = SolidCraft(pasta)
        sc.um("open", path=str(pasta / f"{nome}.sc"))
        aplicar_materiais(sc, dados, largura, altura, amostras)
        for f in lista:
            t = time.time()
            sc.um("render.settings.set", name="fotos", set={"camera": camera(f)})
            job = sc.um("render.start", setup="fotos", replace=True)["job"]
            while True:
                r = sc.um("render.status", job=job)
                if r.get("error"):
                    raise RuntimeError(r["error"])
                try:
                    sc.um("render.export", job=job, path=str(pasta / "fotos" / f"{f['nome']}.png"), overwrite=True)
                    break
                except RuntimeError as e:
                    if time.time() - t > 900:
                        raise RuntimeError(f"{e} {json.dumps(r)[:500]}")
                    time.sleep(3)
            print("ok", f["nome"], f"{time.time() - t:.0f}s", flush=True)
        if not cortada:
            sc.um("save", path=str(pasta / f"{nome}.sc"))       # .sc guardado já com as texturas
        sc.fechar()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
