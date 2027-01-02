"""Quanto do computador está em uso: {"ram", "cpu", "gpu", "vram"} em %, ou None no que não dá para ler.
Sem pacotes extras: Windows (contadores do sistema), Linux (/proc e /sys) e nvidia-smi onde houver."""
import ctypes, glob, os, shutil, subprocess, sys
from pathlib import Path

_cpu_antes = None


def _rodar(comando):
    try:
        return subprocess.run(comando, capture_output=True, text=True, timeout=30, check=True).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def _tempos_cpu():
    """(ocupado, total) acumulados desde que o computador ligou"""
    if os.name == "nt":
        class Tempo(ctypes.Structure):
            _fields_ = [("baixo", ctypes.c_uint32), ("alto", ctypes.c_uint32)]
        parado, nucleo, usuario = Tempo(), Tempo(), Tempo()
        if not ctypes.windll.kernel32.GetSystemTimes(*map(ctypes.byref, (parado, nucleo, usuario))):
            return None
        p, n, u = ((t.alto << 32) | t.baixo for t in (parado, nucleo, usuario))
        return n + u - p, n + u                          # o tempo de núcleo já inclui o parado
    try:
        v = [int(x) for x in Path("/proc/stat").read_text().splitlines()[0].split()[1:9]]
    except (OSError, ValueError):
        return None
    return sum(v) - v[3] - v[4], sum(v)


def cpu():
    """uso desde a chamada anterior"""
    global _cpu_antes
    agora, antes = _tempos_cpu(), _cpu_antes
    _cpu_antes = agora
    if not agora or not antes or agora[1] == antes[1]:
        return None
    return 100 * (agora[0] - antes[0]) / (agora[1] - antes[1])


def ram():
    if os.name == "nt":
        class Memoria(ctypes.Structure):
            _fields_ = [("tamanho", ctypes.c_uint32), ("uso", ctypes.c_uint32)] + \
                       [(n, ctypes.c_uint64) for n in ("total", "livre", "tp", "lp", "tv", "lv", "ev")]
        m = Memoria(ctypes.sizeof(Memoria))
        return float(m.uso) if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)) else None
    try:
        linhas = dict(l.split(":", 1) for l in Path("/proc/meminfo").read_text().splitlines())
        return 100 * (1 - int(linhas["MemAvailable"].split()[0]) / int(linhas["MemTotal"].split()[0]))
    except (OSError, KeyError, ValueError):
        return None


def gpu():
    """(uso, memória de vídeo) em %"""
    if shutil.which("nvidia-smi"):
        saida = _rodar(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used,memory.total", "--format=csv,noheader,nounits"])
        try:
            placas = [[float(x) for x in l.split(",")] for l in saida.strip().splitlines()]
            return max(p[0] for p in placas), max(100 * p[1] / p[2] for p in placas)
        except (ValueError, IndexError, ZeroDivisionError):
            pass
    if os.name == "nt":
        # soma o uso de todos os programas em cada motor da placa e fica com o motor mais ocupado
        saida = _rodar(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                        "$s=(Get-Counter '\\GPU Engine(*)\\Utilization Percentage').CounterSamples; $m=0; "
                        "$s | Group-Object {$_.InstanceName -replace '^pid_\\d+_',''} | ForEach-Object "
                        "{$t=($_.Group | Measure-Object CookedValue -Sum).Sum; if($t -gt $m){$m=$t}}; [int]$m"])
        return (min(float(saida), 100.0), None) if saida.strip().isdigit() else (None, None)
    usos, memorias = [], []
    for placa in glob.glob("/sys/class/drm/card*/device"):           # AMD no Linux
        try:
            usos.append(float(Path(placa, "gpu_busy_percent").read_text()))
            memorias.append(100 * int(Path(placa, "mem_info_vram_used").read_text())
                            / int(Path(placa, "mem_info_vram_total").read_text()))
        except (OSError, ValueError, ZeroDivisionError):
            pass
    return (max(usos) if usos else None), (max(memorias) if memorias else None)


def ler():
    uso, video = gpu()
    return {"ram": ram(), "cpu": cpu(), "gpu": uso, "vram": video}


if __name__ == "__main__":
    import time
    ler(); time.sleep(2); print(ler())
