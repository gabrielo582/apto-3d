// Editor local do projeto. Cria a aba "Preferências" (o quiz) e, dentro da aba Orçamento, as telas "Orçamento" (categorias,
// subcategorias e produtos vinculados) e "Catálogo de produtos" (lista à parte, usada em várias subcategorias).
// Fica num shadow root para o Tailwind (edicao.css, compilado de edicao.tailwind.css) e o CSS da página não se
// misturarem. Todo texto entra como nó de texto: nomes e links vêm de páginas da internet.
(async () => {
  const token = document.querySelector('meta[name=token]').content;
  const aba = document.getElementById('orcamento');
  const abertos = new Set(['mapa']);          // o mapa começa aberto; os outros, fechados
  let dados, tela, quiz, modal, aviso;
  let visao = 'orcamento', busca = '', tipoFiltro = '';

  const reais = v => v.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
  const faixa = (a, b) => a == null ? 'sem preço' : a === b ? reais(a) : `${reais(a)} a ${reais(b)}`;
  const dia = d => d.split('-').reverse().join('/');
  const qtdTexto = q => String(q).replace('.', ',');
  const semAcento = s => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  const numero = t => { t = String(t).trim(); return Number(t.includes(',') ? t.replace(/\./g, '').replace(',', '.') : t); };
  const web = u => /^https?:\/\//.test(u);
  // o mapa vem da página; dentro do shadow root ele precisa do próprio tamanho
  const ESTILO_MAPA = '.mapa svg{width:100%;height:auto;max-height:80vh;display:block;border-radius:10px}'
    + '.mapa .barra{display:flex;gap:8px;flex-wrap:wrap;justify-content:space-between;align-items:center;padding:8px 0;font-size:13px;opacity:.75}'
    + '.mapa .botao{cursor:pointer;border:1px solid var(--borda);border-radius:8px;padding:6px 10px}';

  function el(marca, atributos = {}, ...filhos) {
    const n = document.createElement(marca);
    for (const [k, v] of Object.entries(atributos))
      if (k.startsWith('on')) n[k] = v; else if (v !== false && v != null) n.setAttribute(k, v === true ? '' : v);
    n.append(...filhos.flat(Infinity).filter(f => f != null && f !== false && f !== ''));
    return n;
  }
  const botao = (texto, acao, classe = 'btn btn-sm') => el('button', { class: classe, type: 'button', onclick: acao }, texto);
  const selo = (texto, classe = 'badge badge-ghost') => el('span', { class: classe }, texto);
  const vazio = (texto, ...acoes) => el('div', { class: 'rounded-box border border-dashed border-base-300 p-6 text-center' },
    el('p', { class: 'opacity-70' }, texto), el('div', { class: 'mt-3 flex flex-wrap justify-center gap-2' }, acoes));

  // ---------------------------------------------------------------- servidor
  async function chamar(caminho, corpo) {
    const r = await fetch(caminho, { method: corpo ? 'POST' : 'GET', body: corpo && JSON.stringify(corpo),
                                     headers: { 'X-Token': token, 'Content-Type': 'application/json' } });
    const j = await r.json().catch(() => ({ erro: 'resposta ' + r.status }));
    if (!r.ok) throw new Error(j.erro || 'resposta ' + r.status);
    return j;
  }

  function avisar(texto, erro) {
    const n = el('div', { class: erro ? 'alert alert-error' : 'alert alert-success', role: erro ? 'alert' : 'status' }, texto);
    aviso.append(n);
    setTimeout(() => n.remove(), erro ? 7000 : 2500);
  }

  async function fazer(corpo, sucesso = 'Salvo.') {
    try { dados = await chamar('/api/acao', corpo); desenhar(); avisar(sucesso); }
    catch (e) { desenhar(); avisar('Não gravou: ' + e.message, true); }
  }

  // ---------------------------------------------------------------- formulários (sempre em modal, com título)
  function campo({ nome, rotulo, ajuda, tipo = 'text', valor = '', opcoes, sugestoes, obrigatorio, decimal, inteiro, marcar }) {
    const id = 'c-' + nome;
    if (marcar) return el('fieldset', { class: 'sm:col-span-2' },
      el('legend', { class: 'mb-1 text-sm font-medium' }, rotulo),
      el('div', { class: 'max-h-56 divide-y divide-base-300 overflow-y-auto rounded-box border border-base-300' },
        marcar.map(([v, t]) => el('label', { class: 'flex cursor-pointer items-center gap-2 p-2' },
          el('input', { type: 'checkbox', class: 'checkbox checkbox-primary checkbox-sm', name: nome, value: v, checked: valor.includes(v) }),
          el('span', { class: 'break-words' }, t)))),
      ajuda && el('p', { class: 'mt-1 text-xs opacity-60' }, ajuda));
    let entrada;
    if (opcoes) {
      entrada = el('select', { id, name: nome, class: 'select w-full' },
        opcoes.map(([v, t]) => el('option', { value: v, selected: String(v) === String(valor) }, t)));
    } else if (tipo === 'area') {
      entrada = el('textarea', { id, name: nome, class: 'textarea w-full', rows: 2 }, String(valor));
    } else {
      entrada = el('input', { id, name: nome, type: tipo, class: 'input w-full', value: valor, required: obrigatorio,
                              inputmode: decimal ? 'decimal' : null, list: sugestoes ? id + '-lista' : null, autocomplete: 'off' });
    }
    return el('div', { class: inteiro ? 'sm:col-span-2' : '' },
      el('label', { class: 'mb-1 block text-sm font-medium', for: id }, rotulo, obrigatorio ? ' *' : ''),
      entrada,
      sugestoes && el('datalist', { id: id + '-lista' }, sugestoes.map(s => el('option', { value: s }))),
      ajuda && el('p', { class: 'mt-1 text-xs opacity-60' }, ajuda));
  }

  function abrirModal(titulo, explicacao, ...conteudo) {
    modal.replaceChildren(el('div', { class: 'modal-box max-w-xl' },
      el('h3', { class: 'text-lg font-bold' }, titulo),
      explicacao && el('p', { class: 'mt-1 text-sm opacity-70' }, explicacao),
      ...conteudo),
      el('form', { method: 'dialog', class: 'modal-backdrop' }, el('button', {}, 'fechar')));
    if (!modal.open) modal.showModal();
  }

  /** secoes: [[título ou null, [campos]]]; montar(valores) devolve o pedido para a API */
  function formulario({ titulo, explicacao, secoes, montar, rotulo = 'Salvar', sucesso }) {
    const erro = el('div', { class: 'alert alert-error mt-3 hidden', role: 'alert' });
    const enviar = el('button', { class: 'btn btn-primary', type: 'submit' }, rotulo);
    const form = el('form', { class: 'mt-4', novalidate: true },
      secoes.map(([nome, campos]) => el('fieldset', { class: 'mb-3' },
        nome && el('legend', { class: 'mb-2 w-full border-b border-base-300 pb-1 text-xs font-semibold uppercase tracking-wide opacity-60' }, nome),
        el('div', { class: 'grid gap-3 sm:grid-cols-2' }, campos.map(campo)))),
      erro,
      el('div', { class: 'modal-action' }, botao('Cancelar', () => modal.close(), 'btn btn-ghost'), enviar));
    form.onsubmit = async ev => {
      ev.preventDefault();
      enviar.disabled = true;
      try {
        const preenchido = new FormData(form);
        dados = await chamar('/api/acao', montar(Object.fromEntries(preenchido), preenchido));
        if (form.dataset.recarregar) return location.reload();
        modal.close(); desenhar(); avisar(sucesso || 'Salvo.');
      } catch (e) {
        erro.textContent = e.message; erro.classList.remove('hidden');
      } finally { enviar.disabled = false; }
    };
    abrirModal(titulo, explicacao, form);
    form.querySelector('input, select, textarea')?.focus();
  }

  function confirmar(titulo, explicacao, rotulo, pedido) {
    abrirModal(titulo, explicacao, el('div', { class: 'modal-action' },
      botao('Cancelar', () => modal.close(), 'btn btn-ghost'),
      botao(rotulo, async () => { modal.close(); await fazer(pedido); }, 'btn btn-error')));
  }

  // fotos ou modelo novos: a página se recarrega sozinha, sem interromper quem está preenchendo ou na visita 3D
  function acompanhar(sobre) {
    let atual = document.querySelector('meta[name=versao]')?.content, aviso3d;
    if (!atual) return;
    const ocupado = () => modal.open || /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.shadowRoot?.activeElement?.tagName
                                                                       || document.activeElement?.tagName || '');
    const olhar = async () => {
      try {
        if (!document.hidden) {
          const v = await chamar('/api/versao'), nova = v.pagina + ':' + v.modelo;
          if (nova !== atual) {
            if (location.hash === '#3d' && !atual.endsWith(':')) {      // sem modelo antes, não há visita a interromper
              if (!aviso3d) {
                aviso3d = el('div', { class: 'alert alert-info', role: 'status' }, 'Há imagens ou modelo novos.',
                  botao('Atualizar', () => location.reload()));
                aviso.append(aviso3d);
              }
            } else if (!ocupado()) return location.reload();
          }
        }
      } catch { /* servidor desligado ou religando: tenta de novo */ }
      setTimeout(olhar, 5000);
    };
    setTimeout(olhar, 5000);
  }

  const tipos = () => [...new Set(dados.produtos.map(p => p.tipo).filter(Boolean))].sort();
  // o nome do projeto fica no banco; o botão ao lado dele muda
  const cabecalho = document.querySelector('header h1');
  const nomeNaPagina = el('span', {}, cabecalho.textContent);
  function mostrarNome() {
    if (dados?.titulo) nomeNaPagina.textContent = document.title = dados.titulo;
  }
  const renomear = () => formulario({
    titulo: 'Nome do projeto',
    explicacao: 'Aparece no topo da página, no build e no modelo compartilhado: quem receber o site vê este nome.',
    secoes: [[null, [{ nome: 'titulo', rotulo: 'Nome', valor: nomeNaPagina.textContent, obrigatorio: true, inteiro: true }]]],
    rotulo: 'Salvar nome', sucesso: 'Nome salvo.',
    montar: v => ({ acao: 'renomear', titulo: v.titulo }),
  });

  const camposPreco = obrigatorio => [
    { nome: 'loja', rotulo: 'Loja', sugestoes: dados.lojas, obrigatorio },
    { nome: 'preco', rotulo: 'Preço (R$)', decimal: true, obrigatorio, ajuda: 'Exemplo: 1.299,90' },
    { nome: 'url', rotulo: 'Link do produto', tipo: 'url', inteiro: true, ajuda: 'A página onde dá para comprar. Começa com http:// ou https://' },
    { nome: 'estoque', rotulo: 'Disponibilidade', inteiro: true, opcoes: [['', 'Disponível'], ['1', 'Sem estoque']] },
  ];

  function formProduto(p, item) {
    const novo = !p;
    const secoes = [['Produto', [
      { nome: 'nome', rotulo: 'Nome do produto', valor: p?.nome || '', obrigatorio: true, inteiro: true, ajuda: 'Modelo e medida ajudam a diferenciar.' },
      { nome: 'tipo', rotulo: 'Tipo de produto', valor: p?.tipo || '', sugestoes: tipos(), ajuda: 'Ex.: Cadeira, Remo, Luminária.' },
      { nome: 'obs', rotulo: 'Observações', tipo: 'area', valor: p?.obs || '', inteiro: true },
    ]]];
    if (novo) secoes.push(['Primeiro preço (opcional)', camposPreco(false)]);
    formulario({
      titulo: novo ? 'Cadastrar produto' : 'Editar produto',
      explicacao: item ? `Vai para o catálogo e já fica vinculado a "${item.nome}".`
        : novo ? 'O produto entra no catálogo. Depois dá para vinculá-lo a uma ou mais subcategorias.'
               : 'A mudança vale em todas as subcategorias que usam este produto.',
      secoes, rotulo: item ? 'Cadastrar e vincular' : 'Salvar produto', sucesso: 'Produto salvo.',
      montar: v => ({ acao: 'salvar_produto', produto: p ? p.id : null, item: item?.id ?? null, nome: v.nome, tipo: v.tipo, obs: v.obs,
                      loja: v.loja || '', url: v.url || '', preco: v.preco ? numero(v.preco) : null, sem_estoque: v.preco ? v.estoque === '1' : null }),
    });
  }

  const formPreco = (p, oferta) => formulario({
    titulo: oferta ? 'Atualizar preço' : 'Adicionar preço em outra loja',
    explicacao: `Produto: ${p.nome}. O preço anterior continua no histórico.`,
    secoes: [[null, camposPreco(true).map(c => ({ ...c, valor: oferta && c.nome === 'estoque' ? (oferta.sem_estoque ? '1' : '') : oferta && c.nome !== 'preco' ? oferta[c.nome] : '' }))]],
    rotulo: 'Salvar preço', sucesso: 'Preço salvo.',
    montar: v => ({ acao: 'preco', produto: p.id, loja: v.loja, url: v.url, preco: numero(v.preco), sem_estoque: v.estoque === '1' }),
  });

  function formVincular(item) {
    const usados = new Set(item.produtos.map(p => p.id));
    const livres = dados.produtos.filter(p => !usados.has(p.id));
    const lista = el('ul', { class: 'mt-3 max-h-72 divide-y divide-base-300 overflow-y-auto rounded-box border border-base-300' });
    const procurar = el('input', { class: 'input mt-4 w-full', type: 'search', placeholder: 'Procurar por nome ou tipo', 'aria-label': 'Procurar no catálogo' });
    const filtrar = () => {
      const q = semAcento(procurar.value.trim());
      const achados = livres.filter(p => semAcento(p.nome + ' ' + p.tipo).includes(q));
      lista.replaceChildren(...(achados.length ? achados.map(p => el('li', { class: 'flex items-center gap-3 p-3' },
        el('div', { class: 'min-w-0 flex-1' }, el('div', { class: 'break-words font-medium' }, p.nome),
          el('div', { class: 'text-xs opacity-60' }, [p.tipo, precoDe(p)].filter(Boolean).join(' · '))),
        botao('Vincular', async () => { modal.close(); await fazer({ acao: 'ligar', item: item.id, produto: p.id }, 'Produto vinculado.'); }, 'btn btn-sm btn-primary')))
        : [el('li', { class: 'p-4 text-center opacity-60' }, 'Nada no catálogo com esse texto.')]));
    };
    procurar.oninput = filtrar;
    filtrar();
    abrirModal('Vincular produto do catálogo', `Subcategoria: ${item.nome}. Vincule quantos quiser para comparar.`,
      procurar, lista,
      el('div', { class: 'modal-action justify-between' },
        botao('Cadastrar produto novo', () => formProduto(null, item), 'btn btn-outline'),
        botao('Fechar', () => modal.close(), 'btn btn-ghost')));
  }

  const formCategoria = () => formulario({
    titulo: 'Nova categoria', explicacao: 'Um grupo do orçamento, como Móveis ou Mão de obra.',
    secoes: [[null, [{ nome: 'nome', rotulo: 'Nome da categoria', obrigatorio: true, inteiro: true },
      { nome: 'tipo', rotulo: 'O que ela guarda?', opcoes: [['produto', 'Produtos (com lojas e preços)'], ['servico', 'Serviços (com grupos e cotações)']], inteiro: true }]]],
    rotulo: 'Criar categoria', sucesso: 'Categoria criada.', montar: v => ({ acao: 'nova_categoria', nome: v.nome, tipo: v.tipo }),
  });

  const ehServico = chave => !!dados.categorias.find(c => c.chave === chave)?.servico;

  function formSubcategoria(chave) {
    const servico = ehServico(chave);
    formulario({
      titulo: servico ? 'Novo serviço' : 'Nova subcategoria',
      explicacao: servico ? 'Um serviço a contratar. Depois dá para agrupar e lançar cotações.' : 'O que você precisa comprar. Os produtos são vinculados depois.',
      secoes: [[null, [
        { nome: 'categoria', rotulo: 'Categoria', opcoes: dados.categorias.map(c => [c.chave, c.nome]), valor: chave || 'moveis', inteiro: true },
        { nome: 'nome', rotulo: servico ? 'Nome do serviço' : 'Nome da subcategoria', obrigatorio: true,
          ajuda: servico ? 'Ex.: Pintura, Instalação elétrica.' : 'Ex.: Cadeira, Remo ergométrico.' },
        { nome: 'ambiente', rotulo: 'Ambiente', sugestoes: ['Sala', 'Cozinha', 'Quarto', 'Escritório', 'Banheiro', 'Varanda', 'Academia'],
          ajuda: 'Opcional.' },
        { nome: 'quantidade', rotulo: 'Quantidade', valor: '1', decimal: true, obrigatorio: true },
        { nome: 'unidade', rotulo: 'Unidade', valor: servico ? 'm²' : 'un', sugestoes: ['un', 'm²', 'm', 'kg', 'L', 'ponto', 'diária', 'serviço'] },
      ]]],
      rotulo: servico ? 'Criar serviço' : 'Criar subcategoria', sucesso: 'Criado.',
      montar: v => ({ acao: 'novo_item', ...v, quantidade: numero(v.quantidade) }),
    });
  }

  // ---------------------------------------------------------------- grupos de serviços e cotações
  const servicoTexto = i => `${i.nome} (${qtdTexto(i.quantidade)} ${i.unidade})`;

  function formGrupo(chave, g) {
    const livres = dados.itens.filter(i => i.categoria === chave && !i.removido && !i.fora_da_planta
      && (!i.servico_grupo_id || i.servico_grupo_id === g?.id));
    formulario({
      titulo: g ? 'Editar grupo de serviços' : 'Agrupar serviços',
      explicacao: 'Junte o que o mesmo profissional faz. O grupo passa a ter um valor só.',
      secoes: [['Grupo', [
        { nome: 'titulo', rotulo: 'Título do grupo', valor: g?.titulo || '', obrigatorio: true, ajuda: 'Ex.: Pintura do apartamento. Aparece no site público.' },
        { nome: 'planejado', rotulo: 'Valor planejado (R$)', valor: g?.planejado ?? '', decimal: true, ajuda: 'Opcional: quanto você pretende gastar.' },
        { nome: 'itens', rotulo: 'Serviços do grupo *', marcar: livres.map(i => [String(i.id), servicoTexto(i)]),
          valor: livres.filter(i => g && i.servico_grupo_id === g.id).map(i => String(i.id)) },
        { nome: 'obs', rotulo: 'Observações', tipo: 'area', valor: g?.obs || '', inteiro: true },
      ]]],
      rotulo: g ? 'Salvar grupo' : 'Criar grupo', sucesso: 'Grupo salvo.',
      montar: (v, todos) => ({ acao: 'salvar_grupo', grupo: g?.id ?? null, categoria: chave, titulo: v.titulo, obs: v.obs,
                               planejado: v.planejado ? numero(v.planejado) : null, itens: todos.getAll('itens').map(Number) }),
    });
  }

  function formCotacao(g, c) {
    const hoje = new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
    formulario({
      titulo: c ? 'Editar cotação' : 'Nova cotação',
      explicacao: `Grupo: ${g.titulo}. Nome e contato ficam só no seu computador: não vão para o site público.`,
      secoes: [['Prestador', [
        { nome: 'prestador', rotulo: 'Nome do prestador ou empresa', valor: c?.prestador || '', obrigatorio: true },
        { nome: 'contato', rotulo: 'Contato', valor: c?.contato || '', ajuda: 'Telefone, WhatsApp ou e-mail.' },
      ]], ['Proposta', [
        { nome: 'valor', rotulo: 'Valor cotado (R$)', valor: c?.valor ?? '', decimal: true, obrigatorio: true, ajuda: 'Valor total do grupo.' },
        { nome: 'data', rotulo: 'Data da cotação', tipo: 'date', valor: c?.data || hoje },
        { nome: 'aceita', rotulo: 'Vai fechar com esta?', opcoes: [['', 'Ainda não'], ['1', 'Sim, é a cotação aceita']], valor: c?.aceita ? '1' : '', inteiro: true },
        { nome: 'obs', rotulo: 'O que inclui, prazo, pagamento', tipo: 'area', valor: c?.obs || '', inteiro: true },
      ]]],
      rotulo: 'Salvar cotação', sucesso: 'Cotação salva.',
      montar: v => ({ acao: 'salvar_cotacao', grupo: g.id, cotacao: c?.id ?? null, prestador: v.prestador, contato: v.contato,
                      valor: numero(v.valor), data: v.data || null, obs: v.obs, aceita: v.aceita === '1' }),
    });
  }

  function cartaoCotacao(g, c) {
    const pedido = aceita => ({ acao: 'salvar_cotacao', grupo: g.id, cotacao: c.id, prestador: c.prestador, contato: c.contato,
                                valor: c.valor, data: c.data, obs: c.obs, aceita });
    return el('li', { class: c.aceita ? 'rounded-box border border-primary p-3' : 'rounded-box border border-base-300 p-3' },
      el('div', { class: 'flex flex-wrap items-baseline gap-2' },
        el('span', { class: 'min-w-0 flex-1 break-words font-semibold' }, c.prestador),
        c.aceita ? selo('aceita', 'badge badge-primary') : null,
        el('span', { class: 'font-semibold tabular-nums' }, reais(c.valor))),
      el('p', { class: 'break-words text-xs opacity-70' }, [c.contato, `em ${dia(c.data)}`].filter(Boolean).join(' · ')),
      c.obs && el('p', { class: 'text-sm opacity-70' }, c.obs),
      el('div', { class: 'mt-1 flex flex-wrap gap-1' },
        botao(c.aceita ? 'Desfazer aceite' : 'Aceitar esta', () => fazer(pedido(!c.aceita), c.aceita ? 'Aceite desfeito.' : 'Cotação aceita.'), 'btn btn-xs'),
        botao('Editar', () => formCotacao(g, c), 'btn btn-xs btn-ghost'),
        botao('Excluir', () => confirmar('Excluir cotação', `Excluir a cotação de ${c.prestador}?`, 'Excluir', { acao: 'excluir_cotacao', grupo: g.id, cotacao: c.id }), 'btn btn-xs btn-ghost text-error')));
  }

  function cartaoGrupo(g) {
    const aceita = g.cotacoes.find(c => c.aceita);
    const numeros = [['Previsto (referência)', faixa(g.previsto_min, g.previsto_max), g.sem_estimativa ? `${g.sem_estimativa} serviço(s) sem estimativa` : ''],
      ['Planejado', g.planejado == null ? 'não definido' : reais(g.planejado), ''],
      [aceita ? 'Cotação aceita' : 'Cotações', g.cotacoes.length ? faixa(...(aceita ? [aceita.valor, aceita.valor] : [g.cotacoes[0].valor, g.cotacoes.at(-1).valor])) : 'nenhuma',
       g.cotacoes.length ? `${g.cotacoes.length} recebida(s)` : '']];
    return dobra('g' + g.id, 'collapse collapse-arrow border border-primary/50 bg-base-100',
      el('div', { class: 'flex flex-wrap items-center gap-2' },
        el('span', { class: 'min-w-0 flex-1 basis-full break-words font-semibold sm:basis-0' }, g.titulo),
        selo('grupo', 'badge badge-outline'), selo(g.base, aceita ? 'badge badge-success badge-soft' : 'badge badge-info badge-soft'),
        el('span', { class: 'font-semibold tabular-nums text-primary' }, faixa(g.min, g.max))),
      el('div', { class: 'grid gap-2 sm:grid-cols-3' }, numeros.map(([t, v, d]) => el('div', { class: 'rounded-box border border-base-300 p-2' },
        el('div', { class: 'text-xs opacity-60' }, t), el('div', { class: 'font-bold tabular-nums' }, v), el('div', { class: 'text-xs opacity-60' }, d)))),
      g.obs && el('p', { class: 'mt-2 text-sm opacity-70' }, g.obs),
      el('div', { class: 'my-3 flex flex-wrap gap-2' },
        botao('Adicionar cotação', () => formCotacao(g), 'btn btn-sm btn-primary'),
        botao('Editar grupo', () => formGrupo(g.categoria, g)),
        botao('Desagrupar tudo', () => confirmar('Desagrupar tudo', `Desagrupar "${g.titulo}"? Os serviços voltam para a lista e as cotações deste grupo são apagadas.`,
          'Desagrupar', { acao: 'excluir_grupo', grupo: g.id }), 'btn btn-sm btn-outline btn-error')),
      g.cotacoes.length ? el('ul', { class: 'mb-3 grid gap-2 lg:grid-cols-2' }, g.cotacoes.map(c => cartaoCotacao(g, c))) : null,
      el('p', { class: 'mb-1 text-xs font-semibold uppercase tracking-wide opacity-60' }, 'Serviços deste grupo'),
      el('div', { class: 'flex flex-col gap-2' }, dados.itens.filter(i => i.servico_grupo_id === g.id).map(i =>
        el('div', { class: 'flex flex-col items-end gap-1' }, el('div', { class: 'w-full' }, subcategoria(i)),
          botao('Tirar do grupo', () => confirmar('Tirar do grupo',
            `Tirar "${i.nome}" de "${g.titulo}"?` + (g.servicos.length <= 1 ? ' É o último: o grupo e as cotações dele são apagados.' : ' O valor e as cotações continuam no grupo.'),
            'Tirar', { acao: 'tirar_do_grupo', item: i.id }), 'btn btn-xs btn-ghost')))));
  }

  const formItem = item => formulario({
    titulo: 'Editar subcategoria', explicacao: item.nome,
    secoes: [[null, [
      { nome: 'quantidade', rotulo: `Quantidade (${item.unidade})`, valor: qtdTexto(item.quantidade), decimal: true, obrigatorio: true, inteiro: true,
        ajuda: 'Uma quantidade mudada à mão não é trocada quando a lista é refeita a partir da planta.' },
      { nome: 'obs', rotulo: 'Observações', tipo: 'area', valor: item.obs, inteiro: true },
    ]]],
    montar: v => ({ acao: 'editar_item', item: item.id, quantidade: numero(v.quantidade), obs: v.obs }),
  });

  const formEstimativa = item => formulario({
    titulo: 'Estimativa do serviço', explicacao: `${item.nome}: valor por ${item.unidade}. A quantidade é ${qtdTexto(item.quantidade)}.`,
    secoes: [[null, [
      { nome: 'minimo', rotulo: 'Mínimo (R$)', valor: item.estimativa_min ?? '', decimal: true, obrigatorio: true },
      { nome: 'maximo', rotulo: 'Máximo (R$)', valor: item.estimativa_max ?? '', decimal: true, obrigatorio: true },
      { nome: 'fonte', rotulo: 'Fonte', tipo: 'url', valor: item.estimativa_fonte, inteiro: true, ajuda: 'Opcional: de onde veio o valor.' },
    ]]],
    montar: v => ({ acao: 'estimar', item: item.id, minimo: numero(v.minimo), maximo: numero(v.maximo), fonte: v.fonte }),
  });

  // ---------------------------------------------------------------- orçamento
  const precoDe = p => {
    const v = p.ofertas.map(o => o.preco);
    return v.length ? faixa(Math.min(...v), Math.max(...v)) : 'sem preço';
  };

  const semEstoque = o => o.sem_estoque ? selo('sem estoque', 'badge badge-warning badge-sm') : null;

  function ofertasDe(p) {
    if (!p.ofertas.length) return el('p', { class: 'text-sm opacity-60' }, 'Nenhum preço guardado.');
    return el('ul', { class: 'divide-y divide-base-300' }, p.ofertas.map(o => el('li', { class: 'py-2' },
      el('div', { class: 'flex flex-wrap items-center gap-x-3 gap-y-1' },
        el('span', { class: 'font-semibold tabular-nums' }, reais(o.preco)),
        web(o.url) ? el('a', { class: 'link link-primary', href: o.url, target: '_blank', rel: 'noopener noreferrer' }, o.loja) : el('span', {}, o.loja),
        el('span', { class: 'text-xs opacity-60' }, `em ${dia(o.data)}`), semEstoque(o),
        botao('Atualizar preço', () => formPreco(p, o), 'btn btn-xs btn-ghost ml-auto')),
      o.historico.length > 1 && el('details', { class: 'text-xs opacity-70' }, el('summary', { class: 'cursor-pointer' }, `Histórico (${o.historico.length})`),
        el('ul', { class: 'pl-4 pt-1' }, o.historico.map(h => el('li', {}, `${dia(h.data)}: ${reais(h.valor)}`)))))));
  }

  function opcao(item, p) {
    const catalogo = dados.produtos.find(x => x.id === p.id) || p;
    return el('div', { class: p.escolhido ? 'rounded-box border border-primary p-3' : 'rounded-box border border-base-300 p-3' },
      el('div', { class: 'flex flex-wrap items-start gap-2' },
        el('label', { class: 'flex min-w-0 flex-1 cursor-pointer items-start gap-2' },
          el('input', { type: 'radio', class: 'radio radio-primary radio-sm mt-0.5', name: 'item' + item.id, checked: !!p.escolhido,
                        onchange: () => fazer({ acao: 'escolher', item: item.id, produto: p.id }, 'Escolha salva.') }),
          el('span', { class: 'break-words font-medium' }, p.nome)),
        p.tipo && selo(p.tipo),
        p.escolhido ? selo('escolhido', 'badge badge-primary') : null),
      ofertasDe(catalogo),
      el('div', { class: 'mt-1 flex flex-wrap gap-1' },
        botao('Preço em outra loja', () => formPreco(catalogo), 'btn btn-xs'),
        botao('Desvincular', () => fazer({ acao: 'desligar', item: item.id, produto: p.id }, 'Desvinculado. O produto continua no catálogo.'), 'btn btn-xs btn-ghost')));
  }

  function dobra(chave, classe, resumo, ...filhos) {
    const d = el('details', { class: classe, open: abertos.has(chave) }, el('summary', { class: 'collapse-title' }, resumo),
      el('div', { class: 'collapse-content' }, filhos));
    d.addEventListener('toggle', () => d.open ? abertos.add(chave) : abertos.delete(chave));
    return d;
  }

  // os códigos da planta: passar o mouse ou tocar mostra onde fica (quem desenha é a página)
  const chip = codigo => el('button', { type: 'button', 'data-pecas': codigo,
    title: dados.pecas.find(p => p.codigo === codigo)?.rotulo || codigo,
    style: 'position:relative;z-index:2;font:700 12px system-ui;color:var(--cor);border:1px solid var(--cor);border-radius:6px;padding:1px 6px;cursor:pointer' }, codigo);

  function formPecas(item) {
    const marcadas = new Set(item.pecas);
    const caixas = dados.pecas.map(p => {
      const caixa = el('input', { type: 'checkbox', class: 'checkbox checkbox-sm', value: p.codigo });
      caixa.checked = marcadas.has(p.codigo);
      return el('label', { class: 'flex items-center gap-2 py-1 text-sm', 'data-pecas': p.codigo }, caixa, el('b', {}, p.codigo), p.rotulo);
    });
    const enviar = async codigos => { modal.close(); await fazer({ acao: 'ligar_pecas', item: item.id, codigos }, 'Ligação salva.'); };
    const lista = el('div', { class: 'max-h-80 overflow-y-auto' }, caixas);
    abrirModal('Onde fica na planta', `Marque as peças que são "${item.nome}".`, lista,
      el('div', { class: 'mt-3 flex flex-wrap gap-2' },
        botao('Salvar', () => enviar([...lista.querySelectorAll('input:checked')].map(c => c.value)), 'btn btn-sm btn-primary'),
        botao('Voltar ao automático', () => enviar(null), 'btn btn-sm btn-ghost')));
  }

  function subcategoria(item) {
    const fora = item.removido || item.fora_da_planta;
    const escolhido = item.produtos.some(p => p.escolhido);
    const servico = ehServico(item.categoria);
    const estado = item.removido ? selo('removido') : item.fora_da_planta ? selo('saiu da planta', 'badge badge-warning')
      : escolhido ? selo('escolhido', 'badge badge-success badge-soft')
      : item.produtos.length > 1 ? selo(`${item.produtos.length} opções`, 'badge badge-info badge-soft')
      : item.total_min == null ? selo('sem preço', 'badge badge-warning badge-soft') : null;
    return dobra('i' + item.id, fora ? 'collapse collapse-arrow border border-base-300 bg-base-100 opacity-60' : 'collapse collapse-arrow border border-base-300 bg-base-100',
      el('div', { class: 'flex flex-wrap items-center gap-2' },
        el('span', { class: 'min-w-0 flex-1 basis-full break-words font-medium sm:basis-0' }, item.nome),
        item.pecas.map(chip),
        el('span', { class: 'text-xs opacity-60' }, `${qtdTexto(item.quantidade)} ${item.unidade}`),
        estado,
        el('span', { class: 'font-semibold tabular-nums text-primary' }, fora ? 'fora do total' : faixa(item.total_min, item.total_max))),
      item.confirmar && el('div', { class: 'alert alert-soft alert-warning mb-2 text-sm' }, item.confirmar),
      item.obs && el('p', { class: 'mb-2 text-sm opacity-70' }, item.obs),
      el('div', { class: 'mb-3 flex flex-wrap gap-2' },
        !fora && !servico && botao('Vincular produto', () => formVincular(item), 'btn btn-sm btn-primary'),
        !fora && !servico && botao('Cadastrar produto novo', () => formProduto(null, item)),
        !fora && servico && botao('Estimativa', () => formEstimativa(item)),
        botao('Editar', () => formItem(item)),
        dados.pecas.length > 0 && botao('Ligar à planta', () => formPecas(item), 'btn btn-sm btn-ghost'),
        fora ? botao('Voltar para a lista', () => fazer({ acao: 'restaurar', item: item.id }))
             : botao('Remover', () => fazer({ acao: 'remover', item: item.id }, 'Removido. Dá para trazer de volta.'), 'btn btn-sm btn-ghost text-error')),
      item.produtos.length ? el('div', { class: 'grid gap-2 lg:grid-cols-2' }, item.produtos.map(p => opcao(item, p)))
        : item.estimativa_min != null ? el('p', { class: 'text-sm' }, `Estimativa: ${faixa(item.estimativa_min, item.estimativa_max)} por ${item.unidade}.`)
        : el('p', { class: 'text-sm opacity-60' }, servico ? 'Sem estimativa ainda.' : 'Nenhum produto vinculado ainda.'),
      escolhido && item.produtos.length > 1 && botao('Voltar a comparar todas', () => fazer({ acao: 'escolher', item: item.id, produto: null }), 'btn btn-sm btn-ghost mt-2'));
  }

  // ---------------------------------------------------------------- mapa: móveis e eletrodomésticos no lugar deles
  const NO_MAPA = ['moveis', 'eletrodomesticos'];
  const ativo = i => !i.removido && !i.fora_da_planta;

  const precoOferta = (p, o, unica) => el('li', { class: 'flex flex-wrap items-center gap-x-2 gap-y-1 py-1' },
    !unica && el('span', { class: 'font-semibold tabular-nums' }, reais(o.preco)),
    web(o.url) ? el('a', { class: 'link link-primary', href: o.url, target: '_blank', rel: 'noopener noreferrer' }, o.loja + ' ↗') : el('span', {}, o.loja),
    el('span', { class: 'text-xs opacity-60' }, `em ${dia(o.data)}`), semEstoque(o),
    botao('Atualizar', () => formPreco(p, o), 'btn btn-xs btn-ghost ml-auto'));

  function compra(item, p) {
    const catalogo = dados.produtos.find(x => x.id === p.id) || p;
    const ofertas = [...catalogo.ofertas].sort((a, b) => a.sem_estoque - b.sem_estoque || a.preco - b.preco);
    return el('li', { class: p.escolhido ? 'rounded-box border-2 border-primary bg-base-200 p-3' : 'rounded-box border border-base-300 bg-base-200 p-3' },
      el('div', { class: 'flex items-start gap-2' },
        el('span', { class: 'min-w-0 flex-1 break-words font-medium' }, p.nome),
        p.escolhido ? selo('escolhido', 'badge badge-primary badge-sm') : null),
      el('div', { class: 'text-2xl font-bold tabular-nums text-primary' }, ofertas.length ? reais(ofertas[0].preco) : 'sem preço'),
      el('ul', { class: 'divide-y divide-base-300' }, ofertas.map(o => precoOferta(catalogo, o, ofertas.length === 1))),
      el('div', { class: 'mt-2 flex flex-wrap gap-1' },
        botao(p.escolhido ? 'Desfazer escolha' : 'Escolher este', () => fazer({ acao: 'escolher', item: item.id, produto: p.escolhido ? null : p.id }, 'Escolha salva.'),
              p.escolhido ? 'btn btn-xs btn-ghost' : 'btn btn-xs btn-primary'),
        botao('Preço em outra loja', () => formPreco(catalogo), 'btn btn-xs'),
        botao('Desvincular', () => fazer({ acao: 'desligar', item: item.id, produto: p.id }, 'Desvinculado.'), 'btn btn-xs btn-ghost')));
  }

  // campo de busca para escolher um item entre muitos: digita, a lista encolhe, clica (ou Enter no primeiro)
  function buscaDeItem(itens, rotulo, escolher) {
    const campoBusca = el('input', { class: 'input mt-4 w-full', type: 'search', autocomplete: 'off',
      placeholder: 'Digite o nome, o ambiente, a categoria ou o código (P01)', 'aria-label': 'Procurar item do orçamento' });
    const lista = el('ul', { class: 'mt-2 max-h-72 divide-y divide-base-300 overflow-y-auto rounded-box border border-base-300' });
    const contagem = el('p', { class: 'mt-1 text-xs opacity-60', 'aria-live': 'polite' });
    const nomeDe = chave => dados.categorias.find(c => c.chave === chave)?.nome || chave;
    // o rótulo da peça na planta traz o ambiente, para "quarto" ou "cozinha" também acharem
    const ondeFica = c => dados.pecas.find(p => p.codigo === c)?.rotulo || '';
    const texto = i => semAcento([i.nome, nomeDe(i.categoria), ...i.pecas, ...i.pecas.map(ondeFica)].join(' '));
    let achados = [];
    const filtrar = () => {
      const palavras = semAcento(campoBusca.value.trim()).split(/\s+/);
      achados = itens.filter(i => palavras.every(p => texto(i).includes(p)));
      contagem.textContent = `${achados.length} de ${itens.length} itens`;
      lista.replaceChildren(...(achados.length ? achados.map(i => el('li', { class: 'flex items-center gap-3 p-2' },
        el('div', { class: 'min-w-0 flex-1' }, el('div', { class: 'break-words font-medium' }, i.nome),
          el('div', { class: 'text-xs opacity-60' }, [nomeDe(i.categoria), `${qtdTexto(i.quantidade)} ${i.unidade}`, i.pecas.join(' ')].filter(Boolean).join(' · '))),
        botao(rotulo, () => escolher(i), 'btn btn-xs btn-primary')))
        : [el('li', { class: 'p-4 text-center opacity-60' }, 'Nenhum item com esse texto.')]));
    };
    campoBusca.oninput = filtrar;
    campoBusca.onkeydown = ev => { if (ev.key === 'Enter' && campoBusca.value.trim() && achados.length) { ev.preventDefault(); escolher(achados[0]); } };
    filtrar();
    return [campoBusca, contagem, lista];
  }

  const fecharModal = () => el('div', { class: 'modal-action' }, botao('Fechar', () => modal.close(), 'btn btn-ghost'));

  function formLigarItem(codigo) {
    const livres = dados.itens.filter(i => ativo(i) && !i.pecas.includes(codigo));
    abrirModal(`Ligar item ou serviço à peça ${codigo}`, Mapa.rotulo(codigo),
      ...buscaDeItem(livres, 'Ligar', async i => { modal.close(); await fazer({ acao: 'ligar_pecas', item: i.id, codigos: [...i.pecas, codigo] }, 'Item ligado.'); }),
      fecharModal());
    modal.querySelector('input[type=search]').focus();
  }

  // o caminho inverso: a partir do produto do catálogo, escolher o item do orçamento
  function formLigarProduto(produto) {
    const livres = dados.itens.filter(i => ativo(i) && !ehServico(i.categoria) && !i.produtos.some(p => p.id === produto.id));
    abrirModal('Vincular a um item da casa', `Produto: ${produto.nome}. Dá para vincular a mais de um item.`,
      ...buscaDeItem(livres, 'Vincular', async i => { modal.close(); await fazer({ acao: 'ligar', item: i.id, produto: produto.id }, `Vinculado a ${i.nome}.`); }),
      fecharModal());
    modal.querySelector('input[type=search]').focus();
  }

  const formServicoNaPeca = codigo => formulario({
    titulo: `Serviço sob medida para ${codigo}`, explicacao: `${Mapa.rotulo(codigo)}. Se ele substitui um produto desta peça, remova o produto para não contar duas vezes.`,
    secoes: [[null, [{ nome: 'nome', rotulo: 'Nome do serviço', obrigatorio: true, inteiro: true, ajuda: 'Ex.: Armário sob medida' },
      { nome: 'valor', rotulo: 'Valor previsto (R$)', decimal: true, ajuda: 'Opcional.' }]]],
    rotulo: 'Criar serviço', sucesso: 'Serviço criado.',
    montar: v => ({ acao: 'servico_na_peca', codigo, nome: v.nome, valor: v.valor ? numero(v.valor) : null }),
  });

  function cartaoDaPeca(codigo) {
    const ordem = i => NO_MAPA.includes(i.categoria) ? 0 : 1;
    const itens = dados.itens.filter(i => ativo(i) && i.pecas.includes(codigo)).sort((a, b) => ordem(a) - ordem(b));
    const nomeDe = chave => dados.categorias.find(c => c.chave === chave)?.nome || chave;
    const marcado = dados.pendentes.find(p => p.codigo === codigo);
    return [
      marcado ? botao('Apagar este ponto do mapa', () => apagarPonto(marcado), 'btn btn-xs btn-outline btn-error mb-3') : null,
      itens.length ? null : el('p', { class: 'opacity-70' }, 'Nenhum item do orçamento nesta peça.'),
      itens.map(item => el('section', { class: 'mb-3 border-b border-base-300 pb-3' },
        el('h4', { class: 'break-words text-base font-bold' }, item.nome),
        el('div', { class: 'mb-2 flex flex-wrap items-center gap-2 text-xs' }, selo(nomeDe(item.categoria), 'badge badge-ghost badge-sm'),
          el('span', { class: 'opacity-60' }, `${qtdTexto(item.quantidade)} ${item.unidade}`),
          el('span', { class: 'ml-auto font-semibold tabular-nums text-primary' }, faixa(item.total_min, item.total_max))),
        item.confirmar && el('div', { class: 'alert alert-soft alert-warning mb-2 text-xs' }, item.confirmar),
        item.obs && el('p', { class: 'mb-2 text-xs opacity-70' }, item.obs),
        item.produtos.length ? el('ul', { class: 'flex flex-col gap-2' }, item.produtos.map(p => compra(item, p)))
          : el('p', { class: 'text-sm opacity-70' }, item.estimativa_min != null
              ? `Estimativa: ${faixa(item.estimativa_min, item.estimativa_max)} por ${item.unidade}.` : 'Nenhuma opção de compra ainda.'),
        el('div', { class: 'mt-2 flex flex-wrap gap-1' },
          !ehServico(item.categoria) && botao('Vincular produto', () => formVincular(item), 'btn btn-xs btn-primary'),
          !ehServico(item.categoria) && botao('Cadastrar produto', () => formProduto(null, item), 'btn btn-xs'),
          botao('Editar', () => formItem(item), 'btn btn-xs btn-ghost'),
          botao('Ligar à planta', () => formPecas(item), 'btn btn-xs btn-ghost'),
          botao('Remover', () => fazer({ acao: 'remover', item: item.id }, 'Removido. Dá para trazer de volta.'), 'btn btn-xs btn-ghost text-error')))),
      botao('Ligar item ou serviço a esta peça', () => formLigarItem(codigo), 'btn btn-xs btn-ghost'),
      botao('Novo serviço sob medida', () => formServicoNaPeca(codigo), 'btn btn-xs btn-ghost'),
    ];
  }

  // uma linha por item; passar o mouse no código acende o lugar, clicar abre o cartão
  const linha = item => el('button', { type: 'button', 'data-pecas': item.pecas.join(' '), 'data-linha': '',
      class: 'flex w-full cursor-pointer flex-wrap items-center gap-2 rounded-box border border-base-300 bg-base-100 p-2 text-left hover:border-primary' },
    el('span', { class: 'flex flex-wrap gap-1' }, item.pecas.map(c => el('span', { class: 'badge badge-outline badge-primary badge-sm font-bold' }, c))),
    el('span', { class: 'min-w-0 flex-1 basis-40 break-words' }, item.nome),
    item.produtos.length && item.produtos.every(p => { const o = (dados.produtos.find(x => x.id === p.id) || p).ofertas;
      return o.length && o.every(x => x.sem_estoque); }) ? selo('sem estoque', 'badge badge-warning badge-sm') : null,
    item.produtos.some(p => p.escolhido) ? selo('escolhido', 'badge badge-success badge-soft badge-sm')
      : item.produtos.length > 1 ? selo(`${item.produtos.length} opções`, 'badge badge-info badge-soft badge-sm') : null,
    el('span', { class: 'font-semibold tabular-nums text-primary' }, faixa(item.total_min, item.total_max)));

  function secaoMapa() {
    const categorias = dados.categorias.filter(c => NO_MAPA.includes(c.chave));
    const soma = i => categorias.reduce((s, c) => s + (dados.totais[c.chave]?.[i] || 0), 0);
    const secao = dobra('mapa', 'collapse collapse-arrow border border-base-300 bg-base-200',
      el('div', { class: 'flex flex-wrap items-center gap-2' },
        el('h3', { class: 'min-w-0 flex-1 text-base font-bold' }, 'Móveis e eletrodomésticos'),
        el('span', { class: 'font-semibold tabular-nums text-primary' }, faixa(soma(0), soma(1)))),
      mapaComPontos(),
      categorias.map(c => {
        const itens = dados.itens.filter(i => i.categoria === c.chave);
        const noMapa = itens.filter(i => ativo(i) && i.pecas.length);
        const fora = itens.filter(i => !noMapa.includes(i));
        return el('div', { class: 'mt-3' },
          el('div', { class: 'mb-1 flex flex-wrap items-baseline gap-2' },
            el('h4', { class: 'min-w-0 flex-1 text-xs font-semibold uppercase tracking-wide opacity-60' }, c.nome),
            el('span', { class: 'text-xs tabular-nums opacity-70' }, faixa(...(dados.totais[c.chave] || [null, null])))),
          el('div', { class: 'grid gap-2 lg:grid-cols-2' }, noMapa.map(linha)),
          fora.length ? el('div', { class: 'mt-2 flex flex-col gap-2' },
            el('p', { class: 'text-xs opacity-60' }, 'Sem lugar na planta'), fora.map(subcategoria)) : null,
          botao('+ Nova subcategoria', () => formSubcategoria(c.chave), 'btn btn-sm btn-ghost mt-1'));
      }));
    secao.addEventListener('toggle', () => { if (!secao.open) Mapa.fechar(); });     // o cartão não fica solto na tela
    return secao;
  }

  function telaOrcamento() {
    if (!dados.carregada) return [vazio('O orçamento começa com a lista tirada da planta, que ainda não ficou pronta. Por enquanto você '
      + 'pode cadastrar no catálogo os produtos que está considerando e, depois, ligá-los aos itens.',
      botao('Ir para o catálogo de produtos', () => { visao = 'catalogo'; desenhar(); }, 'btn btn-sm btn-primary'))];
    const ativos = dados.itens.filter(i => !i.removido && !i.fora_da_planta);
    const numeros = [['Total parcial', faixa(dados.total_min, dados.total_max), `versão ${dados.versao}`],
      ['Subcategorias', String(ativos.length), `${ativos.filter(i => i.produtos.some(p => p.escolhido)).length} com produto escolhido`],
      ['Sem preço', String(dados.sem_preco), 'ficam fora do total']];
    return [
      el('div', { class: 'grid gap-2 sm:grid-cols-3' }, numeros.map(([t, v, d], i) => el('div', { class: 'rounded-box border border-base-300 bg-base-100 p-3' },
        el('div', { class: 'text-xs opacity-60' }, t), el('div', { class: i === 0 ? 'text-lg font-bold tabular-nums text-primary' : 'text-lg font-bold' }, v),
        el('div', { class: 'text-xs opacity-60' }, d)))),
      el('div', { class: 'my-3 flex flex-wrap gap-2' },
        botao('Nova subcategoria', () => formSubcategoria(), 'btn btn-sm btn-primary'),
        botao('Nova categoria', formCategoria),
        botao('Atualizar anexos', async () => {
          try { await chamar('/api/acao', { acao: 'regerar' }); location.reload(); } catch (e) { avisar(e.message, true); }
        }, 'btn btn-sm btn-ghost')),
      el('div', { class: 'flex flex-col gap-2' },
        window.Mapa && dados.pecas.length ? secaoMapa() : null,
        dados.categorias.filter(c => !(window.Mapa && dados.pecas.length && NO_MAPA.includes(c.chave))).map(c => {
        const itens = dados.itens.filter(i => i.categoria === c.chave);
        const grupos = dados.grupos.filter(g => g.categoria === c.chave);
        const soltos = itens.filter(i => !i.servico_grupo_id);
        const novo = c.servico ? 'Novo serviço' : 'Nova subcategoria';
        return dobra('c' + c.chave, 'collapse collapse-arrow border border-base-300 bg-base-200',
          el('div', { class: 'flex flex-wrap items-center gap-2' },
            el('span', { class: 'min-w-0 flex-1 text-base font-bold' }, c.nome), selo(String(itens.length)),
            el('span', { class: 'font-semibold tabular-nums text-primary' }, faixa(...(dados.totais[c.chave] || [null, null])))),
          itens.length ? [
            c.servico && el('div', { class: 'mb-3 flex flex-wrap gap-2' }, botao('Agrupar serviços', () => formGrupo(c.chave), 'btn btn-sm btn-primary')),
            el('div', { class: 'flex flex-col gap-2' }, grupos.map(cartaoGrupo), soltos.map(subcategoria)),
            botao('+ ' + novo, () => formSubcategoria(c.chave), 'btn btn-sm btn-ghost mt-2')]
            : vazio(c.servico ? 'Categoria sem serviços.' : 'Categoria sem subcategorias.',
                botao(novo, () => formSubcategoria(c.chave), 'btn btn-sm btn-primary'),
                !c.basica && botao('Excluir categoria', () => confirmar('Excluir categoria', `Excluir "${c.nome}"?`, 'Excluir', { acao: 'excluir_categoria', chave: c.chave }), 'btn btn-sm btn-ghost text-error')));
      })),
    ];
  }

  // ---------------------------------------------------------------- catálogo
  function telaCatalogo() {
    const onde = id => dados.itens.filter(i => i.produtos.some(p => p.id === id)).map(i => i.nome);
    const grade = el('div', { class: 'grid gap-3 md:grid-cols-2' });
    const procurar = el('input', { class: 'input input-sm w-full sm:w-64', type: 'search', value: busca, placeholder: 'Procurar por nome ou tipo', 'aria-label': 'Procurar produto' });
    const porTipo = el('select', { class: 'select select-sm w-full sm:w-48', 'aria-label': 'Filtrar por tipo' },
      el('option', { value: '' }, 'Todos os tipos'), tipos().map(t => el('option', { value: t, selected: t === tipoFiltro }, t)));
    const filtrar = () => {
      busca = procurar.value; tipoFiltro = porTipo.value;
      const q = semAcento(busca.trim());
      const achados = dados.produtos.filter(p => semAcento(p.nome + ' ' + p.tipo).includes(q) && (!tipoFiltro || p.tipo === tipoFiltro));
      grade.replaceChildren(...achados.map(p => {
        const usos = onde(p.id);
        return el('article', { class: 'rounded-box border border-base-300 bg-base-100 p-3' },
          el('div', { class: 'flex items-start gap-2' }, el('h3', { class: 'min-w-0 flex-1 break-words font-semibold' }, p.nome), p.tipo && selo(p.tipo)),
          p.obs && el('p', { class: 'text-sm opacity-70' }, p.obs),
          el('p', { class: 'text-xs opacity-60' }, usos.length ? 'Usado em: ' + usos.join(', ') : 'Ainda não vinculado.'),
          ofertasDe(p),
          el('div', { class: 'mt-2 flex flex-wrap gap-1' },
            dados.carregada && botao('Vincular a um item', () => formLigarProduto(p), 'btn btn-xs btn-primary'),
            botao('Preço em outra loja', () => formPreco(p), 'btn btn-xs'),
            botao('Editar', () => formProduto(p), 'btn btn-xs'),
            !usos.length && botao('Excluir', () => confirmar('Excluir produto', `Excluir "${p.nome}" e o histórico de preços dele?`, 'Excluir', { acao: 'excluir_produto', produto: p.id }), 'btn btn-xs btn-ghost text-error')));
      }));
      if (!achados.length) grade.replaceChildren(el('div', { class: 'md:col-span-2' }, vazio(
        dados.produtos.length ? 'Nenhum produto com esse filtro.' : 'O catálogo está vazio.',
        botao('Cadastrar produto', () => formProduto(), 'btn btn-sm btn-primary'))));
    };
    procurar.oninput = porTipo.onchange = filtrar;
    filtrar();
    return [el('div', { class: 'mb-3 flex flex-wrap items-center gap-2' },
      botao('Cadastrar produto', () => formProduto(), 'btn btn-sm btn-primary'), procurar, porTipo), grade];
  }

  // ---------------------------------------------------------------- preferências (quiz)
  const temResposta = p => p.valor != null && p.valor !== '' && !(Array.isArray(p.valor) && !p.valor.length);
  const valorTexto = v => (Array.isArray(v) ? v.join(', ') : v) || '(em branco)';
  const quando = d => `${dia(d.slice(0, 10))} ${d.slice(11, 16)}`;
  let progresso;

  function mostrarProgresso() {
    const feitas = dados.perguntas.filter(temResposta).length, total = dados.perguntas.length;
    progresso.replaceChildren(
      el('div', { class: 'flex flex-wrap items-baseline justify-between gap-2' },
        el('h2', { class: 'text-lg font-bold' }, 'Suas preferências'),
        el('span', { class: 'text-sm opacity-70' }, `${feitas} de ${total} respondidas`)),
      el('progress', { class: 'progress progress-primary w-full', value: feitas, max: total, 'aria-label': 'Perguntas respondidas' }),
      el('p', { class: 'text-sm opacity-70' }, 'Responda o que quiser, em qualquer ordem. Cada resposta é salva na hora, e a IA lê antes de perguntar de novo.'));
  }

  function formPergunta(p) {
    const editar = p && p.chave ? p : null;               // o botão "Nova pergunta" passa o evento do clique
    formulario({
      titulo: editar ? 'Editar pergunta' : 'Nova pergunta',
      explicacao: 'Algo que você quer deixar registrado para a IA. Nas de escolha sempre existe também o campo "Outro".',
      secoes: [['Pergunta', [
        { nome: 'titulo', rotulo: 'Título', valor: editar?.titulo || '', ajuda: 'Nome curto. Ex.: Cantinho do café.' },
        { nome: 'tipo', rotulo: 'Como responder', valor: editar?.tipo || 'texto',
          opcoes: [['texto', 'Texto livre'], ['uma', 'Escolher uma opção'], ['varias', 'Marcar várias opções']] },
        { nome: 'texto', rotulo: 'A pergunta', valor: editar?.texto || '', obrigatorio: true, inteiro: true },
        { nome: 'opcoes', rotulo: 'Opções prontas (uma por linha)', tipo: 'area', valor: (editar?.opcoes || []).join('\n'), inteiro: true,
          ajuda: 'Só para as de escolha. Ex.: Expresso, Coado, Cápsula.' },
        { nome: 'exportar', rotulo: 'Vai no modelo que você compartilha?', valor: editar && !editar.exportar ? '' : '1', inteiro: true,
          opcoes: [['1', 'Sim, quem baixar o modelo recebe'], ['', 'Não, fica só comigo']] },
        !editar && { nome: 'resposta', rotulo: 'Sua resposta', tipo: 'area', inteiro: true, ajuda: 'Opcional. Em várias opções, separe por vírgula.' },
      ].filter(Boolean)]],
      rotulo: 'Salvar pergunta', sucesso: 'Pergunta salva.',
      montar: v => ({ acao: editar ? 'editar_pergunta' : 'nova_pergunta', chave: editar?.chave, titulo: v.titulo, texto: v.texto, tipo: v.tipo,
                      opcoes: v.opcoes.split('\n').map(x => x.trim()).filter(Boolean), exportar: v.exportar === '1', resposta: v.resposta }),
    });
  }

  function historico(chave) {
    const p = dados.perguntas.find(x => x.chave === chave);
    abrirModal('Respostas anteriores', p.texto,
      el('ul', { class: 'mt-3 max-h-80 divide-y divide-base-300 overflow-y-auto' }, p.historico.map((h, i) => el('li', { class: 'flex items-center gap-3 py-2' },
        el('div', { class: 'min-w-0 flex-1' }, el('div', { class: 'break-words' }, valorTexto(h.valor)),
          el('div', { class: 'text-xs opacity-60' }, `${quando(h.quando)} · ${h.autor === 'ia' ? 'anotada pela IA' : 'respondida por você'}`)),
        i === 0 ? selo('atual', 'badge badge-primary')
                : botao('Voltar para esta', async () => { modal.close(); await fazer({ acao: 'restaurar_resposta', resposta: h.id }, 'Resposta restaurada.'); })))),
      el('div', { class: 'modal-action' }, botao('Fechar', () => modal.close(), 'btn btn-ghost')));
  }

  function cartaoPergunta(inicial) {
    const chave = inicial.chave, nome = 'q-' + chave, atual = inicial.valor;
    const marcados = Array.isArray(atual) ? atual : atual ? [atual] : [];
    const rodape = el('div', { class: 'mt-2 flex flex-wrap items-center gap-2 text-xs' });
    const pintarRodape = p => rodape.replaceChildren(...[
      temResposta(p) ? selo('respondida', 'badge badge-success badge-soft badge-sm') : selo('em aberto', 'badge badge-ghost badge-sm'),
      p.historico.length > 1 && botao(`Histórico (${p.historico.length})`, () => historico(chave), 'btn btn-xs btn-ghost'),
      temResposta(p) && inicial.tipo !== 'texto' && botao('Limpar', async () => { await fazer({ acao: 'responder', chave, valor: inicial.tipo === 'varias' ? [] : '' }, 'Resposta limpa.'); }, 'btn btn-xs btn-ghost'),
      el('label', { class: 'flex cursor-pointer items-center gap-1 opacity-80' },
        el('input', { type: 'checkbox', class: 'checkbox checkbox-xs', checked: !!p.exportar, onchange: async ev => {
          try { dados = await chamar('/api/acao', { acao: 'exportar_pergunta', chave, exportar: ev.target.checked }); }
          catch (e) { avisar('Não gravou: ' + e.message, true); } } }), 'vai no modelo compartilhado'),
      p.propria && botao('Editar pergunta', () => formPergunta(dados.perguntas.find(x => x.chave === chave)), 'btn btn-xs btn-ghost'),
      p.propria && botao('Remover pergunta', () => confirmar('Remover pergunta', `Remover "${p.texto}"?`, 'Remover', { acao: 'remover_pergunta', chave }), 'btn btn-xs btn-ghost text-error'),
    ].filter(Boolean));
    // salva sem redesenhar os campos, para não perder o foco nem o que está sendo digitado ao lado
    const salvar = async valor => {
      try {
        dados = await chamar('/api/acao', { acao: 'responder', chave, valor });
        pintarRodape(dados.perguntas.find(x => x.chave === chave));
        mostrarProgresso();
      } catch (e) { avisar('Não gravou: ' + e.message, true); }
    };
    let campos;
    if (inicial.tipo === 'texto') {
      campos = el('textarea', { class: 'textarea w-full', rows: 2, 'aria-label': inicial.texto, placeholder: 'Escreva aqui',
                                onchange: ev => salvar(ev.target.value) }, String(atual || ''));
    } else {
      const varias = inicial.tipo === 'varias';
      const outro = el('input', { class: 'input input-sm mt-2 w-full sm:w-80', placeholder: 'Outro (escreva)', 'aria-label': 'Outra resposta: ' + inicial.texto,
                                  value: marcados.filter(v => !inicial.opcoes.includes(v)).join(', ') });
      const caixas = inicial.opcoes.map(o => el('input', { type: varias ? 'checkbox' : 'radio', name: nome, value: o, checked: marcados.includes(o),
        class: varias ? 'checkbox checkbox-primary checkbox-sm' : 'radio radio-primary radio-sm' }));
      const enviar = () => {
        const escolhidas = caixas.filter(c => c.checked).map(c => c.value);
        const livre = outro.value.trim();
        salvar(varias ? [...escolhidas, ...(livre ? [livre] : [])] : livre || escolhidas[0] || '');
      };
      caixas.forEach(c => c.onchange = () => { if (!varias) outro.value = ''; enviar(); });
      outro.onchange = () => { if (!varias && outro.value.trim()) caixas.forEach(c => c.checked = false); enviar(); };
      campos = el('div', {}, el('div', { class: 'flex flex-wrap gap-2' }, caixas.map(c => el('label',
        { class: 'flex cursor-pointer items-center gap-2 rounded-field border border-base-300 px-3 py-2 has-checked:border-primary' }, c, c.value))), outro);
    }
    pintarRodape(inicial);
    return el('fieldset', { class: 'rounded-box border border-base-300 bg-base-100 p-3' },
      el('legend', { class: 'sr-only' }, inicial.texto),
      inicial.titulo && el('p', { class: 'text-xs font-semibold uppercase tracking-wide opacity-60' }, inicial.titulo),
      el('p', { class: 'font-semibold', 'aria-hidden': 'true' }, inicial.texto),
      inicial.ajuda && el('p', { class: 'text-xs opacity-60' }, inicial.ajuda),
      el('div', { class: 'mt-2' }, campos), rodape);
  }

  function desenharQuiz() {
    progresso = el('div', { class: 'mb-3' });
    mostrarProgresso();
    const secoes = [...new Set(dados.perguntas.map(p => p.secao))];
    quiz.replaceChildren(progresso,
      el('div', { class: 'mb-3' }, botao('Nova pergunta', formPergunta, 'btn btn-sm btn-primary')),
      ...secoes.map(s => el('section', { class: 'mb-4' },
        el('h3', { class: 'mb-2 text-xs font-semibold uppercase tracking-wide text-primary' }, s),
        el('div', { class: 'flex flex-col gap-2' }, dados.perguntas.filter(p => p.secao === s).map(cartaoPergunta)))));
  }

  // abas que só existem aqui: o site publicado não as tem
  function criarAba(chave, titulo, noInicio, aoAbrir) {
    const nav = document.querySelector('header nav'), main = document.querySelector('main');
    const botaoAba = el('button', { role: 'tab', type: 'button', 'data-aba': chave, 'aria-selected': 'false' }, titulo);
    const secao = el('section', { id: chave, role: 'tabpanel', hidden: true });
    nav[noInicio ? 'prepend' : 'append'](botaoAba);
    main.append(secao);
    const abrir = () => {
      for (const s of main.querySelectorAll(':scope > section')) s.hidden = s !== secao;
      for (const b of nav.querySelectorAll('button')) b.setAttribute('aria-selected', String(b === botaoAba));
      aoAbrir?.();
    };
    const sair = () => { secao.hidden = true; botaoAba.setAttribute('aria-selected', 'false'); };
    nav.addEventListener('click', ev => {
      const b = ev.target.closest('button');
      if (b === botaoAba) { history.replaceState(null, '', '#' + chave); abrir(); scrollTo(0, 0); }
      else if (b) sair();
    });
    const pelaUrl = () => location.hash === '#' + chave ? abrir() : sair();
    addEventListener('hashchange', pelaUrl);
    pelaUrl();
    return secao;
  }

  // ---------------------------------------------------------------- histórico: voltar a um ponto
  let linhaDoTempo, secaoHistorico;
  const quandoPonto = d => new Date(d).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'medium' });

  async function desenharHistorico() {
    if (!secaoHistorico || secaoHistorico.hidden) return;
    let pontos;
    try { pontos = (await chamar('/api/historico')).pontos; }
    catch (e) { linhaDoTempo.replaceChildren(el('div', { class: 'alert alert-error' }, 'Não consegui ler o histórico: ' + e.message)); return; }
    linhaDoTempo.replaceChildren(
      el('h2', { class: 'text-lg font-bold' }, 'Histórico'),
      el('p', { class: 'mb-3 opacity-70' }, 'Cada mudança guarda um ponto com os arquivos e o banco. Voltar a um ponto não apaga nada: o estado de agora também fica guardado.'),
      botao('Marcar um ponto agora', () => formulario({
        titulo: 'Marcar um ponto', explicacao: 'Dê um nome para achar depois. Ex.: "layout aprovado".',
        secoes: [[null, [{ nome: 'nome', rotulo: 'Nome do ponto', obrigatorio: true, inteiro: true }]]],
        rotulo: 'Marcar', sucesso: 'Ponto guardado.', montar: v => ({ acao: 'marcar_ponto_historico', nome: v.nome }),
      }), 'btn btn-sm btn-primary mb-3'),
      pontos.length ? el('ol', { class: 'divide-y divide-base-300 rounded-box border border-base-300' }, pontos.map((p, i) =>
        el('li', { class: 'flex flex-wrap items-center gap-2 p-3' },
          el('div', { class: 'min-w-0 flex-1 basis-full sm:basis-0' },
            el('div', { class: 'break-words font-medium' }, p.nome),
            el('div', { class: 'text-xs opacity-60' }, `${quandoPonto(p.data)} · ${p.ponto}`
              + (p.banco ? ' · dados' : '') + (p.arquivos ? ` · ${p.arquivos} arquivo(s)` : ''))),
          i === 0 ? selo('estado atual', 'badge badge-primary badge-sm') : botao('Voltar para cá', () => voltarPara(p), 'btn btn-sm'))))
        : vazio('Nenhum ponto ainda. O primeiro aparece na próxima mudança.'));
  }

  function voltarPara(p) {
    abrirModal('Voltar para este ponto?', `"${p.nome}", de ${quandoPonto(p.data)}. Orçamento, respostas, plantas e fotos voltam a como estavam. `
      + 'O que existe agora fica guardado no histórico. A visita 3D só muda depois de religar o servidor.',
      el('div', { class: 'modal-action' }, botao('Cancelar', () => modal.close(), 'btn btn-ghost'),
        botao('Voltar', async ev => {
          ev.target.disabled = true; ev.target.textContent = 'Voltando...';
          try { await chamar('/api/acao', { acao: 'voltar_historico', ponto: p.ponto }); location.reload(); }
          catch (e) { modal.close(); avisar('Não voltei: ' + e.message, true); }
        }, 'btn btn-warning')));
  }

  // ---------------------------------------------------------------- pontos que a pessoa marca no mapa
  function mapaComPontos() {
    const caixa = Mapa.novo(), svg = caixa.querySelector('svg');
    let marcando = false;
    const dica = el('span', { class: 'text-sm opacity-70' });
    const alternar = ligar => {
      marcando = ligar;
      svg.style.cursor = ligar ? 'crosshair' : '';
      marcar.textContent = ligar ? 'Cancelar' : '+ Marcar um ponto no mapa';
      dica.textContent = ligar ? 'Clique no lugar da planta onde a coisa vai ficar.' : '';
    };
    const marcar = botao('', () => alternar(!marcando), 'btn btn-sm btn-primary');
    svg.addEventListener('click', ev => {
      if (!marcando) return;
      ev.stopPropagation();
      ev.preventDefault();
      const p = new DOMPoint(ev.clientX, ev.clientY).matrixTransform(svg.getScreenCTM().inverse());
      alternar(false);
      formPonto(p.x, p.y);
    }, true);
    alternar(false);
    botoesDeApagar(svg);
    return el('div', {}, el('div', { class: 'mb-2 flex flex-wrap items-center gap-2' }, marcar, dica), caixa,
      dados.pendentes.length ? el('div', { class: 'mt-2 rounded-box border border-info/50 p-3' },
        el('h4', { class: 'font-semibold' }, `Marcados por você, para desenhar na planta (${dados.pendentes.length})`),
        el('ul', { class: 'divide-y divide-base-300' }, dados.pendentes.map(p => el('li', { class: 'flex flex-wrap items-center gap-2 py-2' },
          selo(p.codigo, 'badge badge-info badge-sm'),
          el('span', { class: 'min-w-0 flex-1 break-words' }, `${p.nome} · ${p.ambiente}` + (p.obs ? ` · ${p.obs}` : '')),
          botao('Apagar ponto', () => apagarPonto(p), 'btn btn-xs btn-ghost text-error'))))) : null);
  }

  function apagarPonto(p) {
    Mapa.fechar();
    abrirModal('Apagar o ponto?', `${p.codigo} · ${p.nome}. O item criado junto com ele sai do orçamento, a não ser que já tenha produto ou esteja em outro lugar. Dá para voltar pela aba Histórico.`,
      el('div', { class: 'modal-action' }, botao('Cancelar', () => modal.close(), 'btn btn-ghost'),
        botao('Apagar ponto', () => { modal.close(); recarregando({ acao: 'apagar_ponto', codigo: p.codigo }); }, 'btn btn-error')));
  }

  // um "×" no canto de cada ponto marcado pela pessoa; as peças desenhadas na planta não têm
  function botoesDeApagar(svg) {
    const novo = (tag, atributos) => {
      const n = document.createElementNS('http://www.w3.org/2000/svg', tag);
      for (const [k, v] of Object.entries(atributos)) n.setAttribute(k, v);
      return n;
    };
    for (const p of dados.pendentes) {
      const caixa = svg.querySelector(`.peca.pendente[data-cod="${CSS.escape(p.codigo)}"] rect`);
      if (!caixa) continue;
      const x = +caixa.getAttribute('x') + +caixa.getAttribute('width'), y = +caixa.getAttribute('y');
      // fica fora do grupo da peça: o clique nele não abre o cartão
      const g = novo('g', { class: 'apagar', tabindex: '0', role: 'button', 'aria-label': `Apagar o ponto ${p.codigo}`, style: 'cursor:pointer' });
      const texto = novo('text', { x, y, fill: '#fff', 'font-size': '15', 'font-weight': '700', 'text-anchor': 'middle', 'dominant-baseline': 'central' });
      texto.textContent = '×';
      g.append(novo('circle', { cx: x, cy: y, r: 10, fill: '#dc2626', stroke: '#fff', 'stroke-width': '1.5' }), texto);
      g.addEventListener('click', () => apagarPonto(p));
      g.addEventListener('keydown', ev => { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); apagarPonto(p); } });
      svg.append(g);
    }
  }

  // o mapa é parte da página: depois de mudar um ponto ela é refeita e recarregada
  async function recarregando(pedido) {
    avisar('Atualizando o mapa...');
    try { await chamar('/api/acao', pedido); location.reload(); }
    catch (e) { avisar('Não gravou: ' + e.message, true); }
  }

  function formPonto(x, y) {
    const categorias = dados.categorias.filter(c => !c.servico).sort((a, b) => NO_MAPA.includes(b.chave) - NO_MAPA.includes(a.chave));
    formulario({
      titulo: 'Novo ponto no mapa',
      explicacao: 'Entra no orçamento e fica na lista do que a IA ainda precisa desenhar na planta.',
      secoes: [[null, [
        { nome: 'nome', rotulo: 'O que vai aqui', obrigatorio: true, inteiro: true, ajuda: 'Ex.: Frigobar, Purificador de água.' },
        { nome: 'categoria', rotulo: 'Categoria', inteiro: true, opcoes: categorias.map(c => [c.chave, c.nome]) },
        { nome: 'obs', rotulo: 'Detalhes para o desenho', tipo: 'area', inteiro: true, ajuda: 'Medidas, cor, onde encostar.' },
      ]]],
      rotulo: 'Marcar ponto', sucesso: 'Ponto marcado.',
      montar: v => ({ acao: 'novo_ponto', x, y, nome: v.nome, categoria: v.categoria, obs: v.obs }),
    });
    // depois de gravar, a página (e o desenho) precisa vir de novo
    modal.querySelector('form.mt-4').dataset.recarregar = 'sim';
  }

  // ---------------------------------------------------------------- aba Ambiente: importar sem IA
  let caixaImportar;
  async function enviarModelo(arquivo, nome, situacao) {
    if (!nome.trim()) return avisar('Dê um nome ao projeto novo.', true);
    situacao.textContent = 'Importando... isso pode levar um minuto.';
    try {
      const r = await fetch('/api/importar', { method: 'POST', body: arquivo,
        headers: { 'X-Token': token, 'X-Nome': encodeURIComponent(nome), 'X-Arquivo': encodeURIComponent(arquivo.name) } });
      const j = await r.json();
      if (!r.ok) throw new Error(j.erro);
      location.hash = '#orcamento'; location.reload();
    } catch (e) { situacao.textContent = ''; avisar('Não importei: ' + e.message, true); }
  }

  async function desenharImportar(pasta) {
    if (!caixaImportar) return;
    let info;
    try { info = await chamar('/api/acao', { acao: 'ver_ambiente', pasta }); }
    catch (e) { avisar(e.message, true); if (!pasta) return; return desenharImportar(); }
    const nome = el('input', { class: 'input w-full', id: 'nome-importado', value: 'modelo-importado', maxlength: '40' });
    const situacao = el('p', { class: 'text-sm opacity-70', role: 'status' });
    const escolher = el('input', { type: 'file', accept: '.zip', class: 'file-input w-full', 'aria-label': 'Escolher o projeto.zip' });
    escolher.onchange = () => escolher.files[0] && enviarModelo(escolher.files[0], nome.value, situacao);
    const solta = el('div', { class: 'rounded-box border-2 border-dashed border-base-300 p-6 text-center' },
      el('p', { class: 'mb-2 font-medium' }, 'Arraste o projeto.zip para cá'), escolher);
    solta.ondragover = ev => { ev.preventDefault(); solta.classList.add('border-primary'); };
    solta.ondragleave = () => solta.classList.remove('border-primary');
    solta.ondrop = ev => { ev.preventDefault(); solta.classList.remove('border-primary'); const f = ev.dataTransfer.files[0]; if (f) enviarModelo(f, nome.value, situacao); };
    const caminho = el('input', { class: 'input min-w-0 flex-1', value: info.pasta, 'aria-label': 'Pasta com os arquivos zip' });
    caixaImportar.replaceChildren(...[
      el('h3', { class: 'mt-4 text-base font-bold' }, 'Importar sem IA'),
      el('p', { class: 'mb-2 opacity-70' }, 'O modelo vira um projeto novo; o atual não muda. Importe só de quem você confia.'),
      el('label', { class: 'mb-1 block text-sm font-medium', for: 'nome-importado' }, 'Nome do projeto novo'), nome,
      el('div', { class: 'mt-3' }, solta), situacao,
      el('h4', { class: 'mt-4 font-semibold' }, 'Ou pegue de uma pasta'),
      el('div', { class: 'my-2 flex flex-wrap gap-2' }, caminho, botao('Procurar', () => desenharImportar(caminho.value))),
      info.arquivos.length ? el('ul', { class: 'divide-y divide-base-300 rounded-box border border-base-300' }, info.arquivos.map(a =>
        el('li', { class: 'flex items-center gap-2 p-2' }, el('span', { class: 'min-w-0 flex-1 break-all' }, `${a.nome} (${qtdTexto(a.mb)} MB)`),
          botao('Importar', async () => {
            situacao.textContent = 'Importando...';
            try { await chamar('/api/acao', { acao: 'importar_da_pasta', pasta: info.pasta, arquivo: a.nome, nome: nome.value }); location.hash = '#orcamento'; location.reload(); }
            catch (e) { situacao.textContent = ''; avisar('Não importei: ' + e.message, true); }
          }, 'btn btn-sm btn-primary'))))
        : el('p', { class: 'text-sm opacity-60' }, 'Nenhum .zip nessa pasta.'),
      info.projetos.length > 1 ? el('div', {}, el('h4', { class: 'mt-4 font-semibold' }, 'Projetos'),
        el('ul', { class: 'divide-y divide-base-300 rounded-box border border-base-300' }, info.projetos.map(p =>
          el('li', { class: 'flex items-center gap-2 p-2' }, el('span', { class: 'min-w-0 flex-1 break-all' }, p.nome),
            p.aberto ? selo('aberto', 'badge badge-primary badge-sm') : botao('Abrir', async () => {
              try { await chamar('/api/acao', { acao: 'abrir_projeto', caminho: p.caminho }); location.reload(); }
              catch (e) { avisar(e.message, true); }
            }, 'btn btn-sm'))))) : null].filter(Boolean));
  }

  function desenhar() {
    mostrarNome();
    desenharQuiz();
    desenharHistorico();
    const guia = (chave, texto) => el('button', { role: 'tab', type: 'button', class: visao === chave ? 'tab tab-active' : 'tab',
      'aria-selected': String(visao === chave), onclick: () => { visao = chave; desenhar(); } }, texto);
    tela.replaceChildren(
      el('div', { role: 'tablist', class: 'tabs tabs-box mb-3 w-fit' }, guia('orcamento', 'Orçamento'), guia('catalogo', `Catálogo de produtos (${dados.produtos.length})`)),
      ...(visao === 'orcamento' ? telaOrcamento() : telaCatalogo()));
    window.Mapa?.atualizar();
  }

  try {
    const [css, estado] = await Promise.all([fetch('/edicao.css').then(r => { if (!r.ok) throw new Error('falta o CSS'); return r.text(); }),
                                             chamar('/api/orcamento')]);
    dados = estado;
    // regras @property não valem dentro do shadow root; vão para o documento
    document.head.append(el('style', {}, (css.match(/@property [^{]+\{[^}]*\}/g) || []).join('\n')));
    const envolver = (host, ...filhos) => host.attachShadow({ mode: 'open' }).append(el('style', {}, css + ESTILO_MAPA),
      el('div', { 'data-theme': 'apto', class: 'bg-transparent text-sm text-base-content' }, filhos));
    tela = el('div');
    quiz = el('div');
    modal = el('dialog', { class: 'modal modal-bottom sm:modal-middle' });
    aviso = el('div', { class: 'toast toast-end z-50', 'aria-live': 'polite' });
    const sobre = el('div');                    // janelas e avisos ficam fora das abas, que podem estar escondidas
    document.body.append(sobre);
    cabecalho.replaceChildren(nomeNaPagina, el('button', { type: 'button', onclick: renomear }, 'Editar nome'));
    envolver(sobre, modal, aviso);
    envolver(aba, tela);
    envolver(criarAba('preferencias', 'Preferências', true), quiz);
    linhaDoTempo = el('div');
    secaoHistorico = criarAba('historico', 'Histórico', false, () => desenharHistorico());
    envolver(secaoHistorico, linhaDoTempo);
    document.head.append(el('style', {}, 'header nav{overflow-x:auto}@media (max-width:640px){header nav button{font-size:13px;flex:1 0 auto;padding-left:6px;padding-right:6px}}'));
    desenharHistorico();
    const alvo = document.getElementById('importar-local');
    if (alvo) {
      caixaImportar = el('div');
      envolver(alvo, caixaImportar);
      desenharImportar();
    }
    if (window.Mapa) window.Mapa.conteudo = codigo => {
      const caixa = el('div');
      envolver(caixa, cartaoDaPeca(codigo).flat(Infinity).filter(Boolean));
      return caixa;
    };
    desenhar();
    acompanhar(sobre);
  } catch (e) {
    aba.prepend(el('p', { class: 'nota' }, 'Não consegui abrir a edição: ' + e.message));
  }
})();
