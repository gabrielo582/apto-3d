"""Liga/desliga o link público temporário (trycloudflare.com) do servidor do projeto: galeria + visão 3D.
SEM senha: quem tiver o endereço vê. O servidor sobe em modo somente leitura. Windows, Linux e macOS.
  python publicar.py --saida <pasta_saida>                       liga; o endereço fica em publicar/link.txt
  python publicar.py --galeria <pasta> [--modelo <arquivo.sc>]   para uma galeria que está em outro lugar
  ... --manter-link   troca só o servidor, sem mudar o endereço que já está no ar
  ... --parar         desliga (só os processos que este script ligou)"""
import argparse, csv, io, os, re, signal, subprocess, sys, time, urllib.request
from pathlib import Path
from ferramentas import achar_cloudflared

WINDOWS = os.name == "nt"
AQUI = Path(__file__).resolve().parent


def programa_do(pid):
    """"servidor", "tunel" ou None: só mexemos em processo que ainda é um dos nossos (o número pode ser reusado)"""
    try:
        if WINDOWS:
            r = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"], capture_output=True,
                               text=True, errors="replace")
            linha = next(csv.reader(io.StringIO(r.stdout.strip())), [])
            texto = linha[0].lower() if len(linha) > 1 else ""
            return "tunel" if texto.startswith("cloudflared") else "servidor" if texto.startswith("python") else None
        r = subprocess.run(["ps", "-p", str(pid), "-o", "stat=", "-o", "command="], capture_output=True, text=True)
        estado, _, comando = r.stdout.strip().partition(" ")
        if estado.startswith("Z"):
            return None
        return "tunel" if "cloudflared" in comando else "servidor" if "servidor.py" in comando else None
    except OSError as e:
        raise SystemExit(f"não consegui consultar os processos: {e}")


def parar(pid):
    try:
        os.kill(pid, signal.SIGTERM)                # no Windows isto encerra o processo na hora
        for _ in range(100):
            if not programa_do(pid):
                return
            time.sleep(0.1)
        os.kill(pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError, OSError):
        pass


def soltar(comando, registro):
    """inicia sem janela e sem depender deste terminal"""
    extra = {"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP} if WINDOWS \
        else {"start_new_session": True}
    with open(registro, "wb") as log:
        return subprocess.Popen(comando, stdin=subprocess.DEVNULL, stdout=log, stderr=log, **extra)


def responde(porta):
    try:
        abridor = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        abridor.open(urllib.request.Request(f"http://127.0.0.1:{porta}/", method="HEAD"), timeout=5)
        return True
    except OSError:
        return False


def main():
    op = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    op.add_argument("--saida", type=Path)
    op.add_argument("--galeria", type=Path)
    op.add_argument("--modelo", type=Path)
    op.add_argument("--porta", type=int, default=8765)
    op.add_argument("--manter-link", action="store_true")
    op.add_argument("--parar", action="store_true")
    a = op.parse_args()
    if not (a.saida or a.galeria):
        op.error("informe --saida <pasta_saida> ou --galeria <pasta>")
    galeria = (a.galeria or a.saida / "publicar").resolve()
    modelo = a.modelo or (a.saida / "projeto.sc" if a.saida and (a.saida / "projeto.sc").is_file() else None)
    pids, link = galeria / "pids.txt", galeria / "link.txt"

    tunel = None
    if pids.is_file():
        for pid in map(int, re.findall(r"\d+", pids.read_text(encoding="utf-8-sig"))):
            tipo = programa_do(pid)
            if tipo == "tunel" and a.manter_link and not a.parar:
                tunel = pid
            elif tipo:
                parar(pid)
        pids.unlink()
    if a.parar:
        return print("Desligado.")
    if not (galeria / "galeria.html").is_file():
        raise SystemExit("rode galeria.py antes")
    cloudflared = achar_cloudflared()
    if not (tunel or cloudflared):
        raise SystemExit("cloudflared não instalado (veja references/instalacao.md)")

    comando = [sys.executable, "-B", str(AQUI / "servidor.py"), "--publico", "--porta", str(a.porta),
               "--galeria", str(galeria)]
    if modelo:
        comando += ["--modelo", str(modelo.resolve())]
    ja_ocupada = responde(a.porta)
    servidor = soltar(comando, galeria / "servidor.log")
    for _ in range(120):
        time.sleep(1)
        if servidor.poll() is not None or (not ja_ocupada and responde(a.porta)):
            break
    if ja_ocupada or servidor.poll() is not None or not responde(a.porta):
        if servidor.poll() is None:
            servidor.kill()
        if tunel:
            pids.write_text(f"{tunel}\n", encoding="utf-8")
        motivo = "a porta está ocupada por outro programa" if ja_ocupada else f"veja {galeria / 'servidor.log'}"
        raise SystemExit(f"o servidor não subiu: {motivo}")

    if tunel:
        pids.write_text(f"{servidor.pid}\n{tunel}\n", encoding="utf-8")
        return print("Servidor trocado. Link:", link.read_text(encoding="utf-8-sig").strip() if link.is_file() else "?")
    registro = galeria / "tunel.log"
    registro.unlink(missing_ok=True)
    link.unlink(missing_ok=True)
    t = soltar([cloudflared, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{a.porta}",
                "--logfile", str(registro)], galeria / "tunel.saida.log")
    pids.write_text(f"{servidor.pid}\n{t.pid}\n", encoding="utf-8")
    for _ in range(40):
        time.sleep(1)
        texto = registro.read_text(encoding="utf-8", errors="replace") if registro.is_file() else ""
        achado = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", texto)
        if achado:
            link.write_text(achado[0] + "\n", encoding="utf-8")
            return print(f"Link: {achado[0]}\nVisão 3D: {achado[0]}/visao-3d/")
    raise SystemExit(f"o link não apareceu; veja {registro}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
