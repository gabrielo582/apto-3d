"""Gera <pasta_saida>/publicar/galeria.html, a página padrão do projeto (abas Fotos, 3D, Orçamento e Anexos,
com as imagens dentro), e projeto.zip. O visual está em assets/galeria/pagina.html.
Uso: python galeria.py <pasta_saida> [apartamento.py] [--orcamento lista.json] [--sem-orcamento]
O orçamento vem do banco do projeto (dados.db); --orcamento usa um arquivo avulso. Use --sem-orcamento antes de criar
um link público se os valores não devem aparecer."""
import base64, html, json, os, re, shutil, subprocess, sys, tempfile, zipfile
from pathlib import Path

import apresentacao, instalacoes
import energia
import banco
import modelo
import pecas
import seguranca
import orcamento

PAGINA = Path(__file__).resolve().parent.parent / "assets" / "galeria" / "pagina.html"
e = html.escape


def jpg(png, destino, lado=1600):
    """PNG -> JPG menor com o que o sistema tiver; se não houver nada, usa o PNG mesmo (página mais pesada)"""
    try:
        from PIL import Image                                   # Pillow, se estiver instalado
        with Image.open(png) as i:
            i = i.convert("RGB")
            i.thumbnail((lado, lado))
            i.save(destino, "JPEG", quality=85)
        return destino
    except ImportError:
        pass
    ambiente = None
    if os.name == "nt":                                         # .NET do próprio Windows
        ps = ("Add-Type -AssemblyName System.Drawing; $i=[System.Drawing.Image]::FromFile($env:DE); "
              f"$e=[Math]::Min(1.0,{lado}/[Math]::Max($i.Width,$i.Height)); "
              "$b=New-Object System.Drawing.Bitmap([int]($i.Width*$e),[int]($i.Height*$e)); "
              "$g=[System.Drawing.Graphics]::FromImage($b); $g.InterpolationMode='HighQualityBicubic'; "
              "$g.DrawImage($i,0,0,$b.Width,$b.Height); $b.Save($env:PARA,[System.Drawing.Imaging.ImageFormat]::Jpeg); "
              "$g.Dispose(); $b.Dispose(); $i.Dispose()")
        comando = ["powershell", "-NoProfile", "-Command", ps]
        ambiente = {**os.environ, "DE": str(png), "PARA": str(destino)}
    elif shutil.which("sips"):                                  # já vem no macOS
        comando = ["sips", "-s", "format", "jpeg", "-Z", str(lado), str(png), "--out", str(destino)]
    elif shutil.which("magick") or shutil.which("convert"):     # ImageMagick, comum no Linux
        comando = [shutil.which("magick") or shutil.which("convert"), str(png), "-resize", f"{lado}x{lado}>",
                   str(destino)]
    else:
        return png
    try:
        subprocess.run(comando, check=True, capture_output=True, env=ambiente)
    except (OSError, subprocess.CalledProcessError):
        return png
    return destino


def dados_uri(arq):
    tipo = {".jpg": "image/jpeg", ".png": "image/png", ".dxf": "application/dxf", ".csv": "text/csv",
            ".md": "text/markdown", ".json": "application/json"}[arq.suffix.lower()]
    return f"data:{tipo};base64," + base64.b64encode(arq.read_bytes()).decode()


def legenda(f):
    t = f.stem.replace("_", " ")
    return t[:1].upper() + t[1:]


def tamanho(n):
    return f"{n / 1e6:.1f} MB" if n >= 1e6 else f"{max(1, round(n / 1e3))} KB"


def figura(f, imagem, classe=""):
    return (f'<figure class="{classe}"><button type="button"><img loading="lazy" alt="{e(legenda(f))}" '
            f'data-nome="{e(f.stem + imagem.suffix)}" src="{dados_uri(imagem)}"></button>'
            f'<figcaption>{e(legenda(f))}</figcaption></figure>')


def faixa(lo, hi):
    if lo is None:
        return "sem preço"
    return orcamento.reais(lo) if lo == hi else f"{orcamento.reais(lo)} a {orcamento.reais(hi)}"


