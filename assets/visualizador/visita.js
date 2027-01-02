import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { Terreno } from './andar.js';
import { orcamentoNa3d } from './orcamento3d.js';

const $ = s => document.querySelector(s);
const tela = $('#cena');
const TOKEN = $('meta[name=token]').content;

const renderer = new THREE.WebGLRenderer({ canvas: tela, antialias: true, powerPreference: 'high-performance' });
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 0.95;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFShadowMap;

const cena = new THREE.Scene();
cena.background = new THREE.Color('#cfd8e3');

// céu simples para os reflexos (espelho, inox, louça)
{
  const ambiente = new THREE.Scene();
  const geo = new THREE.SphereGeometry(10, 32, 16);
  const cores = [];
  const alto = new THREE.Color('#ffffff'), meio = new THREE.Color('#d8d2c8'), baixo = new THREE.Color('#6e665c');
  for (let i = 0; i < geo.attributes.position.count; i++) {
    const h = geo.attributes.position.getY(i) / 10;
    const c = h > 0 ? meio.clone().lerp(alto, h) : meio.clone().lerp(baixo, -h);
    cores.push(c.r, c.g, c.b);
  }
  geo.setAttribute('color', new THREE.Float32BufferAttribute(cores, 3));
  ambiente.add(new THREE.Mesh(geo, new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.BackSide })));
  cena.environment = new THREE.PMREMGenerator(renderer).fromScene(ambiente).texture;
  cena.environmentIntensity = 0.55;
}
cena.add(new THREE.HemisphereLight('#ffffff', '#8d8272', 0.9));
const sol = new THREE.DirectionalLight('#fff3e2', 1.5);
sol.castShadow = true;
sol.shadow.mapSize.set(2048, 2048);
sol.shadow.bias = -0.0004;
sol.shadow.normalBias = 0.02;
cena.add(sol, sol.target);

const camera = new THREE.PerspectiveCamera(75, 1, 0.03, 200);
const cameraGeral = new THREE.PerspectiveCamera(40, 1, 0.1, 300);
const orbita = new OrbitControls(cameraGeral, tela);
orbita.enabled = false;
orbita.maxPolarAngle = Math.PI * 0.49;

const pessoa = { x: 0, z: 0, giro: 0, inclina: -0.08, altura: 1.6 };
let modo = 'visita', modelo = null;      // modelo = {grupo, terreno, portas, teto, caixa, comodos, mapa}
const orcamento = orcamentoNa3d({ camada: $('#marcas'), chave: $('#orc'), rotuloDaChave: $('#l-orc'), tela, token: TOKEN });

// ------------------------------------------------------------------ materiais
const materiais = fetch('./materiais.json').then(r => r.json());
const imagens = new Map();
function textura(nome) {
  if (!imagens.has(nome)) {
    const t = new THREE.TextureLoader().load('./texturas/' + nome);
    t.wrapS = t.wrapT = THREE.RepeatWrapping;
    t.colorSpace = THREE.SRGBColorSpace;
    t.anisotropy = 8;
    imagens.set(nome, t);
  }
  return imagens.get(nome);
}

function regraDe(cor, tabela) {
  const alvo = [1, 3, 5].map(i => parseInt(cor.slice(i, i + 2), 16));
  for (const [chave, regra] of Object.entries(tabela)) {
    if (chave[0] !== '#') continue;
    if ([1, 3, 5].every((i, k) => Math.abs(parseInt(chave.slice(i, i + 2), 16) - alvo[k]) <= 2)) return regra;
  }
  return null;
}

