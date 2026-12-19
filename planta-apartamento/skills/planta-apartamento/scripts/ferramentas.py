"""Acha os programas do ArtCraft e conversa com eles (MCP por stdio). Só biblioteca padrão."""
import json, os, platform, shutil, subprocess, sys
from pathlib import Path

CONFIG = Path.home() / ".planta-apartamento" / "config.json"
SISTEMA = "windows" if os.name == "nt" else "macos" if sys.platform == "darwin" else "linux"
ARQ = "arm64" if platform.machine().lower() in ("arm64", "aarch64") else "x64"
EXE = ".exe" if SISTEMA == "windows" else ""
NOMES = {"cadcraft": "cadcraft-cli" + EXE, "solidcraft": "solidcraft-cli" + EXE}


def pastas_provaveis():
    casa = Path.home()
    yield casa / "ArtCraft"                                   # onde o instalar.py coloca
    if SISTEMA == "windows":
        for var in ("ProgramFiles", "LOCALAPPDATA"):
            if os.environ.get(var):
                yield Path(os.environ[var]) / "ArtCraft"
                yield Path(os.environ[var]) / "Programs" / "ArtCraft"
        for letra in "CDEFGHIJKL":
            yield Path(f"{letra}:/Apps/Artcraft")
            yield Path(f"{letra}:/ArtCraft")
    elif SISTEMA == "macos":
        for base in (Path("/Applications"), casa / "Applications"):
            yield base / "ArtCraft"
            yield base / "CADCraft.app" / "Contents" / "MacOS"
            yield base / "SolidCraft.app" / "Contents" / "MacOS"
        yield Path("/opt/homebrew/bin")
        yield Path("/usr/local/bin")
    else:
        yield Path("/opt/ArtCraft")
        yield casa / ".local" / "bin"
        yield casa / "Applications"


def achar_cloudflared():
    """cloudflared: variável de ambiente, config.json, PATH, a pasta do instalar.py e as pastas usuais"""
    nome = "cloudflared" + EXE
    guardado = None
    if CONFIG.is_file():
        guardado = json.loads(CONFIG.read_text(encoding="utf-8-sig")).get("cloudflared")
    for c in (os.environ.get("CLOUDFLARED"), guardado, shutil.which(nome),
              Path.home() / "ArtCraft" / "cloudflared" / nome,
              *(Path(p) / nome for p in ("C:/Program Files (x86)/cloudflared", "C:/Program Files/cloudflared",
                                         "/opt/homebrew/bin", "/usr/local/bin", "/usr/bin"))):
        if c and Path(c).is_file():
            return str(c)
    return None


def eh_programa(caminho):
    """os pacotes de Linux trazem um arquivo de autocompletar com o mesmo nome do programa, em share/"""
    p = Path(caminho)
    return p.is_file() and "share" not in p.parts[-4:]


def achar(programa):
    """caminho do CLI ou None: variável de ambiente, config.json, PATH e pastas comuns"""
    nome = NOMES[programa]
    candidatos = [os.environ.get(programa.upper() + "_CLI")]
    if CONFIG.is_file():
        candidatos.append(json.loads(CONFIG.read_text(encoding="utf-8-sig")).get(programa))
    candidatos.append(shutil.which(nome))
    for c in candidatos:
        if c and eh_programa(c):
            return str(c)
    for base in pastas_provaveis():
        if base.is_dir():
            for padrao in (nome, f"*/{nome}", f"*/*/{nome}", f"*/*/*/{nome}", f"*/*/*/*/{nome}"):
                achados = sorted(filter(eh_programa, base.glob(padrao)))
                if achados:
                    return str(achados[-1])
    return None


class MCP:
    def __init__(self, programa, *args):
        cli = achar(programa)
        if not cli:
            raise SystemExit(f"{programa} não encontrado. Rode scripts/instalar.py (veja references/instalacao.md).")
        self.cli = cli
        self.p = subprocess.Popen([cli, "mcp", *args], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, encoding="utf-8")
        self.n = 0
        self.rpc("initialize", {"protocolVersion": "2024-11-05", "capabilities": {},
                                "clientInfo": {"name": "planta", "version": "1"}})
        self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")

    def rpc(self, metodo, params):
        self.n += 1
        self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": self.n, "method": metodo, "params": params}) + "\n")
        self.p.stdin.flush()
        while True:
            linha = self.p.stdout.readline()
            if not linha:
                raise RuntimeError(f"{self.cli} fechou")
            r = json.loads(linha)
            if r.get("id") == self.n:
                if "error" in r:
                    raise RuntimeError(r["error"])
                return r["result"]

    def tool(self, nome, **args):
        r = self.rpc("tools/call", {"name": nome, "arguments": args})
        texto = r["content"][0].get("text", "")
        if r.get("isError"):
            raise RuntimeError(f"{nome}: {texto[:700]}")
        return texto

    def fechar(self):
        self.p.kill()