def chips(codigos):
    return "".join(f'<button type="button" class="chip" data-pecas="{e(c)}">{e(c)}</button>' for c in codigos)


NO_MAPA = ("moveis", "eletrodomesticos", "marcenaria")          # o que aparece junto do mapa


def aba_orcamento(linhas, categorias=None, codigos=(), mapa=False):
    if linhas is None:
        return ('<p class="nota">Ainda não há orçamento para este projeto. Peça à IA: "faça o orçamento deste '
                'imóvel" (etapa 4 da skill).</p>')
    def soma(ls):
        com = [l for l in ls if l["total_min"] is not None]
        return (sum(l["total_min"] for l in com), sum(l["total_max"] for l in com)) if com else (None, None)
    # esta aba é a que vai a público: só item, quantidade e valor atual
    sem = sum(l["total_min"] is None for l in linhas)
    partes = ['<div class="cartoes">',
              f'<div class="cartao total"><small>Total parcial</small><b>{e(faixa(*soma(linhas)))}</b>'
              f'<small>{sem} item(ns) sem preço, fora do total</small></div>']
    grupos = [(k, nome, [l for l in linhas if l["categoria"] == k]) for k, nome in (categorias or orcamento.CATEGORIAS).items()]
    grupos = [g for g in grupos if g[2]]
    for _, nome, ls in grupos:
        falta = sum(l["total_min"] is None for l in ls)
        partes.append(f'<div class="cartao"><small>{e(nome)}</small><b>{e(faixa(*soma(ls)))}</b>'
                      f'<small>{len(ls)} itens, {falta} sem preço</small></div>')
    partes.append('</div><p class="nota">Valores estimados. Preços mudam; confira antes de fechar.</p>')
    if mapa and any(k in NO_MAPA for k, _, _ in grupos):
        juntos = [l for k, _, ls in grupos if k in NO_MAPA for l in ls]
        grupos = [("mapa", "Móveis e eletrodomésticos", juntos)] + [g for g in grupos if g[0] not in NO_MAPA]
    for chave, nome, ls in grupos:
        total = faixa(*soma(ls))
        falta = sum(l["total_min"] is None for l in ls)
        aviso = f" ({falta} sem preço, fora do total)" if falta else ""
        no_mapa = chave == "mapa"
        partes.append(f'<details{" open" if no_mapa else ""}><summary>{e(nome)} ({len(ls)})<span>{e(total)}</span></summary>'
                      + ('<div class="mapa-lugar"></div>' if no_mapa else "") + '<table><thead><tr><th>Item</th><th>Qtd.</th>'
                      '<th>Valor</th></tr></thead><tbody>')
        for l in ls:
            inclui = "".join(f'<small>{e(s["nome"])}: {s["quantidade"]:g} {e(s["unidade"])}</small>' for s in l["servicos"])
            onde = dict(codigos).get((l["categoria"], l["nome"]), [])
            partes.append(f'<tr class="{"sem" if l["total_min"] is None else ""}"><td>{e(l["nome"])}{inclui}'
                          f'{"<div>" + chips(onde) + "</div>" if onde else ""}</td>'
                          f'<td class="n" data-r="Qtd.">{e(str(l["quantidade"]))} {e(l["unidade"])}</td>'
                          f'<td class="n" data-r="Valor">{e(faixa(l["total_min"], l["total_max"]))}</td></tr>')
        partes.append(f'</tbody><tfoot><tr><td colspan="2">Total de {e(nome)}{aviso}</td>'
                      f'<td class="n">{e(total)}</td></tr></tfoot></table></details>')
    return "".join(partes)