// UV por projeção de caixa, em metros do mundo (mesma escala das fotos)
function projetar(geo, caixa, passo, veio, desloc) {
  const p = geo.attributes.position, uv = new Float32Array(p.count * 2);
  const a = new THREE.Vector3(), b = new THREE.Vector3(), c = new THREE.Vector3(), n = new THREE.Vector3();
  const longoZ = caixa.max.z - caixa.min.z > caixa.max.x - caixa.min.x;
  const s = 1000 / passo;
  for (let i = 0; i < p.count; i += 3) {
    a.fromBufferAttribute(p, i); b.fromBufferAttribute(p, i + 1); c.fromBufferAttribute(p, i + 2);
    n.subVectors(c, b).cross(a.clone().sub(b));
    const ax = Math.abs(n.x), ay = Math.abs(n.y), az = Math.abs(n.z);
    [a, b, c].forEach((v, k) => {
      let u, w;
      if (ay >= ax && ay >= az) [u, w] = veio && longoZ ? [v.z, v.x] : [v.x, v.z];
      else {
        const h = ax >= az ? v.z : v.x;
        [u, w] = veio === 'v' ? [v.y, h] : [h, v.y];
      }
      uv[(i + k) * 2] = u * s;
      uv[(i + k) * 2 + 1] = w * s + (veio ? desloc : 0);
    });
  }
  geo.setAttribute('uv', new THREE.BufferAttribute(uv, 2));
}

function materialDe(original, tabela) {
  const cor = '#' + original.color.getHexString();
  const regra = regraDe(cor, tabela);
  const vidro = original.transparent || original.opacity < 1 || original.transmission > 0;
  const m = new THREE.MeshStandardMaterial({
    color: regra ? '#ffffff' : original.color,
    map: regra ? textura(regra[0]) : null,
    metalness: original.metalness, roughness: Math.max(original.roughness, regra ? 0.7 : 0.04),
    side: THREE.DoubleSide,
  });
  if (vidro) {
    m.transparent = true;
    m.opacity = original.opacity < 1 ? original.opacity : 0.3;
    m.depthWrite = false;
    m.roughness = 0.05;
  }
  if (cor === '#ffdf8a') { m.emissive.set('#ffca60'); m.emissiveIntensity = 0.9; }
  return { m, regra, vidro, chave: [cor, m.opacity, m.metalness, m.roughness].join('|') };
}

// ------------------------------------------------------------------ montagem do modelo
function nomeDoGrupo(obj, raiz) {
  for (let o = obj; o && o !== raiz; o = o.parent) {
    const nome = o.userData.name || o.name;
    if (/^(Porta |Pisos|Paredes)/i.test(nome)) return nome.replace(/:\d+$/, '').replace(/_\d+$/, '');
  }
  return '';
}

