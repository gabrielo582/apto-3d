"""Sobe o servidor do projeto (fotos + visão 3D) e abre o navegador. Só precisa do Python.
Windows, Linux e macOS. No Windows dá para dar dois cliques neste arquivo.

  python iniciar.py                      procura o projeto na pasta atual (ou em ./saida) e abre
  python iniciar.py PASTA_OU_ARQUIVO     a pasta saida do projeto, ou um modelo .sc / .glb
  python iniciar.py ... --fundo          sobe sem prender o terminal e volta na hora
  python iniciar.py ... --link           também cria o link público temporário (trycloudflare.com)
  python iniciar.py --parar              desliga o que este script ligou

Sem nada para abrir, a página aparece com o botão para escolher um arquivo .sc ou .glb.
O link público NÃO tem senha: quem tiver o endereço vê fotos, 3D, orçamento e anexos (somente leitura)."""
import json, os, re, subprocess, sys, time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI / "scripts"))
from ferramentas import CONFIG                                   # noqa: E402
import publicar                                                  # noqa: E402

ESTADO = CONFIG.parent / "servidor.json"
SERVIDOR = AQUI / "scripts" / "servidor.py"


def versao_atual(pasta):
    """da pasta de trabalho, de apto-3d-projetos ou de um imóvel, chega à última versão (vN)"""
    if (pasta / "apto-3d-projetos").is_dir():
        pasta = pasta / "apto-3d-projetos"
    if pasta.name == "apto-3d-projetos":
        projetos = sorted(p for p in pasta.iterdir() if p.is_dir())
        if len(projetos) > 1:
            raise SystemExit("há mais de um imóvel; escolha um:\n" + "\n".join(f"  {p}" for p in projetos))
        pasta = projetos[0] if projetos else pasta
    versoes = [p for p in pasta.glob("v*") if p.is_dir() and p.name[1:].isdigit()]
    return max(versoes, key=lambda p: int(p.name[1:])) if versoes else pasta


def achar(alvo):
    """(pasta da galeria ou None, modelo ou None, pasta de saída ou None)"""
    alvo = Path(alvo).expanduser().resolve() if alvo else Path.cwd()
    if not alvo.exists():
        raise SystemExit(f"não encontrei {alvo}")
    if alvo.is_dir():
        alvo = versao_atual(alvo)
    if alvo.is_file():
        if alvo.suffix.lower() not in (".sc", ".glb"):
            raise SystemExit(f"{alvo.name} não é um modelo .sc nem .glb")
        galeria = alvo.parent / "publicar"
        return (galeria if (galeria / "galeria.html").is_file() else None), alvo, alvo.parent
    for pasta in (alvo, alvo / "saida"):
        modelo = pasta / "projeto.sc"
        if modelo.is_file() or (pasta / "publicar" / "galeria.html").is_file():
            return (pasta / "publicar" if (pasta / "publicar" / "galeria.html").is_file() else None), \
                   (modelo if modelo.is_file() else None), pasta
    soltos = sorted(alvo.glob("*.sc")) + sorted(alvo.glob("*.glb"))
    if len(soltos) == 1:
        return None, soltos[0], alvo
    return None, None, None


def montar_galeria(saida, vazia=False):
    """cria a página das fotos se ainda não existir e houver o que mostrar"""
    sys.path.insert(0, str(AQUI / "scripts"))
    import galeria
    print("Montando a página do projeto...", flush=True)
    galeria.main(saida, vazia=vazia)
    return saida / "publicar"


