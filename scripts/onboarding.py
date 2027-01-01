"""Onboarding do imóvel: cria a ficha em branco e confere o que falta antes de desenhar (só Python).
  python onboarding.py --novo <pasta_do_imovel>         cria a pasta do imóvel com entrada/ficha.json, saida/ e
                                                        orcamento/ (não sobrescreve uma ficha existente)
  python onboarding.py --checar <ficha.json>            mostra o que falta; sai com 0 se a ficha pode ir ao desenho
O roteiro de conversa com a pessoa está em references/onboarding.md."""
import json, sys
from pathlib import Path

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


def novo(pasta):
    pasta = Path(pasta)
    arq = pasta / "entrada" / "ficha.json"
    for existente in (arq, pasta / "ficha.json"):          # a segunda é o lugar usado pelas versões anteriores
        if existente.exists():
            raise SystemExit(f"já existe {existente}: confira ou apague antes de criar outra ficha")
    for nome in ("entrada", "saida", "orcamento"):
        (pasta / nome).mkdir(parents=True, exist_ok=True)
    arq.write_text(json.dumps(FICHA, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Ficha criada:", arq)
    print("Preencha conversando com a pessoa (references/onboarding.md) e rode --checar.")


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


def checar(arq):
    arq = Path(arq)
    try:
        ficha = json.loads(arq.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as e:
        raise SystemExit(f"não consegui ler {arq}: {e}")
    obrig, avisos = faltas(ficha)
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
    if len(args) == 2 and args[0] == "--novo":
        return novo(args[1]) or 0
    if len(args) == 2 and args[0] == "--checar":
        return checar(args[1])
    raise SystemExit(__doc__)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
