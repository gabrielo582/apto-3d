# Apto 3D

Skill para Claude Code (e outros agentes que leem `SKILL.md`) que, a partir da planta e dos detalhes de um apartamento ou casa, gera:

1. **planta baixa mobiliada** (DXF e imagem);
2. **planta com as metragens** das paredes e dos móveis;
3. **modelo 3D e fotos realistas**, com uma **visita virtual** no navegador para andar pelo imóvel;
4. **orçamento** de materiais, serviços, móveis e eletrodomésticos, a partir da própria planta, com preços
   pesquisados nas lojas.

Antes de tudo, há uma **etapa de onboarding**: a ficha do imóvel (planta, cômodos, o que a construtora entrega,
o que já existe) é preenchida com a pessoa, e só então o desenho começa.

![Exemplo de render](exemplo_3d.png)

*Imagem de um apartamento de exemplo, não de um projeto real.*

## Onde abrir: http://localhost:8765

Com o sistema ligado, **a página fica em http://localhost:8765** (porta **8765**). Para ligar:

```
python ~/.claude/skills/planta-apartamento/iniciar.py apto-3d-projetos/meu-apto
```

Se a 8765 já estiver ocupada, o sistema escolhe outra porta. O endereço certo é sempre o que aparece no terminal,
na linha `Servidor em http://127.0.0.1:...`. No Docker, é a porta do `-p` (8765 no exemplo abaixo).


Na aba **Projeto** fica o documento do imóvel, cômodo a cômodo, com sumário: plantas, fotos, medidas (também de cada porta e nicho), vista das paredes, planos de instalação, paleta de cores, lista por categoria e ordem de execução. Os textos são escritos pela IA e podem ser editados; o botão **Exportar PDF** abre as folhas para baixar. Na aba **Ambientes** ficam os planos de iluminação, elétrica e climatização: clique na planta para criar ou editar um ponto, e vincule nele os produtos do catálogo (a busca já vem filtrada pelo tipo, potência, tensão e corrente do ponto). O produto escolhido entra no orçamento e no total. A climatização mostra a circulação de ar com e sem os aparelhos, e **Custo de energia** estima o consumo de cada um, com tarifa editável e bandeiras. Na aba **3D**, o seletor **Pontos** mostra, juntos ou separados, os pontos do orçamento, de elétrica, de iluminação e de climatização.

## Telas do sistema

Prints de um apartamento de exemplo. Os preços e a loja são inventados.

**Orçamento**, com cada móvel e aparelho numerado na planta:

![Aba Orçamento](docs/telas/orcamento.png)

**Visita 3D**, com os itens do orçamento sobre os móveis:

![Visita 3D](docs/telas/visita-3d.png)

**Fotos**:

![Aba Fotos](docs/telas/fotos.png)

**Preferências**:

![Aba Preferências](docs/telas/preferencias.png)

## Não precisa esperar a planta

O sistema sobe assim que o projeto existe, mesmo sem nenhum desenho. Enquanto a planta é gerada você já responde as
preferências e cadastra no **catálogo** os produtos que está considerando, com lojas e preços. O orçamento só abre
depois: quem faz o primeiro lançamento é a planta, e a página tira a lista dela sozinha. A partir daí você acrescenta
o que quiser e liga os seus produtos aos itens.

## Imagens novas sem religar

Com o servidor ligado, pode gerar fotos, plantas ou o modelo 3D de novo: a página no seu computador se atualiza
sozinha. Na aba **3D** ela mostra um aviso com o botão **Atualizar**, para não interromper a visita. O site já
publicado não muda: gere o build e envie de novo.

## Fotos mais rápidas ou maiores

A visita 3D aproxima a luz e desenha na hora. As fotos simulam o caminho da luz (*path tracing*), por isso demoram
minutos. Para ajustar ao seu computador, peça à IA ou rode, na pasta `saida` do projeto:

```
python ~/.claude/skills/planta-apartamento/scripts/render.py caminho/da/saida --qualidade rascunho --refazer
```

| Qualidade | Tamanho | Amostras | Um cômodo do exemplo* |
|---|---|---|---|
| `rascunho` | 960 × 720 | 48 | 43 s |
| `normal` (padrão) | 1200 × 900 | 96 | 2 min |
| `alta` | 1920 × 1440 | 128 | 7 min |

\* Uma medição num computador com placa de vídeo; o seu tempo será outro.

**Várias ao mesmo tempo.** O render começa com um processo e, a cada 30 segundos, olha a memória, o processador e a placa de
vídeo: se houver folga, liga mais um (até 4; `--max 1` desliga isso). Se a memória chegar perto do fim, ele desliga o
último e a foto volta para a fila. Onde a placa já está no limite, fica em um.