def lido():
    try:
        return json.loads(ESTADO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def desligar():
    est = lido()
    pid = est.get("pid")
    if pid and publicar.programa_do(pid) == "servidor":
        publicar.parar(pid)
        print("Servidor desligado.")
    else:
        print("Nenhum servidor ligado por este script.")
    ESTADO.unlink(missing_ok=True)
    pasta = est.get("galeria")
    if pasta and (Path(pasta) / "pids.txt").is_file():
        publicar.sys.argv = ["publicar.py", "--galeria", pasta, "--parar"]
        publicar.main()


def principal():
    args = sys.argv[1:]
    flags = {a for a in args if a.startswith("--")}
    resto = [a for a in args if not a.startswith("--")]
    if flags - {"--fundo", "--link", "--parar", "--sem-navegador"}:
        raise SystemExit(__doc__)
    if "--parar" in flags:
        return desligar()
    galeria, modelo, saida = achar(resto[0] if resto else None)
    import banco
    if not galeria:                   # projeto ainda sem desenhos: a página sobe assim mesmo, para os cadastros
        alvo = saida or Path(resto[0] if resto else Path.cwd()).expanduser().resolve()
        pasta, versao = banco.localizar(versao_atual(alvo) if alvo.is_dir() else alvo)
        if (pasta / banco.NOME).is_file():
            saida = saida or pasta / versao / "saida"
            saida.mkdir(parents=True, exist_ok=True)
            galeria = montar_galeria(saida, vazia=True)
    desenhos = saida and (list(saida.glob("planta_*.png")) or list((saida / "fotos").glob("*.png")))
    if galeria and desenhos and "<!--vazia-->" in (galeria / "galeria.html").read_text(encoding="utf-8"):
        galeria = None                                            # já há o que mostrar: refaz a página
    if saida and not galeria and desenhos and (saida / "projeto.json").is_file():
        galeria = montar_galeria(saida)
    if galeria:
        print("Fotos:    ", galeria / "galeria.html")
    print("Modelo 3D:", modelo or "nenhum (a página vai pedir um arquivo)")

    if "--link" in flags:
        if not (galeria or modelo):
            raise SystemExit("para o link público é preciso um projeto com galeria ou um modelo")
        if not galeria:
            raise SystemExit("o link público precisa da galeria: rode o fluxo da skill até as fotos")
        if not publicar.achar_cloudflared():
            raise SystemExit("cloudflared não está instalado (veja references/instalacao.md)")
        print("ATENÇÃO: o link público não tem senha; quem tiver o endereço verá fotos, 3D, anexos e o orçamento, se houver.")
        publicar.sys.argv = ["publicar.py", "--galeria", str(galeria)] + (["--modelo", str(modelo)] if modelo else [])
        publicar.main()
        ESTADO.parent.mkdir(parents=True, exist_ok=True)
        ESTADO.write_text(json.dumps({"galeria": str(galeria)}), encoding="utf-8")
        print("Para desligar:  python", Path(__file__).name, "--parar")
        return

    comando = [sys.executable, "-B", str(SERVIDOR)]
    if galeria:
        comando += ["--galeria", str(galeria)]
    if modelo:
        comando += ["--modelo", str(modelo)]
    if "--sem-navegador" in flags:
        comando.append("--sem-navegador")
    if "--fundo" not in flags:
        print("Ctrl+C para desligar.\n", flush=True)
        try:
            return subprocess.call(comando)
        except KeyboardInterrupt:
            return 0

    ESTADO.parent.mkdir(parents=True, exist_ok=True)
    registro = ESTADO.parent / "servidor.log"
    processo = publicar.soltar(comando, registro)
    for _ in range(120):
        time.sleep(1)
        achado = re.search(r"Servidor em (http://\S+)", registro.read_text(encoding="utf-8", errors="replace"))
        if achado or processo.poll() is not None:
            break
    if not achado:
        raise SystemExit(f"o servidor não subiu; veja {registro}")
    ESTADO.write_text(json.dumps({"pid": processo.pid, "url": achado[1], "galeria": None}), encoding="utf-8")
    print(f"Servidor no ar: {achado[1]}   (visão 3D em {achado[1]}visao-3d/)")
    print("Para desligar:  python", Path(__file__).name, "--parar")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        principal()
    except SystemExit as e:
        if e.code not in (None, 0):
            print(e.code if isinstance(e.code, str) else "")
            if os.name == "nt" and len(sys.argv) == 1 and sys.stdin and sys.stdin.isatty():
                input("Pressione Enter para fechar...")           # dois cliques: não some a mensagem
        sys.exit(e.code if not isinstance(e.code, str) else 1)
