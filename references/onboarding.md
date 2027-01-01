# Onboarding: conhecer o imóvel antes de desenhar

Esta é a primeira etapa de qualquer projeto novo. Ela junta a planta e os detalhes da pessoa numa ficha
(`ficha.json`). Sem ficha completa, não se desenha nem se orça.

## 1. Criar a pasta e a ficha

Rode na pasta de trabalho da pessoa (ou aponte com `--em <pasta>`):

```
python <skill>/scripts/onboarding.py --novo <nome_do_imovel>
```

Cria `apto-3d-projetos/<nome>/dados.db` com a ficha em branco (campos explicados abaixo) e a pasta `v1/`.
Guarde em `entrada/` a planta recebida; o `apartamento.py` vai em `v1/`. Não sobrescreve uma ficha que já existe. Grave as respostas conforme a pessoa for dando, só com os campos que mudaram (listas são
substituídas inteiras):

```
echo '{"imovel": {"tipo": "apartamento", "pe_direito": 2.4}}' | python <skill>/scripts/onboarding.py --gravar <projeto> -
```

No PowerShell, prefira gravar o JSON num arquivo temporário (UTF-8) e passar o caminho no lugar do `-`.
`--mostrar <projeto>` imprime a ficha inteira.

## Preferências: o quiz

Logo depois do `--novo`, use o quiz. Ele substitui as perguntas soltas sobre o que a construtora entrega, móveis,
eletrodomésticos, estilo e orçamento. A pessoa escolhe como responder:

- **Na tela:** rode `python <skill>/iniciar.py <projeto> --fundo` e mande abrir o endereço com `#preferencias`.
- **Conversando:** você pergunta, em blocos curtos (uma seção por vez), e grava.

```
python <skill>/scripts/quiz.py <projeto>                    o que ainda falta, com as opções
python <skill>/scripts/quiz.py <projeto> --respostas        o que já foi respondido
python <skill>/scripts/quiz.py <projeto> --responder r.json {"sofa": "Sofá-cama", "cores": ["Branco", "Verde"]}
python <skill>/scripts/quiz.py <projeto> --nova "pergunta" "resposta"
```

**Leia `--respostas` antes de perguntar qualquer coisa**, inclusive ao retomar um projeto, e não repita o que já
está lá. A pessoa pode pular perguntas: pergunte só o que mudar o desenho ou o orçamento. Quando ela disser algo
que vale para o projeto e não há pergunta para isso, guarde com `--nova`. Grave só o que ela disse.

Use as respostas no trabalho: o que a construtora entrega sai do orçamento (`banco.py remover <projeto> <item>`,
depois de confirmar com ela); cores, estilo e o que evitar valem na maquete; tecido, sofá, cama, pias, bancada,
eletrodomésticos, marcas e voltagem guiam a busca de produtos; o teto de gasto é comparado com o total.

## 2. Conversar com a pessoa, nesta ordem

Pergunte em blocos curtos, não tudo de uma vez. Anote o que ela responder direto na ficha.

**a) A planta.** Peça a foto, o PDF ou o croqui. Diga o que ela aceita:
- planta com cotas (metragens escritas): serve para medir;
- planta sem cotas: só dá proporção. Peça **uma medida conhecida** (a porta de entrada, a largura de um cômodo)
  para usar como escala, e diga que o restante é estimado até medirem;
- só medidas à mão (trena): o melhor caso. Peça cômodo a cômodo, de parede a parede por dentro.

Grave em `planta.arquivo` o nome do arquivo que ela enviou e em `planta.origem` o tipo (`cotas`, `proporcao`,
`trena`). Se for uma planta que você só viu na conversa, grave o que ela disse, sem completar.

**b) O imóvel.** Tipo (apartamento, casa, sobrado), cidade e estado (para preço e clima), pé-direito, altura
da porta, número de pavimentos. Se tiver mais de um pavimento, avise que a skill ainda desenha um pavimento só:
combine se ela quer só o térreo ou se prefere esperar.

**c) Os cômodos.** Para cada um: nome, largura e comprimento por dentro, tipo de piso, portas e janelas (medida
e lado). Cômodo em L vira dois registros. Se ela não souber, registre `null` e não invente.

**d) O que já existe e o que vai entrar.**
- `o_que_construtora_entrega`: piso, revestimento, louças, metais, pontos elétricos, box. Isso tira itens do
  orçamento.
- `moveis_que_ja_tem`: com medidas quando souber. Estes não entram na compra.
- `moveis_desejados` e `eletrodomesticos_desejados`: o que ela quer comprar. Lembre que o orçamento sai da
  planta: um item que não está na planta só entra se ela pedir.

**e) Preferências.** Estilo (cores, madeira, industrial, claro ou escuro), orçamento máximo se ela tiver um,
se prefere móveis prontos (modulares) ou planejados, prazo, e se quer o link público para ver de fora de casa (com o orçamento visível ou não).

## 3. Conferir a ficha

```
python scripts/onboarding.py --checar apto-3d-projetos/<nome>
```

Mostra o que falta. Pelo menos estes campos são obrigatórios para desenhar: `planta.origem`, `imovel.tipo`,
`imovel.pe_direito`, `comodos` (com nome e medidas de cada um). O resto é opcional, mas sem
`o_que_construtora_entrega` o orçamento vai superestimar.

Mostre à pessoa o resumo que a ficha gerou (cômodos, área somada, o que a construtora entrega, o que ela já
tem) e peça o sim antes de desenhar. Essa é a única confirmação obrigatória da etapa.

## 4. Passar para o desenho

Com a ficha aprovada, escreva o `apartamento.py` a partir dela (ver `references/descricao.md`), com os
cômodos e as medidas da ficha. Só depois siga para as etapas 1 a 4 da skill.
