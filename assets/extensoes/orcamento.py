# Muda o que se compra para um móvel que já existe: sofá vira sofá-cama
from apto_api import Orcamento, registrar, compra

API = 1


@registrar
class SofaCama(Orcamento):
    def regras(self, nome, maior, menor, modulares):
        if nome != "Sofa":
            return None                                    # os outros móveis não mudam
        return [compra("Sala", f"Sofá-cama ({maior:.2f} m)", "sofá cama casal")]
