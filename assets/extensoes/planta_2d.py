# Muda um detalhe das plantas 2D: a porta sanfonada passa a ter o número de folhas informado na descrição
from apto_api import Planta2D, registrar

API = 1


@registrar
class Sanfona(Planta2D):
    def portas(self):
        todas = self.d["portas"]
        self.d["portas"] = [p for p in todas if p["tipo"] != "sanfona"]
        super().portas()                                   # as outras portas: como a skill desenha
        self.d["portas"] = todas
        self.cor("#8a5a36")
        for p in (p for p in todas if p["tipo"] == "sanfona"):
            x0, y0, x1, y1 = p["r"]
            deitada = x1 - x0 > y1 - y0
            a, b = (x0, x1) if deitada else (y0, y1)
            meio = (y0 + y1) / 2 if deitada else (x0 + x1) / 2
            n = int(p["folhas"])
            pontos = [(a + (b - a) * k / n, meio + (0.05 if k % 2 else -0.05)) for k in range(n + 1)]
            self.linha(pontos if deitada else [(v, u) for u, v in pontos])
