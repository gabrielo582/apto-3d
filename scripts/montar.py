"""Ponto de entrada das três etapas.
Uso: python montar.py <apartamento.py> <pasta_saida> 1|2|3|tudo [--rapido] [--qualidade rascunho|normal|alta] [--tam L,A,AMOSTRAS]
1 = planta mobiliada   2 = planta com metragens   3 = modelo 3D e fotos"""
import os, runpy, subprocess, sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
CORTE = "1.2"                       # altura em que as paredes são cortadas nas vistas gerais (maquete)


def descrever(arquivo, saida, corte=None):
    """roda a descrição do apartamento e grava o json"""
    if corte:
        os.environ["CORTE"] = corte
    else:
        os.environ.pop("CORTE", None)
    sys.path.insert(0, str(AQUI))
    import apto_api, banco, conferir, maquete
    maquete.P = None
    nomes = apto_api.carregar(banco.localizar(saida)[0])
    if nomes:
        print("extensões do projeto:", ", ".join(nomes), flush=True)
        estado, mudou = apto_api.conferir(banco.localizar(saida)[0])
        if estado == "mudou" and not os.environ.get("APTO_CHECANDO"):
            raise SystemExit("a skill mudou em partes que as suas extensões sobrescrevem: " + ", ".join(mudou) +
                             "\nRevise (references/extensoes.md) e rode: extensoes.py checar <projeto>")
        if estado == "nunca" and not os.environ.get("APTO_CHECANDO"):
            print("AVISO: extensões ainda não checadas: rode extensoes.py checar <projeto>", flush=True)
    runpy.run_path(str(arquivo), run_name="apartamento")
    if maquete.P is None:
        raise SystemExit("a descrição precisa chamar iniciar() (veja assets/exemplo/apartamento.py)")
    passos, corpos = maquete.gerar(saida)
    if not corte:
        for aviso in conferir.conferir(maquete.P):
            print("AVISO:", aviso, flush=True)
    print("maquete cortada" if corte else "modelo", f"{passos} passos, {corpos} peças")


def rodar(script, *args):
    subprocess.run([sys.executable, str(AQUI / script), *args], check=True)


def main():
    args = sys.argv[1:]
    if len(args) < 3 or args[2] not in ("1", "2", "3", "tudo"):
        raise SystemExit(__doc__)
    arquivo, saida, etapa, extras = Path(args[0]).resolve(), Path(args[1]).resolve(), args[2], args[3:]
    import banco, historico
    projeto = banco.localizar(saida)[0]
    historico.tentar(projeto, f"antes de gerar (etapa {etapa})", arquivo)
    descrever(arquivo, saida)
    if etapa in ("1", "tudo"):
        rodar("planta2d.py", str(saida), "mobiliada")
    if etapa in ("2", "tudo"):
        rodar("planta2d.py", str(saida), "medidas")
    if etapa in ("3", "tudo"):
        descrever(arquivo, saida, CORTE)
        sys.stdout.flush()
        rodar("render.py", str(saida), *extras)
    historico.tentar(projeto, f"gerou plantas e modelo (etapa {etapa})", arquivo)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
