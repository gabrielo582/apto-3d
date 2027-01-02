"""O servidor do projeto, um só para tudo: a galeria de fotos em /, o pacote em /projeto.zip e a visita 3D em /visao-3d/.
Uso: python servidor.py [pasta_saida | modelo.sc | modelo.glb] [--galeria PASTA] [--modelo ARQUIVO]
                        [--porta N] [--sem-navegador] [--publico]
Com a pasta_saida ele acha sozinho a galeria (pasta_saida/publicar) e o modelo (pasta_saida/projeto.sc).
Escuta só em 127.0.0.1. Neste computador a página 3D aceita abrir outros arquivos.
--publico (para usar atrás de um túnel, ver publicar.py) é SOMENTE LEITURA: ninguém envia arquivo.
Ctrl+C encerra."""
from urllib.parse import unquote
import atexit, gzip, hashlib, io, json, os, secrets, shutil, signal, sys, tempfile, threading, time, webbrowser, zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import api
import ambiente
import etapas
import historico
import quiz
import registro
import banco
import galeria as paginas
import levantamento
from ferramentas import MCP, achar, pasta_temporaria
from publicar import programa_do

ASSETS = Path(__file__).resolve().parent.parent / "assets"
TELA = ASSETS / "visualizador"
PORTA = 8765
LIMITE = 300 * 1024 * 1024
TIPOS = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".json": "application/json", ".jpg": "image/jpeg", ".glb": "model/gltf-binary"}
TOKEN = secrets.token_urlsafe(24)


def limpar_sobras(base):
    """apaga os temporários de servidores que foram encerrados à força. dono.pid diz quem usa cada pasta; as sem
    esse arquivo são de versões anteriores e só saem depois de um dia paradas"""
    for pasta in Path(base).glob("visita-*"):
        try:
            dono = pasta / "dono.pid"
            if dono.is_file():
                if programa_do(int(dono.read_text())):
                    continue
            elif time.time() - max(p.stat().st_mtime for p in (pasta, *pasta.iterdir())) < 86400:
                continue
            shutil.rmtree(pasta, True)
        except (OSError, ValueError, SystemExit):
            pass                                                    # na dúvida, deixa a pasta


BASE_TEMP = pasta_temporaria("solidcraft")
TEMP = Path(tempfile.mkdtemp(prefix="visita-", dir=BASE_TEMP))
(TEMP / "dono.pid").write_text(str(os.getpid()))
atexit.register(shutil.rmtree, TEMP, True)

MODELOS = {}            # id -> (caminho do .glb, nome, cômodos)
CACHE = {}              # sha256 do .sc -> id
TRAVA = threading.Lock()
COMPRIMIDOS = {}        # (caminho, data) -> bytes em gzip

# tudo que pode ser pedido por GET é conhecido de antemão: nada do pedido vira caminho de arquivo
FIXOS = {a.relative_to(TELA).as_posix(): a for a in TELA.rglob("*.js")}
FIXOS.update({"texturas/" + a.name: a for a in (ASSETS / "texturas").glob("*.jpg")})
FIXOS["materiais.json"] = ASSETS / "materiais.json"
EDICAO = {"/edicao.js": ASSETS / "galeria" / "edicao.js", "/edicao.css": ASSETS / "galeria" / "edicao.css"}
ESPERA = 3      # segundos sem mudar antes de ler um arquivo recém-gerado
REGERAR = threading.Lock()

BOTAO_3D = ('<a href="visao-3d/" style="display:block;margin:14px 0;padding:14px;border-radius:8px;'
            'background:#2f6fb0;color:#fff;font:600 16px system-ui;text-align:center;text-decoration:none">'
            'Visão 3D: andar dentro do imóvel</a>')


def comodos_de(dados):
    """aceita o projeto.json: devolve [{nome, r}] ou []"""
    try:
        return [{"nome": str(c["nome"]), "r": [float(v) for v in c["r"]]} for c in json.loads(dados)["comodos"]]
    except (ValueError, KeyError, TypeError):
        return []


