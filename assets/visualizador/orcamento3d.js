// Pontos dentro da visita 3D, em camadas que a pessoa escolhe: orçamento (P01...) sobre os móveis, e os planos de
// elétrica (E), iluminação (L) e climatização (C). Cada marcador abre um cartão.
// Os planos vêm de ./planos (o mesmo da aba Ambientes); a edição deles é nessa aba.
// É só uma camada da página: o modelo 3D não é alterado.
// Dados: ./orcamento (lugar das peças e, de cada item, só nome, quantidade e valor, o mesmo do site público).
// No computador da pessoa, ../api/orcamento acrescenta produtos, lojas, preços e datas.
import * as THREE from 'three';

const ALTURA_SEM_DESENHO = 1.0;      // ponto marcado pela pessoa, ainda sem móvel
const ALCANCE = 9;                   // metros: mais longe que isso o marcador some na visita
const LETRA = { eletrica: 'E', iluminacao: 'L', climatizacao: 'C' };
const PLANO = { eletrica: 'Elétrica', iluminacao: 'Iluminação', climatizacao: 'Climatização' };
const metros = v => v.toFixed(2).replace('.', ',') + ' m';

const lerPlanos = () => fetch('./planos').then(r => r.ok ? r.json() : {}).catch(() => ({}));

// o que o cartão de um ponto de instalação mostra
function fichaDoPonto(p, tipos) {
  const nome = tipos[p.plano]?.[p.tipo]?.[0] || p.tipo;
  const energia = p.plano === 'eletrica' && ['tomada', 'chuveiro', 'quadro'].includes(p.tipo);
  return [nome, [
    p.comodo,
    p.altura == null ? 'no teto' : p.altura === 0 ? 'no chão' : 'a ' + metros(p.altura) + ' do piso',
    p.quantidade > 1 ? p.quantidade + ' unidades' : '',
    energia ? (p.tensao_v ? p.tensao_v + ' V' : 'tensão a confirmar') : '',
    p.tipo === 'tomada' ? (p.corrente_a ? p.corrente_a + ' A' : 'corrente a confirmar') : '',
    p.potencia_w ? p.potencia_w + ' W' : '', p.fluxo_lm ? p.fluxo_lm + ' lm' : '',
    p.temperatura_k ? p.temperatura_k + ' K' : '', p.comando ? 'comando: ' + p.comando : '',
    p.situacao === 'existente' ? 'já vem no imóvel' : 'novo'].filter(Boolean), p.descricao];
}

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

