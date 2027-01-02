"""Log de erros do servidor local: <projeto>/erros.log. Só erros, sem corpo do pedido, chave de acesso ou
parâmetros do endereço. Ao passar de 1 MB, o arquivo vira erros.log.1."""
import threading
import traceback
from datetime import datetime

ARQUIVO = None
TRAVA = threading.Lock()
RECENTES = {}           # linha sem traceback -> quando foi gravada: a mesma recusa repetida não enche o arquivo


def em(pasta):
    global ARQUIVO
    ARQUIVO = pasta / "erros.log"


def erro(texto, com_pilha=False):
    """com_pilha: acrescenta o traceback da exceção que está sendo tratada"""
    if ARQUIVO is None:
        return
    agora = datetime.now()
    if not com_pilha:
        if texto in RECENTES and (agora - RECENTES[texto]).total_seconds() < 600:
            return
        RECENTES[texto] = agora
    linha = f"{agora:%Y-%m-%d %H:%M:%S} {texto}\n"
    if com_pilha:
        linha += "".join("    " + l + "\n" for l in traceback.format_exc().rstrip().splitlines())
    try:
        with TRAVA:
            if ARQUIVO.is_file() and ARQUIVO.stat().st_size > 1_000_000:
                ARQUIVO.replace(ARQUIVO.with_name("erros.log.1"))
            with ARQUIVO.open("a", encoding="utf-8") as f:
                f.write(linha)
    except OSError:
        pass                                  # sem onde gravar, o servidor continua