PEDIDO_DOCKER = """A skill Apto 3D está no contêiner Docker "apto3d", já ligado. Trabalhe dentro dele, sem instalar nada no meu computador.
- Leia as instruções: docker exec apto3d cat SKILL.md (a pasta inicial é a da skill).
- Rode os scripts: docker exec apto3d python scripts/<script>.py ...
- Meus projetos ficam em /dados/apto-3d-projetos/.
- Para editar um arquivo ou me entregar um, use docker cp (ex.: docker cp apto3d:/dados/apto-3d-projetos/meu-apto .).
- Antes e depois de mudar algo, marque o histórico, como manda o SKILL.md.
- Depois de gerar o 3D de novo: docker restart apto3d."""


# (grupo, [(título, o que faz, comando)]). {skill}, {saida}, {projeto} e {descricao} são preenchidos na página local
COMANDOS = [
    ("Página do projeto", [
        ("Ligar o servidor", "Abre a página no navegador. O terminal fica preso; Ctrl+C desliga.",
         'python "{skill}/iniciar.py" "{saida}"'),
        ("Ligar em segundo plano", "Liga e devolve o terminal.", 'python "{skill}/iniciar.py" "{saida}" --fundo'),
        ("Desligar o servidor", "Desliga o que foi ligado em segundo plano.", 'python "{skill}/iniciar.py" --parar'),
        ("Atualizar a página", "Refaz a página com as fotos, plantas e textos atuais.",
         'python "{skill}/scripts/galeria.py" "{saida}" "{descricao}"'),
    ]),
    ("Fotos (render)", [
        ("Gerar as fotos que faltam", "Também continua um render que parou no meio.",
         'python "{skill}/scripts/render.py" "{saida}"'),
        ("Refazer todas", "Gera de novo, em qualidade normal.", 'python "{skill}/scripts/render.py" "{saida}" --refazer'),
        ("Refazer em alta qualidade", "Maior e bem mais demorado.",
         'python "{skill}/scripts/render.py" "{saida}" --qualidade alta --refazer'),
        ("Rascunho rápido", "Para conferir o layout. Substitui as fotos atuais.",
         'python "{skill}/scripts/render.py" "{saida}" --qualidade rascunho --refazer'),
        ("Refazer uma foto", "Troque geral_topo pelo nome do arquivo em fotos/, sem o .png.",
         'python "{skill}/scripts/render.py" "{saida}" --refazer geral_topo'),
    ]),
    ("Plantas, 3D e site", [
        ("Gerar as plantas", "Planta mobiliada (troque 1 por 2 para a das medidas).",
         'python "{skill}/scripts/montar.py" "{descricao}" "{saida}" 1'),
        ("Gerar o 3D e as fotos", "Depois de mudar a descrição. Fotos que já existem não são refeitas.",
         'python "{skill}/scripts/montar.py" "{descricao}" "{saida}" 3'),
        ("Gerar o site para publicar", "Grava a pasta build, sem lojas, links nem contatos. Não envia nada.",
         'python "{skill}/scripts/build.py" "{saida}"'),
    ]),
    ("Programas e atualização", [
        ("Conferir os programas", "Mostra o que está instalado e o que falta.", 'python "{skill}/scripts/instalar.py"'),
        ("Instalar o que falta", "Baixa dos releases oficiais, sem pedir administrador.",
         'python "{skill}/scripts/instalar.py" --baixar'),
        ("Atualizar a skill", "Depois, desligue e ligue o servidor.", 'git -C "{skill}" pull'),
        ("Importar projeto de versão antiga", "Leva os dados antigos para o banco, guardando uma cópia.",
         'python "{skill}/scripts/migrar.py" "{projeto}"'),
    ]),
]
SEM_CAMINHO = {"skill": ".", "saida": "PASTA_DE_SAIDA", "projeto": "PASTA_DO_PROJETO", "descricao": "apartamento.py"}


