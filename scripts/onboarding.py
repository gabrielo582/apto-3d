"""Onboarding do imóvel: cria a ficha em branco e confere o que falta antes de desenhar (só Python).
  python onboarding.py --novo <nome> [--em <pasta>]    cria apto-3d-projetos/<nome>/ com entrada/ficha.json e v1/
  python onboarding.py --versao <nome> [--em <pasta>]  abre a próxima versão, copiando a descrição e o orçamento
  python onboarding.py --gravar <projeto> <arq.json | ->  grava na ficha só os campos enviados
  python onboarding.py --mostrar <projeto>              imprime a ficha
  python onboarding.py --checar <projeto>               mostra o que falta; sai com 0 se a ficha pode ir ao desenho
O roteiro de conversa com a pessoa está em references/onboarding.md."""
import json, shutil, sys
from pathlib import Path

import historico
import banco
import quiz

FICHA = {
    "planta": {"arquivo": None, "origem": None, "observacao": ""},
    "imovel": {"nome": "", "tipo": None, "cidade": "", "estado": "", "pe_direito": None,
               "altura_porta": 2.10, "pavimentos": 1},
    "comodos": [],
    "o_que_construtora_entrega": [],
    "moveis_que_ja_tem": [],
    "moveis_desejados": [],
    "eletrodomesticos_desejados": [],
    "preferencias": {"estilo": "", "orcamento_maximo": None, "prazo": "", "link_publico": None},
    "obs": "",
}
ORIGENS = ("cotas", "proporcao", "trena")
TIPOS = ("apartamento", "casa", "sobrado")
MEDIDAS = ("largura", "comprimento")


RAIZ = "apto-3d-projetos"           # nome fixo: tudo o que a skill gera para a pessoa fica aqui dentro
SKILL = Path(__file__).resolve().parents[1]


def projeto(nome, em=None):
    """<em ou pasta atual>/apto-3d-projetos/<nome>, sem repetir a raiz se já estivermos nela ou abaixo"""
    if not nome or nome in (".", "..") or "/" in nome or "\\" in nome:
        raise SystemExit("dê só o nome do imóvel (ex.: meu-apto); para escolher o lugar, use --em <pasta>")
    base = Path(em or Path.cwd()).expanduser().resolve()
    raiz = next((p for p in (base, *base.parents) if p.name == RAIZ), base / RAIZ)
    if raiz.is_relative_to(SKILL):
        raise SystemExit("os projetos não ficam dentro da skill: rode na pasta de trabalho da pessoa ou use --em <pasta>")
    return raiz / nome


def versoes(pasta):
    achadas = [p for p in Path(pasta).glob("v*") if p.is_dir() and p.name[1:].isdigit()]
    return sorted(achadas, key=lambda p: int(p.name[1:]))


def novo(nome, em=None):
    pasta = projeto(nome, em)
    if (pasta / banco.NOME).exists() or (pasta / "entrada" / "ficha.json").exists():
        raise SystemExit(f"já existe um projeto em {pasta}: confira, ou use --versao para uma nova versão")
    for sub in (pasta / "entrada", pasta / "v1" / "saida"):
        sub.mkdir(parents=True, exist_ok=True)
    ignorar = pasta.parent / ".gitignore"
    if not ignorar.exists():
        ignorar.write_text("# dados pessoais e arquivos gerados; apague o * abaixo para versionar o projeto\n*\n",
                           encoding="utf-8")
    with banco.abrir(pasta) as con:
        banco.gravar_ficha(con, FICHA, FICHA)
    print("Projeto criado:", pasta)
    print("Primeira versão:", pasta / "v1")
    print("Preencha conversando com a pessoa (references/onboarding.md) com --gravar e rode --checar.")


def versao(nome, em=None):
    pasta = projeto(nome, em)
    antigas = versoes(pasta)
    if not antigas:
        raise SystemExit(f"não há projeto em {pasta}: comece com --novo")
    anterior, nova = antigas[-1], pasta / f"v{int(antigas[-1].name[1:]) + 1}"
    banco.importar_antigo(pasta, anterior.name)
    (nova / "saida").mkdir(parents=True)
    if (anterior / "apartamento.py").is_file():
        shutil.copy2(anterior / "apartamento.py", nova / "apartamento.py")
    with banco.abrir(pasta) as con:
        banco.copiar_versao(con, anterior.name, nova.name)
    print("Nova versão:", nova)


def abrir_ficha(alvo):
    """pasta do projeto, com a ficha.json antiga já importada se o banco ainda não tem ficha"""
    pasta = banco.localizar(alvo)[0]
    if not pasta.is_dir():
        raise SystemExit(f"não há projeto em {pasta}")
    antiga = next((p for p in (pasta / "entrada" / "ficha.json", pasta / "ficha.json") if p.is_file()), None)
    if not (pasta / banco.NOME).is_file() and not antiga:
        raise SystemExit(f"não há projeto em {pasta}: comece com --novo")
    with banco.abrir(pasta) as con:
        if antiga and not con.execute("SELECT 1 FROM ficha").fetchone():
            dados = json.loads(antiga.read_text(encoding="utf-8-sig"))
            banco.gravar_ficha(con, {k: v for k, v in dados.items() if k in FICHA}, FICHA)
            print(f"importado para o banco: {antiga}", file=sys.stderr)
    return pasta


