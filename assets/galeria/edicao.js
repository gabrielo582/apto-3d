// Edição do orçamento, só no servidor local. Troca o conteúdo da aba Orçamento pela versão editável do banco.
// Todo texto vai por textContent: nomes e links vêm de páginas da internet.
(() => {
  const token = document.querySelector('meta[name=token]').content;
  const aba = document.getElementById('orcamento');
  const abertos = new Set();
  let dados = null;

  const estilo = document.createElement('style');
  estilo.textContent = `
    .ed input, .ed select { font:inherit; color:inherit; background:transparent; border:1px solid var(--borda); border-radius:6px; padding:4px 8px; max-width:100%; }
    .ed select option { color:#000; }
    .ed .linha { display:flex; flex-wrap:wrap; gap:8px; align-items:center; padding:6px 12px; }
    .ed .item { border-top:1px solid var(--borda); }
    .ed .item > summary { font-weight:500; }
    .ed .opcao { margin:6px 12px; padding:6px 0; border:1px solid var(--borda); border-radius:8px; }
    .ed .fraco { color:var(--fraco); font-size:.9em; }
    .ed .fora { opacity:.55; }
    .ed .erro { position:sticky; bottom:8px; background:#a33; color:#fff; border-radius:8px; padding:8px 12px; }`;
  document.head.append(estilo);

  const reais = v => v.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
  const faixa = (a, b) => a == null ? 'sem preço' : a === b ? reais(a) : reais(a) + ' a ' + reais(b);
  const dia = d => d.split('-').reverse().join('/');

  function el(marca, atributos = {}, ...filhos) {
    const n = document.createElement(marca);
    for (const [k, v] of Object.entries(atributos))
      if (k.startsWith('on')) n[k] = v; else if (v !== false && v != null) n.setAttribute(k, v === true ? '' : v);
    n.append(...filhos.filter(f => f !== null && f !== false));
    return n;
  }
  const botao = (texto, acao) => el('button', { class: 'botao', type: 'button', onclick: acao }, texto);
  const numero = campo => Number(campo.value.trim().replace(/\./g, '').replace(',', '.'));
  const campo = (rotulo, extra = {}) => el('input', { placeholder: rotulo, 'aria-label': rotulo, ...extra });

  function dobra(chave, classe, resumo, ...filhos) {
    const d = el('details', { class: classe, open: abertos.has(chave) }, el('summary', {}, ...resumo), ...filhos);
    d.ontoggle = () => d.open ? abertos.add(chave) : abertos.delete(chave);
    return d;
  }

  function erro(texto) {
    const n = el('p', { class: 'erro', role: 'alert' }, texto);
    aba.firstElementChild.append(n);
    setTimeout(() => n.remove(), 6000);
  }

  async function chamar(caminho, corpo) {
    const r = await fetch(caminho, { method: corpo ? 'POST' : 'GET', body: corpo && JSON.stringify(corpo),
                                     headers: { 'X-Token': token, 'Content-Type': 'application/json' } });
    const j = await r.json().catch(() => ({ erro: 'resposta ' + r.status }));
    if (!r.ok) throw new Error(j.erro || 'resposta ' + r.status);
    return j;
  }
  async function fazer(corpo) {
    try { dados = await chamar('/api/acao', corpo); desenhar(); }
    catch (e) { erro('Não gravou: ' + e.message); }
  }

  function opcao(item, p) {
    const usar = el('input', { type: 'radio', name: 'item' + item.id, checked: !!p.escolhido,
                               onchange: () => fazer({ acao: 'escolher', item: item.id, produto: p.id }) });
    const ofertas = p.ofertas.map(o => {
      const preco = campo('novo preço', { inputmode: 'decimal', size: 9 });
      const antes = o.historico.slice(1).map(h => `${reais(h.valor)} em ${dia(h.data)}`).join('; ');
      return el('div', { class: 'linha' },
        el('b', {}, reais(o.preco)),
        /^https?:\/\//.test(o.url) ? el('a', { href: o.url, target: '_blank', rel: 'noopener noreferrer' }, o.loja) : el('span', {}, o.loja),
        el('span', { class: 'fraco' }, `${dia(o.data)}${antes ? ' · antes: ' + antes : ''}`),
        preco, botao('Atualizar preço', () => fazer({ acao: 'preco', item: item.id, produto: p.nome, loja: o.loja, url: o.url, preco: numero(preco) })));
    });
    return el('div', { class: 'opcao' },
      el('div', { class: 'linha' }, el('label', {}, usar, ' ', el('b', {}, p.nome)),
        botao('Tirar deste item', () => fazer({ acao: 'desligar', item: item.id, produto: p.id }))),
      ...ofertas);
  }

  function novaOpcao(item) {
    const usados = new Set(item.produtos.map(p => p.id));
    const livres = dados.produtos.filter(p => p.categoria === item.categoria && !usados.has(p.id));
    const existente = livres.length ? el('select', { 'aria-label': 'Produto já salvo' }, el('option', { value: '' }, 'ou um produto já salvo...'),
      ...livres.map(p => el('option', { value: p.id }, p.nome))) : null;
    const nome = campo('produto'), loja = campo('loja', { size: 14 }), preco = campo('preço', { inputmode: 'decimal', size: 9 }), url = campo('link', { type: 'url' });
    return el('div', { class: 'linha' }, el('span', {}, 'Outra opção:'), nome, loja, preco, url,
      botao('Salvar opção', () => {
        if (!nome.value.trim()) return erro('Dê o nome do produto.');
        fazer({ acao: 'preco', item: item.id, produto: nome.value, loja: loja.value, url: url.value, preco: numero(preco) });
      }),
      existente, existente && botao('Ligar', () => existente.value && fazer({ acao: 'ligar', item: item.id, produto: Number(existente.value) })));
  }

  function linhaItem(item) {
    const fora = item.removido || item.fora_da_planta;
    const qtd = campo('quantidade', { inputmode: 'decimal', size: 6, value: String(item.quantidade).replace('.', ',') });
    const marca = item.removido ? ' (removido)' : item.fora_da_planta ? ' (saiu da planta)' : '';
    const opcoes = item.produtos.length > 1 && !item.produtos.some(p => p.escolhido) ? ` · ${item.produtos.length} opções em comparação` : '';
    const lo = campo('mínimo', { inputmode: 'decimal', size: 8, value: item.estimativa_min ?? '' });
    const hi = campo('máximo', { inputmode: 'decimal', size: 8, value: item.estimativa_max ?? '' });
    return dobra('i' + item.id, 'item' + (fora ? ' fora' : ''),
      [`${item.nome}${marca}`, el('span', {}, fora ? 'fora do total' : faixa(item.total_min, item.total_max) + opcoes)],
      el('div', { class: 'linha' }, el('span', {}, 'Quantidade:'), qtd, el('span', {}, item.unidade),
        botao('Salvar', () => fazer({ acao: 'quantidade', item: item.id, quantidade: numero(qtd) })),
        botao(fora ? 'Voltar para a lista' : 'Remover', () => fazer({ acao: fora ? 'restaurar' : 'remover', item: item.id }))),
      item.confirmar && el('div', { class: 'linha fraco' }, item.confirmar),
      item.produtos.some(p => p.escolhido) && el('div', { class: 'linha' },
        botao('Voltar a comparar todas', () => fazer({ acao: 'escolher', item: item.id, produto: null }))),
      ...item.produtos.map(p => opcao(item, p)),
      novaOpcao(item),
      item.categoria === 'servicos' && el('div', { class: 'linha' }, el('span', {}, 'Estimativa por unidade:'), lo, hi,
        botao('Salvar', () => fazer({ acao: 'estimar', item: item.id, minimo: numero(lo), maximo: numero(hi) }))));
  }

  function desenhar() {
    const caixa = el('div', { class: 'ed' });
    caixa.append(el('div', { class: 'cartoes' }, el('div', { class: 'cartao total' },
      el('small', {}, `Total parcial, versão ${dados.versao}`), el('b', {}, faixa(dados.total_min, dados.total_max)),
      el('small', {}, `${dados.sem_preco} item(ns) sem preço, fora do total`))));
    caixa.append(el('p', { class: 'nota' }, 'Suas mudanças são gravadas na hora. Os anexos e o site publicado só mudam quando gerados de novo. '),
      el('p', { class: 'linha' }, botao('Atualizar anexos', async () => {
        try { await chamar('/api/acao', { acao: 'regerar' }); location.reload(); } catch (e) { erro(e.message); }
      })));
    for (const [chave, titulo] of Object.entries(dados.categorias)) {
      const nome = campo('nome do item'), q = campo('quantidade', { inputmode: 'decimal', size: 6, value: '1' });
      const lista = dados.itens.filter(i => i.categoria === chave);
      caixa.append(dobra('c' + chave, '', [`${titulo} (${lista.length})`, el('span', {}, faixa(...(dados.totais[chave] || [null, null])))],
        ...lista.map(linhaItem),
        el('div', { class: 'linha' }, el('span', {}, 'Novo item:'), nome, q,
          botao('Adicionar', () => fazer({ acao: 'novo_item', categoria: chave, nome: nome.value, quantidade: numero(q) })))));
    }
    aba.replaceChildren(caixa);
  }

  chamar('/api/orcamento').then(j => { dados = j; desenhar(); })
    .catch(e => aba.prepend(el('p', { class: 'nota' }, 'Não consegui abrir a edição: ' + e.message)));
})();
