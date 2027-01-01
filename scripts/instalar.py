"""Confere, instala e registra os programas externos que a skill usa: CADCraft, SolidCraft, cloudflared e outros.
Windows, Linux e macOS. Primeiro procura o que já está instalado (ambiente, configuração, PATH, pastas usuais) e usa
isso; só baixa o que falta, e só com --baixar. Não pede administrador nem senha.
  python instalar.py                                  confere e mostra o que está instalado e o que falta
  python instalar.py --definir cadcraft "CAMINHO"     informa onde já está instalado (fica salvo no config)
  python instalar.py --baixar --flatpak              Linux: instala CADCraft e SolidCraft como Flatpak do usuário
  python instalar.py --outro NOME EXECUTAVEL          cadastra outro programa que a skill deve achar e usar
  python instalar.py --pasta PASTA                    pasta padrão para as próximas instalações (fica salva)
  python instalar.py --simular                        mostra o que seria baixado (arquivo, origem, tamanho)
  python instalar.py --baixar [--so NOME]             instala o que falta (só depois de a pessoa autorizar)
  python instalar.py --destino PASTA                  pasta só desta vez"""
import argparse, hashlib, json, re, shutil, subprocess, sys, tarfile, urllib.request, zipfile
from pathlib import Path
from ferramentas import (ARQ, NOMES, PROGRAMAS, SISTEMA, cadastrar_outro, definir, detectar, eh_programa,
                         gravar_config, ler_config, pasta_instalacao, registro, salvar, versao_de, FLATPAK, flatpak_tem)

# arquivo oficial de cada programa em cada sistema; {a} = arquitetura
PACOTES = {
    "cadcraft": ("storytold/cadcraft", {"windows": (r"cadcraft-[\d.]+-windows-{a}-portable\.zip", "x64", "arm64"),
                                        "linux": (r"cadcraft-[\d.]+-linux-{a}\.tar\.gz", "x86_64", "aarch64"),
                                        "macos": (r"cadcraft-cli-[\d.]+-macos-universal\.zip", "", "")}),
    "solidcraft": ("tangency-labs/solidcraft", {"windows": (r"solidcraft-cli-[\d.]+-windows-{a}\.zip", "x64", "arm64"),
                                                "linux": (r"solidcraft-cli-[\d.]+-linux-{a}\.tar\.gz", "x86_64", "aarch64"),
                                                "macos": (r"solidcraft-cli-[\d.]+-macos-{a}\.zip", "x86_64", "aarch64")}),
}
# o cloudflared publica binário para cada sistema, mas não publica arquivo de SHA-256: o que se confere é o
# HTTPS do GitHub oficial e o cloudflared responder a --version. O SHA-256 calculado fica anotado no config.
CLOUDFLARED_REPO = "cloudflare/cloudflared"
CLOUDFLARED_ARQ = {
    "windows": {"x64": "cloudflared-windows-amd64.exe", "arm64": "cloudflared-windows-386.exe"},   # arm64: emulado
    "macos": {"x64": "cloudflared-darwin-amd64.tgz", "arm64": "cloudflared-darwin-arm64.tgz"},
    "linux": {"x64": "cloudflared-linux-amd64", "arm64": "cloudflared-linux-arm64"},
}
CLOUDFLARED_MANUAL = {"windows": "winget install -e --id Cloudflare.cloudflared",
                      "macos": "brew install cloudflared",
                      "linux": "o pacote da sua distribuição (pkg.cloudflare.com) ou rode este script"}


def instalavel(programa):
    return programa in PACOTES or programa == "cloudflared"


def abrir(url):
    if not url.startswith("https://"):
        raise SystemExit(f"endereço inesperado: {url}")
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "planta-apartamento"}), timeout=120)


def ultimo_release(repo):
    return json.load(abrir(f"https://api.github.com/repos/{repo}/releases/latest"))


def escolher(programa, flatpak=False):
    """(versão, arquivo do release, sha256 publicado)"""
    repo, por_sistema = PACOTES[programa]
    padrao, x64, arm = por_sistema[SISTEMA]
    if flatpak:
        padrao = programa + r"-[\d.]+-linux-{a}\.flatpak"
    release = ultimo_release(repo)
    arquivos = {a["name"]: a for a in release["assets"]}
    regra = padrao.format(a=arm if ARQ == "arm64" else x64)
    alvo = next((a for n, a in arquivos.items() if re.fullmatch(regra, n)), None)
    if not alvo or "SHA256SUMS.txt" not in arquivos:
        raise SystemExit(f"o release {release['tag_name']} de {repo} não tem o arquivo esperado para {SISTEMA} {ARQ}")
    somas = abrir(arquivos["SHA256SUMS.txt"]["browser_download_url"]).read().decode()
    soma = next((l.split()[0] for l in somas.splitlines() if l.strip().endswith(alvo["name"])), None)
    if not soma:
        raise SystemExit(f"SHA-256 de {alvo['name']} não publicado")
    return release["tag_name"], alvo, soma.lower()