def comandos_basicos():
    def cartao(titulo, texto, comando):
        pronto = comando
        for chave, valor in SEM_CAMINHO.items():
            pronto = pronto.replace("{" + chave + "}", valor)
        return (f'<li><div><b>{e(titulo)}</b><span>{e(texto)}</span></div><code data-modelo="{e(comando)}">{e(pronto)}</code>'
                '<button type="button" class="botao" data-copiar>Copiar</button></li>')
    grupos = "".join(f'<h3>{e(g)}</h3><ul class="comandos">' + "".join(cartao(*c) for c in itens) + "</ul>"
                     for g, itens in COMANDOS)
    return ('<h2>Comandos básicos</h2><p class="nota" id="comandos-nota">Para rodar no terminal, sem IA. Rode na pasta da '
            'skill e troque as palavras em maiúsculas pelos seus caminhos.</p>' + grupos)


def aba_planos(saida, dados, lista_pecas, pontos, titulos, conforto, custo=None, fluxos=None):
    """aba Ambientes: uma planta e uma tabela por plano de instalação"""
    if not dados.get("comodos"):
        return '<p class="nota">Os planos de luz, elétrica e climatização aparecem depois que a planta for gerada.</p>'
    botoes, paineis = [], []
    for plano, nome in instalacoes.PLANOS.items():
        do_plano = [p for p in pontos if p["plano"] == plano]
        botoes.append(f'<button type="button" class="botao" data-plano="{plano}" aria-pressed="false">{e(nome)} ({len(do_plano)})</button>')
        linhas = instalacoes.linhas_da_tabela(do_plano, titulos)
        corpo = ('<table class="pontos"><thead><tr>' + "".join(f"<th>{e(c)}</th>" for c in instalacoes.colunas(plano)) + "</tr></thead><tbody>"
                 + "".join(f'<tr data-id="{p["id"]}">' + "".join(f"<td>{v}</td>" for v in l) + "</tr>"
                           for p, l in zip(do_plano, linhas)) + "</tbody></table>") if do_plano else '<p class="nota">Nenhum ponto neste plano.</p>'
        if plano == "climatizacao":
            corpo += ('<h3>Conforto térmico</h3><table class="conforto"><thead><tr>'
                      + "".join(f"<th>{e(c)}</th>" for c in instalacoes.COLUNAS_CONFORTO) + "</tr></thead><tbody>"
                      + "".join(f'<tr data-comodo="{e(c["nome"])}">' + "".join(f"<td>{v}</td>" for v in l) + "</tr>"
                                for c, l in zip(dados["comodos"], instalacoes.linhas_de_conforto(dados, conforto, titulos)))
                      + "</tbody></table>")
        controle = ""
        if plano == "climatizacao" and fluxos:
            controle = '<label class="chave-ar"><input type="checkbox" id="ar-com" checked> Circulação de ar com os aparelhos</label>'
            corpo += energia.textos_do_fluxo(fluxos, dados["comodos"], titulos)
        paineis.append(f'<div data-painel-plano="{plano}" hidden><div class="acoes-plano"></div>' + controle
                       + instalacoes.desenho(dados, lista_pecas, do_plano, plano, titulos,
                                             fluxos if plano == "climatizacao" else None) + corpo + "</div>")
    if custo is not None:
        botoes.append('<button type="button" class="botao" data-plano="energia" aria-pressed="false">Custo de energia</button>')
        texto = json.dumps(custo, ensure_ascii=False).replace("<", "\\u003c")
        paineis.append('<div data-painel-plano="energia" hidden><div class="acoes-plano"></div><div id="energia"></div>'
                       f'<script type="application/json" id="energia-dados">{texto}</script></div>')
    # o que a página local usa para preencher o formulário (não leva nada que a tabela já não mostre)
    extra = json.dumps({"tipos": {k: {t: [v[0], v[3]] for t, v in ts.items()} for k, ts in instalacoes.TIPOS.items()},
                        "pontos": pontos, "conforto": conforto}, ensure_ascii=False).replace("<", "\\u003c")
    return (f'<h2>Ambientes</h2><div class="sub" role="group" aria-label="Plano">{"".join(botoes)}</div>'
            + "".join(paineis) + f'<script type="application/json" id="planos-dados">{extra}</script>')


