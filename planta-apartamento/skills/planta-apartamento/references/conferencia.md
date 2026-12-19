# Conferência antes de entregar

## Etapa 1 (mobiliada)
- Cada porta abre sem bater em móvel; o arco está do lado certo.
- Sobra pelo menos 0,60 m de passagem (0,80 é confortável).
- Nenhum móvel atravessa parede ou outro móvel (tapete pode ficar embaixo).
- Janela não fica tapada por armário alto.
- Rótulos legíveis, sem um cobrir o outro.

## Etapa 2 (metragens)
- Soma das cotas internas mais as paredes dá a cota total.
- Área de cada cômodo bate com o folheto ou a trena. Se o folheto dá área privativa diferente, diga a
  diferença em vez de esticar paredes para fechar.
- Medidas dos móveis são as de mercado ou as que a pessoa informou.
- Diga quais medidas são confirmadas e quais são estimadas.

## Etapa 3 (3D)
- `--rapido` primeiro. Câmera dentro de armário ou parede dá imagem preta ou de uma cor só: declare `foto()`
  em outro ponto.
- Portas de correr e janelas não ficam dentro de móveis.
- Armários até o teto quando combinado.
- A saída diz `0 falhas` nas texturas.

## Armadilhas conhecidas do ArtCraft
- CADCraft cria hachura sólida atrás do que já existe (o preenchimento "some"): use
  `draworder order:"front"` no objeto retornado. `planta2d.py` já faz isso.
- SolidCraft: reaplicar textura no mesmo corpo exige `replace=True` em `render.surface.import`.
- Erro de `solid.fillet` em geral é raio grande demais para a peça.
- `python -I` impede os scripts de se importarem entre si; use `python` normal.
