# Instalação (guia para a IA)

## O que é preciso

| Item | Para quê | Origem oficial |
|---|---|---|
| Windows, Linux ou macOS | scripts em Python, sem pacotes extras | |
| Python 3.10+ (3.12+ para `--baixar` no Linux) | rodar os scripts | ver abaixo |
| CADCraft (`cadcraft-cli`) | plantas 2D e DXF | github.com/storytold/cadcraft/releases |
| SolidCraft (`solidcraft-cli`) | modelo 3D, fotos e conversão para a visão 3D | github.com/tangency-labs/solidcraft/releases |
| Placa de vídeo | fotos realistas (sem ela, `--rapido`) | |
| cloudflared (opcional) | link público temporário `trycloudflare.com` | github.com/cloudflare/cloudflared/releases (ou winget/brew) |

| Sistema | Python | cloudflared |
|---|---|---|
| Windows | `winget install -e --id Python.Python.3.12` | `winget install -e --id Cloudflare.cloudflared` |
| Linux | já vem na maioria (`python3`) | pacote da distribuição, ver pkg.cloudflare.com |
| macOS | `brew install python` | `brew install cloudflared` |

Comandos com `sudo` ou que pedem senha são sempre da pessoa.

A visão 3D (`scripts/servidor.py`) usa o Python, o `solidcraft-cli` e um navegador com WebGL2. O Three.js já
vem em `assets/visualizador/vendor`. Os scripts falam direto com os programas; **não é preciso** registrar
servidor MCP nem abrir janela.

## Compatibilidade dos downloads (conferido em 18/12/2026)

Os nomes de arquivo do `instalar.py` batem com os releases mais recentes:

| Programa | Windows x64 | Windows arm64 | Linux x64 | Linux arm64 | macOS |
|---|---|---|---|---|---|
| CADCraft | `windows-x64-portable.zip` | `windows-arm64-portable.zip` | `linux-x86_64.tar.gz` | `linux-aarch64.tar.gz` | `cadcraft-cli-…-macos-universal.zip` |
| SolidCraft | `solidcraft-cli-…-windows-x64.zip` | `…-windows-arm64.zip` | `solidcraft-cli-…-linux-x86_64.tar.gz` | `…-linux-aarch64.tar.gz` | `solidcraft-cli-…-macos-aarch64.zip` / `-x86_64.zip` |
| cloudflared | `windows-amd64.exe` | `windows-386.exe` (emulado) | `linux-amd64` | `linux-arm64` | `darwin-arm64.tgz` / `darwin-amd64.tgz` |

Ainda **não conferido**: se o zip do CADCraft para Windows traz o `cadcraft-cli.exe` (o arquivo só é visto
depois do download) e se os pacotes de macOS trazem o binário no nível que o script procura. Isso se confere
na primeira instalação real, com `--baixar --so cadcraft` em cada sistema.

## O que foi testado

- **Windows:** o fluxo inteiro.
- **Linux (Ubuntu no WSL), com CADCraft 0.21.0 e SolidCraft 0.63.0:** instalação com `--baixar`, plantas
  (etapas 1 e 2), 3D `--rapido`, conversão para a visão 3D, galeria, servidor e publicação com um `cloudflared`
  de mentira. As fotos com a placa de vídeo saíram com granulação em 24 amostras e o render **derrubou o WSL**
  na terceira foto; por isso ele é recusado no WSL. Em Linux fora do WSL não foi testado.
- **macOS:** nada foi executado. O código de caminhos, `ps` e `sips` foi lido, não rodado.

No Linux e no macOS, confira cada etapa na primeira vez e conte à pessoa o que falhar. No Linux sem placa de
vídeo acessível, use `--rapido` nas fotos.

## Onde ficam os programas (configuração)

Cada programa é procurado nesta ordem: variável de ambiente (`CADCRAFT_CLI`, `SOLIDCRAFT_CLI`, `CLOUDFLARED`),
o arquivo `~/.planta-apartamento/config.db`, o PATH e as pastas usuais. Quem achar o programa usa a versão
que estiver instalada: o instalador não atualiza nada que já exista.

Se o instalador não encontrar um programa que está no computador, informe o caminho no chat (ou no terminal):

```
python scripts/instalar.py --definir cadcraft "L:\Apps\Artcraft\CADCraft\cadcraft-cli.exe"
```

O caminho só é gravado depois de o programa responder a `--version`. Para outro programa que a skill deva usar:

```
python scripts/instalar.py --outro NOME_DO_EXECUTAVEL_SEM_EXTENSAO
python scripts/instalar.py --definir NOME CAMINHO
```

Para escolher a pasta onde os downloads vão ficar nas próximas vezes (padrão `~/ArtCraft`):

```
python scripts/instalar.py --pasta "CAMINHO_DA_PASTA"
```

