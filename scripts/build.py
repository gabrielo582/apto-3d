"""Gera o site estático de um projeto, para publicar em qualquer hospedagem (GitHub Pages, Cloudflare Pages...).
Uso: python build.py <projeto, versão ou pasta de saída> [--sem-orcamento] [--sem-preferencias] [--destino <pasta>]
Grava em <versão>/build/: index.html (fotos e anexos), projeto.zip e visao-3d/ (a visita, com o modelo já convertido).
O zip é um modelo que outra pessoa importa (modelo.py): leva o orçamento (item e valor atual) e as preferências
marcadas para compartilhar. --sem-orcamento e --sem-preferencias tiram. Nada é enviado: publicar é com a pessoa."""
import json, shutil, sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path[:0] = [str(AQUI), str(AQUI.parent)]
import galeria
from iniciar import versao_atual

MARCA = ".apto-3d-build"                        # só mexemos numa pasta vazia ou que este script gerou
ABA = '<button role="tab" data-aba="{}">{}</button>'


def localizar(alvo):
    """(pasta de saída, pasta da versão)"""
    pasta = Path(alvo).expanduser().resolve()
    if not pasta.is_dir():
        raise SystemExit(f"não encontrei a pasta {pasta}")
    pasta = versao_atual(pasta)
    saida = pasta if (pasta / "projeto.json").is_file() else pasta / "saida"
    if not (saida / "projeto.json").is_file():
        raise SystemExit(f"não há projeto gerado em {pasta} (rode montar.py antes)")
    return saida, (saida.parent if saida.name == "saida" else saida)


def preparar(destino):
    if destino.exists():
        outros = [p for p in destino.iterdir() if not p.name.startswith(".git")]
        if outros and not (destino / MARCA).is_file():
            raise SystemExit(f"{destino} já tem arquivos que não são de um build: escolha outra pasta com --destino")
        shutil.rmtree(destino / "visao-3d", ignore_errors=True)        # o .git da pessoa fica
    destino.mkdir(parents=True, exist_ok=True)
    (destino / MARCA).write_text("pasta gerada por build.py; é refeita a cada build\n", encoding="utf-8")
    (destino / ".nojekyll").write_text("", encoding="utf-8")           # sem isto o GitHub Pages ignora vendor/


def visita(saida, destino):
    """copia o visualizador e grava o modelo em .glb e o que o servidor responderia em visao-3d/inicial"""
    import banco
    import servidor                              # importar cria um temporário, apagado na saída
    projeto = saida / "projeto.json"
    nome = banco.titulo(saida) or json.loads(projeto.read_text(encoding="utf-8"))["nome"]
    comodos = servidor.comodos_de(projeto.read_bytes())
    print("convertendo o modelo 3D...", flush=True)
    try:
        ident = servidor.registrar((saida / "projeto.sc").read_bytes(), nome, comodos)
    except (OSError, ValueError, RuntimeError) as e:
        raise SystemExit(f"não consegui converter o modelo 3D: {e}")
    tela = destino / "visao-3d"
    for rel, origem in {**servidor.FIXOS, "vendor/LICENSE": servidor.TELA / "vendor" / "LICENSE",
                        "modelo/modelo.glb": servidor.MODELOS[ident][0]}.items():
        if origem.is_file():
            (tela / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(origem, tela / rel)
    pagina = (servidor.TELA / "index.html").read_text(encoding="utf-8").replace("__TOKEN__", "")
    (tela / "index.html").write_text(pagina, encoding="utf-8")
    inicial = {"envio": False, "galeria": True, "id": "modelo", "nome": nome, "comodos": comodos}
    (tela / "inicial").write_text(json.dumps(inicial, ensure_ascii=False), encoding="utf-8")


def main(args):
    com_orcamento, com_preferencias = "--sem-orcamento" not in args, "--sem-preferencias" not in args
    args = [a for a in args if a not in ("--com-orcamento", "--sem-orcamento", "--sem-preferencias")]
    destino = None
    if "--destino" in args:
        i = args.index("--destino")
        if i + 1 >= len(args):
            raise SystemExit(__doc__)
        destino, args = args[i + 1], args[:i] + args[i + 2:]
    if len(args) != 1 or args[0].startswith("-"):
        raise SystemExit(__doc__)
    saida, versao = localizar(args[0])
    destino = Path(destino).expanduser().resolve() if destino else versao / "build"
    preparar(destino)
    descricao = versao / "apartamento.py"
    galeria.main(saida, descricao if descricao.is_file() else None, com_orcamento=com_orcamento, destino=destino,
                 com_preferencias=com_preferencias)
    pagina = (destino / "galeria.html").read_text(encoding="utf-8")
    (destino / "galeria.html").unlink()
    pagina = galeria.sem_rotina(pagina)
    if (saida / "projeto.sc").is_file():
        visita(saida, destino)
        (destino / "visao-3d" / "orcamento").write_text(galeria.pecas_da_pagina(pagina), encoding="utf-8")
        (destino / "visao-3d" / "planos").write_text(galeria.planos_da_pagina(pagina), encoding="utf-8")
        pagina = pagina.replace('data-3d="nao"', 'data-3d="sim"', 1)
    else:
        pagina = pagina.replace(ABA.format("3d", "3D"), "", 1)
        print("sem projeto.sc: o site saiu sem a visita 3D")
    if not com_orcamento:
        pagina = pagina.replace(ABA.format("orcamento", "Orçamento"), "", 1)
    (destino / "index.html").write_text(pagina, encoding="utf-8")
    arquivos = [p for p in destino.rglob("*") if p.is_file() and ".git" not in p.relative_to(destino).parts]
    total, maior = sum(p.stat().st_size for p in arquivos), max(arquivos, key=lambda p: p.stat().st_size)
    print(f"build pronto em {destino}: {len(arquivos)} arquivos, {total / 1e6:.1f} MB, "
          f"orçamento: {'incluído' if com_orcamento else 'fora'}, preferências: {'incluídas' if com_preferencias else 'fora'}")
    if maior.stat().st_size > 25e6:
        print(f"AVISO    {maior.name} passa de 25 MB, o limite por arquivo do Cloudflare Pages")
    print("Quem tiver o endereço do site vê tudo o que está nesta pasta, inclusive o zip.")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main(sys.argv[1:])
