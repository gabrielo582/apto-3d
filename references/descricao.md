# Como escrever o `apartamento.py`

Comece com `from maquete import *` e `iniciar("Nome", pe_direito=2.40, altura_porta=2.10)`.
Não precisa chamar mais nada no fim: o `montar.py` grava e desenha.

## Coordenadas

Metros. `x` cresce para leste (direita na planta), `y` para norte (cima). Ponha a origem no canto interno
sudoeste do imóvel. Todo retângulo é `(x0, y0, x1, y1)` com `x0 < x1` e `y0 < y1`.

## Arquitetura

| Chamada | O que é |
|---|---|
| `parede(x0,y0,x1,y1)` | bloco de parede (externa ~0,14 de espessura, interna ~0,10) |
| `comodo(nome, x0,y0,x1,y1, piso=)` | retângulo **interno**, de face a face: daqui saem área e cotas. `piso`: `madeira`, `porcelanato`, `borracha`. Cômodo em L = dois `comodo` |
| `porta(x0,y0,x1,y1, tipo=, abre=, dobradica=, cor=)` | o retângulo é o vão dentro da parede. `tipo`: `abrir`, `correr` (trilho na face `abre`, corre para `dobradica`), `vidro`, `sanfona` (`folhas=`), `vao`. `abre`: N, S, L, O. `dobradica`: `inicio` (menor x/y) ou `fim` |
| `janela(x0,y0,x1,y1, peitoril=0.95, verga=None, folhas=3)` | também dentro da parede |
| `painel(x0,y0,x1,y1, acabamento)` | lâmina de 5 mm na face da parede: `tijolo`, `azul`, `cimento` (queimado; o mesmo que `cinza`), `azulejo` ou uma cor `#rrggbb` |
| `guarda_corpo(x0,y0,x1,y1, alt=1.10)` | gradil metálico de varanda em linha reta: corrimão, travessa de baixo e barras verticais |
| `iniciar(..., cor_parede="#f4efe2")` | cor da pintura de todas as paredes sem revestimento (o exemplo é branco casca de ovo) |

## Móveis

Assinatura geral: `movel_x(x, y, frente="S", larg=, prof=)`.

- `(x, y)` é o canto **sudoeste do espaço ocupado**, já girado. Não muda com a frente.
- `frente` é para onde o móvel olha. Cama: para os pés (a cabeceira fica do lado oposto). Sofá, armário,
  geladeira: o lado de quem usa.
- `larg` é vista de frente, `prof` da frente ao fundo. Com frente `L` ou `O`, a `larg` ocupa o eixo y.

| Função | Padrão larg x prof |
|---|---|
| `cama` | 1,40 x 1,90 (solteiro 0,90; queen 1,58 x 2,00) |
| `criado_mudo` | 0,40 x 0,40 |
| `guarda_roupa`, `armario` (até o teto) | 1,60 x 0,60; `alt=`, `cor=` |
| `estante_mosaico` | rasa, nichos de alturas variadas; `padrao=` (um grupo por módulo, blocos de cima para baixo divididos em 1, 2 ou 3), `portas=(2, 4)`, `cor=` |
| `armario_correr` | raso; alterna vão aberto com prateleiras e porta de correr; `modulos=4`, `prateleiras=4`, `cor=` |
| `armario_aereo` | 1,20 x 0,35; `z0=1.50`, `nome=`; não aparece na planta |
| `sofa` | 1,60 x 0,85 |
| `tv` (na parede) | 0,98; `z=0.85` |
| `tapete(x, y, larg, prof)` | 1,60 x 1,20 |
| `mesa` | 1,20 x 0,60; `alt=0.75` |
| `cadeira` | 0,40 x 0,40 |
| `cadeira_escritorio` | 0,50 x 0,50 |
| `balcao` | 1,40 x 0,40; bancos do lado oposto à frente; `cor=` (também em `mesa`, `bancada_cozinha` e, com `corpo=`, em `armario_aereo`) |
| `banqueta(x, y)` | 0,34 |
| `geladeira` | 0,60 x 0,68 |
| `bancada_cozinha` | 1,80 x 0,56; `cuba=`, `cooktop=`, `azulejo=` |
| `vaso_sanitario` | 0,38 x 0,64 |
| `lavatorio` (com espelho) | 0,45 x 0,35 |
| `box_chuveiro` | 0,90 x 0,80; vidro na frente |
| `lavadora` | 0,60 x 0,65 |
| `tanque` | 0,50 x 0,45 |
| `planta_vaso(x, y)` | 0,32 |
| `suporte_tv(x, y)` | braço articulado, para a TV presa em parede lateral |
| `pendente(x, y, base=1.62)` | luminária pendente; entra na lista de compras |
| `calistenia(x, y)`, `barras_apoio(x, y)`, `remo(x, y)` | torre com escada e barras, par de barras de flexão, remo ergométrico |
| `bloco(nome, x, y, larg, prof, alt, frente=, cor=, z0=)` | qualquer outra coisa |

`rotulo="..."` muda o texto na planta; `rotulo=""` esconde.

## Móvel que não está no catálogo

Para algo com forma própria (aparelho de ginástica, escada, berço), monte com as peças básicas dentro de um
móvel. Aqui as coordenadas são **locais** (0,0 no canto da frente à esquerda):

```python
with movel("Estante", 2.0, 0.0, 0.80, 0.30, "N", "ESTANTE"):
    for z in (0.02, 0.60, 1.20, 1.80):
        box(0, 0, z, 0.80, 0.30, z + 0.03, MADEIRA)
    for x in (0.01, 0.79):
        cil((x, 0.02, 0), (x, 0.02, 1.83), 0.02, PRETO)
```

Disponíveis: `box`, `arred` (cantos arredondados, raio menor que metade da menor aresta), `cil`, `disco`.
Cores prontas: `PRETO GRAFITE INOX MADEIRA MAD_ESC MAD_CLARA CASTANHO BRANCO OFFWHITE LINHO MOSTARDA VERDE
ESTOFADO`. As de madeira, tecido, piso e pedra recebem textura fotográfica nas fotos.

Se o móvel se repete, ou se o que falta é um detalhe da planta 2D, do 3D ou do orçamento, crie uma extensão no
projeto: `extensoes.md`.

## Câmeras

Sem `foto()`, saem três vistas gerais e uma por cômodo. Para escolher, declare **todas** as que quiser:

```python
foto("sala_tv", (olho_x, olho_y, 1.6), (alvo_x, alvo_y, 0.9), fov=1.2)
foto("geral", (-3.6, -6.0, 9.0), (3.0, 2.5, 0.3), fov=0.6, maquete=True)   # paredes cortadas
```

## Estilo

Base sóbria (cinza, branco, madeira, preto) com cor em poucos pontos costuma agradar; troque se a pessoa
pedir outra coisa. As cores ficam no topo de `scripts/maquete.py`; para um projeto só, redefina no
`apartamento.py` antes de usar, ou use `bloco`/peças básicas com a cor desejada.