def sc_para_glb(origem, destino):
    """o SolidCraft não grava GLB com textura de imagem: tira a configuração de render só na memória e exporta"""
    m = MCP("solidcraft", "--headless", "--allow-path", str(TEMP))
    try:
        def um(comando, **params):
            t = m.tool("batch", commands=[{"command": comando, "params": params}], verbose=False, rollback=False)
            return json.JSONDecoder().raw_decode(t)[0]["results"][0]
        um("open", path=str(origem))
        for s in um("render.settings.get").get("setups", []):
            revisao = um("render.library.targets")["revision"]
            um("render.shot.remove", name=s if isinstance(s, str) else s["name"], expected_revision=revisao)
        um("file.export", path=str(destino), format="glb")
    finally:
        m.fechar()
    if not destino.is_file():
        raise RuntimeError("o SolidCraft não gerou o arquivo 3D")


def registrar(dados, nome, comodos=()):
    """bytes de um .sc ou .glb -> id de um modelo pronto para a página"""
    chave = hashlib.sha256(dados).hexdigest()
    with TRAVA:
        if chave not in CACHE:
            ident = secrets.token_hex(8)
            glb = TEMP / f"{ident}.glb"
            if dados[:4] == b"glTF":
                glb.write_bytes(dados)
            else:
                try:
                    valido = "document.json" in zipfile.ZipFile(io.BytesIO(dados)).namelist()
                except zipfile.BadZipFile:
                    valido = False
                if not valido:
                    raise ValueError("isto não é um arquivo .sc do SolidCraft nem um .glb")
                if not achar("solidcraft"):
                    raise ValueError("SolidCraft não encontrado neste computador (veja references/instalacao.md)")
                origem = TEMP / f"{ident}.sc"
                origem.write_bytes(dados)
                try:
                    sc_para_glb(origem, glb)
                finally:
                    origem.unlink(missing_ok=True)
            CACHE[chave] = ident
            MODELOS[ident] = (glb, nome, list(comodos))
        ident = CACHE[chave]
        if comodos:
            MODELOS[ident] = (MODELOS[ident][0], nome, list(comodos))
    return ident


