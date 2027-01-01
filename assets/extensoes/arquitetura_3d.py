# Muda o 3D do que não é móvel: aqui, uma faixa de madeira (boiserie baixa) em volta da sala
from apto_api import Arquitetura, registrar, box
from maquete import MADEIRA
import maquete

API = 1


@registrar
class FaixaNaSala(Arquitetura):
    def rodapes(self):
        super().rodapes()                                  # mantém os rodapés de sempre
        maquete.P["grupo"] = "Rodapes"                     # grupo fixo do modelo
        for c in maquete.P["comodos"]:
            if c["nome"].startswith("Sala"):
                x0, y0, x1, y1 = c["r"]
                box(x0, y1 - 0.012, 0.90, x1, y1, 0.96, MADEIRA)