export function orcamentoNa3d({ camada, menu, tela, token }) {
  const caixas = [...menu.querySelectorAll('input')], nenhum = caixas.find(c => c.value === 'nenhum');
  const escolhidas = () => nenhum.checked ? [] : caixas.filter(c => c.checked && c !== nenhum && !c.disabled).map(c => c.value);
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
    const [x, y, w, d, z] = m.pos;
    if (m.ponto) {
      destaque.position.set(x, alturaDe(m), -y);
      destaque.scale.set(0.16, 0.16, 0.16);
      return;
    }
    const alto = Math.max(z, 0.03);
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

  const alturaDe = m => m.ponto ? (m.ponto.altura ?? (modelo?.altura ?? 2.4) - 0.12)
    : m.manual ? ALTURA_SEM_DESENHO : Math.min(m.pos[4], modelo.altura - 0.35) + 0.12;

  function mostrarCartao(m) {
    cartao.setAttribute('role', 'dialog');
    document.body.append(cartao);
    const r = m.botao.getBoundingClientRect(), c = cartao.getBoundingClientRect();
    const direita = r.right + 12 + c.width < innerWidth;
    cartao.style.left = Math.max(8, Math.min(direita ? r.right + 12 : r.left - c.width - 12, innerWidth - c.width - 8)) + 'px';
    cartao.style.top = Math.max(60, Math.min(r.top - 30, innerHeight - c.height - 8)) + 'px';
    realcar(m);
  }

  function cabecalho(codigo, titulo) {
    const fechador = criar('button', { type: 'button', textContent: '×', onclick: () => { fechar(); tela.focus(); } });
    fechador.setAttribute('aria-label', 'Fechar');
    return criar('header', {}, criar('b', { textContent: codigo }), criar('span', { textContent: titulo }), fechador);
  }

  function abrir(m) {
    fechar();
    aberto = m.codigo;
    m.botao.classList.add('ativo');
    if (m.ponto) {
      const [nome, linhas, descricao] = fichaDoPonto(m.ponto, dados.planos.tipos);
      cartao = criar('div', { id: 'cartao3d', className: 'painel' }, cabecalho(m.codigo, PLANO[m.ponto.plano]),
        criar('section', {}, criar('strong', { textContent: nome }), ...linhas.map(l => criar('div', { textContent: l })),
          descricao ? criar('small', { textContent: descricao }) : null),
        token ? criar('section', {}, criar('small', { textContent: 'Para editar, use a aba Ambientes.' })) : null);
      return mostrarCartao(m);
    }
    const itens = itensDe(m.codigo, dados);
    cartao = criar('div', { id: 'cartao3d', className: 'painel' },
      cabecalho(m.codigo, dados.publico[m.codigo].rotulo),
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
    mostrarCartao(m);
  }

  function marcador(m, rotulo, classe) {
    const botao = criar('button', { type: 'button', className: 'marca ' + classe, textContent: m.codigo, hidden: true });
    botao.setAttribute('aria-label', `${m.codigo} · ${rotulo}`);
    m.botao = botao;
    botao.onclick = () => aberto === m.codigo ? fechar() : abrir(m);
    botao.onpointerenter = botao.onfocus = () => realcar(m);
    botao.onpointerleave = botao.onblur = () => realcar(null);
    camada.append(botao);
    marcas.push(m);
  }

  let pedido = 0;
  async function mostrar() {
    const quais = escolhidas(), vez = ++pedido;
    ligado = quais.length > 0;
    camada.hidden = !ligado;
    if (!ligado) return limpar();
    const [orcamento, planos] = await Promise.all([lerDados(token), lerPlanos()]);   // de novo a cada vez: pode ter mudado
    if (vez !== pedido) return;                   // a pessoa já mudou a seleção
    dados = { ...orcamento, planos };
    limpar();
    if (quais.includes('orcamento')) for (const [codigo, p] of Object.entries(dados.publico))
      if (Array.isArray(p.pos)) marcador({ codigo, pos: p.pos, manual: p.manual }, p.rotulo, p.manual ? 'pendente' : '');
    for (const plano of Object.keys(LETRA)) {
      if (!quais.includes(plano)) continue;
      // a numeração é a mesma da tabela da aba Ambientes
      (planos.pontos || []).filter(p => p.plano === plano).forEach((p, i) =>
        marcador({ codigo: LETRA[plano] + (i + 1), pos: [p.x, p.y, 0, 0, 0], ponto: p },
                 fichaDoPonto(p, planos.tipos)[0], plano));
    }
    destaque = new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1),
      new THREE.MeshBasicMaterial({ color: '#ff9a00', transparent: true, opacity: 0.32, depthWrite: false }));
    destaque.visible = false;
    modelo?.grupo.add(destaque);
  }

  function resumir() {
    for (const c of caixas) if (c !== nenhum && nenhum.checked) c.checked = false;
    for (const c of caixas) if (c !== nenhum) c.disabled = nenhum.checked || c.dataset.vazio === 'sim';
    const nomes = { orcamento: 'Orçamento', ...PLANO }, quais = escolhidas();
    menu.querySelector('summary').textContent = quais.length > 1 ? `Pontos: ${quais.length} camadas`
      : 'Pontos: ' + (quais.length ? nomes[quais[0]] : 'nenhum');
  }
  for (const c of caixas) c.onchange = () => {
    if (c !== nenhum && c.checked) nenhum.checked = false;
    resumir();
    mostrar();
  };
  addEventListener('keydown', e => { if (e.key === 'Escape') { fechar(); menu.open = false; } });
  addEventListener('pointerdown', e => { if (menu.open && !menu.contains(e.target)) menu.open = false; });

  return {
    // um modelo foi aberto; doProjeto = é o do projeto, e não um arquivo escolhido pela pessoa
    async modelo(novo, doProjeto) {
      limpar();
      ligado = false;
      camada.hidden = true;
      modelo = novo;
      menu.hidden = true;
      if (!doProjeto) return;
      const [{ publico }, planos] = await Promise.all([lerDados(''), lerPlanos()]);
      if (modelo !== novo) return;
      const lista = Object.values(publico);
      const tem = { orcamento: lista.some(p => Array.isArray(p.pos)) && lista.some(p => p.itens.length || p.manual) };
      for (const plano of Object.keys(LETRA)) tem[plano] = (planos.pontos || []).some(p => p.plano === plano);
      for (const c of caixas) if (c !== nenhum) {
        c.dataset.vazio = tem[c.value] ? 'nao' : 'sim';
        c.checked = c.value === 'orcamento' && tem.orcamento;          // o orçamento já vem marcado
      }
      nenhum.checked = false;
      menu.hidden = !Object.values(tem).some(Boolean);
      resumir();
      await mostrar();
    },
    // a cada quadro: leva cada marcador para cima do seu móvel na tela
    quadro(camera, naVisita) {
      if (!ligado || !modelo || !marcas.length) return;
      camera.updateMatrixWorld();
      const L = tela.clientWidth, A = tela.clientHeight, visiveis = [];
      for (const m of marcas) {
        const [x, y, w, d] = m.pos;
        alvo.set(x + w / 2, alturaDe(m), -(y + d / 2));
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
