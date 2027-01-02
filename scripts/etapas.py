"""Etapas do trabalho: o que já foi feito no projeto e o que falta, com o pedido pronto para cada uma.

     python etapas.py <projeto>                              lista as etapas e o estado de cada uma
     python etapas.py <projeto> concluir <chave> [--nota "..."]
     python etapas.py <projeto> reabrir <chave>
     python etapas.py <projeto> automatico <chave>           esquece a marcação e volta a detectar

O estado vem do que existe no projeto (plantas, fotos, orçamento...). Uma marcação manual, da IA ou da pessoa,
vale mais que a detecção."""
import json
import sys
from datetime import datetime
from pathlib import Path

import banco
import quiz

FEITA, ANDAMENTO, PENDENTE = "feita", "andamento", "pendente"

# (chave, grupo, título, o que é, pedido para a IA). {projeto} é preenchido com a pasta do projeto
ETAPAS = (
    ("instalacao", "Começo", "Instalar o ambiente", "A skill, os programas e o sistema no ar.", None),
    ("ficha", "Começo", "Contar sobre o imóvel", "Enviar a planta recebida, as medidas e o que já vem entregue.",
     "Vou enviar a planta do meu imóvel. Faça o onboarding: pergunte o que faltar (medidas, o que a construtora entrega, "
     "o que quero manter) e grave a ficha."),
    ("preferencias", "Começo", "Responder às preferências", "Estilo, cores, marcas e o que você prioriza.",
     "Me faça, uma a uma, as perguntas de preferências que ainda estão sem resposta e grave as respostas."),
    ("planta", "Planta", "Planta baixa com os móveis (2D)", "Conferir o layout: onde fica cada móvel.",
     "Gere a planta baixa mobiliada a partir da ficha e me mostre para eu conferir o layout antes de seguir."),
    ("medidas", "Planta", "Medidas dos cômodos e móveis", "Conferir paredes, áreas e tamanho dos móveis.",
     "Gere as plantas com as medidas das paredes e dos móveis e me aponte o que eu preciso conferir no local."),
    ("modelo3d", "3D", "Modelo 3D e visita", "Andar pelo imóvel na aba 3D.",
     "Gere o modelo 3D a partir da planta aprovada e me avise para eu passear na aba 3D."),
    ("fotos", "3D", "Fotos realistas", "Uma foto por cômodo e as vistas gerais.",
     "Renderize as fotos que faltam ou que ficaram antigas e confira cada uma antes de me mostrar."),
    ("orcamento", "Compras", "Orçamento com preços", "Lista tirada da planta, cotada em lojas.",
     "Atualize o orçamento pela planta e cote os itens sem preço, com o link de cada produto, seguindo as regras de cotação."),
    ("iluminacao", "Instalações", "Plano de iluminação", "Onde fica cada luz e o que ela precisa.",
     "Proponha o plano de iluminação, revise comigo cômodo a cômodo e grave os pontos."),
    ("eletrica", "Instalações", "Plano de elétrica", "Tomadas, interruptores, tensão e corrente.",
     "Monte o plano de elétrica: pergunte quais tomadas a construtora já entrega, a tensão do imóvel e o que falta acrescentar."),
    ("climatizacao", "Instalações", "Climatização", "Ventilação, conforto e circulação de ar.",
     "Monte o plano de climatização com o que eu quiser usar, o conforto por cômodo e a circulação de ar com e sem os aparelhos."),
    ("energia", "Instalações", "Custo de energia", "Quanto tempo cada aparelho fica ligado.",
     "Pergunte a minha rotina e preencha o tempo de uso de cada aparelho, na semana e no fim de semana."),
    ("apresentacao", "Entrega", "Tela de projeto", "Os textos e detalhes cômodo a cômodo.",
     "Escreva os textos da aba Projeto, por partes, e me peça para revisar."),
    ("publicar", "Entrega", "Publicar (opcional)", "Gerar o site para compartilhar, sem dados sensíveis.",
     "Gere o build do projeto, me diga o que vai ficar público e espere eu confirmar antes de publicar qualquer coisa."),
)
CHAVES = [x[0] for x in ETAPAS]


