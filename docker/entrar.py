"""Entrada do contêiner: abre o projeto mais recente de /dados (ou cria um vazio) e liga o servidor."""
import os, sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))
import banco, galeria, onboarding

base = Path(os.environ.get("APTO3D_DADOS", "/dados"))
projetos = [d for d in (base / "apto-3d-projetos").glob("*") if (d / banco.NOME).is_file()]
if not projetos:
    onboarding.novo("meu-apto", str(base))
    projetos = [onboarding.projeto("meu-apto", str(base))]
pasta, versao = banco.localizar(max(projetos, key=lambda d: (d / banco.NOME).stat().st_mtime))
saida = pasta / versao / "saida"
saida.mkdir(parents=True, exist_ok=True)
if not (saida / "publicar" / "galeria.html").is_file():
    galeria.main(saida, vazia=True)
sys.stdout.flush()
comando = [sys.executable, str(RAIZ / "scripts" / "servidor.py"), str(saida), "--porta", os.environ.get("APTO3D_PORTA", "8765"),
           "--escutar", os.environ.get("APTO3D_ESCUTAR", "0.0.0.0"), "--sem-navegador"]
if os.name == "nt":                      # no Windows o execv não substitui o processo
    import subprocess
    sys.exit(subprocess.call(comando))
os.execv(sys.executable, comando)
