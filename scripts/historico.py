"""Histórico do projeto, para voltar atrás. Cada ponto guarda os arquivos e uma cópia do banco num git próprio,
na pasta .historico/ do projeto (não se mistura com o git de quem usa e nunca é enviado a lugar nenhum).

Uso: python historico.py marcar <projeto> "antes de ..." [apartamento.py]
     python historico.py listar <projeto>
     python historico.py voltar <projeto> <ponto>      (o estado atual é guardado antes; dá para desfazer)"""
import contextlib, os, shutil, sqlite3, subprocess, sys, threading, time
from pathlib import Path

import banco

PASTA = ".historico"
COPIA = "historico/dados.db"                     # a cópia do banco que entra em cada ponto
DESCRICAO = "historico/apartamento.py"           # a descrição, quando ela mora fora da pasta do projeto
FORA = ("/.historico/", "publicar/", "build/", "/dados.db*", "/dados.antes-de-*", "*.zip", "*.bak", "*.log", "__pycache__/", "extensoes/teste/")
TRAVA = threading.Lock()


def git(pasta, *args, checar=True):
    ambiente = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    fixos = ["core.autocrlf=false", "core.safecrlf=false", "core.quotepath=false", "core.longpaths=true",
             "commit.gpgsign=false", "user.name=Apto 3D", "user.email=historico@localhost",
             f"core.hooksPath={PASTA}/sem-ganchos", "core.excludesFile="]
    comando = ["git", f"--git-dir={Path(pasta) / PASTA}", f"--work-tree={pasta}"]
    for c in fixos:
        comando += ["-c", c]
    for tentativa in range(20):                   # o servidor e a linha de comando podem gravar ao mesmo tempo
        r = subprocess.run(comando + list(args), cwd=pasta, env=ambiente, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=300)
        if "index.lock" not in r.stderr:
            break
        time.sleep(.5)
    if checar and r.returncode:
        raise RuntimeError(f"git {args[0]}: {r.stderr.strip()[:300]}")
    return r


def iniciar(pasta):
    pasta = Path(pasta)
    if not shutil.which("git"):
        raise RuntimeError("o histórico precisa do git instalado")
    if not (pasta / PASTA / "HEAD").is_file():
        git(pasta, "init", "--quiet")
    info = pasta / PASTA / "info"
    info.mkdir(exist_ok=True)
    (info / "exclude").write_text("\n".join(FORA) + "\n", encoding="utf-8")


def _conteudo(arquivo):
    with contextlib.closing(sqlite3.connect(arquivo, timeout=20)) as con:
        return "\n".join(con.iterdump())


def _copiar(origem, destino):
    """cópia consistente de um banco SQLite, mesmo com o servidor usando"""
    with contextlib.closing(sqlite3.connect(origem, timeout=20)) as de, \
            contextlib.closing(sqlite3.connect(destino, timeout=20)) as para:
        de.backup(para)


def _preparar(pasta, descricao):
    (pasta / "historico").mkdir(exist_ok=True)
    vivo, copia = pasta / banco.NOME, pasta / COPIA
    if vivo.is_file() and (not copia.is_file() or _conteudo(vivo) != _conteudo(copia)):
        _copiar(vivo, copia)
    # descrição fora do projeto: o caminho fica só no .historico, que não é versionado
    anotado = pasta / PASTA / "descricao"
    if descricao and Path(descricao).is_file() and pasta not in Path(descricao).resolve().parents:
        anotado.write_text(str(Path(descricao).resolve()), encoding="utf-8")
    if anotado.is_file():
        origem = Path(anotado.read_text(encoding="utf-8"))
        if origem.is_file():
            shutil.copyfile(origem, pasta / DESCRICAO)


def descricao_de(saida):
    """o apartamento.py de uma saída: ao lado dela ou, fora da pasta do projeto, o último caminho anotado"""
    saida = Path(saida).resolve()
    junto = saida.parent / "apartamento.py"
    anotado = banco.localizar(saida)[0] / PASTA / "descricao"
    if not junto.is_file() and anotado.is_file():
        junto = Path(anotado.read_text(encoding="utf-8"))
    return junto if junto.is_file() else None


def _marcar(pasta, nome, descricao=None, sempre=False):
    iniciar(pasta)
    _preparar(pasta, descricao)
    git(pasta, "add", "-A")
    if not sempre and git(pasta, "diff", "--cached", "--quiet", checar=False).returncode == 0:
        return None
    git(pasta, "commit", "--quiet", "--allow-empty", "-m", " ".join(str(nome).split())[:120] or "ponto")
    return git(pasta, "rev-parse", "--short", "HEAD").stdout.strip()


