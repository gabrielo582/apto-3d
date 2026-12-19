"""Confere e instala os programas externos que a skill usa: CADCraft, SolidCraft e cloudflared.
Windows, Linux e macOS. Primeiro verifica o que já está instalado; só baixa o que falta, e só com --baixar.
Não pede administrador nem senha: tudo vai para ~/ArtCraft (ou --destino).
  python instalar.py                              confere e mostra o que falta
  python instalar.py --simular                    mostra o que seria baixado (arquivo, origem, tamanho)
  python instalar.py --baixar                     instala o que falta
  python instalar.py --baixar --so cloudflared    instala só um item (cadcraft, solidcraft ou cloudflared)
  python instalar.py --destino PASTA              outra pasta (padrão: ~/ArtCraft)"""
import argparse, hashlib, json, re, subprocess, sys, tarfile, urllib.request, zipfile
from pathlib import Path
from ferramentas import ARQ, CONFIG, NOMES, SISTEMA, achar, achar_cloudflared, eh_programa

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
NECESSARIOS = ("cadcraft", "solidcraft")


def abrir(url):
    if not url.startswith("https://"):
        raise SystemExit(f"endereço inesperado: {url}")
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "planta-apartamento"}), timeout=120)


def ultimo_release(repo):
    return json.load(abrir(f"https://api.github.com/repos/{repo}/releases/latest"))


def escolher(programa):
    """(versão, arquivo do release, sha256 publicado)"""
    repo, por_sistema = PACOTES[programa]
    padrao, x64, arm = por_sistema[SISTEMA]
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
    return str(cli)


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
    teste = subprocess.run([str(cli), "--version"], capture_output=True, text=True, timeout=60)
    if teste.returncode != 0:
        raise SystemExit(f"o cloudflared baixado não roda: {teste.stderr.strip()[:300]}")
    print(f"INFO     {teste.stdout.strip()} ({tag}); SHA-256 {digest}")
    return str(cli), digest


def anotar(encontrados, digests):
    """guarda o caminho de cada programa no config (mantém o que já estava lá)"""
    antigo = json.loads(CONFIG.read_text(encoding="utf-8-sig")) if CONFIG.is_file() else {}
    antigo.update({p: c for p, c in encontrados.items() if c})
    antigo.update({f"{p}_sha256": d for p, d in digests.items()})
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    CONFIG.write_text(json.dumps(antigo, indent=2), encoding="utf-8")


def achar_item(item):
    return achar_cloudflared() if item == "cloudflared" else achar(item)


def main():
    op = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    op.add_argument("--baixar", action="store_true")
    op.add_argument("--simular", action="store_true")
    op.add_argument("--so", choices=["cadcraft", "solidcraft", "cloudflared"])
    op.add_argument("--destino", type=Path, default=Path.home() / "ArtCraft")
    args = op.parse_args()
    destino = args.destino.expanduser().resolve()
    itens = [args.so] if args.so else ["cadcraft", "solidcraft", "cloudflared"]
    print(f"INFO     sistema: {SISTEMA} {ARQ}; python {sys.version.split()[0]}")
    if sys.version_info < (3, 10):
        raise SystemExit("FALTA    Python 3.10 ou mais novo")

    # 1º: verificar o que já existe
    encontrados = {i: achar_item(i) for i in itens}
    for i, cli in encontrados.items():
        if cli:
            print(f"OK       {i}  {cli}")
        elif i in NECESSARIOS:
            print(f"FALTA    {i}")
        else:
            print(f"OPCIONAL {i} (só para publicar um link): instalar com --baixar, ou {CLOUDFLARED_MANUAL[SISTEMA]}")
    print("INFO     as fotos realistas usam a placa de vídeo; sem ela, use --rapido")
    faltam = [i for i in itens if not encontrados[i]]

    # 2º: simular (mostra origem e tamanho, sem baixar o programa)
    if args.simular:
        for i in faltam:
            if i == "cloudflared":
                tag, alvo = escolher_cloudflared()
                print(f"BAIXARIA {alvo['name']} ({alvo['size'] / 1e6:.0f} MB, {tag}) de {alvo['browser_download_url']}")
                print("         sem SHA-256 publicado: a conferência é o HTTPS do GitHub oficial e --version")
            else:
                versao, alvo, soma = escolher(i)
                print(f"BAIXARIA {alvo['name']} ({alvo['size'] / 1e6:.0f} MB, {versao}) de {alvo['browser_download_url']}")
                print(f"         sha256 publicado: {soma}")
        return

    # 3º: instalar só o que falta, e só com --baixar
    digests = {}
    if args.baixar:
        for i in faltam:
            if i == "cloudflared":
                encontrados[i], digests[i] = instalar_cloudflared(destino)
            else:
                encontrados[i] = baixar(i, destino)
            print(f"OK       {i}  {encontrados[i]}")
        anotar(encontrados, digests)
        faltam = [i for i in itens if not encontrados[i] and i in NECESSARIOS]
    elif faltam:
        print("Nada foi baixado. Rode com --baixar depois de a pessoa autorizar o download.")
    if [i for i in faltam if i in NECESSARIOS]:
        raise SystemExit(f"Faltam: {', '.join(i for i in faltam if i in NECESSARIOS)}.")
    print("Pronto.")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
