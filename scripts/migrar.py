"""Leva para o banco (dados.db) os projetos feitos com versões anteriores da skill.
Uso: python migrar.py <pasta> [--simular]
Procura em <pasta> e nas subpastas os orcamento.json e ficha.json desta skill e importa cada um no projeto a que
pertence; também converte o config.json da pessoa. Os arquivos originais não são alterados nem apagados, e o que já
está no banco não é sobrescrito. --simular só mostra o que faria. Pode rodar quantas vezes quiser."""
import json, os, sys
from pathlib import Path

import banco
import ferramentas
from onboarding import FICHA

PULAR = {".git", "node_modules", "build", "publicar", "__pycache__"}
NOMES = ("orcamento.json", "ficha.json")


def achar(raiz):
    for pasta, subpastas, arquivos in os.walk(raiz):
        subpastas[:] = [d for d in subpastas if d not in PULAR and len(Path(pasta, d).relative_to(raiz).parts) <= 5]
        yield from (Path(pasta, a) for a in arquivos if a in NOMES)


def ler(arq):
    """o conteúdo, se for um arquivo desta skill; None se for de outra coisa com o mesmo nome"""
    dados = json.loads(arq.read_text(encoding="utf-8-sig"))
    chaves = ("itens",) if arq.name == "orcamento.json" else ("imovel", "comodos")
    return dados if isinstance(dados, dict) and all(k in dados for k in chaves) else None


def prioridade(arq):
    """quando há mais de um arquivo para o mesmo destino, vale o do lugar mais novo"""
    pai = arq.parent.name
    return 0 if banco.VERSAO.fullmatch(pai) else 1 if pai in ("orcamento", "entrada") else 2 if pai != "saida" else 3


def migrar(arq, dados, projeto, versao, simular):
    orcamento = arq.name == "orcamento.json"
    destino = f"{projeto / banco.NOME}" + (f" (versão {versao})" if orcamento else " (ficha)")
    if (projeto / banco.NOME).is_file():
        with banco.abrir(projeto) as con:
            tem = con.execute("SELECT 1 FROM item WHERE versao = ?", (versao,)) if orcamento else \
                con.execute("SELECT 1 FROM comodo UNION SELECT 1 FROM ficha_lista")
            if tem.fetchone():
                print(f"MANTIDO  {arq}: o banco já tem dados em {destino}")
                return
    if simular:
        print(f"FARIA    {arq} -> {destino}")
        return
    with banco.abrir(projeto) as con:                       # uma transação por arquivo: ou entra inteiro ou nada
        if orcamento:
            banco.importar(con, versao, arq)
        else:
            banco.gravar_ficha(con, {k: v for k, v in dados.items() if k in FICHA}, FICHA)
    print(f"OK       {arq} -> {destino}")


def main(args):
    simular = "--simular" in args
    args = [a for a in args if a != "--simular"]
    if len(args) != 1 or args[0].startswith("-"):
        raise SystemExit(__doc__)
    raiz = Path(args[0]).expanduser().resolve()
    if not raiz.is_dir():
        raise SystemExit(f"não encontrei a pasta {raiz}")
    antigo = ferramentas.CONFIG.with_name("config.json")
    if antigo.is_file() and not ferramentas.CONFIG.is_file():
        if not simular:
            ferramentas.ler_config()
        print(f"{'FARIA   ' if simular else 'OK      '} {antigo} -> {ferramentas.CONFIG}")
    usados, falhas, achados = set(), 0, 0
    for arq in sorted(achar(raiz), key=lambda a: (prioridade(a), str(a))):
        try:
            dados = ler(arq)
            if dados is None:
                continue
            achados += 1
            projeto, versao = banco.localizar(arq)
            chave = (projeto, versao if arq.name == "orcamento.json" else "ficha")
            if chave in usados:
                print(f"IGNORADO {arq}: já há outro arquivo para o mesmo destino")
                continue
            usados.add(chave)
            migrar(arq, dados, projeto, versao, simular)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            falhas += 1
            print(f"ERRO     {arq}: {e}")
    if not achados:
        print("Nenhum orcamento.json ou ficha.json desta skill em", raiz)
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