def marcar(pasta, nome, descricao=None, sempre=False):
    """guarda um ponto; sem mudança não cria nada (sempre=True marca mesmo assim). Devolve o ponto ou None."""
    with TRAVA:
        return _marcar(Path(pasta).resolve(), nome, descricao, sempre)


def tentar(pasta, nome, descricao=None):
    """para os comandos que gravam: o histórico nunca impede o trabalho, só avisa"""
    try:
        if (Path(pasta) / banco.NOME).is_file():
            return marcar(pasta, nome, descricao)
    except (OSError, RuntimeError, sqlite3.Error, subprocess.SubprocessError) as e:
        print(f"aviso: não guardei o ponto no histórico: {e}", file=sys.stderr)


def listar(pasta, limite=150):
    """do mais novo para o mais antigo: {ponto, data, nome, banco, arquivos}"""
    pasta = Path(pasta).resolve()
    if not (pasta / PASTA / "HEAD").is_file() or not shutil.which("git"):
        return []
    r = git(pasta, "log", f"-n{limite}", "--name-only", "--format=%x1e%h%x1f%cI%x1f%s", checar=False)
    saida = []
    for bloco in r.stdout.split("\x1e")[1:]:
        cabeca, *arquivos = [l for l in bloco.split("\n") if l]
        ponto, data, nome = cabeca.split("\x1f", 2)
        saida.append({"ponto": ponto, "data": data, "nome": nome, "banco": COPIA in arquivos,
                      "arquivos": sum(a != COPIA for a in arquivos)})
    return saida


def voltar(pasta, ponto):
    """deixa os arquivos e o banco como estavam naquele ponto. O estado de agora é guardado antes."""
    pasta = Path(pasta).resolve()
    ponto = str(ponto).strip().lower()
    with TRAVA:
        iniciar(pasta)
        if not (4 <= len(ponto) <= 40 and set(ponto) <= set("0123456789abcdef")) \
                or git(pasta, "cat-file", "-e", ponto + "^{commit}", checar=False).returncode:
            raise ValueError(f"não há o ponto {ponto} no histórico")
        nome = git(pasta, "log", "-1", "--format=%s", ponto).stdout.strip()
        _marcar(pasta, f"antes de voltar para {ponto}")
        git(pasta, "read-tree", "--reset", "-u", ponto)
        if git(pasta, "cat-file", "-e", f"{ponto}:{COPIA}", checar=False).returncode == 0:
            _copiar(pasta / COPIA, pasta / banco.NOME)
            banco.atualizar(pasta)                        # o ponto pode ser de um esquema antigo
        anotado = pasta / PASTA / "descricao"
        if anotado.is_file() and git(pasta, "cat-file", "-e", f"{ponto}:{DESCRICAO}", checar=False).returncode == 0:
            shutil.copyfile(pasta / DESCRICAO, anotado.read_text(encoding="utf-8"))
        _marcar(pasta, f"voltou para {ponto}: {nome}", sempre=True)
    return nome


def refazer_paginas(pasta):
    """regenera a página das saídas que têm uma, para ela mostrar o estado restaurado"""
    import galeria
    pasta = Path(pasta)
    for saida in [pasta, *sorted(pasta.glob("v*/saida"))]:
        if (saida / "projeto.json").is_file() and (saida / "publicar" / "galeria.html").is_file():
            galeria.main(saida, descricao_de(saida), vazia=True)


def main(args):
    if len(args) < 2 or args[0] not in ("marcar", "listar", "voltar"):
        raise SystemExit(__doc__)
    cmd, pasta, resto = args[0], banco.localizar(args[1])[0], args[2:]
    if not pasta.is_dir():
        raise SystemExit(f"não há projeto em {pasta}")
    try:
        if cmd == "marcar" and resto:
            ponto = marcar(pasta, resto[0], resto[1] if len(resto) > 1 else None, sempre=True)
            print("ponto guardado:", ponto)
        elif cmd == "listar":
            for p in listar(pasta):
                print(f"{p['ponto']}  {p['data'][:19].replace('T', ' ')}  {p['nome']}")
        elif cmd == "voltar" and len(resto) == 1:
            print("voltei para:", voltar(pasta, resto[0]))
            refazer_paginas(pasta)
        else:
            raise SystemExit(__doc__)
    except (ValueError, OSError, RuntimeError, sqlite3.Error) as e:
        raise SystemExit(f"falhou: {e}")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
