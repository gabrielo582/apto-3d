"""Lista e confere as extensões de um projeto (references/extensoes.md).
Uso: python extensoes.py listar <projeto>
     python extensoes.py checar <projeto> [apartamento.py]
checar gera as plantas, o modelo e a lista de compras com as extensões; se nada falhar, anota em
extensoes/versoes.json que elas servem para esta versão da skill. Olhe as plantas em extensoes/teste/."""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

import apto_api, banco, historico, levantamento, modelo


def checar(projeto, versao, descricao=None):
    nomes = apto_api.carregar(projeto)
    if not nomes:
        raise SystemExit(f"não há extensões em {apto_api.pasta_de(projeto)}")
    descricao = Path(descricao) if descricao else None
    if descricao is None:
        for saida in (projeto / versao / "saida", projeto):
            descricao = historico.descricao_de(saida)
            if descricao:
                break
    if not descricao or not descricao.is_file():
        raise SystemExit("não achei o apartamento.py: informe o caminho depois do projeto")
    extensoes = apto_api.pasta_de(projeto)
    with tempfile.TemporaryDirectory() as tmp:
        saida = Path(tmp) / "saida"
        r = subprocess.run([sys.executable, str(Path(__file__).with_name("montar.py")), str(descricao.resolve()), str(saida), "2"],
                           env={**os.environ, "APTO_EXTENSOES": str(extensoes), "APTO_CHECANDO": "1"})
        if r.returncode:
            raise SystemExit("falhou: corrija a extensão; nada foi anotado")
        lista = levantamento.levantar(json.loads((saida / "projeto.json").read_text(encoding="utf-8")))
        (extensoes / "teste").mkdir(exist_ok=True)
        for png in saida.glob("*.png"):
            shutil.copy2(png, extensoes / "teste" / png.name)
    (extensoes / "versoes.json").write_text(json.dumps(
        {"skill": modelo.versao_da_skill(), "api": apto_api.API, "bases": apto_api.bases()}, indent=1), encoding="utf-8")
    print(f"ok: {', '.join(nomes)} ({len(lista['itens'])} itens no orçamento). Confira as plantas em {extensoes / 'teste'}")


def main(args):
    if len(args) < 2 or args[0] not in ("listar", "checar"):
        raise SystemExit(__doc__)
    projeto, versao = banco.localizar(args[1])
    if args[0] == "checar":
        return checar(projeto, versao, args[2] if len(args) > 2 else None) or 0
    nomes = apto_api.carregar(projeto)
    estado, mudou = apto_api.conferir(projeto) if nomes else ("ok", [])
    print("extensões:", ", ".join(nomes) or "nenhuma")
    if nomes:
        print({"ok": "em dia", "nunca": "ainda não checadas: rode checar", "mudou": "REVISE, a base mudou: " + ", ".join(mudou)}[estado])
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
