"""Acha os programas externos (ArtCraft, cloudflared e outros) e conversa com eles (MCP por stdio). Só biblioteca padrão.
Ordem de busca de cada programa: variável de ambiente, arquivo de configuração (~/.planta-apartamento/config.json),
PATH, pastas usuais e, no Linux, Flatpak. O "caminho" de um programa em Flatpak é "flatpak:<id do app>", e a linha de
comando sai sempre de comando(), que libera para o isolamento do Flatpak as pastas usadas. O instalar.py é quem baixa e quem grava o que encontrou ou o que a pessoa informou no chat."""
import json, os, platform, shutil, sqlite3, subprocess, sys
from contextlib import contextmanager
from pathlib import Path

CONFIG = Path.home() / ".planta-apartamento" / "config.db"
SISTEMA = "windows" if os.name == "nt" else "macos" if sys.platform == "darwin" else "linux"
ARQ = "arm64" if platform.machine().lower() in ("arm64", "aarch64") else "x64"
EXE = ".exe" if SISTEMA == "windows" else ""

# os programas que a skill conhece. "obrigatorio" = sem ele o fluxo não roda; "versao" = argumento que mostra a versão
PROGRAMAS = {
    "cadcraft": {"exe": "cadcraft-cli", "obrigatorio": True, "versao": ["--version"], "para": "plantas 2D e DXF"},
    "solidcraft": {"exe": "solidcraft-cli", "obrigatorio": True, "versao": ["--version"],
                   "para": "modelo 3D, fotos e visita 3D"},
    "cloudflared": {"exe": "cloudflared", "obrigatorio": False, "versao": ["--version"],
                    "para": "link público temporário"},
}
# variável de ambiente que aponta para o programa (ex.: CADCRAFT_CLI); o cloudflared mantém o nome antigo
AMBIENTE = {"cloudflared": "CLOUDFLARED"}
NOMES = {p: v["exe"] + EXE for p, v in PROGRAMAS.items()}
# ids dos pacotes Flatpak oficiais (o segundo do SolidCraft é o id antigo, de antes da versão nova)
FLATPAK = {"cadcraft": ("ai.storyteller.cadcraft",),
           "solidcraft": ("io.tangencylabs.solidcraft", "ai.storyteller.solidcraft")}
SKILL = Path(__file__).resolve().parents[1]


ESQUEMA = """
CREATE TABLE IF NOT EXISTS opcao (chave TEXT PRIMARY KEY, valor TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS programa (nome TEXT PRIMARY KEY, dados TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS outro (nome TEXT PRIMARY KEY, dados TEXT NOT NULL);
"""


@contextmanager
def banco_config():
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(CONFIG, timeout=20)
    try:
        con.executescript(ESQUEMA)
        with con:
            yield con
    finally:
        con.close()


def _gravar(con, cfg):
    for tabela, chave in (("programa", "programas"), ("outro", "outros")):
        con.execute(f"DELETE FROM {tabela}")
        con.executemany(f"INSERT INTO {tabela} VALUES (?,?)",
                        [(n, json.dumps(v, ensure_ascii=False)) for n, v in cfg.get(chave, {}).items()])
    con.execute("DELETE FROM opcao")
    con.executemany("INSERT INTO opcao VALUES (?,?)", [(k, json.dumps(v, ensure_ascii=False)) for k, v in cfg.items()
                                                       if k not in ("programas", "outros") and k not in PROGRAMAS])


