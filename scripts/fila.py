"""Fila de fotos em paralelo. Começa com um processo do SolidCraft; a cada intervalo olha quanto do computador está
em uso e, se houver folga, liga mais um. Se a memória chegar perto do fim, desliga o último e devolve a foto à fila."""
import collections, threading, time
import recursos

# média do último intervalo abaixo disto: cabe mais um
FOLGA = {"ram": 80, "cpu": 85, "gpu": 90, "vram": 80}
# acima disto em qualquer leitura: desliga o último
PERIGO = {"ram": 92, "vram": 95}
NOMES = {"ram": "RAM", "cpu": "CPU", "gpu": "GPU", "vram": "memória de vídeo"}


def media(leituras):
    junto = {}
    for chave in FOLGA:
        v = [l[chave] for l in leituras if l.get(chave) is not None]
        junto[chave] = sum(v) / len(v) if v else None
    return junto


def texto(uso):
    """RAM, CPU e GPU sempre na mesma largura; "--" no que não dá para ler"""
    return "  ".join(f"{r} {'--' if uso.get(k) is None else format(uso[k], '.0f') + '%':>4}"
                     for k, r in (("ram", "RAM"), ("cpu", "CPU"), ("gpu", "GPU")))


def duracao(seg):
    return f"{int(seg) // 60}m{int(seg) % 60:02d}s"


class Tabela:
    """o log em colunas: hora, processo, evento, foto (ou uso do computador) e detalhe"""

    def __init__(self, avisar, largura):
        self.avisar, self.largura = avisar, max(largura, len(texto({})))

    def __call__(self, proc="", evento="", foto="", detalhe="", hora=None):
        hora = time.strftime("%H:%M:%S") if hora is None else hora
        self.avisar(f"{hora:<8}  {proc:<4}  {evento:<8}  {foto:<{self.largura}}  {detalhe}".rstrip())

    def titulo(self):
        self("PROC", "EVENTO", "FOTO / USO DO COMPUTADOR", "DETALHE", "HORA")
        self("-" * 4, "-" * 8, "-" * self.largura, "-" * 36, "-" * 8)


def pode_mais(uso, ativos, maximo, antes):
    """(sim ou não, motivo). antes: uso de RAM com nenhum processo ligado"""
    if ativos >= maximo:
        return False, f"limite de {maximo}"
    if uso.get("ram") is None:
        return False, "sem leitura de RAM"
    if uso.get("gpu") is None and ativos >= 2:
        return False, "sem leitura da GPU, fico em 2"
    cheios = [f"{NOMES[k]} {uso[k]:.0f}%" for k, lim in FOLGA.items() if uso.get(k) is not None and uso[k] >= lim]
    if cheios:
        return False, ", ".join(cheios) + " sem folga"
    gasto = max(uso["ram"] - antes, 0) / max(ativos, 1) if antes is not None else 0
    if uso["ram"] + gasto >= FOLGA["ram"]:
        return False, "mais um estouraria a RAM"
    return True, "há folga"


def rodar(itens, trabalho, maximo=4, intervalo=30, amostra=10, ler=recursos.ler, avisar=print):
    """trabalho() devolve um trabalhador com fazer(item, ativos) e fechar(), e matar() para parar na hora.
    Devolve os itens que falharam duas vezes."""
    fila, trava = collections.deque(itens), threading.Lock()
    tentativas, falhas, trabalhadores = collections.Counter(), [], []

    log = Tabela(avisar, max([len(str(nome)) for _, nome in fila], default=0))

    def um(t):
        quem = f"P{t['numero']}"
        while not t["parar"]:
            with trava:
                if not fila:
                    break
                item = t["item"] = fila.popleft()
                log(quem, "começa", item[1], f"restam {len(fila)} na fila")
            inicio = time.time()
            try:
                t["obj"].fazer(item, lambda: sum(x["thread"].is_alive() for x in trabalhadores))
                t["feitos"] += 1
                log(quem, "pronta", item[1], f"em {duracao(time.time() - inicio)}")
            except Exception as e:                     # qualquer falha devolve o item: uma foto não derruba a fila
                with trava:
                    if t["parar"]:                     # desligado de propósito: não conta como tentativa
                        fila.appendleft(item)
                        break
                    tentativas[item] += 1
                    log(quem, "falhou", item[1], f"tentativa {tentativas[item]}: {' '.join(str(e).split())[:60]}")
                    (falhas if tentativas[item] >= 2 else fila).append(item)
                t["obj"].fechar()                      # recomeça com o programa limpo
            finally:
                t["item"] = None
        t["obj"].fechar()

    def ligar():
        t = {"obj": trabalho(), "parar": False, "item": None, "feitos": 0, "numero": len(trabalhadores) + 1}
        t["thread"] = threading.Thread(target=um, args=(t,), daemon=True)
        trabalhadores.append(t)
        rodando = 1 + sum(x["thread"].is_alive() for x in trabalhadores[:-1])
        log(f"P{t['numero']}", "ligado", "", f"{rodando} rodando")      # antes de começar, para a ordem no log
        t["thread"].start()

    ler()
    time.sleep(1)                                      # o uso de CPU é medido entre duas leituras
    antes = ler().get("ram")
    avisar(f"\n{len(fila)} foto(s) na fila | até {maximo} processo(s) | avaliação a cada {intervalo} s")
    for n, (_, nome) in enumerate(fila, 1):
        avisar(f"  {n:>2}. {nome}")
    avisar("")
    log.titulo()
    historico, marca = [], time.time()
    try:
        ligar()
        while True:
            vivos = [t for t in trabalhadores if t["thread"].is_alive()]
            if not vivos:
                if not fila:
                    break
                ligar()                                # todos pararam e ainda há foto: segue com um
                continue
            vivos[0]["thread"].join(amostra)
            agora = ler()
            historico.append(agora)
            perigo = [k for k, lim in PERIGO.items() if agora.get(k) is not None and agora[k] >= lim]
            vivos = [t for t in trabalhadores if t["thread"].is_alive() and not t["parar"]]
            if perigo and len(vivos) > 1:
                log(f"P{vivos[-1]['numero']}", "desliga", texto(agora), "uso alto: a foto volta para a fila")
                vivos[-1]["parar"] = True
                vivos[-1]["obj"].matar()
                maximo = len(vivos) - 1                # não volta a subir além do que aguentou
                historico, marca = [], time.time()
            elif time.time() - marca >= intervalo and vivos and fila:
                uso = media(historico)
                sim, motivo = pode_mais(uso, len(vivos), maximo, antes)
                log("--", "média", texto(uso), f"{len(vivos)} rodando, {len(fila)} na fila: "
                    + ("liga mais um" if sim else f"não liga ({motivo})"))
                if sim:
                    ligar()
                historico, marca = [], time.time()
    except KeyboardInterrupt:
        for t in trabalhadores:
            t["parar"] = True
            t["obj"].matar()
        raise
    return falhas