def gravar(alvo, origem):
    pasta = abrir_ficha(alvo)
    try:
        texto = sys.stdin.buffer.read().decode("utf-8-sig") if origem == "-" else Path(origem).read_text(encoding="utf-8-sig")
        with banco.abrir(pasta) as con:
            banco.gravar_ficha(con, json.loads(texto), FICHA)
    except (OSError, ValueError, TypeError, AttributeError) as e:
        raise SystemExit(f"nada foi gravado: {e}")
    print("Ficha gravada.")


def mostrar(alvo):
    with quiz.abrir(abrir_ficha(alvo)) as con:
        ficha = banco.ler_ficha(con, FICHA)
        ficha["preferencias_do_quiz"] = quiz.resumo(con)
    print(json.dumps(ficha, ensure_ascii=False, indent=2))


def faltas(ficha):
    """(obrigatórios que faltam, avisos)"""
    obrig, avisos = [], []
    if ficha["planta"].get("origem") not in ORIGENS:
        obrig.append(f"planta.origem deve ser {' ou '.join(ORIGENS)}")
    if ficha["imovel"].get("tipo") not in TIPOS:
        obrig.append(f"imovel.tipo deve ser {' ou '.join(TIPOS)}")
    if not isinstance(ficha["imovel"].get("pe_direito"), (int, float)):
        obrig.append("imovel.pe_direito (em metros, ex.: 2.40)")
    if not ficha["comodos"]:
        obrig.append("comodos: pelo menos um cômodo")
    for n, c in enumerate(ficha["comodos"], 1):
        rot = f"comodo {n} ({c.get('nome') or 'sem nome'})"
        if not c.get("nome"):
            obrig.append(f"comodo {n}: falta o nome")
        for m in MEDIDAS:
            v = c.get(m)
            if not isinstance(v, (int, float)) or v <= 0:
                obrig.append(f"{rot}: falta {m} em metros (use null só se não souber, e depois meça)")
    if ficha["planta"].get("origem") == "proporcao" and not ficha["planta"].get("observacao"):
        obrig.append("planta por proporção: escreva em planta.observacao a medida de referência usada")
    if not ficha["o_que_construtora_entrega"]:
        avisos.append("o_que_construtora_entrega está vazio: o orçamento vai incluir tudo, inclusive o que já vem pronto")
    if not ficha["moveis_que_ja_tem"]:
        avisos.append("moveis_que_ja_tem está vazio: confirme que não tem nenhum móvel reaproveitável")
    if not ficha["preferencias"].get("orcamento_maximo"):
        avisos.append("sem orcamento_maximo: a faixa do orçamento não será comparada com um limite")
    return obrig, avisos


def checar(alvo):
    with quiz.abrir(abrir_ficha(alvo)) as con:
        ficha = banco.ler_ficha(con, FICHA)
        respostas, total = quiz.respostas(con), len(quiz.perguntas(con))
    ficha["o_que_construtora_entrega"] = ficha["o_que_construtora_entrega"] or respostas.get("construtora_entrega", [])
    ficha["moveis_que_ja_tem"] = ficha["moveis_que_ja_tem"] or respostas.get("moveis_tem", "")
    ficha["preferencias"]["orcamento_maximo"] = ficha["preferencias"].get("orcamento_maximo") or respostas.get("teto")
    obrig, avisos = faltas(ficha)
    if len(respostas) < total:
        avisos.append(f"quiz de preferências: {len(respostas)} de {total} respondidas (quiz.py)")
    area = sum((c.get("largura") or 0) * (c.get("comprimento") or 0) for c in ficha.get("comodos", []))
    print(f"Imóvel: {ficha['imovel'].get('nome') or '(sem nome)'}, {len(ficha.get('comodos', []))} cômodos, "
          f"{area:.1f} m² somados (sem paredes)")
    for o in obrig:
        print("FALTA    ", o)
    for a in avisos:
        print("AVISO    ", a)
    if obrig:
        print("Ficha incompleta: complete os campos acima antes de desenhar.")
        return 1
    print("Ficha pronta para o desenho. Mostre o resumo à pessoa e peça o sim.")
    return 0


def main(args):
    em = None
    if "--em" in args:
        i = args.index("--em")
        if i + 1 >= len(args):
            raise SystemExit(__doc__)
        em, args = args[i + 1], args[:i] + args[i + 2:]
    if len(args) == 2 and args[0] == "--novo":
        return novo(args[1], em) or 0
    if len(args) == 2 and args[0] == "--versao":
        pasta = projeto(args[1], em)
        historico.tentar(pasta, "antes de criar uma versão nova")
        versao(args[1], em)
        historico.tentar(pasta, "versão nova criada")
        return 0
    if len(args) == 3 and args[0] == "--gravar":
        pasta = banco.localizar(args[1])[0]
        historico.tentar(pasta, "antes de gravar a ficha")
        codigo = gravar(args[1], args[2]) or 0
        historico.tentar(pasta, "ficha gravada")
        return codigo
    if len(args) == 2 and args[0] == "--mostrar":
        return mostrar(args[1]) or 0
    if len(args) == 2 and args[0] == "--checar":
        return checar(args[1])
    raise SystemExit(__doc__)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