function montar(gltf, tabela, comodos) {
  const raiz = gltf.scene;
  raiz.updateMatrixWorld(true);
  const lotes = new Map(), pecas = [];
  let n = 0;
  raiz.traverse(o => {
    if (!o.isMesh) return;
    const grupo = nomeDoGrupo(o, raiz);
    let geo = o.geometry.clone().applyMatrix4(o.matrixWorld);
    if (geo.index) geo = geo.toNonIndexed();
    if (!geo.attributes.normal) geo.computeVertexNormals();
    geo.computeBoundingBox();
    const caixa = geo.boundingBox;
    const { m, regra, vidro, chave } = materialDe(o.material, tabela);
    for (const nome of Object.keys(geo.attributes))
      if (nome !== 'position' && nome !== 'normal') geo.deleteAttribute(nome);
    if (regra) projetar(geo, caixa, regra[1], regra[2], (n++ % 17) * 0.137);
    else geo.setAttribute('uv', new THREE.BufferAttribute(new Float32Array(geo.attributes.position.count * 2), 2));
    geo.morphAttributes = {};
    const porta = /^Porta /i.test(grupo) ? grupo : '';
    const k = porta + '#' + chave;
    if (!lotes.has(k)) lotes.set(k, { material: m, geos: [], porta, vidro });
    lotes.get(k).geos.push(geo);
    pecas.push({ caixa: caixa.clone(), grupo, porta });
  });
  if (!pecas.length) throw new Error('o arquivo não tem nenhuma peça 3D');

  const grupo = new THREE.Group(), portas = new Map();
  for (const lote of lotes.values()) {
    const malha = new THREE.Mesh(mergeGeometries(lote.geos, false), lote.material);
    malha.castShadow = !lote.vidro;
    malha.receiveShadow = true;
    if (lote.porta) {
      if (!portas.has(lote.porta)) portas.set(lote.porta, { malhas: [], caixa: new THREE.Box3(), aberta: false });
      portas.get(lote.porta).malhas.push(malha);
    }
    grupo.add(malha);
  }

  const caixa = new THREE.Box3(), paredes = new THREE.Box3();
  const obstaculos = [], pisos = [], caixasDeParede = [];
  for (const p of pecas) {
    const b = p.caixa, chao = { x0: b.min.x, z0: b.min.z, x1: b.max.x, z1: b.max.z, y1: b.max.y };
    caixa.union(b);
    if (/^Paredes/i.test(p.grupo)) { paredes.union(b); caixasDeParede.push(b); }
    if (p.porta) { portas.get(p.porta).caixa.union(b); continue; }
    if (/^Pisos/i.test(p.grupo) && b.max.y > -0.03 && b.max.y < 0.05) pisos.push(chao);
    else if (b.max.y > 0.15 && b.min.y < 1.7) obstaculos.push(chao);
  }

  // teto, só visto de dentro
  let teto = null;
  const altura = paredes.isEmpty() ? caixa.max.y : paredes.max.y;
  if (altura >= 2) {
    const t = caixa.getSize(new THREE.Vector3()), c = caixa.getCenter(new THREE.Vector3());
    teto = new THREE.Mesh(new THREE.PlaneGeometry(t.x, t.z),
      new THREE.MeshStandardMaterial({ color: '#efede8', emissive: '#efede8', emissiveIntensity: 0.18, roughness: 1 }));
    teto.rotation.x = Math.PI / 2;
    teto.position.set(c.x, altura - 0.002, c.z);
    grupo.add(teto);
  }
  return { grupo, terreno: new Terreno(obstaculos, pisos), portas: [...portas.values()], teto, caixa,
           altura, comodos, obstaculos, pisos, paredes: caixasDeParede };
}

function abrir(novo, nome) {
  if (modelo) {
    cena.remove(modelo.grupo);
    modelo.grupo.traverse(o => { if (o.isMesh) { o.geometry.dispose(); o.material.dispose(); } });
  }
  modelo = novo;
  cena.add(modelo.grupo);
  const { caixa } = modelo, c = caixa.getCenter(new THREE.Vector3()), t = caixa.getSize(new THREE.Vector3());
  const raio = Math.max(t.x, t.z);

  sol.position.set(c.x + raio * 0.35, raio * 1.6, c.z + raio * 0.25);
  sol.target.position.copy(c);
  Object.assign(sol.shadow.camera, { left: -raio, right: raio, top: raio, bottom: -raio, near: 0.1, far: raio * 4 });
  sol.shadow.camera.updateProjectionMatrix();

  orbita.target.set(c.x, 0.4, c.z);
  cameraGeral.position.set(c.x - raio * 0.55, raio * 1.35, c.z + raio * 1.0);
  orbita.update();

  const corte = $('#corte');
  corte.max = Math.max(1, caixa.max.y + 0.05).toFixed(2);
  corte.value = corte.max;
  cortar();

  // começa no maior cômodo (ou no meio), olhando para o lado mais comprido
  const maior = [...modelo.comodos].sort((a, b) => area(b) - area(a))[0];
  if (maior) irAoComodo(maior);
  else {
    [pessoa.x, pessoa.z] = modelo.terreno.partida(caixa.min.x, caixa.min.z, caixa.max.x, caixa.max.z);
    pessoa.giro = modelo.terreno.vista(pessoa.x, pessoa.z);
  }
  pessoa.inclina = -0.08;

  const barra = $('#comodos');
  barra.replaceChildren(...modelo.comodos.map(cm => {
    const b = document.createElement('button');
    b.textContent = cm.nome;
    b.onclick = () => { trocarModo('visita'); irAoComodo(cm); tela.focus(); };
    return b;
  }));
  barra.hidden = !modelo.comodos.length;
  for (const s of ['#topo', '#mapa']) $(s).hidden = false;
  $('#inicio').hidden = true;
  $('#toque').hidden = !comToque || modo !== 'visita';
  desenharFundoDoMapa();
  document.title = 'Visita virtual - ' + nome;
  tela.focus();
}