class Pedido(BaseHTTPRequestHandler):
    server_version = "galeria"
    sys_version = ""
    timeout = 300
    publico = False
    galeria = None          # pasta com galeria.html e projeto.zip
    inicial = None          # id do modelo que abre sozinho
    modelo = None           # (arquivo .sc/.glb, data) do modelo inicial, para ver se foi gerado de novo
    sem_lista = None        # projeto.json que já passou pelo levantamento
    falhou = 0              # data das fotos que não deu para pôr na página: não tenta de novo a cada pedido

    def log_message(self, *a):
        pass

    def cabecalho(self, status, tipo, tamanho, extra=()):
        # tudo que não é 2xx vai para o log de erros, menos o "não encontrado"
        if not 200 <= status < 300 and status != 404:
            partes = [str(status), self.command, self.path.split("?", 1)[0], getattr(self, "acao_pedida", ""), getattr(self, "motivo", "")]
            registro.erro(" ".join(p for p in partes if p))
        self.motivo = self.acao_pedida = ""
        self.send_response(status)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(tamanho))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Robots-Tag", "noindex, nofollow")
        self.send_header("X-Frame-Options", "SAMEORIGIN")   # a aba 3D mostra /visao-3d/ num quadro
        self.send_header("Cache-Control", "no-cache")
        for nome, valor in extra:
            self.send_header(nome, valor)
        self.end_headers()

    def enviar(self, status, tipo, corpo, chave=None):
        extra = []
        if chave and len(corpo) > 2000 and "gzip" in self.headers.get("Accept-Encoding", ""):
            if chave not in COMPRIMIDOS:            # o modelo 3D encolhe umas cinco vezes: importa pelo celular
                COMPRIMIDOS[chave] = gzip.compress(corpo, 5)
            corpo, extra = COMPRIMIDOS[chave], [("Content-Encoding", "gzip"), ("Vary", "Accept-Encoding")]
        self.cabecalho(status, tipo, len(corpo), extra)
        if self.command != "HEAD":
            self.wfile.write(corpo)

    def arquivo(self, arq, tipo=None):
        self.enviar(200, tipo or TIPOS[arq.suffix], arq.read_bytes(), (str(arq), arq.stat().st_mtime_ns))

    def estado(self):
        """o que a página local mostra: o banco do projeto e as etapas, que dependem também dos arquivos da saída"""
        pasta, versao = api.ORCAMENTO
        dados = api.estado()
        with quiz.abrir(pasta) as con:
            dados["etapas"] = etapas.listar(con, versao, self.galeria.parent)
        return dados

    def em_json(self, status, dados):
        if status >= 400 and isinstance(dados, dict):
            self.motivo = "- " + str(dados.get("erro", ""))[:300]
        self.enviar(status, TIPOS[".json"], json.dumps(dados).encode())

    def nada(self, status=404):
        self.enviar(status, "text/plain", b"Nao encontrado" if status == 404 else b"Acesso recusado")

    def ir(self, destino):
        self.cabecalho(302, "text/plain", 0, [("Location", destino)])

    def permitido(self):
        """no modo local recusa nomes de fora (DNS rebinding, túnel ligado por engano)"""
        porta = self.server.server_address[1]
        if self.publico or self.headers.get("Host") in (f"127.0.0.1:{porta}", f"localhost:{porta}"):
            return True
        self.nada(403)
        return False

    def resumo(self, ident):
        dados = {"envio": not self.publico, "galeria": bool(self.galeria)}
        if ident:
            _, nome, comodos = MODELOS[ident]
            dados.update(id=ident, nome=nome, comodos=comodos)
        return dados

    def edita(self):
        return not self.publico and api.ORCAMENTO is not None

    def com_token(self):
        return secrets.compare_digest(self.headers.get("X-Token", ""), TOKEN)

    def refazer(self):
        saida = self.galeria.parent
        paginas.main(saida, historico.descricao_de(saida), destino=self.galeria, vazia=True)

    def atualizar(self):
        """fotos, plantas ou modelo gerados com o servidor ligado entram sozinhos, sem religar"""
        classe, agora = type(self), time.time()
        if self.publico or not REGERAR.acquire(blocking=False):      # já tem outro pedido atualizando
            return
        try:
            if classe.modelo:
                arq, data = classe.modelo
                nova = arq.stat().st_mtime if arq.is_file() else data
                if nova != data and agora - nova > ESPERA:
                    classe.modelo = (arq, nova)
                    _, nome, comodos = MODELOS.get(classe.inicial) or (None, arq.name, [])
                    projeto = arq.parent / "projeto.json"
                    if projeto.is_file():
                        comodos = comodos_de(projeto.read_bytes())
                    classe.inicial = registrar(arq.read_bytes(), nome, comodos)
                    print("modelo 3D atualizado", flush=True)
            elif self.galeria and (self.galeria.parent / "projeto.sc").is_file():     # o primeiro modelo
                arq = self.galeria.parent / "projeto.sc"
                data = arq.stat().st_mtime
                if agora - data > ESPERA:
                    classe.modelo = (arq, data)                   # marcado antes: se falhar, não repete a cada pedido
                    projeto = arq.parent / "projeto.json"
                    classe.inicial = registrar(arq.read_bytes(), banco.localizar(arq.parent)[0].name,
                                               comodos_de(projeto.read_bytes()) if projeto.is_file() else [])
                    print("modelo 3D carregado", flush=True)
            carregou = self.carregar_da_planta()
            pagina = self.galeria / "galeria.html" if self.galeria else None
            if not (pagina and pagina.is_file() and api.ORCAMENTO and b'data-3d="nao"' in pagina.read_bytes()):
                return                                              # página feita à mão: não é reescrita
            saida = self.galeria.parent
            fontes = [*saida.glob("planta_*.png"), *(saida / "fotos").glob("*.png"), *saida.glob("projeto.json")]
            # depois de um git pull, a página antiga também é refeita com o modelo novo da skill
            skill = Path(__file__).resolve().parent.parent
            fontes += [skill / "assets" / "galeria" / "pagina.html", skill / "scripts" / "galeria.py"]
            nova = max((f.stat().st_mtime for f in fontes), default=0)
            # espera alguns segundos: a foto pode ainda estar sendo gravada
            if carregou or (nova > pagina.stat().st_mtime and nova != classe.falhou and agora - nova > ESPERA):
                try:
                    self.refazer()
                    print("página atualizada com as imagens novas", flush=True)
                except (Exception, SystemExit) as e:
                    classe.falhou = nova
                    print("não consegui atualizar a página:", e, flush=True)
                    registro.erro(f"não consegui atualizar a página: {e}", com_pilha=True)
        except (Exception, SystemExit) as e:
            print("não consegui atualizar:", e, flush=True)
            registro.erro(f"não consegui atualizar: {e}", com_pilha=True)
        finally:
            REGERAR.release()

    def carregar_da_planta(self):
        """planta pronta e orçamento ainda sem ela: é a planta que faz o primeiro lançamento"""
        if not (self.galeria and api.ORCAMENTO):
            return False
        pasta, versao = api.ORCAMENTO
        projeto = self.galeria.parent / "projeto.json"
        if not projeto.is_file() or time.time() - projeto.stat().st_mtime <= ESPERA:
            return False
        marca = (str(projeto), projeto.stat().st_mtime)
        if marca == type(self).sem_lista:                  # já tentou com este arquivo
            return False
        with banco.abrir(pasta) as con:
            if banco.carregada(con, versao):
                return False
        type(self).sem_lista = marca
        historico.tentar(pasta, "antes: lista tirada da planta")
        levantamento.main([str(projeto), str(self.galeria.parent)])
        historico.tentar(pasta, "lista tirada da planta")
        return True

    def versao_da_pagina(self):
        pagina = self.galeria / "galeria.html" if self.galeria else None
        return {"pagina": str(pagina.stat().st_mtime_ns) if pagina and pagina.is_file() else "",
                "modelo": self.inicial or ""}

    def abrir_projeto(self, pasta):
        """passa a servir outro projeto (o importado, ou de volta ao de antes)"""
        pasta, versao = banco.localizar(pasta)
        saida = pasta / versao / "saida" if (pasta / versao / "saida").is_dir() else pasta
        if not (saida / "publicar" / "galeria.html").is_file():
            paginas.main(saida, historico.descricao_de(saida), vazia=True)
        classe, inicial = type(self), None
        if (saida / "projeto.sc").is_file():
            try:
                projeto = saida / "projeto.json"
                inicial = registrar((saida / "projeto.sc").read_bytes(), pasta.name,
                                    comodos_de(projeto.read_bytes()) if projeto.is_file() else [])
            except (OSError, ValueError, RuntimeError, SystemExit) as e:
                print("visita 3D indisponível neste projeto:", e, flush=True)
        classe.galeria, classe.inicial, api.ORCAMENTO = saida / "publicar", inicial, (pasta, versao)
        classe.modelo = (saida / "projeto.sc", (saida / "projeto.sc").stat().st_mtime) if inicial else None

    def ambiente(self, pedido):
        """importação pela página: lista zips, importa e troca de projeto"""
        atual = api.ORCAMENTO[0]
        if pedido["acao"] == "ver_ambiente":
            return {"projetos": ambiente.projetos(atual, INICIAL[0]), **ambiente.zips(atual, pedido.get("pasta")),
                    "comandos": ambiente.caminhos(atual, self.galeria.parent)}
        if pedido["acao"] == "abrir_projeto":
            alvo = next((p["caminho"] for p in ambiente.projetos(atual, INICIAL[0]) if p["caminho"] == pedido["caminho"]), None)
            if not alvo:
                raise ValueError("projeto desconhecido")
            self.abrir_projeto(alvo)
            return {"ok": True}
        achados = ambiente.zips(atual, pedido.get("pasta"))
        if pedido["arquivo"] not in [a["nome"] for a in achados["arquivos"]]:
            raise ValueError("esse arquivo não está na pasta")
        novo, linhas = ambiente.importar(Path(achados["pasta"]) / pedido["arquivo"], pedido["nome"], atual)
        self.abrir_projeto(novo)
        return {"ok": True, "log": linhas}

    def receber_modelo(self):
        try:
            with REGERAR:
                novo, linhas = ambiente.enviado(self.rfile, int(self.headers.get("Content-Length", "0")),
                                                unquote(self.headers.get("X-Arquivo", "")),
                                                unquote(self.headers.get("X-Nome", "")), api.ORCAMENTO[0])
                self.abrir_projeto(novo)
            self.em_json(200, {"ok": True, "log": linhas})
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            self.close_connection = True
            self.em_json(400, {"erro": str(e)})
        except (Exception, SystemExit) as e:
            self.close_connection = True
            print("falha na importação:", e, flush=True)
            registro.erro(f"falha na importação: {e}", com_pilha=True)
            self.em_json(500, {"erro": str(e)[:300]})

    def acao(self):
        try:
            tamanho = int(self.headers.get("Content-Length", ""))
            if not 0 < tamanho <= 100_000:
                raise ValueError("pedido vazio ou grande demais")
            pedido = json.loads(self.rfile.read(tamanho).decode("utf-8"))
            nome, pasta, saida = pedido.get("acao"), api.ORCAMENTO[0], self.galeria.parent
            self.acao_pedida = f"acao={str(nome)[:40]}"
            if nome in ("ver_ambiente", "abrir_projeto", "importar_da_pasta"):
                with REGERAR:
                    return self.em_json(200, self.ambiente(pedido))
            if nome == "marcar_ponto_historico":
                historico.marcar(pasta, pedido.get("nome") or "marcado à mão", sempre=True)
                return self.em_json(200, self.estado())
            if nome == "voltar_historico":
                with REGERAR:
                    historico.voltar(pasta, pedido["ponto"])
                    self.refazer()
                return self.em_json(200, self.estado())
            historico.tentar(pasta, "antes: " + api.ROTULOS.get(nome, "edição na página"))
            if nome in ("novo_ponto", "apagar_ponto"):
                api.ponto(pedido, saida)
            elif nome in api.INSTALACAO:
                api.instalacao(pedido, saida)
            elif nome != "regerar":
                api.agir(pedido)
            if nome in ("regerar", "renomear", "novo_ponto", "apagar_ponto", "salvar_textos", *api.INSTALACAO):   # o que muda a página
                with REGERAR:
                    self.refazer()
            historico.tentar(pasta, api.ROTULOS.get(nome, "edição na página"))
            self.em_json(200, self.estado())
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            self.em_json(400, {"erro": str(e)})
        except ConnectionError:              # a página recarregou antes da resposta: não é falha
            self.close_connection = True
        except (Exception, SystemExit) as e:
            print("falha na edição:", e, flush=True)
            registro.erro(f"falha na edição ({getattr(self, 'acao_pedida', '')}): {e}", com_pilha=True)
            self.em_json(500, {"erro": str(e)[:300]})

    def do_GET(self):
        if not self.permitido():
            return
        caminho = self.path.split("?", 1)[0]
        tem_3d = bool(self.inicial) or not self.publico
        if caminho in ("/", "/index.html"):
            if not self.galeria:
                return self.ir("/visao-3d/")
            self.atualizar()
            tem_3d = bool(self.inicial) or not self.publico
            arq = self.galeria / "galeria.html"
            pagina = arq.read_bytes()
            if self.publico:                            # quem vê de fora não recebe a rotina da casa
                pagina = paginas.sem_rotina(pagina.decode("utf-8")).encode("utf-8")
            if b'data-3d="nao"' in pagina:              # página padrão: a aba 3D já existe
                if tem_3d:
                    pagina = pagina.replace(b'data-3d="nao"', b'data-3d="sim"', 1)
            elif tem_3d:                                # página antiga ou feita à mão: só o botão
                marca = b"</header>" if b"</header>" in pagina else b"<h2"
                pagina = pagina.replace(marca, BOTAO_3D.encode() + marca, 1)
            if self.edita():                            # só no local: o site publicado não leva nada disto
                v = self.versao_da_pagina()
                pagina = pagina.replace(b"</body>", f'<meta name="token" content="{TOKEN}">'
                                        f'<meta name="versao" content="{v["pagina"]}:{v["modelo"]}">'
                                        '<script src="/edicao.js"></script></body>'.encode(), 1)
            self.enviar(200, TIPOS[".html"], pagina, (str(arq), arq.stat().st_mtime_ns, tem_3d, self.edita()))
        elif caminho in EDICAO and self.edita():
            self.arquivo(EDICAO[caminho])
        elif caminho == "/api/orcamento" and self.edita():
            if not self.com_token():
                return self.nada(403)
            self.em_json(200, self.estado())
        elif caminho == "/api/versao" and self.edita():
            if not self.com_token():
                return self.nada(403)
            self.atualizar()
            self.em_json(200, self.versao_da_pagina())
        elif caminho == "/api/historico" and self.edita():
            if not self.com_token():
                return self.nada(403)
            try:
                self.em_json(200, {"pontos": historico.listar(api.ORCAMENTO[0])})
            except (OSError, RuntimeError) as e:
                self.em_json(500, {"erro": str(e)[:300]})
        elif caminho == "/projeto.zip" and self.galeria and (self.galeria / "projeto.zip").is_file():
            zipado = self.galeria / "projeto.zip"
            with zipado.open("rb") as f:
                self.cabecalho(200, "application/zip", zipado.stat().st_size,
                               [("Content-Disposition", 'attachment; filename="projeto.zip"')])
                if self.command != "HEAD":
                    shutil.copyfileobj(f, self.wfile, 1 << 20)
        elif caminho == "/visao-3d" and tem_3d:
            self.ir("/visao-3d/")
        elif caminho.startswith("/visao-3d/") and tem_3d:
            self.visao(caminho[len("/visao-3d/"):])
        else:
            self.nada()

    do_HEAD = do_GET

    def visao(self, resto):
        if resto in ("", "index.html"):
            pagina = (TELA / "index.html").read_text(encoding="utf-8")
            pagina = pagina.replace("__TOKEN__", "" if self.publico else TOKEN)
            self.enviar(200, TIPOS[".html"], pagina.encode("utf-8"))
        elif resto == "inicial":
            self.em_json(200, self.resumo(self.inicial))
        elif resto == "orcamento":                  # só o que a página pública já mostra
            arq = self.galeria / "galeria.html" if self.galeria else None
            texto = paginas.pecas_da_pagina(arq.read_text(encoding="utf-8")) if arq and arq.is_file() else "{}"
            self.enviar(200, TIPOS[".json"], texto.encode("utf-8"))
        elif resto == "planos":
            arq = self.galeria / "galeria.html" if self.galeria else None
            texto = paginas.planos_da_pagina(arq.read_text(encoding="utf-8")) if arq and arq.is_file() else "{}"
            self.enviar(200, TIPOS[".json"], texto.encode("utf-8"))
        elif resto in FIXOS:
            self.arquivo(FIXOS[resto])
        elif resto.startswith("modelo/") and resto.endswith(".glb") and resto[7:-4] in MODELOS \
                and (not self.publico or resto[7:-4] == self.inicial):
            self.arquivo(MODELOS[resto[7:-4]][0])
        else:
            self.nada()

    def do_POST(self):
        if not self.permitido():
            return
        if self.path == "/api/importar" and self.edita() and self.com_token():
            return self.receber_modelo()
        if self.path == "/api/acao" and self.edita() and self.com_token():
            return self.acao()
        if self.publico or self.path != "/visao-3d/converter" \
                or not secrets.compare_digest(self.headers.get("X-Token", ""), TOKEN):
            return self.nada(403)
        try:
            tamanho = int(self.headers.get("Content-Length", ""))
        except ValueError:
            tamanho = -1
        if not 0 < tamanho <= LIMITE:
            return self.em_json(413, {"erro": "arquivo vazio ou grande demais"})
        dados = self.rfile.read(tamanho)
        try:
            self.em_json(200, self.resumo(registrar(dados, "modelo")))
        except ValueError as e:
            self.em_json(400, {"erro": str(e)})
        except (Exception, SystemExit) as e:
            print("falha na conversão:", e, flush=True)
            registro.erro(f"falha na conversão: {e}", com_pilha=True)
            self.em_json(500, {"erro": f"não consegui converter: {str(e)[:300]}"})


