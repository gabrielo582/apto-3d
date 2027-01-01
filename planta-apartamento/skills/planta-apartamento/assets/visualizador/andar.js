// Onde a pessoa pode ficar: caixas 2D (no chão: x e z) dos obstáculos e do piso.
// meio corpo por altura, em metros: pernas com 26 cm de largura, quadril com 30, tronco com 34
const FAIXAS = [{ ate: 0.5, raio: 0.13 }, { ate: 1.0, raio: 0.15 }, { ate: Infinity, raio: 0.17 }];
export const RAIO = 0.17;                 // o maior: usado na grade e nas buscas
// um obstáculo vale pela faixa mais larga que ele alcança (quem não informa altura conta como parede)
const raioDe = b => FAIXAS.find(f => (b.y1 ?? Infinity) <= f.ate).raio;
const CELULA = 0.5;

export class Terreno {
  constructor(obstaculos, pisos) {       // cada item: {x0, z0, x1, z1} e, nos obstáculos, y1 (topo)
    this.pisos = pisos;
    this.grade = new Map();
    for (const b of obstaculos)
      for (let i = Math.floor((b.x0 - RAIO) / CELULA); i <= Math.floor((b.x1 + RAIO) / CELULA); i++)
        for (let j = Math.floor((b.z0 - RAIO) / CELULA); j <= Math.floor((b.z1 + RAIO) / CELULA); j++) {
          const k = i + ',' + j;
          if (!this.grade.has(k)) this.grade.set(k, []);
          this.grade.get(k).push(b);
        }
  }

  temPiso(x, z) {
    return !this.pisos.length || this.pisos.some(p => x >= p.x0 && x <= p.x1 && z >= p.z0 && z <= p.z1);
  }

  // quanto o corpo, em (x, z), está enfiado nas coisas (0 = livre)
  aperto(x, z) {
    let soma = 0;
    for (const b of this.grade.get(Math.floor(x / CELULA) + ',' + Math.floor(z / CELULA)) || []) {
      const dx = x - Math.max(b.x0, Math.min(x, b.x1));
      const dz = z - Math.max(b.z0, Math.min(z, b.z1));
      const d = Math.hypot(dx, dz), r = raioDe(b);
      if (d < r - 1e-6) soma += r - d;
    }
    return soma;
  }

  livre(x, z) {
    return this.temPiso(x, z) && this.aperto(x, z) === 0;
  }

  // anda de (x, z) por (dx, dz), deslizando ao longo do que encontrar; devolve a posição final
  andar(x, z, dx, dz) {
    const n = Math.max(1, Math.ceil(Math.hypot(dx, dz) / 0.07));
    const pode = (nx, nz) => {
      if (!this.temPiso(nx, nz)) return false;
      const depois = this.aperto(nx, nz);
      return depois === 0 || depois < this.aperto(x, z);      // quem começou preso consegue sair
    };
    for (let i = 0; i < n; i++) {
      if (pode(x + dx / n, z + dz / n)) { x += dx / n; z += dz / n; continue; }
      if (pode(x + dx / n, z)) x += dx / n;
      if (pode(x, z + dz / n)) z += dz / n;
    }
    return [x, z];
  }

  // quantos metros dá para andar em linha reta a partir de (x, z) no rumo `giro`
  alcance(x, z, giro) {
    let d = 0;
    while (d < 12 && this.livre(x - Math.sin(giro) * (d + 0.15), z - Math.cos(giro) * (d + 0.15))) d += 0.15;
    return d;
  }

  // o rumo com mais espaço à frente
  vista(x, z) {
    let melhor = 0, maior = -1;
    for (let i = 0; i < 16; i++) {
      const giro = (i / 16) * Math.PI * 2;
      const d = [-0.3, 0, 0.3].reduce((s, a) => s + this.alcance(x, z, giro + a), 0);
      if (d > maior) { maior = d; melhor = giro; }
    }
    return melhor;
  }

  // ponto de partida: onde se enxerga mais longe (procurado numa grade sobre a área)
  partida(x0, z0, x1, z1) {
    let melhor = null, maior = -1;
    for (let x = x0 + 0.15; x < x1; x += 0.25)
      for (let z = z0 + 0.15; z < z1; z += 0.25) {
        if (!this.livre(x, z)) continue;
        let soma = 0;
        for (let i = 0; i < 8; i++) soma += Math.min(this.alcance(x, z, (i / 8) * Math.PI * 2), 4);
        if (soma > maior) { maior = soma; melhor = [x, z]; }
      }
    return melhor || this.perto((x0 + x1) / 2, (z0 + z1) / 2);
  }

  // lugar livre mais perto de (x, z)
  perto(x, z) {
    for (let r = 0; r <= 6; r += 0.1) {
      const passos = r ? Math.ceil(r * 40) : 1;
      for (let i = 0; i < passos; i++) {
        const a = (i / passos) * Math.PI * 2, px = x + r * Math.cos(a), pz = z + r * Math.sin(a);
        if (this.livre(px, pz)) return [px, pz];
      }
    }
    return [x, z];
  }
}