const area = c => (c.r[2] - c.r[0]) * (c.r[3] - c.r[1]);
function irAoComodo(c) {
  const [x0, y0, x1, y1] = c.r;                        // projeto.json: y para o norte; no 3D é -z
  [pessoa.x, pessoa.z] = modelo.terreno.partida(x0, -y1, x1, -y0);
  pessoa.giro = modelo.terreno.vista(pessoa.x, pessoa.z);
}

// ------------------------------------------------------------------ carregar arquivos
const aviso = texto => { $('#aviso').textContent = texto; };
async function carregar(url, nome, comodos, doProjeto = false) {
  aviso('Montando o ambiente...');
  const [gltf, tabela] = await Promise.all([new GLTFLoader().loadAsync(url), materiais]);
  abrir(montar(gltf, tabela, comodos), nome);
  trocarModo('geral');                            // abre vendo o imóvel de cima; os botões de cômodo levam à visita
  orcamento.modelo(modelo, doProjeto);
  aviso('');
}

let envio = false;                       // o link público não aceita abrir outros arquivos
async function escolher(arquivos) {
  if (!envio) return;
  const lista = [...arquivos];
  const principal = lista.find(a => /\.(sc|glb)$/i.test(a.name));
  if (!principal) return falha('Selecione um arquivo .sc ou .glb.');
  $('#inicio').hidden = false;
  $('#inicio').classList.toggle('sobre', !!modelo);
  try {
    let comodos = [];
    const projeto = lista.find(a => /\.json$/i.test(a.name));
    if (projeto) {
      comodos = (JSON.parse(await projeto.text()).comodos || [])
        .filter(c => Array.isArray(c.r) && c.r.length === 4 && c.r.every(Number.isFinite));
    }
    if (/\.glb$/i.test(principal.name)) {
      const url = URL.createObjectURL(principal);
      try { await carregar(url, principal.name, comodos); } finally { URL.revokeObjectURL(url); }
      return;
    }
    aviso('Convertendo o arquivo do SolidCraft (alguns segundos)...');
    const r = await fetch('./converter', { method: 'POST', headers: { 'X-Token': TOKEN }, body: principal });
    const dados = await r.json().catch(() => ({ erro: 'resposta ' + r.status }));
    if (!r.ok) throw new Error(dados.erro);
    await carregar('./modelo/' + dados.id + '.glb', principal.name, comodos.length ? comodos : dados.comodos);
  } catch (e) {
    falha('Não consegui abrir: ' + e.message);
  }
}
function falha(texto) {
  $('#inicio').hidden = false;
  $('#inicio').classList.toggle('sobre', !!modelo);
  aviso(texto);
  if (modelo) setTimeout(() => { $('#inicio').hidden = true; }, 5000);
}

for (const campo of document.querySelectorAll('.arquivo'))
  campo.onchange = () => { escolher(campo.files).finally(() => { campo.value = ''; }); };
addEventListener('dragover', e => e.preventDefault());
addEventListener('drop', e => { e.preventDefault(); escolher(e.dataTransfer.files); });

