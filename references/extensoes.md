# Extensões: mudar a skill para um projeto, sem editar a skill

Use quando o `apartamento.py` não dá conta: um móvel com forma própria que se repete, um detalhe de porta ou de
parede, uma compra diferente. **Antes, tente o `apartamento.py`** (`bloco`, `movel` com `box`/`cil`: veja
`descricao.md`). **Nunca edite os arquivos da skill**: o `git pull` para de funcionar.

## Em cinco passos

1. Marque o histórico: `python scripts/historico.py marcar <projeto> "antes da extensão" <apartamento.py>`.
2. Crie `<projeto>/extensoes/` e copie para lá o exemplo mais parecido de `assets/extensoes/` (tabela abaixo).
3. Edite a cópia. Todo arquivo tem `API = 1` e classes marcadas com `@registrar`.
4. Confira: `python scripts/extensoes.py checar <projeto> [apartamento.py]` e **olhe as plantas** em
   `<projeto>/extensoes/teste/`.
5. Gere normalmente (`montar.py`), anote em `<projeto>/extensoes/LEIAME.md` o que mudou e por quê, e marque o
   histórico: `... marcar <projeto> "depois: extensão ..."`.

A pasta do projeto é a que tem o `dados.db`. Os arquivos de `extensoes/` são carregados sozinhos, em ordem
alfabética; os que começam com `_` são ignorados (serve para desligar um: renomeie).

## Qual classe herdar

| Quero | Classe | Exemplo | O que implementar |
|---|---|---|---|
| Um móvel novo, ou redesenhar um do catálogo | `Movel` | `movel_novo.py` | `funcao`, `nome`, `desenhar`, `compras` |
| Mudar o desenho das plantas 2D | `Planta2D` | `planta_2d.py` | só o método a mudar |
| Mudar paredes, pisos, portas, janelas no 3D | `Arquitetura` | `arquitetura_3d.py` | só o método a mudar |
| Mudar o que se compra para um móvel | `Orcamento` | `orcamento.py` | `regras` |

Tudo vem de `apto_api`: as quatro classes, `registrar`, `compra`, `box`, `arred`, `cil`, `disco`. Só pode haver
**uma** classe herdando `Planta2D` e uma herdando `Arquitetura` por projeto.

## Movel

- `funcao`: como se chama no `apartamento.py`. Se for o nome de um móvel do catálogo (`"sofa"`), **substitui** o
  catálogo neste projeto. `nome`: como aparece na planta e no orçamento (`"Sofa"` mantém as regras de compra).
- A chamada fica `funcao(x, y, frente="S", larg=, prof=, rotulo=, ...)`. Argumentos a mais (`cor=`) chegam em
  `desenhar(self, larg, prof, **opcoes)`: ao substituir um móvel, aceite as opções que a descrição já usa.
- `desenhar`: coordenadas **locais**, `(0, 0)` no canto da frente à esquerda; o giro pela `frente` é automático.
  `box(x0, y0, z0, x1, y1, z1, cor)`, `arred(..., cor, raio)`, `cil(p0, p1, diametro, cor)`,
  `disco(x, y, z0, z1, diametro, cor)`. Cores: as constantes do `maquete.py` ou `"#rrggbb"`.
- `compras(self, maior, menor)`: lista de `compra(grupo, nome, busca, qtd=1, aviso="", categoria="moveis")`.
  `None` deixa a skill decidir; `[]` não compra nada.

## Planta2D

Herda o desenhista das plantas. Os dados estão em `self.d` (o `projeto.json`: `comodos`, `paredes`, `vaos`,
`portas`, `janelas`, `moveis`, `corpos`). Coordenadas em metros, as mesmas da descrição.

- Partes que dá para sobrescrever: `pisos`, `paredes`, `janelas`, `portas`, `moveis`, `rotulos_moveis(com_medidas)`,
  `nomes_comodos(com_area)`, `cotas`, `salvar(base, titulo)`.
- Para desenhar: `camada(nome)`, `cor("#rrggbb")`, `linha(pontos, fechada=False)`, `ret(x0, y0, x1, y1, cor)`,
  `texto(x, y, texto, altura, giro=0)`, `preenchido(forma, geo, cor)`, `ex(comando, **params)` (comando do CADCraft).

## Arquitetura

Métodos: `paredes`, `pisos`, `rodapes`, `janelas`, `janela(j)`, `portas`, `porta(numero, d)`,
`porta_de_correr(d, deitada)`. Os dados estão em `maquete.P`. Antes de desenhar peças, diga o grupo:
`maquete.P["grupo"] = "Paredes"` (grupos fixos: `Paredes`, `Pisos`, `Rodapes`, `Janelas`, `Porta <n>`).

**Limite:** o modelo só tem caixas alinhadas aos eixos, cilindros e discos. Parede diagonal ou curva não sai só
com uma extensão; dá para aproximar com degraus ou cilindros, e a visita 3D pode não bloquear como esperado.

## Orcamento

`regras(self, nome, maior, menor, modulares)` é chamado para cada móvel da planta (`nome` sem número: `"Cama"`,
`"Sofa"`). Devolva `None` para não mudar, ou a lista de `compra(...)`.

## Depois de atualizar a skill (`git pull`)

Antes de usar de novo, rode `python scripts/extensoes.py listar <projeto>`:

- **em dia:** pode usar.
- **REVISE, a base mudou:** o código da skill que a extensão sobrescreve foi alterado (o nome vai na mensagem). O
  `montar.py` **se recusa a gerar** até a conferência passar. Compare o método novo em `scripts/` com o seu,
  ajuste e rode `extensoes.py checar`.
- **foi escrita para a interface N:** a interface mudou de forma incompatível; ajuste conforme este guia.

A conferência compara o código **sobrescrito**. Se a extensão usa ajudantes (`self.ret`, `maquete.P`) que mudaram
sem o método mudar, quem pega é o `checar` (erro) ou o seu olho nas plantas: **rode `checar` depois de todo pull**.

## Cuidados

- Extensão é programa: roda no seu computador. Leia antes de usar uma que veio de outra pessoa.
- Ela **não** vai no `projeto.zip` nem é importada. Quem importar um modelo que usa um móvel de extensão recebe o
  `apartamento.py` como `apartamento.recebido.py` (não executado).
- O histórico do projeto guarda a pasta `extensoes/`, então dá para voltar atrás.
- Serve a um projeto. Para outro, copie a pasta. Se a mudança serve a todo mundo, peça para entrar na skill.
