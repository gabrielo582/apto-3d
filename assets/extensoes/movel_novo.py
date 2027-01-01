# Móvel que não está no catálogo. Depois, no apartamento.py: beliche(0.10, 0.10, frente="N")
from apto_api import Movel, registrar, compra, box
from maquete import MADEIRA, OFFWHITE

API = 1


@registrar
class Beliche(Movel):
    funcao = "beliche"               # nome da função no apartamento.py
    nome = "Beliche"                 # nome na planta e no orçamento
    rotulo = "BELICHE"
    larg, prof = 0.96, 1.98          # medidas padrão, em metros

    def desenhar(self, larg, prof):
        for x in (0.0, larg - 0.06):                       # quatro montantes
            for y in (0.0, prof - 0.06):
                box(x, y, 0, x + 0.06, y + 0.06, 1.70, MADEIRA)
        for z in (0.30, 1.25):                             # dois estrados com colchão
            box(0, 0, z, larg, prof, z + 0.05, MADEIRA)
            box(0.04, 0.04, z + 0.05, larg - 0.04, prof - 0.04, z + 0.20, OFFWHITE)

    def compras(self, maior, menor):
        return [compra("Quarto", "Beliche de madeira", "beliche solteiro madeira"),
                compra("Quarto", "Colchão de solteiro 88x188", "colchão solteiro 88x188", 2)]
