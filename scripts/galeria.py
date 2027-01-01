"""Gera <pasta_saida>/publicar/galeria.html, a página padrão do projeto (abas Fotos, 3D, Orçamento e Anexos,
com as imagens dentro), e projeto.zip. O visual está em assets/galeria/pagina.html.
Uso: python galeria.py <pasta_saida> [apartamento.py] [--orcamento lista.json] [--sem-orcamento]
O orçamento é procurado em orcamento/orcamento.json ao lado da pasta de saída (e, como antes, na própria saída e
na pasta acima). Use --sem-orcamento antes de criar um
link público se os valores não devem aparecer."""
import base64, html, json, os, re, shutil, subprocess, sys, tempfile, zipfile
from pathlib import Path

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


def link(url, texto):
    # só http(s): o endereço vem da lista, que foi preenchida com o que se leu na internet
    if not str(url).startswith(("http://", "https://")):
        return ""
    return f'<a href="{e(url)}" target="_blank" rel="noopener noreferrer">{e(texto)}</a>'


def aba_orcamento(linhas):
    if linhas is None:
        return ('<p class="nota">Ainda não há orçamento para este projeto. Peça à IA: "faça o orçamento deste '
                'imóvel" (etapa 4 da skill).</p>')
    def soma(ls):
        com = [l for l in ls if l["total_min"] is not None]
        return (sum(l["total_min"] for l in com), sum(l["total_max"] for l in com)) if com else (None, None)
    sem = sum(l["total_min"] is None for l in linhas)
    datas = sorted({c["data"] for l in linhas for c in l["cotacoes"]})
    partes = ['<div class="cartoes">',
              f'<div class="cartao total"><small>Total parcial</small><b>{e(faixa(*soma(linhas)))}</b>'
              f'<small>{sem} item(ns) sem preço, fora do total</small></div>']
    grupos = [(k, nome, [l for l in linhas if l["categoria"] == k]) for k, nome in orcamento.CATEGORIAS.items()]
    grupos = [g for g in grupos if g[2]]
    for _, nome, ls in grupos:
        falta = sum(l["total_min"] is None for l in ls)
        partes.append(f'<div class="cartao"><small>{e(nome)}</small><b>{e(faixa(*soma(ls)))}</b>'
                      f'<small>{len(ls)} itens, {falta} sem preço</small></div>')
    quando = ", ".join("/".join(reversed(d.split("-"))) for d in datas) or "sem cotações"
    partes.append(f'</div><p class="nota">Preços consultados em: {e(quando)}. Eles mudam; confira antes de comprar. '
                  'Serviços são estimativas. Frete e montagem só entram se a loja os incluir.</p>')
    for _, nome, ls in grupos:
        total = faixa(*soma(ls))
        falta = sum(l["total_min"] is None for l in ls)
        aviso = f" ({falta} sem preço, fora do total)" if falta else ""
        partes.append(f'<details><summary>{e(nome)} ({len(ls)})<span>{e(total)}</span></summary><table><thead><tr><th>Item</th><th>Qtd.</th>'
                      '<th>Unitário</th><th>Total</th></tr></thead><tbody>')
        for l in ls:
            fontes = [link(c["url"], f'{c["loja"]} {orcamento.reais(c["preco"])}') for c in l["cotacoes"]]
            fontes.append(link(l["fonte"], "referência da estimativa"))
            nota = "; ".join(x for x in (l["confirmar"], l["obs"]) if x)
            detalhe = "".join(f"<small>{x}</small>" for x in (" · ".join(f for f in fontes if f), e(nota)) if x)
            partes.append(f'<tr class="{"sem" if l["total_min"] is None else ""}"><td>{e(l["nome"])}{detalhe}</td>'
                          f'<td class="n" data-r="Qtd.">{e(str(l["quantidade"]))} {e(l["unidade"])}</td>'
                          f'<td class="n" data-r="Unitário">{e(faixa(l["unit_min"], l["unit_max"]) if l["total_min"] is not None else "—")}</td>'
                          f'<td class="n" data-r="Total">{e(faixa(l["total_min"], l["total_max"]))}</td></tr>')
        partes.append(f'</tbody><tfoot><tr><td colspan="3">Total de {e(nome)}{aviso}</td>'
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


def main(saida, descricao=None, arq_orcamento=None, com_orcamento=True, destino=None):
    saida = Path(saida).resolve()
    pub = Path(destino) if destino else saida / "publicar"
    pub.mkdir(parents=True, exist_ok=True)
    nome = json.loads((saida / "projeto.json").read_text(encoding="utf-8"))["nome"]
    plantas = sorted(saida.glob("planta_*.png"))
    fotos = sorted((saida / "fotos").glob("*.png"), key=lambda f: (not f.stem.startswith("geral"), f.stem))
    if not plantas and not fotos:
        raise SystemExit("nada para publicar: rode montar.py antes")
    if not com_orcamento:
        arq_orcamento = None
    elif arq_orcamento:
        arq_orcamento = Path(arq_orcamento).resolve()
        if not arq_orcamento.is_file():
            raise SystemExit(f"não encontrei {arq_orcamento}")
    else:
        arq_orcamento = next((p for p in (saida.parent / "orcamento" / "orcamento.json",
                                           saida / "orcamento.json", saida.parent / "orcamento.json")
                              if p.is_file()), None)
    lista, linhas = ler_orcamento(arq_orcamento) if arq_orcamento else (None, None)

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        planilhas = []
        if linhas is not None:
            orcamento.escrever(lista, linhas, tmp)
            planilhas = [tmp / "orcamento.csv", tmp / "orcamento.md"]
        dxfs = [p.with_suffix(".dxf") for p in plantas if p.with_suffix(".dxf").is_file()]

        # o zip leva só o que o fluxo gerou (e a descrição), nunca a pasta inteira de quem pediu
        itens = plantas + dxfs + fotos + planilhas
        itens += [saida / f for f in ("projeto.json", "projeto.sc", "maquete.sc")]
        if descricao:
            itens.append(Path(descricao).resolve())
        with zipfile.ZipFile(pub / "projeto.zip", "w", zipfile.ZIP_DEFLATED) as z:
            for f in itens:
                if f.is_file():
                    z.write(f, f"{nome}/{f.name}")
        mb = tamanho((pub / "projeto.zip").stat().st_size)

        corpo = []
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
                       arquivo("Relatório completo (Markdown)", planilhas[1]), "</ul>"]

        partes = {"__TITULO__": e(nome), "__FOTOS__": "".join(corpo), "__ORCAMENTO__": aba_orcamento(linhas),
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