INICIAL = []                     # o projeto que ligou o servidor, para poder voltar a ele


class Servidor(ThreadingHTTPServer):
    request_queue_size = 128        # o padrao (5) recusa conexoes quando chegam varias de uma vez
    # no Windows, True deixaria dois servidores na mesma porta; no Linux e no macOS só permite religar em seguida
    allow_reuse_address = os.name != "nt"
    daemon_threads = True

    def handle_error(self, request, client_address):
        if isinstance(sys.exc_info()[1], ConnectionError):      # o navegador desistiu do pedido: não é falha
            return
        registro.erro("falha ao atender um pedido", com_pilha=True)
        super().handle_error(request, client_address)


def opcao(args, nome):
    if nome not in args:
        return None
    i = args.index(nome)
    valor = args[i + 1]
    del args[i:i + 2]
    return valor


def pasta_de_saida(alvo):
    """a pasta de saída do projeto em alvo, mesmo ainda sem nenhum desenho; None se alvo não é de um projeto"""
    pasta, versao = banco.localizar(alvo)
    if not (pasta / banco.NOME).is_file():
        return None
    if (alvo / "projeto.json").is_file() or (alvo / "fotos").is_dir():     # já é uma pasta de saída
        return alvo
    saida = pasta / versao / "saida"
    saida.mkdir(parents=True, exist_ok=True)
    return saida