// ------------------------------------------------------------------ controles
const teclas = new Set();
addEventListener('keydown', e => {
  if (!modelo || e.ctrlKey || e.metaKey || e.altKey) return;
  if (e.target.tagName === 'INPUT' && e.target.type === 'range' && e.code.startsWith('Arrow')) e.preventDefault();
  if (/^(Arrow|Key[WASDQE]|Shift)/.test(e.code)) { teclas.add(e.code); if (e.code.startsWith('Arrow')) e.preventDefault(); }
});
addEventListener('keyup', e => teclas.delete(e.code));
addEventListener('blur', () => teclas.clear());

let arrasto = null;
tela.addEventListener('pointerdown', e => {
  if (modo !== 'visita') return;
  arrasto = [e.clientX, e.clientY];
  tela.setPointerCapture(e.pointerId);
  tela.focus();
});
tela.addEventListener('pointermove', e => {
  if (!arrasto || modo !== 'visita') return;
  pessoa.giro += (e.clientX - arrasto[0]) * 0.0045;
  pessoa.inclina = THREE.MathUtils.clamp(pessoa.inclina + (e.clientY - arrasto[1]) * 0.0045, -1.45, 1.45);
  arrasto = [e.clientX, e.clientY];
});
for (const fim of ['pointerup', 'pointercancel']) tela.addEventListener(fim, () => { arrasto = null; });
tela.addEventListener('wheel', e => {
  if (modo === 'visita' && modelo) { e.preventDefault(); mudarAltura(pessoa.altura - Math.sign(e.deltaY) * 0.05); }
}, { passive: false });

function mudarAltura(v) {
  pessoa.altura = THREE.MathUtils.clamp(v, 0.5, 2.3);
  $('#altura').value = pessoa.altura;
  $('#altura-v').textContent = pessoa.altura.toFixed(2).replace('.', ',') + ' m';
}
$('#altura').oninput = e => mudarAltura(+e.target.value);
$('#fov').oninput = e => { camera.fov = +e.target.value; camera.updateProjectionMatrix(); };
function cortar() {
  const c = $('#corte'), v = +c.value, inteiro = v >= +c.max - 0.06;
  $('#corte-v').textContent = inteiro ? 'inteiras' : v.toFixed(2).replace('.', ',') + ' m';
  renderer.clippingPlanes = modo === 'geral' && !inteiro ? [new THREE.Plane(new THREE.Vector3(0, -1, 0), v)] : [];
}
$('#corte').oninput = cortar;
function trocarModo(novo) {
  modo = novo;
  orbita.enabled = novo === 'geral';
  teclas.clear();
  $('#m-visita').classList.toggle('ativo', novo === 'visita');
  $('#m-geral').classList.toggle('ativo', novo === 'geral');
  for (const e of document.querySelectorAll('.so-visita')) e.hidden = novo !== 'visita';
  for (const e of document.querySelectorAll('.so-geral')) e.hidden = novo !== 'geral';
  $('#toque').hidden = !comToque || novo !== 'visita';
  cortar();
  mostrarAjuda();
}
$('#m-visita').onclick = () => { trocarModo('visita'); tela.focus(); };
$('#m-geral').onclick = () => trocarModo('geral');
// tutorial: aparece sozinho até a pessoa fechar (o navegador lembra); "Ajuda" abre e fecha
function lembrar(fechado) { try { localStorage.setItem('ajuda-fechada', fechado ? '1' : ''); } catch { /* sem armazenamento */ } }
let ajudaFechada = false;
try { ajudaFechada = localStorage.getItem('ajuda-fechada') === '1'; } catch { /* sem armazenamento */ }
function mostrarAjuda() {
  const com = matchMedia('(pointer: coarse)').matches ? 'toque' : 'mouse';
  for (const d of document.querySelectorAll('#ajuda dl')) d.hidden = d.dataset.modo !== modo || d.dataset.com !== com;
  $('#ajuda-titulo').textContent = modo === 'geral' ? 'Como navegar: visão geral' : 'Como navegar: visita';
  $('#ajuda').style.top = $('#topo').offsetHeight + 18 + 'px';
  $('#ajuda').hidden = ajudaFechada || !modelo;
}
function ajuda(fechada) { ajudaFechada = fechada; lembrar(fechada); mostrarAjuda(); tela.focus(); }
$('#b-ajuda').onclick = () => ajuda(!ajudaFechada);
$('#ajuda-fechar').onclick = () => ajuda(true);
addEventListener('resize', mostrarAjuda);
function leve(sim) {
  $('#leve').checked = sim;
  sol.castShadow = !sim;
  renderer.setPixelRatio(sim ? Math.min(devicePixelRatio, 1) * 0.75 : Math.min(devicePixelRatio, 1.5));
  redimensionar();
}
$('#leve').onchange = e => leve(e.target.checked);