def pasta_de_saida(projeto):
    alvo = Path(projeto).resolve()
    if (alvo / "projeto.json").is_file() or (alvo / "fotos").is_dir():
        return alvo
    pasta, versao = banco.localizar(alvo)
    return pasta / versao / "saida"


def detectar(con, versao, saida):
    """chave -> (estado, detalhe) pelo que existe no projeto"""
    def um(sql, *a):
        return con.execute(sql, a).fetchone()[0]

    saida = Path(saida)
    json_ = saida / "projeto.json"
    mudou = json_.stat().st_mtime - 60 if json_.is_file() else 0
    tem = lambda n: (saida / n).is_file()
    r = {"instalacao": (FEITA, "o sistema está no ar")}

    # um projeto recém-criado já tem a ficha em branco: só conta o que foi preenchido
    campos = {x["chave"]: json.loads(x["valor"]) for x in con.execute("SELECT chave, valor FROM ficha")}
    planta, imovel = campos.get("planta") or {}, campos.get("imovel") or {}
    ficha = (planta.get("arquivo") or planta.get("origem") or any(imovel.get(k) for k in ("tipo", "cidade", "pe_direito"))
             or um("SELECT count(*) FROM comodo"))
    r["ficha"] = (FEITA, "dados gravados") if ficha else (FEITA, "a planta já saiu dos seus dados") if mudou else (PENDENTE, "")

    perguntas = quiz.perguntas(con)
    feitas = sum(1 for p in perguntas if quiz.respondida(p))
    r["preferencias"] = (FEITA if perguntas and feitas == len(perguntas) else ANDAMENTO if feitas else PENDENTE,
                         f"{feitas} de {len(perguntas)} respondidas")

    r["planta"] = (FEITA, "") if tem("planta_mobiliada.png") else (PENDENTE, "")
    medidas = sum(tem(f"planta_medidas_{x}.png") for x in ("paredes", "moveis"))
    r["medidas"] = (FEITA if medidas == 2 else ANDAMENTO if medidas else PENDENTE, "")

    modelo = next((saida / n for n in ("projeto.sc", "maquete.sc") if tem(n)), None)
    r["modelo3d"] = ((PENDENTE, "") if not modelo else (ANDAMENTO, "a planta mudou depois do 3D")
                     if modelo.stat().st_mtime < mudou else (FEITA, ""))
    fotos = list((saida / "fotos").glob("*.png"))
    antigas = sum(f.stat().st_mtime < mudou for f in fotos)
    r["fotos"] = ((PENDENTE, "") if not fotos else (ANDAMENTO, f"{antigas} de {len(fotos)} são de uma planta anterior")
                  if antigas else (FEITA, f"{len(fotos)} fotos"))

    import orcamento
    lista = banco.lista(con, versao) if banco.carregada(con, versao) else None
    linhas = orcamento.montar(lista) if lista else []
    sem = sum(l["total_min"] is None for l in linhas)
    r["orcamento"] = ((PENDENTE, "") if not linhas else (ANDAMENTO, f"{sem} de {len(linhas)} itens sem preço") if sem
                      else (FEITA, f"{len(linhas)} itens com preço"))

    for plano in ("iluminacao", "eletrica", "climatizacao"):
        n = um("SELECT count(*) FROM ponto_instalacao WHERE versao = ? AND plano = ? AND removido = 0", versao, plano)
        r[plano] = (FEITA, f"{n} pontos") if n else (PENDENTE, "")
    if r["eletrica"][0] == FEITA:
        falta = um("SELECT count(*) FROM ponto_instalacao WHERE versao = ? AND tipo = 'tomada' AND removido = 0 AND tensao_v IS NULL", versao)
        if falta:
            r["eletrica"] = (ANDAMENTO, f"{falta} tomadas sem tensão")

    usos = um("SELECT count(*) FROM consumo WHERE versao = ? AND horas_util IS NOT NULL", versao)
    r["energia"] = ((FEITA, f"{usos} aparelhos com o seu tempo de uso") if usos
                    else (ANDAMENTO, "ainda com os tempos médios") if r["eletrica"][0] != PENDENTE else (PENDENTE, ""))
    textos = um("SELECT count(*) FROM texto WHERE versao = ?", versao)
    r["apresentacao"] = (FEITA, "") if textos else (PENDENTE, "")

    build = saida / "build" / "index.html"
    velho = build.is_file() and build.stat().st_mtime < max([mudou] + [f.stat().st_mtime for f in fotos])
    r["publicar"] = (PENDENTE, "") if not build.is_file() else (ANDAMENTO, "o site gerado está desatualizado") if velho else (FEITA, "site gerado")
    return r