O `config.db` tem três partes: `pasta_instalacao`, `programas` (caminho, origem, versão e SHA-256 quando
baixado) e `outros`. É um banco SQLite: mude pelas opções do `instalar.py` (`--definir`, `--outro`,
`--pasta`). Um `config.json` de versão anterior é importado na primeira vez.

## Linux com Flatpak

CADCraft e SolidCraft publicam um `.flatpak` em cada release do GitHub (ids `ai.storyteller.cadcraft` e
`io.tangencylabs.solidcraft`). A skill reconhece os dois já instalados e, para instalar assim:

```
python3 scripts/instalar.py --simular --flatpak
python3 scripts/instalar.py --baixar --flatpak
```

A instalação é só do usuário (`flatpak install --user`), com o SHA-256 conferido. O runtime vem do Flathub; se o
`flatpak` reclamar que falta o repositório, rode `flatpak remote-add --user --if-not-exists flathub
https://dl.flathub.org/repo/flathub.flatpakrepo`. O cloudflared não tem Flatpak: usa o binário normal.

- **Ordem de preferência:** se também houver o programa direto (`.tar.gz`, pacote da distribuição), ele é usado.
  Para forçar o Flatpak: `python3 scripts/instalar.py --definir cadcraft flatpak:ai.storyteller.cadcraft`.
- **Isolamento:** a cada chamada a skill libera só a pasta do projeto e a própria skill (leitura). Guarde o
  projeto dentro da sua pasta pessoal, não em `/tmp`.
- **Agente também em Flatpak:** se o editor ou agente roda isolado, ele não enxerga o comando `flatpak` do
  sistema. Use o `--baixar` sem `--flatpak`, que instala em `~/ArtCraft`.
- **Testado:** só com um `flatpak` simulado no Ubuntu do WSL. O isolamento real e o render com placa de vídeo
  dentro do Flatpak ainda não foram testados.

## Passo a passo

1. Rode `python scripts/instalar.py` (só verifica). Ele mostra cada programa, de onde foi achado (variável,
   configuração, PATH ou pasta usual) e a versão. Se terminar em "Pronto.", acabou.
   Se algo instalado não foi achado, use `--definir` com o caminho que a pessoa informar.
2. Se faltar Python, peça para a pessoa instalar (tabela acima) e abrir um terminal novo.
3. Se faltar algo, rode `python scripts/instalar.py --simular`: mostra nome, tamanho e origem de cada download,
   sem baixar nada. Conte isso à pessoa e **espere o sim** (são uns 250 MB de programas de terceiros, mais o
   cloudflared se ela quiser o link público).
4. Com o sim, `python scripts/instalar.py --baixar`. Ele instala só o que falta, em `~/ArtCraft` (sem
   administrador), e anota os caminhos em `~/.planta-apartamento/config.db`. Para instalar um item só:
   `--so cadcraft`, `--so solidcraft` ou `--so cloudflared`. CADCraft e SolidCraft conferem o SHA-256 publicado;
   o cloudflared não publica SHA-256, então o script confere o HTTPS do GitHub oficial, roda `--version` e
   anota o SHA-256 calculado. Para o cloudflared, `winget` (Windows) e `brew` (macOS) conferem pelo próprio
   gerenciador, se a pessoa preferir.
5. Rode `python scripts/instalar.py` de novo para confirmar.

No macOS, se aparecer erro de certificado ao baixar, o Python do python.org precisa do passo
"Install Certificates" que vem com ele. Se o sistema bloquear o programa baixado, quem libera é a pessoa.

## Quando quem roda é a pessoa

Se o comando for bloqueado por permissão, antivírus, política da empresa, pedir senha de administrador, ou se
você não tiver terminal, não tente contornar. Entregue o comando exato, com o caminho completo, e peça:

> Rode este comando no terminal e me mande o que aparecer:
> `python "<caminho>/scripts/instalar.py" --baixar`

## Alternativa: ArtCraft Launcher (com janela)

Quem quer os programas com interface instala o launcher em
github.com/storytold/craft-launcher/releases (há pacote para Windows, Linux e macOS) e, por
ele, o CADCraft e o SolidCraft. É a pessoa que executa o instalador e aceita os termos. Os scripts procuram
nas pastas usuais; se estiver em outro lugar, defina `CADCRAFT_CLI` e `SOLIDCRAFT_CLI` com o caminho de cada
programa, ou edite o `config.db`.

## Usar as ferramentas também no chat (opcional)

Para a IA operar os programas como ferramentas MCP, a pessoa pode registrar cada um:

```
claude mcp add cadcraft -- "/caminho/cadcraft-cli" mcp
```

```
claude mcp add solidcraft -- "/caminho/solidcraft-cli" mcp
```

Mudar a configuração do assistente é decisão da pessoa: ofereça, não faça por conta própria.