def escolher_cloudflared():
    release = ultimo_release(CLOUDFLARED_REPO)
    nome = CLOUDFLARED_ARQ[SISTEMA][ARQ]
    alvo = next((a for a in release["assets"] if a["name"] == nome), None)
    if not alvo:
        raise SystemExit(f"o release {release['tag_name']} do cloudflared não tem {nome}")
    return release["tag_name"], alvo


def baixar_arquivo(alvo, local):
    """grava o arquivo e devolve o SHA-256 do que chegou"""
    print(f"BAIXANDO {local.name} ({alvo['size'] / 1e6:.0f} MB) de {alvo['browser_download_url']}", flush=True)
    resumo = hashlib.sha256()
    with abrir(alvo["browser_download_url"]) as origem, local.open("wb") as saida:
        while bloco := origem.read(1 << 20):
            resumo.update(bloco)
            saida.write(bloco)
    return resumo.hexdigest()


def extrair(pacote, pasta):
    """recusa caminhos que saiam da pasta"""
    if pacote.name.endswith(".zip"):
        with zipfile.ZipFile(pacote) as z:
            z.extractall(pasta)                     # o zipfile já descarta ".." e caminhos absolutos
    else:
        with tarfile.open(pacote) as t:
            if not hasattr(tarfile, "data_filter"):
                raise SystemExit("atualize o Python (3.12 ou mais novo) para extrair com segurança")
            t.extractall(pasta, filter="data")


def baixar(programa, destino):
    versao, alvo, soma = escolher(programa)
    pasta = destino / programa
    pasta.mkdir(parents=True, exist_ok=True)
    local = pasta / Path(alvo["name"]).name
    if baixar_arquivo(alvo, local) != soma:
        local.unlink()
        raise SystemExit(f"SHA-256 não confere: {local.name}")
    extrair(local, pasta)
    local.unlink()
    achados = sorted(filter(eh_programa, pasta.rglob(NOMES[programa])), key=lambda p: p.stat().st_mtime)
    if not achados:
        raise SystemExit(f"{NOMES[programa]} não veio no pacote {local.name}")
    cli = achados[-1]
    if SISTEMA != "windows":
        cli.chmod(cli.stat().st_mode | 0o755)       # o zip não guarda a permissão de execução
    return str(cli), soma


def instalar_flatpak(programa, destino):
    """baixa o pacote .flatpak do release, confere o SHA-256 e instala só para a pessoa (--user, sem administrador)"""
    versao, alvo, soma = escolher(programa, flatpak=True)
    destino.mkdir(parents=True, exist_ok=True)
    local = destino / Path(alvo["name"]).name
    if baixar_arquivo(alvo, local) != soma:
        local.unlink()
        raise SystemExit(f"SHA-256 não confere: {local.name}")
    r = subprocess.run(["flatpak", "install", "--user", "-y", "--noninteractive", str(local)])
    local.unlink()
    app = FLATPAK[programa][0]
    if r.returncode or not flatpak_tem(app):
        raise SystemExit(f"o flatpak não instalou {app}; veja a mensagem acima (pode faltar o repositório flathub, "
                         "de onde vem o runtime: veja references/instalacao.md)")
    return f"flatpak:{app}", soma


def instalar_cloudflared(destino):
    if sys.version_info < (3, 12) and SISTEMA != "windows":
        raise SystemExit("o cloudflared para macOS e Linux vem em .tgz: use Python 3.12 ou mais novo")
    tag, alvo = escolher_cloudflared()
    pasta = destino / "cloudflared"
    pasta.mkdir(parents=True, exist_ok=True)
    local = pasta / alvo["name"]
    digest = baixar_arquivo(alvo, local)
    if local.suffix == ".tgz":
        with tarfile.open(local) as t:
            membro = next(m for m in t.getmembers() if Path(m.name).name == "cloudflared")
            t.extract(membro, pasta, filter="data")
        local.unlink()
        cli = pasta / "cloudflared"
    else:
        cli = pasta / ("cloudflared.exe" if SISTEMA == "windows" else "cloudflared")
        local.replace(cli)
    if SISTEMA != "windows":
        cli.chmod(cli.stat().st_mode | 0o755)
    if not versao_de(cli, "cloudflared"):
        raise SystemExit("o cloudflared baixado não responde a --version")
    print(f"INFO     cloudflared ({tag}); SHA-256 {digest}")
    return str(cli), digest


