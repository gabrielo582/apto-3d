// Coletor de preços para rodar NA PÁGINA da própria loja, pela ferramenta de JavaScript do navegador.
// 1) navegue até a loja; 2) execute este arquivo inteiro; 3) window.__coletar('leroy' | 'magalu', [buscas]);
// 4) consulte window.__andamento() até terminar; 5) leia window.__ler(inicio, fim).
// Só lê páginas públicas (GET). Para sozinho se a loja bloquear (403/429/503): não insista.
(() => {
  const espera = ms => new Promise(r => setTimeout(r, ms));
  const pagina = async u => {
    const r = await fetch(u);
    return { status: r.status, doc: new DOMParser().parseFromString(await r.text(), 'text/html') };
  };
  const produtoLD = doc => [...doc.querySelectorAll('script[type="application/ld+json"]')]
    .map(s => { try { return JSON.parse(s.textContent) } catch { return null } })
    .flat().find(o => o && o['@type'] === 'Product');

  const LOJAS = {
    leroy: {
      host: 'leroymerlin.com.br',
      // a busca é montada no navegador: carrega num iframe escondido da mesma origem e junta os links
      async links(q, n) {
        const f = document.createElement('iframe');
        f.style.cssText = 'position:fixed;left:-3000px;width:1200px;height:900px';
        f.src = '/search?term=' + encodeURIComponent(q);
        document.body.appendChild(f);
        let l = [];
        for (let i = 0; i < 30 && l.length < n; i++) {
          await espera(500);
          try {
            l = [...new Set([...f.contentDocument.querySelectorAll('a[href]')]
              .map(a => a.href.split('?')[0].split('#')[0]).filter(h => /_\d{6,}$/.test(h)))];
          } catch { }
        }
        f.remove();
        return l.slice(0, n);
      },
    },
    magalu: {
      host: 'magazineluiza.com.br',
      async links(q, n) {
        const b = await pagina('/busca/' + encodeURIComponent(q).replace(/%20/g, '+') + '/');
        if (b.status !== 200) throw new Error('bloqueio ' + b.status);
        return [...new Set([...b.doc.querySelectorAll('a[href*="/p/"]')]
          .map(a => new URL(a.getAttribute('href'), location.origin).href.split('?')[0]))].slice(0, n);
      },
    },
  };

  window.__coletar = (loja, buscas, n = 3) => {
    const L = LOJAS[loja];
    if (!location.hostname.endsWith(L.host)) return 'navegue até ' + L.host + ' antes';
    window.__res = window.__res || {};
    window.__estado = { total: buscas.length, feitas: 0, bloqueio: null, fim: false };
    const fila = [...buscas];
    const trabalhador = async () => {
      while (fila.length && !window.__estado.bloqueio) {
        const q = fila.shift();
        try {
          const links = await L.links(q, n);
          const achados = [];
          for (const u of links) {
            const p = await pagina(u);
            if ([403, 429, 503].includes(p.status)) throw new Error('bloqueio ' + p.status);
            const j = produtoLD(p.doc);
            const o = [].concat(j?.offers || [])[0] || {};
            const vista = p.doc.body.textContent.match(/R\$\s?([\d.]+,\d{2})(\/m²)?\s?à vista/);
            const preco = vista ? Number(vista[1].replace(/\./g, '').replace(',', '.')) : Number(o.price ?? o.lowPrice);
            if (preco > 0) achados.push({ nome: (p.doc.querySelector('h1')?.textContent || j?.name || '').trim(), preco, url: u });
          }
          window.__res[loja + ' | ' + q] = achados;
        } catch (e) {
          if (String(e).includes('bloqueio')) window.__estado.bloqueio = String(e);
          else window.__res[loja + ' | ' + q] = [];
        }
        window.__estado.feitas++;
        await espera(600);
      }
    };
    Promise.all([trabalhador(), trabalhador()]).then(() => window.__estado.fim = true);
    return 'coletando ' + buscas.length + ' buscas';
  };
  window.__andamento = () => JSON.stringify(window.__estado);
  // texto curto, para caber na resposta da ferramenta; a url inteira sai com window.__res[chave][n].url
  window.__ler = (a = 0, b = 20) => Object.entries(window.__res || {}).slice(a, b).map(([q, l]) =>
    '## ' + q + '\n' + l.map((x, i) => i + ' | ' + x.nome.slice(0, 80) + ' | ' + x.preco + ' | ' + x.url).join('\n'));
  return 'coletor pronto';
})();