**Parou no meio?** Rode o mesmo comando de novo: ele continua de onde parou, inclusive com `--refazer`.

## Extensões: quando a sua planta pede algo a mais

Móvel com forma própria, detalhe de porta ou parede, outra regra de compra: crie um arquivo em
`<projeto>/extensoes/` herdando `Movel`, `Planta2D`, `Arquitetura` ou `Orcamento`. A skill não é editada, então o
`git pull` continua funcionando. Depois de atualizar, rode `python scripts/extensoes.py checar <projeto>`.
Guia: [references/extensoes.md](references/extensoes.md), com exemplos em `assets/extensoes/`.

## Rodar no Docker

Sem instalar nada além do Docker. A imagem é montada na sua máquina e baixa CADCraft, SolidCraft e cloudflared dos
releases oficiais.

```
git clone https://github.com/gabrielo582/apto-3d.git
cd apto-3d
docker build -t apto-3d .
docker run -d --name apto3d -p 127.0.0.1:8765:8765 -v apto3d-dados:/dados apto-3d
```

Abra http://localhost:8765. Os projetos ficam no volume `apto3d-dados`. Mantenha o `127.0.0.1:` no `-p`: quem abre a
página consegue editar o projeto. Para outra porta, troque as duas juntas:
`-e APTO3D_PORTA=9000 -p 127.0.0.1:9000:9000`. Fotos realistas precisam de placa de vídeo, que o contêiner não configura.

`docker stop apto3d` desliga e `docker start apto3d` liga de novo.

**Com uma IA:** um agente que rode comandos no seu computador trabalha no contêiner por `docker exec`, sem ser instalado
dentro dele. A aba Configurações da página traz o pedido pronto para copiar.

## Importar um modelo

Na aba **Configurações** da página local: com IA (copie o pedido), manual (arraste o `projeto.zip`, ou deixe-o em
`apto-3d-projetos/importar/`) ou Docker. O modelo vira um projeto novo; o atual não muda.

## Desfazer e pontos no mapa

- **Histórico:** cada mudança guarda os arquivos e o banco num git próprio do projeto (precisa do git instalado). A aba
  Histórico, ou o pedido "volte para como estava antes de ...", restaura um ponto.
- **Marcar no mapa:** o que você quer comprar e ainda não está na planta vira um ponto no mapa, um item do orçamento e
  uma pendência para a IA desenhar.

## Como funciona

Você conversa com a IA; ela faz as perguntas, escreve a descrição do imóvel e roda os scripts.

```mermaid
flowchart TD
    A["Você: manda a planta, as medidas e o que quer"] --> B["IA: preenche a ficha no banco<br/>onboarding.py"]
    B --> C{"Você: ficha está certa?"}
    C -- ajustar --> B
    C -- sim --> D["IA: confere os programas<br/>instalar.py (baixa só com o seu sim)"]
    D --> E["IA: escreve v1/apartamento.py"]
    E --> F["montar.py 1 e 2<br/>planta mobiliada e metragens"]
    F --> G{"Você: layout e medidas conferem?"}
    G -- ajustar --> E
    G -- sim --> H["montar.py 3<br/>modelo 3D e fotos"]
    H --> I["iniciar.py<br/>página e visita virtual"]
    I --> J{"Você: aprovou?"}
    J -- ajustar --> E
    J -- sim --> K["levantamento.py<br/>lista tirada da planta"]
    K --> L["IA: pesquisa os preços nas lojas"]
    L --> M["orcamento.py e galeria.py<br/>orçamento na página"]
    M --> N["Opcional, com o seu sim<br/>publicar.py: link temporário"]
```

| Quem | O que faz |
|---|---|
| Você | envia planta e medidas, confere cada etapa, autoriza downloads e publicação |
| IA | pergunta o que falta, escreve a descrição, roda os scripts, pesquisa preços |
| Scripts | desenham, geram o 3D, somam o orçamento e montam a página |

### Exemplo de primeiro pedido

Anexe a foto ou o PDF da planta e mande:

> Use a skill planta-apartamento. Quero planejar meu apartamento, e a planta vai anexa. Pé-direito de 2,40 m.
> A construtora entrega piso frio na cozinha e no banheiro, louças e portas. Já tenho geladeira e TV de 43".
> Quero cama de casal, guarda-roupa, sofá de dois lugares e um canto para trabalhar. Prefiro móveis modulares
> e quero gastar até R$ 30.000. Comece pela ficha do imóvel e me pergunte o que faltar.

### O que é o apartamento.py

É a **descrição do seu imóvel** em Python: uma linha para cada parede, cômodo, porta, janela e móvel, com as
medidas em metros.

```python
iniciar("Exemplo", pe_direito=2.40)
comodo("Quarto", 3.30, 0, 6.00, 2.90, piso="madeira")
porta(3.20, 1.90, 3.30, 2.70, abre="L", dobradica="fim")
cama(4.05, .80, frente="O", larg=1.40, prof=1.90)
```