def aba_ambiente(com_ia):
    """três jeitos de montar o ambiente; a importação por arrastar só aparece no servidor local (edicao.js)"""
    clone = f"git clone {modelo.REPOSITORIO}.git"
    docker = (f"{clone}\ncd apto-3d\ndocker build -t apto-3d .\n"
              "docker run -d --name apto3d -p 127.0.0.1:8765:8765 -v apto3d-dados:/dados apto-3d")
    formas = "".join(f'<button type="button" class="botao" data-forma="{c}" aria-pressed="{"true" if c == "ia" else "false"}">{n}</button>'
                     for c, n in (("ia", "Com IA"), ("manual", "Manual"), ("docker", "Docker")))
    return (f'<h2>Montar o ambiente</h2><div class="sub" role="group" aria-label="Como montar">{formas}</div>'
            f'<div data-painel="ia">{com_ia}</div>'
            '<div data-painel="manual" hidden><ol class="passos">'
            f'<li>Baixe a skill:<pre class="codigo">{e(clone)}\ncd apto-3d</pre></li>'
            '<li>Instale o que faltar (precisa de Python 3.12 e git):<pre class="codigo">python scripts/instalar.py --baixar</pre></li>'
            '<li>Crie um projeto e ligue a página:<pre class="codigo">python scripts/onboarding.py --novo meu-apto\n'
            'python iniciar.py apto-3d-projetos/meu-apto</pre></li>'
            '<li>Nesta mesma aba, no seu computador, arraste o projeto.zip que você recebeu.</li></ol>'
            '<div id="importar-local"></div></div>'
            '<div data-painel="docker" hidden><p class="nota">Cria um contêiner com a skill em ~/.agents, CADCraft, SolidCraft '
            'e o servidor ligado. Precisa do Docker; a imagem é montada na sua máquina.</p>'
            f'<pre class="codigo">{e(docker)}</pre>'
            '<p class="nota">Depois abra http://localhost:8765. Para desligar: docker stop apto3d; para ligar de novo: '
            'docker start apto3d. Seus projetos ficam no volume apto3d-dados. As fotos realistas precisam de placa de vídeo.</p>'
            '<h3>Usar com uma IA</h3><p class="nota">Não precisa instalar a IA dentro do contêiner: um agente que rode comandos '
            'no seu computador (como o Claude Code ou o Gemini CLI) trabalha nele por docker exec. Envie este pedido:</p>'
            f'<pre class="codigo" id="pedido-docker">{e(PEDIDO_DOCKER)}</pre>'
            '<button type="button" class="botao" onclick="navigator.clipboard.writeText('
            "document.getElementById('pedido-docker').textContent).then(()=>this.textContent='Copiado')\">Copiar o pedido</button></div>"
            + comandos_basicos())


def dados_do_mapa(svg, lista_pecas, linhas, codigos, categorias):
    """o desenho e, para o cartão do site público, só item, quantidade e valor de cada peça"""
    if not svg:
        return ""
    nomes = categorias or orcamento.CATEGORIAS
    por_peca = {p["codigo"]: {"rotulo": pecas.rotulo(p), "itens": [], "manual": bool(p.get("manual")),   # pos: para a visita 3D
                              "pos": [round(p[k], 3) for k in ("x", "y", "w", "d", "z")]} for p in lista_pecas}
    for l in linhas or []:
        for c in codigos.get((l["categoria"], l["nome"]), []):
            if c in por_peca:
                por_peca[c]["itens"].append({"nome": l["nome"], "categoria": nomes.get(l["categoria"], ""),
                                             "qtd": f'{l["quantidade"]} {l["unidade"]}', "valor": faixa(l["total_min"], l["total_max"])})
    texto = json.dumps(por_peca, ensure_ascii=False).replace("<", "\\u003c")
    return f'<template id="mapa-molde">{svg}</template><script type="application/json" id="pecas-dados">{texto}</script>'


def pecas_da_pagina(pagina):
    """o mesmo {código: rótulo, lugar, itens} que a página pública leva, para a visita 3D; "{}" se não houver"""
    achado = re.search(r'<script type="application/json" id="pecas-dados">(.*?)</script>', pagina, re.S)
    return achado[1] if achado else "{}"


