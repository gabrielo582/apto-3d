// Orçamento dentro da visita 3D: marcadores (P01...) sobre os móveis e um cartão com os itens de cada um.
// É só uma camada da página: o modelo 3D não é alterado.
// Dados: ./orcamento (lugar das peças e, de cada item, só nome, quantidade e valor, o mesmo do site público).
// No computador da pessoa, ../api/orcamento acrescenta produtos, lojas, preços e datas.
import * as THREE from 'three';

const ALTURA_SEM_DESENHO = 1.0;      // ponto marcado pela pessoa, ainda sem móvel
const ALCANCE = 9;                   // metros: mais longe que isso o marcador some na visita

function criar(tag, atributos = {}, ...filhos) {
  const n = Object.assign(document.createElement(tag), atributos);
  n.append(...filhos.filter(Boolean));
  return n;
}
const reais = v => v.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
const dia = d => d ? d.slice(0, 10).split('-').reverse().join('/') : '';
const simples = t => t.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();

async function lerDados(token) {
  const publico = await fetch('./orcamento').then(r => r.ok ? r.json() : {}).catch(() => ({}));
  if (!token) return { publico, local: null };
  const local = await fetch('../api/orcamento', { headers: { 'X-Token': token } })
    .then(r => r.ok ? r.json() : null).catch(() => null);
  return { publico, local };
}

// o que o cartão mostra de uma peça
function itensDe(codigo, { publico, local }) {
  if (!local) return publico[codigo]?.itens || [];
  return local.itens.filter(i => !i.removido && !i.fora_da_planta && i.pecas.includes(codigo)).map(i => ({
    nome: i.nome,
    categoria: local.categorias.find(c => c.chave === i.categoria)?.nome || '',
    qtd: `${i.quantidade} ${i.unidade}`,
    valor: i.total_min == null ? 'sem preço' : i.total_min === i.total_max ? reais(i.total_min)
      : `${reais(i.total_min)} a ${reais(i.total_max)}`,
    produtos: i.produtos,
    item: i,
  }));
}

function produto(p) {
  const ofertas = [...p.ofertas].sort((a, b) => a.sem_estoque - b.sem_estoque || a.preco - b.preco);
  return criar('li', { className: p.escolhido ? 'escolhido' : '' },
    criar('span', { textContent: p.nome + (p.escolhido ? ' (escolhido)' : '') }),
    ...(ofertas.length ? ofertas.map(o => criar('div', { className: 'oferta' },
      criar('b', { textContent: reais(o.preco) }),
      /^https?:\/\//i.test(o.url || '')
        ? criar('a', { href: o.url, target: '_blank', rel: 'noopener noreferrer', textContent: o.loja + ' ↗' })
        : criar('span', { textContent: o.loja }),
      criar('small', { textContent: 'em ' + dia(o.data) + (o.sem_estoque ? ' · sem estoque' : '') })))
      : [criar('div', {}, criar('small', { textContent: 'sem preço' }))]));
}