- **Quem escreve:** a IA, a partir da ficha, um arquivo para cada imóvel. Para mudar algo, ela altera só as
  linhas necessárias e gera de novo.
- **Quem desenha:** os scripts desta skill (`scripts/maquete.py` e os demais), que já vêm no repositório e são
  os mesmos para qualquer imóvel.
- **Onde fica:** na pasta do seu projeto, em `apto-3d-projetos/<nome>/v1/`. Ele não vai para este repositório. O que vem aqui é um
  exemplo fictício, em [assets/exemplo/apartamento.py](assets/exemplo/apartamento.py).

### Onde fica o resultado

Sempre em `apto-3d-projetos/`, na pasta onde você está trabalhando:

```
apto-3d-projetos/
  .gitignore          criado pela skill: o Git ignora tudo aqui dentro
  meu-apto/
    dados.db          ficha, orçamento, produtos e histórico de preços (SQLite)
    entrada/          planta recebida
    v1/               apartamento.py e saida/ (plantas, 3D, fotos, página)
    v2/               a próxima versão
```

## Quiz de preferências

Logo no começo, um quiz curto registra o que a construtora entrega, estilo, cores, móveis, eletrodomésticos e
quanto gastar. Responda conversando com a IA ou na aba **Preferências** (`iniciar.py`, que já abre um projeto
ainda sem desenhos). As respostas ficam em `dados.db` com histórico, dá para voltar a uma anterior e acrescentar
as suas próprias perguntas. As perguntas da skill estão em `assets/onboarding/perguntas.json`.

## Editar o orçamento

Com o servidor local ligado (`iniciar.py`), a aba **Orçamento** tem categorias e subcategorias (por exemplo,
Móveis → Cadeira (Sala)) e um **catálogo de produtos** à parte. Cada produto guarda lojas, links e histórico de
preços, pode ser vinculado a várias subcategorias, e você marca o escolhido. Tudo fica em
`dados.db`. A edição não vai para o link público nem para o site gerado.

**Serviços** têm cadastro próprio: agrupe o que o mesmo profissional faz, informe o valor planejado e lance as
cotações recebidas, com o contato de cada prestador. O grupo vale pela cotação aceita; sem ela, pelas cotações, pelo
planejado ou pela estimativa.

**O que vai a público:** categoria, item ou título do grupo (com os serviços e m²), o valor atual e as preferências que
você deixar marcadas. Lojas, links, histórico de preços, observações, prestadores e contatos ficam no seu computador.

## Compartilhar e importar um modelo

O `projeto.zip` (aba Anexos, ou no site gerado) leva plantas, fotos, 3D, preferências e orçamento. Quem recebe envia à
IA o pedido que aparece na aba Anexos, ou roda:

```
python ~/.claude/skills/planta-apartamento/scripts/modelo.py importar caminho/do/projeto.zip meu-apto
```

O `apartamento.py` vai junto (sem os comentários), então quem importa não precisa refazer a descrição. Como é um
programa feito por outra pessoa, a importação confere se ele só usa as peças da skill; se usar algo além, fica como
`apartamento.recebido.py` e não é executado. Importe só de quem você confia. Cada importação grava um log em
`apto-3d-projetos/`, útil para relatar erros.

## Atualizações e banco de dados

