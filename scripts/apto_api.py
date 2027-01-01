"""Interface para extensões: mudar a skill para UM projeto sem editar a skill. Guia: references/extensoes.md

Uma extensão é um arquivo .py em <projeto>/extensoes/ com `API = 1` e classes marcadas com @registrar, herdando de
Movel, Arquitetura, Planta2D ou Orcamento. É código que roda no seu computador: nunca vem de um modelo importado."""
import hashlib, importlib.util, inspect, json, os, sys
from pathlib import Path

import maquete, planta2d
from maquete import box, arred, cil, disco                      # peças básicas, para a extensão usar

API = 1                                  # só muda quando uma mudança na skill quebra extensões existentes
Arquitetura = maquete.Arquitetura
Planta2D = planta2d.Desenho

ITENS, ORCAMENTOS, CLASSES = {}, [], []
PLANTA2D = None
_originais = {}


class Movel:
    """um móvel novo, ou no lugar de um do catálogo (mesmo `funcao`)"""
    funcao = None                        # como se chama no apartamento.py: beliche(x, y, frente="L")
    nome = None                          # como aparece na planta e no orçamento: "Beliche"
    larg, prof = 1.0, 0.6
    rotulo = None

    def desenhar(self, larg, prof, **opcoes):
        """peças em coordenadas locais: (0, 0) é o canto da frente à esquerda; metros"""
        raise NotImplementedError

    def compras(self, maior, menor):
        """lista de compra(...) deste móvel; None = usa o que a skill já faz; [] = não se compra"""
        return None


class Orcamento:
    """muda as compras de móveis que já existem"""
    def regras(self, nome, maior, menor, modulares):
        """lista de compra(...) para o móvel `nome` ("Cama", "Sofa"...); None = não muda"""
        return None


def compra(grupo, nome, busca, qtd=1, aviso="", categoria="moveis"):
    """um item do orçamento. categoria: moveis, eletrodomesticos ou materiais"""
    import levantamento
    return levantamento.M(grupo, nome, busca, qtd, aviso, categoria)


def regras(nome, medidas, modulares):
    """o que as extensões mandam comprar para um móvel da planta; None = a skill decide"""
    maior, menor = max(medidas["w"], medidas["d"]), min(medidas["w"], medidas["d"])
    for o in ORCAMENTOS:
        r = o.regras(nome, maior, menor, modulares)
        if r is not None:
            return r
    return ITENS[nome].compras(maior, menor) if nome in ITENS else None


def registrar(cls):
    global PLANTA2D
    if issubclass(cls, Movel):
        if not (cls.funcao and cls.funcao.isidentifier() and cls.nome):
            raise ValueError(f"{cls.__name__}: um Movel precisa de funcao e nome")
        obj = cls()

        def colocar(x, y, frente="S", larg=None, prof=None, rotulo=None, **opcoes):
            w, d = larg or cls.larg, prof or cls.prof
            with maquete.movel(cls.nome, x, y, w, d, frente, cls.rotulo if rotulo is None else rotulo):
                obj.desenhar(w, d, **opcoes)
        _originais.setdefault(cls.funcao, getattr(maquete, cls.funcao, None))
        setattr(maquete, cls.funcao, colocar)
        ITENS[cls.nome] = obj
    elif issubclass(cls, Arquitetura):
        if maquete.classe_arquitetura is not Arquitetura:
            raise ValueError("só uma classe pode herdar de Arquitetura em um projeto: junte as duas")
        maquete.classe_arquitetura = cls
    elif issubclass(cls, Planta2D):
        if PLANTA2D:
            raise ValueError("só uma classe pode herdar de Planta2D em um projeto: junte as duas")
        PLANTA2D = cls
    elif issubclass(cls, Orcamento):
        ORCAMENTOS.append(cls())
    else:
        raise ValueError(f"{cls.__name__} não herda de Movel, Arquitetura, Planta2D nem Orcamento")
    CLASSES.append(cls)
    return cls


def pasta_de(projeto):
    return Path(os.environ.get("APTO_EXTENSOES") or Path(projeto) / "extensoes")


def limpar():
    """desfaz o que as extensões de outro projeto registraram (o servidor troca de projeto)"""
    global PLANTA2D
    for nome, original in _originais.items():
        if original is None:
            delattr(maquete, nome)
        else:
            setattr(maquete, nome, original)
    _originais.clear()
    ITENS.clear()
    ORCAMENTOS.clear()
    CLASSES.clear()
    PLANTA2D = None
    maquete.classe_arquitetura = Arquitetura


def carregar(projeto):
    """importa <projeto>/extensoes/*.py (os que começam com _ ficam de fora). Devolve os nomes carregados."""
    limpar()
    sys.modules.setdefault("apto_api", sys.modules[__name__])
    carregados = []
    for arq in sorted(pasta_de(projeto).glob("*.py")):
        if arq.name.startswith("_"):
            continue
        try:
            spec = importlib.util.spec_from_file_location(f"extensao_{arq.stem}", arq)
            modulo = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(modulo)
            if getattr(modulo, "API", None) != API:
                raise ValueError(f"foi escrita para a interface {getattr(modulo, 'API', '?')} e a skill usa a {API}: "
                                 "revise com references/extensoes.md")
        except Exception as e:
            limpar()
            raise SystemExit(f"extensão {arq.name}: {type(e).__name__}: {e}")
        carregados.append(arq.name)
    return carregados


# ------------------------------------------------------------------ compatibilidade depois de atualizar a skill
def bases():
    """{o que foi sobrescrito: resumo do código original}. Se o original muda numa atualização, o resumo muda."""
    def resumo(objeto):
        try:
            fonte = inspect.getsource(objeto)
        except (TypeError, OSError):
            fonte = repr(objeto)
        return hashlib.sha256(fonte.replace("\r\n", "\n").encode("utf-8")).hexdigest()[:16]
    saida = {f"maquete.{n}": resumo(o) for n, o in _originais.items() if o is not None}
    for cls in CLASSES:
        for base, nome in ((Arquitetura, "maquete.Arquitetura"), (Planta2D, "planta2d.Desenho")):
            if issubclass(cls, base):
                for metodo in vars(cls):
                    if not metodo.startswith("__") and hasattr(base, metodo):
                        saida[f"{nome}.{metodo}"] = resumo(getattr(base, metodo))
    return saida


def conferir(projeto):
    """(estado, o que mudou): "ok", "nunca" (não foi checada) ou "mudou" (a base mudou desde a checagem)"""
    arq = pasta_de(projeto) / "versoes.json"
    if not arq.is_file():
        return "nunca", []
    antes = json.loads(arq.read_text(encoding="utf-8"))
    agora = bases()
    mudou = sorted(k for k, v in agora.items() if k in antes.get("bases", {}) and antes["bases"][k] != v)
    mudou += sorted(k for k in antes.get("bases", {}) if k not in agora and k.split(".")[0] in ("maquete", "planta2d"))
    return ("mudou", mudou) if mudou else ("ok", [])