def sem_rotina(pagina):
    """para quem vê de fora: só os totais de energia. A rotina da casa (moradores, horas fora, quando cada aparelho
    fica ligado) diz quando não há ninguém em casa e não é publicada."""
    def resumo(achado):
        d = json.loads(achado[1])
        grupos = {}
        for x in d["itens"]:
            grupos[x["grupo"]] = grupos.get(x["grupo"], 0) + x["kwh_mes"]
        total, preco = sum(grupos.values()), d["tarifa"]["kwh"]
        def reais(v):
            return "R$ " + f"{v:,.2f}".translate(str.maketrans(",.", ".,"))
        def kwh(v):
            return f"{v:.1f} kWh".replace(".", ",")
        cartoes = [("Consumo estimado", kwh(total) + "/mês", ""), ("Conta estimada", reais(total * preco), "por mês, bandeira verde")]
        cartoes += [(g, reais(v * preco), kwh(v)) for g, v in grupos.items()]
        return ('<div class="totais-energia">' + "".join(f"<div>{e(a)}<b>{e(b)}</b>{e(c)}</div>" for a, b, c in cartoes)
                + '</div><p class="nota">Estimativa com tarifa de ' + reais(preco) + " por kWh.</p>")

    return re.sub(r'<div id="energia"></div><script type="application/json" id="energia-dados">(.*?)</script>',
                  resumo, pagina, flags=re.S)


def planos_da_pagina(pagina):
    """os pontos de instalação que a página leva (aba Ambientes), para a visita 3D"""
    achado = re.search(r'<script type="application/json" id="planos-dados">(.*?)</script>', pagina, re.S)
    return achado[1] if achado else "{}"