def main():
    signal.signal(signal.SIGTERM, lambda *a: sys.exit(0))      # apaga os temporários também quando é encerrado
    limpar_sobras(TEMP.parent)
    args = sys.argv[1:]
    publico, sem_navegador = "--publico" in args, "--sem-navegador" in args
    args = [a for a in args if a not in ("--publico", "--sem-navegador")]
    porta, galeria, modelo = opcao(args, "--porta"), opcao(args, "--galeria"), opcao(args, "--modelo")
    escutar = opcao(args, "--escutar") or "127.0.0.1"     # 0.0.0.0 só dentro de um contêiner com a porta presa ao 127.0.0.1
    projeto = None
    if args:
        alvo = Path(args[0]).resolve()
        if alvo.is_dir():
            # o servidor não depende de haver planta: sem página ainda, monta uma vazia e os cadastros já funcionam
            saida = None if publico or galeria else pasta_de_saida(alvo)
            if saida:
                if not (saida / "publicar" / "galeria.html").is_file():
                    paginas.main(saida, historico.descricao_de(saida), vazia=True)
                alvo = saida
            if not galeria and (alvo / "publicar" / "galeria.html").is_file():
                galeria = alvo / "publicar"
            if not modelo and (alvo / "projeto.sc").is_file():
                modelo = alvo / "projeto.sc"
        else:
            modelo = modelo or alvo
    if galeria:
        galeria = Path(galeria).resolve()
        if not (galeria / "galeria.html").is_file():
            raise SystemExit(f"não há galeria.html em {galeria} (rode galeria.py antes)")
        Pedido.galeria = galeria
        if not publico:
            pasta, versao = banco.localizar(galeria.parent)
            registro.em(pasta)
            try:
                if (pasta / banco.NOME).is_file():
                    for feita in banco.atualizar(pasta):
                        print("banco atualizado:", feita, flush=True)
                banco.importar_antigo(pasta, versao)
                if (pasta / banco.NOME).is_file():
                    api.ORCAMENTO = (pasta, versao)
                    INICIAL[:] = [pasta]
                    historico.tentar(pasta, "página ligada")
            except (OSError, ValueError, KeyError, RuntimeError) as e:
                print("edição do orçamento desligada:", e, flush=True)
                registro.erro(f"edição do orçamento desligada (banco ou migration): {e}", com_pilha=True)
    if modelo:
        modelo = Path(modelo).resolve()
        projeto = modelo.parent / "projeto.json"
        print("preparando", modelo.name, "...", flush=True)
        try:
            Pedido.inicial = registrar(modelo.read_bytes(), modelo.name,
                                       comodos_de(projeto.read_bytes()) if projeto.is_file() else [])
        except (OSError, ValueError, RuntimeError) as e:
            raise SystemExit(f"não consegui abrir {modelo.name}: {e}")
        Pedido.modelo = (modelo, modelo.stat().st_mtime)
    Pedido.publico = publico
    if publico and not (Pedido.galeria or Pedido.inicial):
        raise SystemExit("para publicar é preciso uma galeria ou um modelo")
    try:
        servidor = Servidor((escutar, int(porta or PORTA)), Pedido)
    except OSError:
        if porta or publico:
            raise SystemExit(f"a porta {porta or PORTA} está ocupada (outro servidor ligado?)")
        servidor = Servidor((escutar, 0), Pedido)
    url = f"http://127.0.0.1:{servidor.server_address[1]}/"
    print(f"Servidor em {url}   visão 3D em {url}visao-3d/   (Ctrl+C para encerrar)", flush=True)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    if not (sem_navegador or publico):
        webbrowser.open(url)
    try:
        while True:
            threading.Event().wait(1)
    except KeyboardInterrupt:
        print("encerrado")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