// ------------------------------------------------------------------ mini-mapa
const mapa = $('#mapa canvas'), pincel = mapa.getContext('2d');
const fundo = document.createElement('canvas');
let escala = 1, origem = [0, 0];
const noMapa = (x, z) => [(x - origem[0]) * escala, (z - origem[1]) * escala];

function desenharFundoDoMapa() {
  const { caixa, obstaculos, pisos } = modelo;
  const t = caixa.getSize(new THREE.Vector3());
  escala = 200 / Math.max(t.x, t.z);
  mapa.width = fundo.width = Math.ceil(t.x * escala);
  mapa.height = fundo.height = Math.ceil(t.z * escala);
  origem = [caixa.min.x, caixa.min.z];
  const f = fundo.getContext('2d');
  for (const [lista, cor] of [[pisos, '#8d857a'], [obstaculos, '#e9e6e0']]) {
    f.fillStyle = cor;
    for (const b of lista) f.fillRect(...noMapa(b.x0, b.z0), (b.x1 - b.x0) * escala, (b.z1 - b.z0) * escala);
  }
}

function desenharMapa() {
  pincel.clearRect(0, 0, mapa.width, mapa.height);
  pincel.drawImage(fundo, 0, 0);
  const [x, y] = noMapa(pessoa.x, pessoa.z);
  const a = Math.atan2(-Math.cos(pessoa.giro), -Math.sin(pessoa.giro));
  pincel.fillStyle = 'rgba(64,156,255,.35)';
  pincel.beginPath(); pincel.moveTo(x, y); pincel.arc(x, y, 30, a - 0.6, a + 0.6); pincel.fill();
  pincel.fillStyle = '#2f8cff';
  pincel.beginPath(); pincel.arc(x, y, 5, 0, Math.PI * 2); pincel.fill();
}
mapa.onclick = e => {
  const r = mapa.getBoundingClientRect();
  const x = origem[0] + (e.clientX - r.left) * (mapa.width / r.width) / escala;
  const z = origem[1] + (e.clientY - r.top) * (mapa.height / r.height) / escala;
  [pessoa.x, pessoa.z] = modelo.terreno.perto(x, z);
  trocarModo('visita');
  tela.focus();
};

// ------------------------------------------------------------------ laço
function redimensionar() {
  renderer.setSize(innerWidth, innerHeight, false);
  for (const c of [camera, cameraGeral]) { c.aspect = innerWidth / innerHeight; c.updateProjectionMatrix(); }
}
addEventListener('resize', redimensionar);

function passo(dt) {
  const tecla = (...c) => c.some(k => teclas.has(k));
  pessoa.giro += (tecla('ArrowLeft') - tecla('ArrowRight')) * 1.9 * dt;
  if (tecla('KeyQ')) mudarAltura(pessoa.altura - 0.8 * dt);
  if (tecla('KeyE')) mudarAltura(pessoa.altura + 0.8 * dt);
  const frente = tecla('KeyW', 'ArrowUp') - tecla('KeyS', 'ArrowDown');
  const lado = tecla('KeyD') - tecla('KeyA');
  if (!frente && !lado) return;
  const v = (tecla('ShiftLeft', 'ShiftRight') ? 2.6 : 1.3) * dt / Math.hypot(frente, lado);
  const s = Math.sin(pessoa.giro), c = Math.cos(pessoa.giro);
  andar((-s * frente + c * lado) * v, (-c * frente - s * lado) * v);
}
function andar(dx, dz) {
  if ($('#colisao').checked) [pessoa.x, pessoa.z] = modelo.terreno.andar(pessoa.x, pessoa.z, dx, dz);
  else { pessoa.x += dx; pessoa.z += dz; }
}