Depois de um `git pull`, o banco é atualizado sozinho por migrations ([Caribou](https://github.com/clutchski/caribou),
domínio público, já incluída). Uma cópia do banco é guardada antes. Para rodar à mão:
`python ~/.claude/skills/planta-apartamento/scripts/migrar.py caminho/dos/projetos`.

```mermaid
erDiagram
    CATEGORIA ||--o{ ITEM : "agrupa (item = subcategoria)"
    ITEM }o--o{ PRODUTO : "opções (item_produto)"
    PRODUTO ||--o{ OFERTA : "é vendido em"
    LOJA ||--o{ OFERTA : tem
    OFERTA ||--o{ PRECO : "histórico"
    CATEGORIA ||--o{ SERVICO_GRUPO : "de serviços"
    SERVICO_GRUPO ||--o{ ITEM : "agrupa serviços"
    SERVICO_GRUPO ||--o{ COTACAO_SERVICO : recebe
```

## Já usava uma versão anterior?

Os dados agora ficam em SQLite. Atualize a skill (`git pull`) e rode, apontando para a pasta dos seus projetos:

```
python ~/.claude/skills/planta-apartamento/scripts/migrar.py caminho/dos/projetos --simular
python ~/.claude/skills/planta-apartamento/scripts/migrar.py caminho/dos/projetos
```

Os arquivos `.json` continuam onde estão, e nada que já esteja no banco é sobrescrito. Também dá para pedir à
IA: "migre meus projetos antigos para o banco".

## Publicar num site seu

O servidor da skill só funciona com o seu computador ligado. Para um endereço permanente, gere o site estático:

```
python ~/.claude/skills/planta-apartamento/scripts/build.py apto-3d-projetos/meu-apto
```

A pasta `v1/build/` tem a página, o zip e a visita 3D. Suba o conteúdo dela para o GitHub Pages ou o Cloudflare
Pages (cada arquivo precisa ter menos de 25 MB no Cloudflare). O orçamento e as preferências marcadas vão junto; use `--sem-orcamento`
ou `--sem-preferencias` para deixar de fora. **Quem tiver o endereço vê tudo o que está na pasta.** A skill não envia nada por você.

## Instalar

**Como plugin do Claude Code**, digite dentro dele:

```
/plugin marketplace add gabrielo582/apto-3d
/plugin install apto-3d@apto-3d
```

**Ou por clone**, em qualquer agente. Clone direto na pasta de skills do seu agente: o repositório já é a skill.

```
git clone https://github.com/gabrielo582/apto-3d.git ~/.claude/skills/planta-apartamento
```

Para outro agente, troque o destino pela pasta de skills dele (por exemplo, `~/.agent/skills/planta-apartamento`).
Para atualizar, rode `git pull` dentro dessa pasta.

## O que precisa estar instalado

- **Python 3.10 ou mais novo** (3.12 recomendado). Não há pacotes extras de Python.
- **CADCraft** (`cadcraft-cli`) e **SolidCraft** (`solidcraft-cli`), do ArtCraft. Não são distribuídos com esta skill.
- **cloudflared**, só se quiser um link público temporário para ver o projeto de fora de casa.
- **Placa de vídeo**, para as fotos realistas. Sem ela, use o modo rápido.

Confira com (dentro da pasta da skill):

```
python scripts/instalar.py
```

Ele mostra o que já está instalado e o que falta. Com `--simular`, mostra o que baixaria, sem baixar nada.
Com `--baixar`, instala o que falta em `~/ArtCraft`, sem administrador. Os downloads são dos releases oficiais;
CADCraft e SolidCraft conferem o SHA-256 publicado. O guia completo, por sistema, está em
[references/instalacao.md](references/instalacao.md).

## Testado em

| Sistema | Situação |
|---|---|
| Windows 11 (x64) | fluxo inteiro, incluindo downloads |
| Linux (Ubuntu no WSL, x86_64) | verificação e downloads; render com placa de vídeo recusado no WSL |
| Linux com Flatpak | `--flatpak` no instalador; testado só com um `flatpak` simulado |
| macOS | não testado: os nomes de arquivo batem com os releases, mas o código não foi executado |

## Como usar

Peça à IA algo como "quero planejar o meu apartamento" ou "faça o orçamento da reforma". Ela segue a skill:
onboarding, desenho, visita 3D e orçamento, cada etapa esperando a sua aprovação.

Para ver o projeto no navegador:

```
python ~/.claude/skills/planta-apartamento/iniciar.py apto-3d-projetos/meu-apto
```

A página abre em http://localhost:8765 e tem as abas **Projeto**, **Etapas** (o que já foi feito, o que falta e o
pedido pronto para a IA em cada passo; só na página local), **3D**, **Fotos**, **Ambientes**, **Orçamento**, **Anexos**,
**Preferências**, **Configurações** e **Histórico**.

O orçamento pode ser feito com móveis planejados ou, para gastar menos, com móveis prontos (`--modulares`).

## Limites

- Desenha um pavimento de cada vez, com cômodos retangulares (um cômodo em L é feito de dois retângulos).
- A planta não é lida sozinha: a descrição do imóvel é escrita a partir das medidas.
- O orçamento usa preços de lojas e referências do Brasil (São Paulo como base); os preços mudam.
- O link público (trycloudflare) não tem senha: só use se quiser que quem tiver o endereço veja o projeto.

## Licença

Código desta skill sob a [licença MIT](LICENSE). O Three.js, incluído em
`assets/visualizador/vendor`, também é MIT. Os programas do ArtCraft têm as próprias licenças e não são
distribuídos aqui.

O estilo do editor é gerado com [Tailwind CSS](https://tailwindcss.com) e [daisyUI](https://daisyui.com), ambos MIT. O CSS já vai compilado.

## Mapa dos itens

Na aba Orçamento, móveis e eletrodomésticos aparecem numa vista aérea em que cada peça tem um código (P01, P02...).
Passe o mouse no código para ver o lugar e clique para abrir os itens do orçamento daquela peça: no seu computador,
com os produtos, preços, lojas e datas; no site publicado, só item e valor.
