"""Importar um modelo pela página local (sem IA) e trocar o projeto aberto. Usado só pelo servidor.py no modo local."""
import os, sys, tempfile
from pathlib import Path

import banco, galeria, historico, modelo, onboarding

LIMITE = 200_000_000                              # maior zip aceito pela página


def caminhos(pasta, saida):
    """o que entra nos comandos prontos da aba Configurações. Só vai para a página local."""
    saida = Path(saida)
    descricao = historico.descricao_de(saida) or saida / "apartamento.py"
    return {"skill": str(Path(__file__).resolve().parent.parent), "saida": str(saida), "projeto": str(pasta),
            "descricao": str(descricao), "python": "python" if os.name == "nt" else "python3",
            "docker": sys.platform.startswith("linux") and Path("/.dockerenv").is_file()}


def trabalho(pasta):
    """a pasta de trabalho onde fica apto-3d-projetos/"""
    pasta = Path(pasta)
    return pasta.parent.parent if pasta.parent.name == "apto-3d-projetos" else pasta.parent


def projetos(pasta, inicial):
    """os projetos que dá para abrir: o que ligou o servidor e os de apto-3d-projetos"""
    base = trabalho(pasta) / "apto-3d-projetos"
    achados = [Path(inicial)] + sorted(d for d in base.glob("*") if (d / banco.NOME).is_file())
    saida = []
    for d in dict.fromkeys(a.resolve() for a in achados):
        saida.append({"nome": d.name, "caminho": str(d), "aberto": d == Path(pasta).resolve()})
    return saida


def zips(pasta_projeto, pasta=None):
    """os .zip de uma pasta; a padrão é apto-3d-projetos/importar"""
    padrao = trabalho(pasta_projeto) / "apto-3d-projetos" / "importar"
    alvo = Path(pasta.strip().strip('"')).expanduser() if pasta and pasta.strip() else padrao
    if alvo == padrao:
        padrao.mkdir(parents=True, exist_ok=True)
    if not alvo.is_dir():
        raise ValueError(f"não há a pasta {alvo}")
    arquivos = sorted(alvo.glob("*.zip"), key=lambda f: f.stat().st_mtime, reverse=True)
    return {"pasta": str(alvo.resolve()), "arquivos": [{"nome": f.name, "mb": round(f.stat().st_size / 1e6, 1)} for f in arquivos[:50]]}


def importar(origem, nome, pasta_projeto):
    """cria o projeto novo a partir do zip e monta a página dele; devolve (pasta, linhas do log)"""
    nome = banco.texto(nome, "nome do projeto", limite=40)
    em = trabalho(pasta_projeto)
    anotado = []
    gravar = modelo.Registro.gravar

    def guardar(registro):
        anotado.extend(registro.linhas)
        gravar(registro)
    modelo.Registro.gravar = guardar
    try:
        modelo.importar(origem, nome, str(em))
    except SystemExit as e:
        raise ValueError(str(e))
    finally:
        modelo.Registro.gravar = gravar
    novo = onboarding.projeto(nome, str(em))
    saida = novo / "v1" / "saida"
    galeria.main(saida, historico.descricao_de(saida), vazia=True)
    historico.tentar(novo, "importado de um modelo")
    return novo, anotado[-40:]


def enviado(corpo, tamanho, arquivo_nome, nome, pasta_projeto):
    """o zip arrastado para a página: grava num temporário, importa e apaga"""
    if not 0 < tamanho <= LIMITE:
        raise ValueError(f"o arquivo precisa ter até {LIMITE // 1_000_000} MB")
    if not arquivo_nome.lower().endswith(".zip"):
        raise ValueError("envie o projeto.zip")
    with tempfile.TemporaryDirectory() as tmp:
        alvo = Path(tmp) / "projeto.zip"
        with alvo.open("wb") as f:
            while tamanho:
                bloco = corpo.read(min(tamanho, 1 << 20))
                if not bloco:
                    raise ValueError("o envio foi interrompido")
                f.write(bloco)
                tamanho -= len(bloco)
        return importar(alvo, nome, pasta_projeto)