const ponto = new THREE.Vector3();
function portas() {
  for (const p of modelo.portas) {
    const perto = modo === 'visita' && p.caixa.distanceToPoint(ponto.set(pessoa.x, 1, pessoa.z)) < 0.75;
    if (perto !== p.aberta) {
      p.aberta = perto;
      for (const m of p.malhas) m.visible = !perto;
    }
  }
}

let antes = performance.now(), quadros = 0, desde = antes, fps = 0, lentos = 0, jaAliviou = false;
function quadro(agora) {
  const dt = Math.min((agora - antes) / 1000, 0.1);
  antes = agora;
  if (!modelo) return;
  if (modo === 'visita') {
    passo(dt);
    camera.position.set(pessoa.x, pessoa.altura, pessoa.z);
    camera.rotation.set(pessoa.inclina, pessoa.giro, 0, 'YXZ');
  } else orbita.update();
  portas();
  if (modelo.teto) modelo.teto.visible = modo === 'visita' && pessoa.altura < modelo.altura;
  renderer.render(cena, modo === 'visita' ? camera : cameraGeral);
  orcamento.quadro(modo === 'visita' ? camera : cameraGeral, modo === 'visita');
  desenharMapa();

  quadros++;
  if (agora - desde >= 1000) {
    fps = Math.round(quadros * 1000 / (agora - desde));
    lentos = fps >= 4 && fps < 24 && !document.hidden ? lentos + 1 : 0;     // ~1 fps = aba em segundo plano
    if (lentos >= 4 && !jaAliviou) { jaAliviou = true; leve(true); }     // máquina fraca: alivia uma vez
    quadros = 0; desde = agora;
  }
}

leve(false);
renderer.setAnimationLoop(quadro);

// para conferência pelo console
// tempo real de desenho, sem depender do ritmo do navegador
function medir(n = 30) {
  const gl = renderer.getContext(), px = new Uint8Array(4), t = performance.now();
  for (let i = 0; i < n; i++) {
    renderer.render(cena, modo === 'visita' ? camera : cameraGeral);
    gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
  }
  return (performance.now() - t) / n;
}
window.visita = { pessoa, andar, medir, get modelo() { return modelo; }, get fps() { return fps; },
                  get chamadas() { return renderer.info.render.calls; },
                  get triangulos() { return renderer.info.render.triangles; } };

// botões de andar na tela, para celular e tablet
const comToque = matchMedia('(pointer: coarse)').matches;
for (const b of document.querySelectorAll('#toque button')) {
  const tecla = b.dataset.tecla;
  b.addEventListener('pointerdown', e => { e.preventDefault(); b.setPointerCapture(e.pointerId); teclas.add(tecla); });
  for (const fim of ['pointerup', 'pointercancel', 'lostpointercapture']) b.addEventListener(fim, () => teclas.delete(tecla));
  b.addEventListener('contextmenu', e => e.preventDefault());
}

fetch('./inicial').then(r => r.json()).then(i => {
  envio = i.envio;
  for (const e of document.querySelectorAll('.envio')) e.hidden = !envio;
  for (const e of document.querySelectorAll('.fotos')) e.hidden = !i.galeria;
  if (i.id) return carregar('./modelo/' + i.id + '.glb', i.nome, i.comodos, true);
  aviso(i.galeria ? 'A planta 3D deste projeto ainda não foi gerada. Quando ficar pronta, aparece aqui sozinha.' : '');
}).catch(e => falha('Não consegui abrir: ' + e.message));