export function orcamentoNa3d({ camada, chave, rotuloDaChave, tela, token }) {
  let dados = null, marcas = [], ligado = false, aberto = null, destaque = null, modelo = null, cartao = null;
  const raio = new THREE.Ray(), alvo = new THREE.Vector3(), tmp = new THREE.Vector3(), batida = new THREE.Vector3();

  function limpar() {
    fechar();
    camada.replaceChildren();
    marcas = [];
    destaque?.removeFromParent();
    destaque = null;
  }

  function fechar() {
    cartao?.remove();
    cartao = aberto = null;
    realcar(null);
    for (const m of marcas) m.botao.classList.remove('ativo');
  }

  function realcar(marca) {
    const m = marca || marcas.find(x => x.codigo === aberto);
    if (!destaque) return;
    destaque.visible = !!m && ligado;
    if (!m) return;
    const [x, y, w, d, z] = m.pos, alto = Math.max(z, 0.03);
    destaque.position.set(x + w / 2, alto / 2, -(y + d / 2));
    destaque.scale.set(w + 0.02, alto + 0.01, d + 0.02);
  }

  // grava pela mesma API da página e mostra o cartão atualizado
  async function agir(pedido, m) {
    const r = await fetch('../api/acao', { method: 'POST', headers: { 'X-Token': token, 'Content-Type': 'application/json' },
      body: JSON.stringify(pedido) }).catch(() => null);
    const resposta = r && await r.json().catch(() => null);
    if (!r?.ok || !resposta) {
      const aviso = cartao?.querySelector('.erro');
      if (aviso) aviso.textContent = resposta?.erro || 'Não consegui gravar. O servidor está ligado?';
      return;
    }
    dados.local = resposta;
    abrir(m);
  }

  // troca o conteúdo do cartão por um campo de busca
  function buscar(m, titulo, opcoes) {
    const campo = criar('input', { type: 'search', autocomplete: 'off', placeholder: 'Digite para procurar' });
    campo.setAttribute('aria-label', titulo);
    const lista = criar('ul', { className: 'achados' });
    const filtrar = () => {
      const palavras = simples(campo.value.trim()).split(/\s+/);
      const achados = opcoes.filter(o => palavras.every(p => simples(o.texto + ' ' + o.detalhe).includes(p)));
      lista.replaceChildren(...(achados.length ? achados.slice(0, 40).map(o => criar('li', {},
        criar('button', { type: 'button', onclick: o.escolher },
          criar('span', { textContent: o.texto }), criar('small', { textContent: o.detalhe }))))
        : [criar('li', {}, criar('small', { textContent: 'Nada com esse texto.' }))]));
    };
    campo.oninput = filtrar;
    filtrar();
    corpo(m, criar('section', {}, criar('div', { textContent: titulo }), campo, lista,
      criar('small', { className: 'erro' }), acao('Voltar', () => abrir(m))));
    campo.focus();
  }

  function corpo(m, ...partes) {
    cartao.replaceChildren(cartao.querySelector('header'), ...partes);
  }

  const acao = (texto, fazer) => criar('button', { type: 'button', className: 'acao', textContent: texto, onclick: fazer });
  const ativos = () => dados.local.itens.filter(i => !i.removido && !i.fora_da_planta);
  const categoria = chave => dados.local.categorias.find(c => c.chave === chave);

  function vincularProduto(m, item) {
    const usados = new Set(item.produtos.map(p => p.id));
    buscar(m, `Produto para "${item.nome}"`, dados.local.produtos.filter(p => !usados.has(p.id)).map(p => ({
      texto: p.nome, detalhe: [p.tipo, p.ofertas.length ? reais(Math.min(...p.ofertas.map(o => o.preco))) : 'sem preço'].filter(Boolean).join(' · '),
      escolher: () => agir({ acao: 'ligar', item: item.id, produto: p.id }, m),
    })));
  }

  function ligarItem(m) {
    buscar(m, `Item ou serviço da lista para ${m.codigo}`, ativos().filter(i => !i.pecas.includes(m.codigo)).map(i => ({
      texto: i.nome, detalhe: [categoria(i.categoria)?.nome, ...i.pecas].filter(Boolean).join(' · '),
      escolher: () => agir({ acao: 'ligar_pecas', item: i.id, codigos: [...i.pecas, m.codigo] }, m),
    })));
  }

  function novoServico(m) {
    const nome = criar('input', { required: true, placeholder: 'Ex.: Armário sob medida' });
    const valor = criar('input', { inputMode: 'decimal', placeholder: 'Opcional' });
    const form = criar('form', {}, criar('label', {}, 'Nome do serviço', nome), criar('label', {}, 'Valor previsto (R$)', valor),
      criar('small', { textContent: 'Se este serviço substitui um produto desta peça, remova o produto no orçamento para não contar duas vezes.' }),
      criar('small', { className: 'erro' }), criar('button', { type: 'submit', className: 'acao', textContent: 'Criar serviço' }),
      acao('Voltar', () => abrir(m)));
    form.onsubmit = e => {
      e.preventDefault();
      const t = valor.value.trim();
      agir({ acao: 'servico_na_peca', codigo: m.codigo, nome: nome.value,
             valor: t ? Number(t.includes(',') ? t.replace(/\./g, '').replace(',', '.') : t) : null }, m);
    };
    corpo(m, criar('section', {}, criar('div', { textContent: `Serviço para ${m.codigo}` }), form));
    nome.focus();
  }

  function abrir(m) {
    fechar();
    aberto = m.codigo;
    m.botao.classList.add('ativo');
    const itens = itensDe(m.codigo, dados);
    const fechador = criar('button', { type: 'button', textContent: '×', onclick: () => { fechar(); tela.focus(); } });
    fechador.setAttribute('aria-label', 'Fechar');
    cartao = criar('div', { id: 'cartao3d', className: 'painel' },
      criar('header', {}, criar('b', { textContent: m.codigo }),
        criar('span', { textContent: dados.publico[m.codigo].rotulo }), fechador),
      ...(itens.length ? itens.map(i => criar('section', {},
        criar('div', { textContent: i.nome }),
        criar('strong', { textContent: i.valor }),
        criar('small', { textContent: [i.categoria, i.qtd].filter(Boolean).join(' · ') }),
        i.produtos?.length ? criar('ul', {}, ...i.produtos.map(produto)) : null,
        i.item && !categoria(i.item.categoria)?.servico ? acao('Vincular produto', () => vincularProduto(m, i.item)) : null))
        : [criar('section', {}, criar('small', { textContent: 'Nenhum item do orçamento nesta peça.' }))]),
      dados.local?.carregada ? criar('section', {},
        acao('Ligar item ou serviço da lista', () => ligarItem(m)),
        acao('Novo serviço sob medida', () => novoServico(m)),
        criar('small', { className: 'erro' })) : null);
    // digitar no cartão não pode andar pela visita
    for (const tipo of ['keydown', 'keyup']) cartao.addEventListener(tipo, e => {
      if (e.key !== 'Escape') e.stopPropagation();
    });
    cartao.setAttribute('role', 'dialog');
    document.body.append(cartao);
    const r = m.botao.getBoundingClientRect(), c = cartao.getBoundingClientRect();
    const direita = r.right + 12 + c.width < innerWidth;
    cartao.style.left = Math.max(8, Math.min(direita ? r.right + 12 : r.left - c.width - 12, innerWidth - c.width - 8)) + 'px';
    cartao.style.top = Math.max(60, Math.min(r.top - 30, innerHeight - c.height - 8)) + 'px';
    realcar(m);
  }

  async function ligar(sim) {
    ligado = sim;
    camada.hidden = !sim;
    if (!sim) return fechar();
    dados = await lerDados(token);                // de novo a cada vez: o orçamento pode ter mudado
    limpar();
    for (const [codigo, p] of Object.entries(dados.publico)) {
      if (!Array.isArray(p.pos)) continue;
      const botao = criar('button', { type: 'button', className: 'marca', textContent: codigo, hidden: true });
      botao.setAttribute('aria-label', `${codigo} · ${p.rotulo}`);
      if (p.manual) botao.classList.add('pendente');
      const m = { codigo, botao, pos: p.pos, manual: p.manual };
      botao.onclick = () => aberto === codigo ? fechar() : abrir(m);
      botao.onpointerenter = botao.onfocus = () => realcar(m);
      botao.onpointerleave = botao.onblur = () => realcar(null);
      camada.append(botao);
      marcas.push(m);
    }
    destaque = new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1),
      new THREE.MeshBasicMaterial({ color: '#ff9a00', transparent: true, opacity: 0.32, depthWrite: false }));
    destaque.visible = false;
    modelo?.grupo.add(destaque);
  }

  chave.onchange = () => { ligar(chave.checked); tela.focus(); };
  addEventListener('keydown', e => { if (e.key === 'Escape') fechar(); });

  return {
    // um modelo foi aberto; doProjeto = é o do projeto, e não um arquivo escolhido pela pessoa
    async modelo(novo, doProjeto) {
      limpar();
      chave.checked = ligado = false;
      camada.hidden = true;
      modelo = novo;
      rotuloDaChave.hidden = true;
      if (!doProjeto) return;
      const { publico } = await lerDados('');
      const lista = Object.values(publico);
      rotuloDaChave.hidden = !(lista.some(p => Array.isArray(p.pos)) && lista.some(p => p.itens.length || p.manual));
      if (!rotuloDaChave.hidden && modelo === novo) { chave.checked = true; await ligar(true); }   // já vem marcado
    },
    // a cada quadro: leva cada marcador para cima do seu móvel na tela
    quadro(camera, naVisita) {
      if (!ligado || !modelo || !marcas.length) return;
      camera.updateMatrixWorld();
      const L = tela.clientWidth, A = tela.clientHeight, visiveis = [];
      for (const m of marcas) {
        const [x, y, w, d, z] = m.pos;
        const alto = m.manual ? ALTURA_SEM_DESENHO : Math.min(z, modelo.altura - 0.35) + 0.12;
        alvo.set(x + w / 2, alto, -(y + d / 2));
        const distancia = camera.position.distanceTo(alvo);
        tmp.copy(alvo).project(camera);
        let ve = tmp.z < 1 && Math.abs(tmp.x) < 1.02 && Math.abs(tmp.y) < 1.02;
        if (ve && naVisita) {                     // some atrás de parede ou porta fechada
          ve = distancia < ALCANCE;
          raio.origin.copy(camera.position);
          raio.direction.copy(alvo).sub(camera.position).normalize();
          const tapa = b => raio.intersectBox(b, batida) && batida.distanceTo(camera.position) < distancia - 0.25;
          if (ve) ve = !modelo.paredes.some(tapa) && !modelo.portas.some(p => !p.aberta && tapa(p.caixa));
        }
        m.botao.hidden = !ve;
        if (ve) visiveis.push({ m, distancia, x: (tmp.x + 1) / 2 * L, y: (1 - tmp.y) / 2 * A });
      }
      visiveis.sort((a, b) => a.distancia - b.distancia);
      const postos = [];
      for (const v of visiveis) {                 // os de trás sobem para não ficar um sobre o outro
        let choque;
        while ((choque = postos.find(p => Math.abs(p.x - v.x) < 42 && Math.abs(p.y - v.y) < 24))) v.y = choque.y - 25;
        postos.push(v);
        v.m.botao.style.transform = `translate(${Math.round(v.x)}px, ${Math.round(v.y)}px) translate(-50%, -50%)`;
        v.m.botao.style.zIndex = String(1000 - postos.length);
      }
    },
  };
}