def listar(con, versao, saida):
    import modelo
    achado = detectar(con, versao, saida)
    marcas = {r["chave"]: r for r in con.execute("SELECT * FROM etapa WHERE versao = ?", (versao,))}
    projeto = banco.localizar(saida)[0]
    saidas = []
    for chave, grupo, titulo, oque, pedido in ETAPAS:
        estado, detalhe = achado[chave]
        marca = marcas.get(chave)
        if marca:
            estado = marca["estado"]
            detalhe = marca["nota"] or f"marcada pela {'IA' if marca['autor'] == 'ia' else 'pessoa'}"
        if pedido is None:
            texto = modelo.PEDIDO
        else:
            texto = (f'Use a skill Apto 3D no projeto em "{projeto}".\n{pedido}\n'
                     f'Quando eu aprovar, registre com: python scripts/etapas.py "{projeto}" concluir {chave}')
        saidas.append({"chave": chave, "grupo": grupo, "titulo": titulo, "oque": oque, "estado": estado,
                       "detalhe": detalhe, "manual": bool(marca), "pedido": texto})
    return saidas


def marcar(con, versao, chave, estado, autor, nota=""):
    """estado: 'feita', 'pendente' ou None (volta a detectar)"""
    if chave not in CHAVES:
        raise ValueError(f"etapa desconhecida: {chave}. Use uma de: {', '.join(CHAVES)}")
    if estado is None:
        con.execute("DELETE FROM etapa WHERE versao = ? AND chave = ?", (versao, chave))
        return
    if estado not in (FEITA, PENDENTE):
        raise ValueError("estado deve ser feita ou pendente")
    con.execute("INSERT OR REPLACE INTO etapa VALUES (?,?,?,?,?,?)",
                (versao, chave, estado, str(nota)[:200], autor, datetime.now().isoformat(timespec="seconds")))


def main(args):
    nota = ""
    if "--nota" in args:
        i = args.index("--nota")
        nota = args[i + 1]
        del args[i:i + 2]
    if not args:
        raise SystemExit(__doc__)
    saida = pasta_de_saida(args[0])
    pasta, versao = banco.localizar(args[0])
    if not (pasta / banco.NOME).is_file():
        raise SystemExit(f"não há projeto em {pasta}")
    banco.atualizar(pasta)
    with quiz.abrir(pasta) as con:
        if len(args) == 3 and args[1] in ("concluir", "reabrir", "automatico"):
            marcar(con, versao, args[2], {"concluir": FEITA, "reabrir": PENDENTE, "automatico": None}[args[1]], "ia", nota)
        elif len(args) > 1 and args[1] != "listar":
            raise SystemExit(__doc__)
        for e in listar(con, versao, saida):
            sinal = {FEITA: "[x]", ANDAMENTO: "[~]", PENDENTE: "[ ]"}[e["estado"]]
            print(f"{sinal} {e['chave']:13} {e['titulo']}" + (f"  ({e['detalhe']})" if e["detalhe"] else ""))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        main(sys.argv[1:])
    except ValueError as erro:
        raise SystemExit(str(erro))