def ler_orcamento(arq):
    try:
        lista = json.loads(arq.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as erro:
        print(f"aviso: orçamento fora da página, não consegui ler {arq}: {erro}")
        return None, None
    problemas = orcamento.checar(lista)
    if problemas:
        print(f"aviso: orçamento fora da página, a lista tem problemas (rode orcamento.py): {problemas[0]}")
        return None, None
    return lista, orcamento.montar(lista)


def main(saida, descricao=None, arq_orcamento=None, com_orcamento=True, destino=None, vazia=False, com_preferencias=True):
    saida = Path(saida).resolve()
    import apto_api                          # as compras de móveis de extensão entram no vínculo com o mapa
    try:
        apto_api.carregar(banco.localizar(saida)[0])
    except SystemExit as erro:
        print("aviso:", erro, flush=True)
    pub = Path(destino) if destino else saida / "publicar"
    pub.mkdir(parents=True, exist_ok=True)
    if vazia and not (saida / "projeto.json").is_file():
        nome = banco.localizar(saida)[0].name
    else:
        nome = json.loads((saida / "projeto.json").read_text(encoding="utf-8"))["nome"]
    nome = banco.titulo(saida) or nome
    plantas = sorted(saida.glob("planta_*.png"))
    fotos = sorted((saida / "fotos").glob("*.png"), key=lambda f: (not f.stem.startswith("geral"), f.stem))
    if not plantas and not fotos and not vazia:          # vazia: projeto novo, só com preferências e orçamento
        raise SystemExit("nada para publicar: rode montar.py antes")
    dados = json.loads((saida / "projeto.json").read_text(encoding="utf-8")) if (saida / "projeto.json").is_file() else {}
    pecas_da_planta = []
    if dados.get("moveis"):
        pasta, versao = banco.localizar(saida)
        if (pasta / banco.NOME).is_file():
            with banco.abrir(pasta) as con:
                pecas_da_planta = pecas.sincronizar(con, versao, dados)
        else:
            pecas_da_planta = [{**p, "codigo": f"P{i:02d}"} for i, p in enumerate(pecas.da_planta(dados), 1)]
    lista = linhas = None
    if com_orcamento and arq_orcamento:
        arq_orcamento = Path(arq_orcamento).resolve()
        if not arq_orcamento.is_file():
            raise SystemExit(f"não encontrei {arq_orcamento}")
        lista, linhas = ler_orcamento(arq_orcamento)
    elif com_orcamento:
        lista = banco.orcamento_do_banco(saida, nome)
        linhas = orcamento.montar(lista) if lista else None

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        planilhas = []
        if linhas is not None:
            orcamento.escrever_publico(lista, linhas, tmp)
            planilhas = [tmp / "orcamento.csv", tmp / "orcamento.md"]
        dxfs = [p.with_suffix(".dxf") for p in plantas if p.with_suffix(".dxf").is_file()]

        vista, mapa_svg = saida / "fotos" / "geral_topo.png", ""
        if pecas_da_planta:
            foto = (jpg(vista, tmp / "vista_mapa.jpg"), vista) if vista.is_file() else None
            if foto and vista.stat().st_mtime < (saida / "projeto.json").stat().st_mtime - 60:
                print("aviso: a foto de cima é mais antiga que a planta; gere de novo (render.py <saida> geral_topo --refazer)")
            mapa_svg = pecas.mapa(dados, pecas_da_planta, foto)
            (saida / "mapa_dos_itens.svg").write_text(pecas.mapa(dados, pecas_da_planta, foto, legenda=True), encoding="utf-8")

        # o zip leva só o que o fluxo gerou (e a descrição), nunca a pasta inteira de quem pediu
        exportado = modelo.exportar(saida, nome, lista, linhas, com_preferencias)
        itens = plantas + dxfs + fotos + planilhas
        itens += [saida / f for f in ("projeto.json", "projeto.sc", "maquete.sc")]
        if mapa_svg:
            itens.append(saida / "mapa_dos_itens.svg")

        with zipfile.ZipFile(pub / "projeto.zip", "w", zipfile.ZIP_DEFLATED) as z:
            for f in itens:
                if f.is_file():
                    z.write(f, f"{nome}/fotos/{f.name}" if f in fotos else f"{nome}/{f.name}")
            if descricao and Path(descricao).is_file():         # sem os comentários, que podem ser anotação pessoal
                z.writestr(f"{nome}/apartamento.py",
                           seguranca.sem_comentarios(Path(descricao).read_text(encoding="utf-8-sig")))
            z.writestr(f"{nome}/modelo.json", json.dumps(exportado, ensure_ascii=False, indent=1))
        mb = tamanho((pub / "projeto.zip").stat().st_size)

        corpo = [] if plantas or fotos else ['<!--vazia--><p class="nota">Ainda não há plantas nem fotos. Comece pela '
                                             'aba <a href="#preferencias">Preferências</a>.</p>']
        if plantas:
            corpo.append('<h2>Plantas</h2><div class="grade">')
            corpo += [figura(f, f, "planta") for f in plantas]
            corpo.append("</div>")
        if fotos:
            corpo.append('<h2>Fotos do 3D</h2><div class="grade">')
            corpo += [figura(f, jpg(f, tmp / f"{f.stem}.jpg")) for f in fotos]
            corpo.append("</div>")

        def anexo(rotulo, atributos, nota):
            return f"<li><a {atributos}><span>{e(rotulo)}</span><small>{e(nota)}</small></a></li>"

        def arquivo(rotulo, f):
            return anexo(rotulo, f'download="{e(f.name)}" href="{dados_uri(f)}"', tamanho(f.stat().st_size))

        intro = 'Envie este pedido à sua IA para instalar e usar a skill. Importar um modelo é opcional.'
        if plantas or fotos:
            leva = [x for x, tem in (("plantas", plantas), ("fotos", fotos), ("3D", (saida / "projeto.sc").is_file()),
                                     ("preferências", exportado.get("preferencias")), ("orçamento", exportado.get("orcamento"))) if tem]
            intro += (f' Se quiser partir deste, baixe o <a href="projeto.zip" download>projeto.zip</a> ({mb}; leva '
                      f'{e(", ".join(leva))}) e informe o caminho no passo 3.')
        com_ia = [f'<p class="nota">{intro}</p>', f'<pre class="codigo" id="pedido-ia">{e(modelo.PEDIDO)}</pre>',
                  '<button type="button" class="botao" onclick="navigator.clipboard.writeText('
                  "document.getElementById('pedido-ia').textContent).then(()=>this.textContent='Copiado')\">"
                  'Copiar o pedido</button>']

        anexos = ['<h2>Projeto completo</h2><ul class="anexos">',
                  anexo("Baixar tudo (.zip)", 'href="projeto.zip" download', mb), "</ul>"]
        if plantas:
            anexos.append('<h2>Plantas</h2><ul class="anexos">')
            for p in plantas:
                anexos.append(anexo(f"{legenda(p)} (imagem)", f'download="{e(p.name)}" href="#" data-imagem="{e(p.name)}"',
                                    tamanho(p.stat().st_size)))
                if p.with_suffix(".dxf") in dxfs:
                    anexos.append(arquivo(f"{legenda(p)} (CAD, DXF)", p.with_suffix(".dxf")))
            anexos.append("</ul>")
        if planilhas:
            anexos += ['<h2>Orçamento</h2><ul class="anexos">', arquivo("Planilha para o Excel (CSV)", planilhas[0]),
                       arquivo("Resumo (Markdown)", planilhas[1]), "</ul>"]

        codigos = {(l["categoria"], l["nome"]): o["pecas"] for o, l in zip((lista or {}).get("itens", []), linhas or []) if o.get("pecas")}
        textos, pontos, conforto = {}, [], {}
        custo, fluxos = None, None
        base, versao = banco.localizar(saida)
        if (base / banco.NOME).is_file():
            with banco.abrir(base) as con:
                textos = apresentacao.ler(con, versao)
                pontos = instalacoes.listar(con, versao)
                conforto = instalacoes.conforto(con, versao)
                if dados.get("comodos"):
                    custo = energia.resumo(con, versao, dados, pecas_da_planta)
                    fluxos = energia.fluxo(con, versao, dados)
        documento = apresentacao.pagina(saida, nome, dados, pecas_da_planta, linhas, (lista or {}).get("categorias")
                                        or orcamento.CATEGORIAS, [p.stem for p in plantas], [f.stem for f in fotos], textos, faixa, pontos, conforto)
        titulos = {c["nome"]: textos.get(f"comodo.{apresentacao.slug(c['nome'])}.titulo") or c["nome"] for c in dados.get("comodos", [])}
        partes = {"__TITULO__": e(nome), "__FOTOS__": "".join(corpo), "__PROJETO__": documento,
                  "__AMBIENTES__": aba_planos(saida, dados, pecas_da_planta, pontos, titulos, conforto, custo, fluxos),
                  "__ORCAMENTO__": aba_orcamento(linhas, (lista or {}).get("categorias"), codigos, bool(mapa_svg))
                                   + dados_do_mapa(mapa_svg, pecas_da_planta, linhas, codigos, (lista or {}).get("categorias")),
                  "__ANEXOS__": "".join(anexos), "__AMBIENTE__": aba_ambiente("".join(com_ia))}
        # uma passada só: um texto do projeto que contenha "__ANEXOS__" não é substituído de novo
        pagina = re.sub("|".join(partes), lambda m: partes[m[0]], PAGINA.read_text(encoding="utf-8"))
    (pub / "galeria.html").write_text(pagina, encoding="utf-8")
    print(f"ok {pub / 'galeria.html'} ({tamanho((pub / 'galeria.html').stat().st_size)}), zip {mb}, "
          f"orçamento: {'sim' if linhas is not None else 'não'}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = sys.argv[1:]
    sem = "--sem-orcamento" in args
    args = [x for x in args if x != "--sem-orcamento"]
    lista = None
    if "--orcamento" in args:
        i = args.index("--orcamento")
        lista = args[i + 1]
        del args[i:i + 2]
    main(*args[:2], arq_orcamento=lista, com_orcamento=not sem)