def mostrar(itens, achados):
    """uma linha por programa: o que foi achado e de onde, ou o que falta e como informar"""
    for i in itens:
        r = registro(i)
        if achados[i]:
            cli, origem, versao = achados[i]
            print(f"OK       {i:<12} {cli}  {versao or '(versão não informada)'}  [{origem}]")
        elif r["obrigatorio"]:
            print(f"FALTA    {i:<12} {r['para']}")
        else:
            print(f"OPCIONAL {i:<12} {r['para']}")
        if not achados[i] and instalavel(i):
            print(f"         se já estiver instalado em outro lugar: python instalar.py --definir {i} \"CAMINHO\"")
        elif not achados[i]:
            print(f"         programa cadastrado que este script não instala: informe o caminho com --definir {i} \"CAMINHO\"")


def main():
    op = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    op.add_argument("--baixar", action="store_true")
    op.add_argument("--simular", action="store_true")
    op.add_argument("--flatpak", action="store_true", help="no Linux, instala CADCraft e SolidCraft como Flatpak")
    op.add_argument("--so", choices=list(PACOTES) + ["cloudflared"])
    op.add_argument("--definir", nargs=2, metavar=("PROGRAMA", "CAMINHO"))
    op.add_argument("--outro", nargs=2, metavar=("NOME", "EXECUTAVEL"))
    op.add_argument("--pasta", type=Path)
    op.add_argument("--destino", type=Path)
    args = op.parse_args()
    print(f"INFO     sistema: {SISTEMA} {ARQ}; python {sys.version.split()[0]}")
    if sys.version_info < (3, 10):
        raise SystemExit("FALTA    Python 3.10 ou mais novo")

    # ações de configuração: gravam e seguem para a conferência, para a pessoa ver o resultado
    try:
        if args.outro:
            cadastrar_outro(*args.outro)
            print(f"OK       {args.outro[0]} cadastrado (executável {args.outro[1]})")
        if args.definir:
            cli, versao = definir(*args.definir)
            print(f"OK       {args.definir[0]} informado: {cli}  ({versao})")
    except ValueError as e:
        raise SystemExit(f"ERRO     {e}")
    if args.pasta:
        cfg = ler_config()
        cfg["pasta_instalacao"] = str(args.pasta.expanduser().resolve())
        gravar_config(cfg)
        print(f"OK       pasta de instalação salva: {cfg['pasta_instalacao']}")
    destino = (args.destino or pasta_instalacao()).expanduser().resolve()
    if args.flatpak and (SISTEMA != "linux" or not shutil.which("flatpak")):
        raise SystemExit("ERRO     --flatpak só vale no Linux com o comando flatpak instalado")

    # 1º: procurar o que já existe e usar a versão instalada
    cfg = ler_config()
    itens = [args.so] if args.so else list(PROGRAMAS) + list(cfg["outros"])
    achados = {i: detectar(i) for i in itens}
    mostrar(itens, achados)
    faltam = [i for i in itens if not achados[i] and instalavel(i)]
    print("INFO     as fotos realistas usam a placa de vídeo; sem ela, use --rapido")

    # 2º: simular (origem e tamanho, sem baixar)
    if args.simular:
        for i in faltam:
            if i == "cloudflared":
                tag, alvo = escolher_cloudflared()
                print(f"BAIXARIA {alvo['name']} ({alvo['size'] / 1e6:.0f} MB, {tag}) de {alvo['browser_download_url']}")
                print("         sem SHA-256 publicado: a conferência é o HTTPS do GitHub oficial e --version")
            else:
                versao, alvo, soma = escolher(i, args.flatpak)
                print(f"BAIXARIA {alvo['name']} ({alvo['size'] / 1e6:.0f} MB, {versao}) de {alvo['browser_download_url']}")
                print(f"         sha256 publicado: {soma}")
        return

    # 3º: instalar só o que falta, e só com --baixar; o que foi instalado fica registrado no config
    if faltam and not args.baixar:
        print("Nada foi baixado. Rode com --baixar depois de a pessoa autorizar o download.")
    for i in (faltam if args.baixar else []):
        if i == "cloudflared":
            cli, digest = instalar_cloudflared(destino)
            salvar(i, cli, "instalado", versao_de(cli, i), digest)
        else:
            cli, digest = (instalar_flatpak if args.flatpak else baixar)(i, destino)
            salvar(i, cli, "instalado", versao_de(cli, i), digest)
        print(f"OK       {i:<12} {cli}  [instalado]")
    necessarios = [i for i in itens if registro(i)["obrigatorio"] and not detectar(i)]
    if necessarios:
        raise SystemExit(f"Faltam: {', '.join(necessarios)}. Use --definir se já estiverem instalados, ou --baixar.")
    print("Pronto.")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
