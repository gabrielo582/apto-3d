# Exemplo fictício: apartamento de um quarto, 6,00 x 5,00 m por dentro. Copie e troque pelas medidas reais.
# Metros; x cresce para leste, y para norte. Móveis: (x, y) = canto sudoeste; frente = para onde o móvel olha.
from maquete import *

iniciar("Exemplo", pe_direito=2.40)

# paredes externas (14 cm) e internas (10 cm)
parede(-.14, -.14, 6.14, 0)
parede(-.14, 5.00, 6.14, 5.14)
parede(-.14, 0, 0, 5.00)
parede(6.00, 0, 6.14, 5.00)
parede(3.20, 0, 3.30, 5.00)      # sala | quarto e banho
parede(3.30, 2.90, 6.00, 3.00)   # quarto | banho

comodo("Sala e cozinha", 0, 0, 3.20, 5.00, piso="porcelanato")
comodo("Quarto", 3.30, 0, 6.00, 2.90, piso="madeira")
comodo("Banho", 3.30, 3.00, 6.00, 5.00, piso="porcelanato")

porta(-.14, .30, 0, 1.20, abre="L", dobradica="inicio", cor=GRAFITE)      # entrada
porta(3.20, 1.90, 3.30, 2.70, abre="L", dobradica="fim")                  # quarto
porta(3.20, 3.30, 3.30, 4.00, tipo="sanfona")                             # banho
janela(.90, 5.00, 2.30, 5.14)                                             # sala
janela(6.00, .80, 6.14, 2.00)                                             # quarto
janela(6.00, 3.90, 6.14, 4.50, peitoril=1.50, folhas=2)                   # banho

painel(5.995, 0, 6.00, 2.90, "tijolo")                                    # parede da cabeceira
painel(3.30, 4.995, 6.00, 5.00, "azulejo")

# sala e cozinha
sofa(2.35, 1.00, frente="O", larg=1.60)
tapete(1.00, 1.10, .95, 1.40)
tv(0, 1.35, frente="L")
balcao(1.10, 3.20, frente="N", larg=1.30)
banqueta(1.30, 2.75)
banqueta(1.90, 2.75)
geladeira(.02, 4.28, frente="S")
bancada_cozinha(.65, 4.44, frente="S", larg=2.50)
armario_aereo(.65, 4.65, frente="S", larg=2.50)

# quarto
cama(4.05, .80, frente="O", larg=1.40, prof=1.90)
criado_mudo(5.55, .35, frente="O")
criado_mudo(5.55, 2.25, frente="O")
guarda_roupa(3.32, .05, frente="L", larg=1.50)

# banho
box_chuveiro(5.10, 3.00, frente="O", larg=2.00, prof=.90)
vaso_sanitario(3.90, 4.36, frente="S")
lavatorio(4.45, 4.65, frente="S")