def _importar_json():
    """config.json das versões anteriores: entra no banco uma vez; o arquivo fica onde está"""
    antigo = CONFIG.with_name("config.json")
    if CONFIG.is_file() or not antigo.is_file():
        return
    try:
        cfg = json.loads(antigo.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return
    progs = cfg.get("programas") or {}
    for nome in PROGRAMAS:
        if isinstance(cfg.get(nome), str) and nome not in progs:
            progs[nome] = {"caminho": cfg[nome], "origem": "antigo"}
    cfg["programas"] = progs
    with banco_config() as con:
        _gravar(con, cfg)


def ler_config():
    _importar_json()
    if not CONFIG.is_file():
        return {"programas": {}, "outros": {}}
    with banco_config() as con:
        cfg = {k: json.loads(v) for k, v in con.execute("SELECT chave, valor FROM opcao")}
        cfg["programas"] = {n: json.loads(d) for n, d in con.execute("SELECT nome, dados FROM programa")}
        cfg["outros"] = {n: json.loads(d) for n, d in con.execute("SELECT nome, dados FROM outro")}
    return cfg


def gravar_config(cfg):
    with banco_config() as con:
        _gravar(con, cfg)


def registro(programa):
    """dados do programa (exe, versao, obrigatorio, para): dos conhecidos ou dos que a pessoa cadastrou"""
    if programa in PROGRAMAS:
        return PROGRAMAS[programa]
    outro = ler_config()["outros"].get(programa)
    return {"exe": outro["exe"], "versao": ["--version"], "obrigatorio": False, "para": "cadastrado pela pessoa"} \
        if outro else None


def nome_exe(programa):
    return registro(programa)["exe"] + EXE


def pasta_instalacao():
    """onde o instalar.py baixa; a pessoa pode mudar com --pasta, e a escolha fica no config"""
    guardada = ler_config().get("pasta_instalacao")
    return Path(guardada).expanduser() if guardada else Path.home() / "ArtCraft"


def pastas_provaveis():
    casa = Path.home()
    yield pasta_instalacao()                                  # a pasta de instalação escolhida
    if SISTEMA == "windows":
        for var in ("ProgramFiles", "LOCALAPPDATA"):
            if os.environ.get(var):
                yield Path(os.environ[var]) / "ArtCraft"
                yield Path(os.environ[var]) / "Programs" / "ArtCraft"
        for letra in "CDEFGHIJKL":
            yield Path(f"{letra}:/Apps/Artcraft")
            yield Path(f"{letra}:/ArtCraft")
        yield Path("C:/Program Files (x86)/cloudflared")
        yield Path("C:/Program Files/cloudflared")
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
        yield Path("/usr/bin")


def eh_programa(caminho):
    """os pacotes de Linux trazem um arquivo de autocompletar com o mesmo nome do programa, em share/"""
    p = Path(caminho)
    return p.is_file() and "share" not in p.parts[-4:]


def flatpak_tem(app):
    if SISTEMA != "linux" or not shutil.which("flatpak"):
        return False
    try:
        return subprocess.run(["flatpak", "info", app], capture_output=True, timeout=30).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def existe(caminho):
    c = str(caminho)
    return flatpak_tem(c[8:]) if c.startswith("flatpak:") else eh_programa(c)


def linha_de_comando(cli, exe, args=(), pastas=()):
    """lista para o subprocess. No Flatpak, só o que for liberado aqui é visível ao programa: as pastas pedidas, as
    dos argumentos que são caminhos (que viram absolutos) e a própria skill, esta só para leitura."""
    cli, args = str(cli), [str(a) for a in args]
    if not cli.startswith("flatpak:"):
        return [cli, *args]
    usar = [Path(p).expanduser().resolve() for p in pastas]
    for i, a in enumerate(args):
        if ("/" in a or os.sep in a) and not a.startswith(("-", "{", "[")):
            p = Path(a).expanduser().resolve()
            if p.is_dir() or p.parent.is_dir():
                args[i] = str(p)
                usar.append(p if p.is_dir() else p.parent)
    liberar = [f"--filesystem={SKILL}:ro"] + [f"--filesystem={p}" for p in dict.fromkeys(usar)]
    return ["flatpak", "run", *liberar, f"--command={exe}", cli[8:], *args]


def comando(programa, args=(), pastas=()):
    cli = achar(programa)
    if not cli:
        raise SystemExit(f"{programa} não encontrado. Rode scripts/instalar.py (veja references/instalacao.md).")
    return linha_de_comando(cli, nome_exe(programa), args, pastas)


def pasta_temporaria(programa):
    """onde criar temporários que o programa precisa ler: o /tmp do Flatpak é só dele, então usa o cache da pessoa"""
    if SISTEMA != "linux" or not str(achar(programa)).startswith("flatpak:"):
        return None                                           # None: o temporário padrão do sistema
    pasta = Path.home() / ".cache" / "planta-apartamento"
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta


def versao_de(cli, programa):
    """primeira linha do que o programa diz sobre a própria versão, ou None se não responder"""
    try:
        r = subprocess.run(linha_de_comando(cli, nome_exe(programa), registro(programa)["versao"]),
                           capture_output=True, text=True, timeout=30, encoding="utf-8", errors="replace")
    except (OSError, subprocess.TimeoutExpired):
        return None
    texto = (r.stdout or r.stderr or "").strip().splitlines()
    return texto[0][:120] if r.returncode == 0 and texto else None


def detectar(programa):
    """(caminho, origem, versão) do programa instalado, ou None. A origem diz onde foi achado."""
    nome = nome_exe(programa)
    cfg = ler_config()
    variavel = os.environ.get(AMBIENTE.get(programa, programa.upper() + "_CLI"))
    guardado = cfg["programas"].get(programa, {}).get("caminho")
    fontes = [("variável de ambiente", variavel), ("configuração", guardado), ("PATH", shutil.which(nome))]
    for origem, c in fontes:
        if c and existe(c):
            return str(c), origem, versao_de(c, programa)
    for base in pastas_provaveis():
        if base.is_dir():
            for padrao in (nome, f"*/{nome}", f"*/*/{nome}", f"*/*/*/{nome}", f"*/*/*/*/{nome}"):
                achados = sorted(filter(eh_programa, base.glob(padrao)))
                if achados:
                    return str(achados[-1]), "pasta usual", versao_de(achados[-1], programa)
    for app in FLATPAK.get(programa, ()):                     # por último: o programa direto não tem isolamento
        if flatpak_tem(app):
            return f"flatpak:{app}", "Flatpak", versao_de(f"flatpak:{app}", programa)
    return None


def achar(programa):
    """caminho do programa ou None (ver a ordem de busca no topo do arquivo)"""
    achado = detectar(programa)
    return achado[0] if achado else None


def achar_cloudflared():
    return achar("cloudflared")


def definir(programa, caminho):
    """grava no config o caminho que a pessoa informou, depois de conferir que o programa responde"""
    if registro(programa) is None:
        raise ValueError(f"'{programa}' não é um programa conhecido: cadastre-o antes com --outro {programa} NOME_DO_EXE")
    p = caminho if str(caminho).startswith("flatpak:") else Path(caminho).expanduser().resolve()
    if not existe(p):
        raise ValueError(f"não encontrei um arquivo executável em {p}")
    versao = versao_de(p, programa)
    if not versao:
        raise ValueError(f"{p} não respondeu a {' '.join(registro(programa)['versao'])}: não parece ser o programa certo")
    salvar(programa, str(p), "informado", versao)
    return str(p), versao


def salvar(programa, caminho, origem, versao=None, sha256=None):
    cfg = ler_config()
    entrada = {"caminho": caminho, "origem": origem, "versao": versao}
    if sha256:
        entrada["sha256"] = sha256
    cfg["programas"][programa] = entrada
    gravar_config(cfg)


def cadastrar_outro(nome, exe):
    """cadastra um programa que a skill não conhece, para ser achado e usado do mesmo jeito"""
    if nome in PROGRAMAS:
        raise ValueError(f"'{nome}' já é um programa conhecido")
    cfg = ler_config()
    cfg["outros"][nome] = {"exe": exe}
    gravar_config(cfg)


class MCP:
    def __init__(self, programa, *args, pastas=()):
        """pastas: onde o programa vai ler e gravar depois de aberto (só faz diferença no Flatpak)"""
        linha = comando(programa, ["mcp", *args], pastas)
        self.cli = achar(programa)
        self.p = subprocess.Popen(linha, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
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
        try:
            self.p.stdin.close()              # no Flatpak, fechar a entrada é o que encerra o programa lá dentro
            self.p.wait(timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            self.p.kill()
