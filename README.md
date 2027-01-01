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

## Instalar

Clone direto na pasta de skills do seu agente: o repositório já é a skill.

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
python ~/.claude/skills/planta-apartamento/iniciar.py <projeto>/saida
```

A página tem as abas **Fotos**, **3D**, **Orçamento** e **Anexos**.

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
