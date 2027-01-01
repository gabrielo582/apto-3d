"""Gera <pasta_saida>/publicar/galeria.html, a página padrão do projeto (abas Fotos, 3D, Orçamento e Anexos,
com as imagens dentro), e projeto.zip. O visual está em assets/galeria/pagina.html.
Uso: python galeria.py <pasta_saida> [apartamento.py] [--orcamento lista.json] [--sem-orcamento]
O orçamento vem do banco do projeto (dados.db); --orcamento usa um arquivo avulso. Use --sem-orcamento antes de criar
um link público se os valores não devem aparecer."""
import base64, html, json, os, re, shutil, subprocess, sys, tempfile, zipfile
from pathlib import Path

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


def aba_orcamento(linhas, categorias=None, codigos=()):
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
    for _, nome, ls in grupos:
        total = faixa(*soma(ls))
        falta = sum(l["total_min"] is None for l in ls)
        aviso = f" ({falta} sem preço, fora do total)" if falta else ""
        partes.append(f'<details><summary>{e(nome)} ({len(ls)})<span>{e(total)}</span></summary><table><thead><tr><th>Item</th><th>Qtd.</th>'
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
    pub = Path(destino) if destino else saida / "publicar"
    pub.mkdir(parents=True, exist_ok=True)
    if vazia and not (saida / "projeto.json").is_file():
        nome = banco.localizar(saida)[0].name
    else:
        nome = json.loads((saida / "projeto.json").read_text(encoding="utf-8"))["nome"]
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
        if mapa_svg:
            corpo.append('<h2>Mapa dos itens</h2><p class="nota">Cada móvel e aparelho tem um código, o mesmo que aparece '
                         'no orçamento. Passe o mouse ou toque para ver onde fica.</p>'
                         f'<div id="mapa">{mapa_svg}</div><p class="barra"><button type="button" class="botao" id="mapa-png">'
                         'Baixar esta vista</button></p><ul class="legenda-pecas">'
                         + "".join(f'<li>{chips([p["codigo"]])} {e(pecas.rotulo(p))}</li>' for p in pecas_da_planta) + "</ul>")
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

        anexos = ['<h2>Projeto completo</h2><ul class="anexos">',
                  anexo("Baixar tudo (.zip)", 'href="projeto.zip" download', mb), "</ul>"]
        if plantas or fotos:
            leva = [x for x, tem in (("plantas", plantas), ("fotos", fotos), ("3D", (saida / "projeto.sc").is_file()),
                                     ("preferências", exportado.get("preferencias")), ("orçamento", exportado.get("orcamento"))) if tem]
            anexos.append('<h2>Usar este modelo no seu computador</h2>'
                          f'<p class="nota">O arquivo .zip acima é o modelo: {e(", ".join(leva))}. Baixe, guarde numa pasta '
                          'e envie este pedido à sua IA, trocando o caminho.</p>'
                          f'<pre id="pedido-ia">{e(modelo.PEDIDO)}</pre>'
                          '<button type="button" class="botao" onclick="navigator.clipboard.writeText('
                          "document.getElementById('pedido-ia').textContent).then(()=>this.textContent='Copiado')\">"
                          'Copiar o pedido</button>')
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
        partes = {"__TITULO__": e(nome), "__FOTOS__": "".join(corpo),
                  "__ORCAMENTO__": aba_orcamento(linhas, (lista or {}).get("categorias"), codigos),
                  "__ANEXOS__": "".join(anexos)}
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
