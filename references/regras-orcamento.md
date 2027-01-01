# Regras de cotação

Leia antes de gravar qualquer preço. Quem usa o orçamento vai abrir o link para comprar: um preço sem a página do
produto não serve.

## Produtos (móveis, eletrodomésticos, materiais)

1. **Todo preço tem o link da página do produto**, aquela com o botão de comprar ou adicionar ao carrinho. Não vale
   a raiz da loja, o resultado de uma busca, a página de categoria nem link de anúncio ou encurtado.
2. **Abra o link antes de gravar** e confira na própria página: a URL existe e é do produto certo (tipo, medida,
   cor, voltagem), o preço à vista é o que está escrito ali e há ou não estoque. Não copie preço de resultado de
   busca nem de memória. O coletor só sugere candidatos.
3. **Sem estoque pode ser gravado**, com `"sem_estoque": true`: o produto pode voltar. Procure também uma opção
   disponível. Se a pessoa já tinha o produto e ele acabou, atualize a oferta com a marca.
4. **Não conseguiu abrir e conferir** (bloqueio, captcha, site que a ferramenta não acessa): não grave o preço.
   Deixe o item sem preço e diga o motivo. Nunca contorne o bloqueio.
5. Só leia as páginas: sem login, carrinho ou compra.

## Onde procurar

Prefira empresas grandes e conhecidas, por segurança:

- marketplaces e varejo: Mercado Livre, Magazine Luiza, Americanas, Amazon, Casas Bahia, Leroy Merlin;
- móveis modulados e sob medida: Madesa, Corte Cloud.

Outras lojas valem quando o item não está nessas ou quando o preço é muito melhor. Nesse caso confira que a loja é
de verdade (CNPJ no rodapé, reputação pública, pagamento protegido) e escreva na observação do item por que a
escolheu. Em marketplace, prefira o vendido pela própria plataforma, loja oficial ou vendedor bem avaliado.
Preço muito abaixo dos demais é sinal de golpe: não grave sem conferir.

## Serviços

Serviço não tem preço de prateleira: vale a média de uma pesquisa de mercado, como estimativa (mínimo e máximo),
com o link da referência (`banco.py estimar`). A pessoa ainda precisa pedir as cotações.

## Gravar e revisar

`banco.py preco <versao> precos.json` exige `url` de página de produto e `"conferido": true`, que você só escreve
depois de ter aberto a página:

```
[{"item": 3, "loja": "...", "produto": "nome exato", "preco": 99.9, "url": "https://...", "conferido": true,
  "sem_estoque": false, "data": "AAAA-MM-DD"}]
```

`banco.py conferir-links <versao>` lista as ofertas sem link, com link que não é de produto, nunca conferidas ou
sem estoque. Rode antes de entregar o orçamento e corrija ou diga o que ficou pendente.
