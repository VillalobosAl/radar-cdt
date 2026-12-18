'use strict';
/* ---------- utilidades ---------- */
const $ = s => document.querySelector(s);
const C = { vivo: '#1769d4', naranja: '#d9730d', verde: '#12a07a', gris: '#8a94a3', linea: '#e3e8ef', tinta: '#162233', tinta2: '#5a6777' };
// Crea elementos con texto seguro: los nombres vienen de archivos externos y nunca se interpretan como HTML.
function h(tag, p, ...hijos) {
  const [t, ...cl] = tag.split('.'), e = document.createElement(t || 'div');
  if (cl.length) e.className = cl.join(' ');
  for (const [k, v] of Object.entries(p || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (k === 'style') e.style.cssText = v;
    else if (k in e && k !== 'list') e[k] = v;
    else e.setAttribute(k, v);
  }
  e.append(...hijos.flat(9).filter(x => x != null && x !== false));
  return e;
}
const nf = (x, d = 2) => x == null ? '–' : x.toLocaleString('es-CO', { minimumFractionDigits: d, maximumFractionDigits: d });
const pct = (x, d = 2) => x == null ? '–' : nf(x, d) + ' %';
const pesos = x => '$\u00a0' + nf(x, 0);
// Montos en millones de pesos, en la escala que se lee mejor.
const monto = m => m == null ? '–' : m >= 1e6 ? `$ ${nf(m / 1e6)} billones` : m >= 1000 ? `$ ${nf(m / 1000, m >= 1e5 ? 0 : 1)} mil M` : `$ ${nf(m, 0)} M`;
const aFecha = s => new Date(s.slice(0, 10) + 'T12:00');
const fch = (s, o = { day: 'numeric', month: 'short', year: 'numeric' }) => !s ? '–' : o.month === 'short' ? aFecha(s).toLocaleDateString('es-CO', o).replace(/ de /g, ' ') : aFecha(s).toLocaleDateString('es-CO', o);
const rangoVence = (a, b) => !a ? '–' : !b ? `Desde ${fch(a)}` : a === b ? fch(a) : `${fch(a)} a ${fch(b)}`;
const iso = d => new Date(d - d.getTimezoneOffset() * 6e4).toISOString().slice(0, 10);
const menos = (s, dias) => { const d = aFecha(s); d.setDate(d.getDate() - dias); return iso(d); };
const qs = o => new URLSearchParams(Object.entries(o).filter(([, v]) => v !== '' && v != null)).toString();
async function api(ruta, op) {
  let r;
  try { r = await fetch('/api/' + ruta, op); } catch { throw Error('La aplicación no responde. Ábrela de nuevo.'); }
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw Error(j.error || 'No se pudo completar la consulta.');
  return j;
}
function avisar(t) { const a = $('#aviso'); a.textContent = t; a.classList.add('ver'); clearTimeout(avisar.t); avisar.t = setTimeout(() => a.classList.remove('ver'), 4200); }
const espera = (f, ms = 350) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => f(...a), ms); }; };

/* ---------- piezas ---------- */
const chips = (ops, actual, al, nombre) => h('div.chips', { role: 'group', 'aria-label': nombre }, ops.map(([v, t]) =>
  h('button.chip', { type: 'button', 'aria-pressed': String(v === actual), onclick: () => al(v) }, t)));
const campo = (t, e, cl = '') => h('label.campo' + cl, null, t, e);
const selec = (ops, v, al) => { const s = h('select', { onchange: e => al(e.target.value) }, ops.map(([k, t]) => h('option', { value: k }, t))); s.value = v ?? ''; return s; };
const delta = (a, b, txt) => {
  if (a == null || b == null) return null;
  const d = a - b, c = Math.abs(d) < .005 ? '' : d > 0 ? 's' : 'b';
  return h('span.delta' + (c && '.' + c), null, `${c === 's' ? '▲ ' : c === 'b' ? '▼ ' : ''}${nf(Math.abs(d))} pp ${txt}`);
};
const carta = (tit, nota, ...r) => h('section.carta', null, h('div.cab', null, h('div', null, h('h2', null, tit), nota && h('p.nota', null, nota))), r);
function tabla(cols, filas, op = {}) {
  return h('div.tabla', null, h('table', null,
    h('thead', null, h('tr', null, cols.map(c => h('th' + (c.n ? '.n' : ''), null, c.t)))),
    h('tbody', null, filas.map(f => h('tr' + (op.clase ? op.clase(f) : ''), op.toca ? { onclick: () => op.toca(f), tabIndex: 0, onkeydown: e => e.key === 'Enter' && op.toca(f) } : null,
      cols.map(c => h('td' + (c.n ? '.n' : ''), null, c.v(f))))))));
}
const barras = (xs, nombre, der, sub, val, color) => { const mx = Math.max(...xs.map(val), 1e-9); return h('div.lista', null, xs.map(x => h('div.item', null, h('strong', null, nombre(x)), h('strong.der', null, der(x)),
  h('span.nota', null, sub(x)[0]), h('span.nota.der', null, sub(x)[1]), h('div.barra', null, h('i', { style: `width:${val(x) / mx * 100}%;${color ? 'background:' + color(x) : ''}` }))))); };

/* ---------- gráficos ---------- */
const vivos = new Set();
function graf(op, alto = 300, clic) {
  const e = h('div.graf', { style: `height:${alto}px`, role: 'img', 'aria-label': op.desc || 'Gráfico' });
  requestAnimationFrame(() => {
    if (!e.isConnected) return;
    const g = echarts.init(e, null, { locale: 'ES' }); g.setOption(op); vivos.add(g);
    if (clic) g.on('click', clic);
  });
  return e;
}
addEventListener('resize', espera(() => vivos.forEach(g => g.resize()), 120));
const eje = { axisLine: { lineStyle: { color: '#c6ccd6' } }, axisTick: { show: false }, axisLabel: { color: C.tinta2, fontSize: 12.5, hideOverlap: true } };
const tip = (fmt, trigger = 'axis') => ({ trigger, borderWidth: 0, padding: [10, 14], extraCssText: 'border-radius:14px;box-shadow:0 8px 28px rgba(13,27,46,.18)', axisPointer: { type: trigger === 'axis' ? 'line' : 'none', lineStyle: { color: '#b6bdc8', type: 'solid' } }, formatter: fmt });
const cajaTip = (t, ls) => h('div.tip', null, h('div.t', null, t), ls.map(l => h('div.l', null, l.c && h('i', { style: 'background:' + l.c }), h('strong', null, l.v), h('span', null, l.n))));
const linea = (n, datos, color, o = {}) => ({ name: n, type: 'line', data: datos, showSymbol: false, symbolSize: 8, lineStyle: { width: 2, color, ...(o.guion ? { type: [6, 4], width: 1.5 } : {}) }, itemStyle: { color }, connectNulls: true, emphasis: { disabled: true }, ...o });
const anio = v => aFecha(iso(new Date(v)));
function enTiempo(series, desc, alto) {
  return graf({
    desc, animationDuration: 300, grid: { left: 50, right: 18, top: innerWidth < 760 && series.length > 2 ? 60 : 36, bottom: 30 }, legend: series.length > 1 ? { left: 0, top: 0, icon: 'roundRect', itemWidth: 16, itemHeight: 4, textStyle: { color: C.tinta2, fontSize: 13 } } : undefined,
    xAxis: { type: 'time', ...eje, splitLine: { show: false } },
    yAxis: { type: 'value', scale: true, axisLabel: { color: C.tinta2, fontSize: 12.5, formatter: v => nf(v, v % 1 ? 1 : 0) + ' %' }, splitLine: { lineStyle: { color: C.linea } } },
    tooltip: tip(ps => cajaTip(anio(ps[0].value[0]).toLocaleDateString('es-CO', { day: 'numeric', month: 'long', year: 'numeric' }), ps.map(p => ({ c: p.color, v: pct(p.value[1]), n: p.seriesName })))),
    series,
  }, alto);
}

/* ---------- estado compartido ---------- */
let cat, est = {}, version = null, vista = 'inicio', turno = 0;
const V = {};
const S = {
  inicio: { r: '1A', fecha: '' },
  cot: { monto: 1e9, dias: 180, perfil: 'tesoreria', pago: 0, rete: 4, base: 365, emision: iso(new Date()), propia: '', op: 'mercado' },
  ent: { r: '1M', perfil: 'todas', tipo: '', sub: 'total', sel: '' },
  his: { desde: '', hasta: '', sub: '', ent: '', tipo: '', agr: 'dia', salto: 0 },
  ase: { nombre: '', tipo: 'juridica', sector: 'servicios', ventas: 5e9, monto: 5e8, dias: 180, rival: '', propia: '' },
  ven: { dias: 30, ent: '' },
};
const DIAS = { '5D': 7, '1M': 30, '3M': 91, '6M': 182, '1A': 365, '3A': 1096, 'Todo': 9999 };
const rangos = ks => ks.map(k => [k, { '5D': '1 semana', '1M': '1 mes', '3M': '3 meses', '6M': '6 meses', '1A': '1 año', '3A': '3 años', 'Todo': 'Todo' }[k]]);
const desdeDe = r => r === 'Todo' ? est.desde : menos(est.hasta, DIAS[r]);
const PERFIL = [['tesoreria', 'Perfil tesorería'], ['todas', 'Todo el mercado']];

async function pintar() {
  const t = ++turno, v = $('#vista');
  document.querySelectorAll('nav a').forEach(a => { const on = a.hash === '#' + vista; a.classList.toggle('activo', on); on ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current'); });
  v.classList.add('cargando');
  let r;
  try {
    r = est.dias || vista === 'datos' ? await V[vista]() : { t: 'Preparando los datos', s: 'Solo pasa la primera vez y tarda cerca de un minuto.', n: [h('section.carta', null, h('div.vacio', null, h('strong', null, est.avance || 'Iniciando'), h('span', null, est.error || 'Esta pantalla se llena sola al terminar.')))] };
  } catch (e) { r = { t: 'No se pudo cargar esta sección', s: '', n: [h('section.carta', null, h('div.vacio', null, h('strong', null, e.message), h('button.boton', { onclick: pintar }, 'Intentar de nuevo')))] }; }
  if (t !== turno) return;
  vivos.forEach(g => g.dispose()); vivos.clear();
  $('#titulo').textContent = r.t; $('#subtitulo').textContent = r.s || '';
  v.replaceChildren(...r.n); v.classList.remove('cargando');
}
const poner = (k, o) => { Object.assign(S[k], o); pintar(); };

/* ---------- inicio ---------- */
V.inicio = async () => {
  const s = S.inicio, agr = { '3M': 'dia', '1A': 'dia', '3A': 'semana', 'Todo': 'semana' }[s.r];
  const [r, t] = await Promise.all([api('resumen?' + qs({ fecha: s.fecha })), api('tendencia?' + qs({ desde: desdeDe(s.r), agr }))]);
  const hora = new Date().getHours(), q = S.cot;
  const inM = entradaMonto(q.monto, v => q.monto = v);
  const rapida = h('div.rapida', null, h('h2', null, '¿Qué tasa le ofrezco a mi cliente?'), campo('Monto a invertir', inM, '.grande'),
    chips([[90, '90 días'], [180, '180'], [270, '270'], [360, '360'], [540, '540']], q.dias, v => { q.dias = v; rapida.querySelectorAll('.chip').forEach(c => c.setAttribute('aria-pressed', String(parseInt(c.textContent) === v))); }, 'Plazo'),
    h('button.boton', { onclick: () => { location.hash = 'cotizar'; } }, 'Ver tasa sugerida'));
  const T = r.tesoreria;
  const hero = h('section.hero', null, h('div', null,
    h('div.et', null, `Tesorerías del mercado, ${fch(r.fecha, { weekday: 'long', day: 'numeric', month: 'long' })}`),
    h('div.num', null, pct(T.tasa), h('small', null, 'E.A.')), delta(T.tasa, r.tes_prev.tasa, `frente al ${fch(r.anterior, { day: 'numeric', month: 'short' })}`),
    h('div.det', null, h('div', null, h('strong', null, monto(T.monto)), 'captados en el día'), h('div', null, h('strong', null, T.entidades), 'entidades'), h('div', null, h('strong', null, pct(r.tes20.tasa)), 'promedio 20 días hábiles'))), rapida);
  const ficha = (n, v, d, nota) => h('section.carta.ficha', null, h('p.nota', null, n), h('div.v', null, v), d, nota && h('p.nota', null, nota));
  const prima = r.tib && T.tasa != null ? T.tasa - r.tib.tasa : null;
  const plz = r.curva.map(x => x.plazo);
  const curva = graf({
    desc: 'Tasa ponderada por plazo', animationDuration: 300, grid: { left: 50, right: 16, top: innerWidth < 760 ? 60 : 36, bottom: 54 }, legend: { left: 0, top: 0, icon: 'roundRect', itemWidth: 16, itemHeight: 4, textStyle: { color: C.tinta2, fontSize: 13 } },
    xAxis: { type: 'category', data: plz, ...eje, axisLabel: { ...eje.axisLabel, rotate: 35, interval: 0, fontSize: 12 } }, yAxis: { type: 'value', scale: true, axisLabel: { color: C.tinta2, formatter: v => nf(v, v % 1 ? 1 : 0) + ' %' }, splitLine: { lineStyle: { color: C.linea } } },
    tooltip: tip(ps => cajaTip(ps[0].axisValue, [...ps.map(p => ({ c: p.color, v: pct(p.value), n: p.seriesName })), { v: monto(r.curva[ps[0].dataIndex].monto), n: `en ${r.curva[ps[0].dataIndex].entidades} entidades` }])),
    series: [linea('5 días hábiles anteriores', r.curva_previa.map(x => x.tasa), '#b2b9c4', { z: 1 }), linea('Últimos 5 días hábiles', r.curva.map(x => x.tasa), C.vivo, { showSymbol: true, symbol: 'circle', itemStyle: { color: C.vivo, borderColor: '#fff', borderWidth: 2 }, symbolSize: 10 })],
  }, 520);
  const f = h('input', { type: 'date', value: r.fecha, min: est.desde, max: est.hasta, onchange: e => e.target.value && poner('inicio', { fecha: e.target.value }) });
  return {
    t: hora < 12 ? 'Buenos días' : hora < 19 ? 'Buenas tardes' : 'Buenas noches', s: `Así está el mercado de CDT con el reporte del ${fch(r.fecha)}.`,
    n: [hero,
      h('div.fila.tres', null,
        ficha('Red de oficinas', pct(r.red.tasa), delta(r.red.tasa, r.red_prev.tasa, 'frente al día anterior'), `${monto(r.red.monto)} en ${r.red.entidades} entidades`),
        ficha('Interbancaria a 1 día', pct(r.tib?.tasa), null, r.tib ? `Ponderada por monto, ${fch(r.tib.fecha)}` : ''),
        ficha('Prima de tesorería', prima == null ? '–' : `${prima < 0 ? '−' : '+'}${nf(Math.abs(prima))} pp`, null, 'Tasa de tesorería menos interbancaria')),
      h('section.carta', null, h('div.cab', null, h('div', null, h('h2', null, 'Cómo se ha movido la tasa'), h('p.nota', null, `Efectiva anual ponderada por monto, ${agr === 'dia' ? 'dato diario' : 'promedio semanal'}`)), chips(rangos(['3M', '1A', '3A', 'Todo']), s.r, v => poner('inicio', { r: v }), 'Periodo')),
        enTiempo([linea('Tesorería', t.tesoreria.map(x => [x[0], x[1]]), C.vivo), linea('Red de oficinas', t.red.map(x => [x[0], x[1]]), C.naranja), linea('Interbancaria 1 día', t.tib, C.gris, { guion: 1 })], 'Tendencia de la tasa de CDT', 320)),
      h('div.fila.dos', null, carta('Tasa según el plazo', 'Todo el mercado, red y tesorería', curva),
        carta('Quién captó por tesorería', fch(r.fecha), r.entidades_tes.length ? barras(r.entidades_tes, x => x.nombre, x => pct(x.tasa), x => [monto(x.monto), pct(x.parte * 100, 0) + ' del total'], x => x.monto) : h('div.vacio', null, 'Sin captaciones ese día.'))),
      h('div.fila.mitad', null,
        carta('Lo que más cambió en la semana', 'Últimos 5 días hábiles contra los 5 anteriores', tabla([{ t: 'Plazo', v: x => x.plazo }, { t: 'Tasa actual', n: 1, v: x => pct(x.tasa) }, { t: 'Cambio', n: 1, v: x => delta(x.cambio, 0, '') }], r.cambios)),
        cat.propia ? carta(`Últimas colocaciones de ${cat.propia.nombre}`, 'Según lo reportado a la Superfinanciera', tabla([{ t: 'Fecha', v: x => fch(x.fecha) }, { t: 'Plazo', v: x => x.plazo }, { t: 'Tasa', n: 1, v: x => pct(x.tasa) }, { t: 'Monto', n: 1, v: x => monto(x.monto) }], r.propias)) : cartaSigue()),
      h('section.carta', null, h('div.filtros', null, campo('Ver el mercado de otro día', f), s.fecha && h('button.boton.sec', { onclick: () => poner('inicio', { fecha: '' }) }, 'Volver al más reciente')))],
  };
};

/* ---------- cotizar ---------- */
function entradaMonto(v, al) {
  const i = h('input', { type: 'text', inputMode: 'numeric', value: pesos(v) });
  i.addEventListener('input', () => { const n = +i.value.replace(/\D/g, ''); i.value = n ? pesos(n) : ''; al(n); });
  return i;
}
V.cotizar = async () => {
  const q = S.cot, res = h('div.fila');
  let ult, n = 0;
  const cargar = async () => {
    if (!q.monto || !q.dias) { res.replaceChildren(h('section.carta', null, h('div.vacio', null, 'Escribe el monto y el plazo.'))); return; }
    const { op, ...p } = q, yo = ++n;
    try { const x = await api('cotizar?' + qs(p)); if (yo !== n) return; ult = x; dibujar(); } catch (e) { res.replaceChildren(h('section.carta', null, h('div.vacio', null, h('strong', null, e.message)))); }
  };
  const pronto = espera(cargar);
  const texto = (r, o) => { const l = r.liquidacion[o]; return `Propuesta CDT${cat.propia ? ' ' + cat.propia.nombre : ''}\nMonto: ${pesos(q.monto)}\nPlazo: ${r.dias} días, del ${fch(r.emision)} al ${fch(r.vence_habil)}\nTasa: ${pct(r.opciones[o])} E.A. (${pct(l.nominal)} nominal, ${PAGOS[r.pago].toLowerCase()})\nIntereses: ${pesos(l.interes)}\nRetención en la fuente (${nf(r.rete, r.rete % 1 ? 1 : 0)} %): ${pesos(l.retencion)}\nTotal neto estimado: ${pesos(l.total)}\nCifras indicativas, sujetas a confirmación.`; };
  const dibujar = () => {
    const r = ult;
    if (r.sin_datos) { res.replaceChildren(h('section.carta', null, h('div.vacio', null, h('strong', null, `Nadie reportó CDT a ${r.plazo} en los últimos ${r.ventana} días hábiles`), 'Cambia la referencia a "Todo el mercado" o prueba otro plazo.'))); return; }
    if (!r.opciones[q.op]) q.op = 'mercado';
    const l = r.liquidacion[q.op], N = { prudente: ['Prudente', 'Solo 1 de cada 4 pesos se captó a esta tasa o menos'], mercado: ['Mercado', 'La mitad del dinero se captó a esta tasa o menos'], competitiva: ['Competitiva', '3 de cada 4 pesos se captaron a esta tasa o menos'], propia: ['Tu tasa', r.percentil_propia == null ? '' : `Iguala o supera al ${pct(r.percentil_propia * 100, 0)} del monto`] };
    res.replaceChildren(
      h('section.carta.form', null,
        h('div', null, h('h2', null, `Tasa sugerida a ${r.dias} días`), h('p.nota', null, `Plazo de referencia: ${r.plazo}. ${r.datos} datos de ${r.entidades.length} entidades, del ${fch(r.desde)} al ${fch(r.corte)}.`)),
        h('div.opciones', null, Object.entries(r.opciones).map(([k, t]) => h('button.opcion', { type: 'button', 'aria-pressed': String(k === q.op), onclick: () => { q.op = k; dibujar(); } }, h('span', null, N[k][0]), h('b', null, pct(t)), h('small', null, N[k][1])))),
        h('div.pago', null, h('div.total', null, 'El cliente recibe', h('strong', null, pesos(l.total))), h('div', null, 'Intereses', h('strong', null, pesos(l.interes))), h('div', null, `Retención (${nf(r.rete, r.rete % 1 ? 1 : 0)} %)`, h('strong', null, pesos(l.retencion))),
          r.pago ? h('div', null, `Cada pago ${PAGOS[r.pago].toLowerCase()}`, h('strong', null, pesos(l.por_periodo))) : null, h('div', null, 'Tasa nominal', h('strong', null, pct(l.nominal))),
          h('div', null, 'Vence', h('strong', null, fch(r.vence_habil)), r.vence !== r.vence_habil ? `El ${fch(r.vence)} no es hábil` : null)),
        r.avisos.length ? h('div.avisos', null, r.avisos.map(a => h('div.ojo', null, a))) : null,
        h('div.pie', { style: 'margin:0;justify-content:flex-start' }, h('button.boton', { onclick: () => navigator.clipboard.writeText(texto(r, q.op)).then(() => avisar('Propuesta copiada. Pégala en tu correo o chat.'), () => avisar('El navegador no permitió copiar.')) }, 'Copiar propuesta'))),
      h('div.fila', null,
        carta('Puntos de referencia', null, h('dl.ancha', null, [['Ponderada por monto', pct(r.ponderada)], ['Rango observado', `${pct(r.min)} a ${pct(r.max)}`], ['Monto observado', monto(r.monto_mercado)],
          cat.propia && [`Última de ${cat.propia.nombre}`, r.propio ? `${pct(r.propio.tasa)}, ${fch(r.propio.fecha)}` : 'Sin registro en este plazo'], ['Interbancaria a 1 día', r.tib ? pct(r.tib.tasa) : '–']].filter(Boolean).map(([a, b]) => h('div', null, h('dt', null, a), h('dd', null, b))))),
        carta('Qué están pagando', 'Tasa ponderada de cada entidad en el periodo', tabla([{ t: 'Entidad', v: x => x.nombre }, { t: 'Tasa', n: 1, v: x => pct(x.tasa) }, { t: 'Última', n: 1, v: x => `${pct(x.ult_tasa)}, ${fch(x.ultima, { day: 'numeric', month: 'short' })}` }, { t: 'Monto', n: 1, v: x => monto(x.monto) }], r.entidades))));
  };
  const dias = h('input', { type: 'number', min: 1, max: 7300, value: q.dias, oninput: e => { q.dias = +e.target.value; marcar(); pronto(); } });
  const ch = chips([[90, '90'], [120, '120'], [180, '180'], [270, '270'], [360, '360'], [540, '540'], [720, '720']], q.dias, v => { q.dias = v; dias.value = v; marcar(); cargar(); }, 'Plazo en días');
  const marcar = () => ch.querySelectorAll('.chip').forEach(c => c.setAttribute('aria-pressed', String(+c.textContent === q.dias)));
  const num = (k, o) => h('input', { type: 'number', step: 'any', value: q[k], ...o, oninput: e => { q[k] = e.target.value; if (k === 'propia') q.op = e.target.value ? 'propia' : 'mercado'; pronto(); } });
  const form = h('section.carta.form', null, campo('Monto a invertir', entradaMonto(q.monto, v => { q.monto = v; pronto(); }), '.grande'), campo('Plazo en días', dias), ch,
    campo('Comparar contra', selec(PERFIL, q.perfil, v => { q.perfil = v; cargar(); })),
    h('p.nota', { style: 'margin-top:-12px' }, 'Perfil tesorería usa solo a quienes captaron ese día al menos 80 % por tesorería.'),
    campo('Tasa que quieres probar (E.A. %)', num('propia', { min: 0, max: 60, placeholder: 'Opcional' })),
    campo('Pago de intereses', selec(Object.entries(PAGOS), q.pago, v => { q.pago = +v; cargar(); })),
    campo('Fecha de emisión', h('input', { type: 'date', value: q.emision, onchange: e => { q.emision = e.target.value; cargar(); } })),
    h('div.fila.mitad', { style: 'grid-template-columns:1fr 1fr' }, campo('Retención (%)', num('rete', { min: 0, max: 100 })), campo('Base de días', selec([['365', '365'], ['360', '360']], q.base, v => { q.base = +v; cargar(); }))));
  await cargar();
  return { t: 'Cotizar un CDT', s: 'Una tasa sugerida con lo que otras entidades acaban de pagar.', n: [h('div.fila.cotiza', { style: 'align-items:start' }, form, res)] };
};
const PAGOS = { 0: 'Al vencimiento', 12: 'Mensual', 4: 'Trimestral', 2: 'Semestral' };

/* ---------- entidades ---------- */
// Rampa de un solo tono; el texto cambia a blanco cuando el fondo es oscuro.
const RAMPA = ['#e6effb', '#cfe0f7', '#b0ccf1', '#8bb4ea', '#6299e0', '#3c7fd6', '#1f66c4', '#12509a'];
V.entidades = async () => {
  const s = S.ent, desde = desdeDe(s.r), r = await api('entidades?' + qs({ desde, perfil: s.perfil, tipo: s.tipo, sub: s.sub }));
  if (!r.ranking.some(x => x.ent === s.sel)) s.sel = r.ranking.find(x => x.ent === cat.propia?.ent)?.ent || r.ranking[0]?.ent || '';
  const sel = r.ranking.find(x => x.ent === s.sel);
  const d = sel && await api('serie?' + qs({ desde: desdeDe('1A'), sub: s.sub, ents: s.sel, agr: 'semana' }));
  const top = r.ranking.slice(0, 18), vals = top.flatMap(x => Object.values(r.mapa[x.ent] || {}).map(v => v[0])).sort((a, b) => a - b);
  const lo = vals[Math.floor(vals.length * .25)] ?? 0, hi = vals[Math.floor(vals.length * .98)] ?? 1;
  const niv = t => Math.max(0, Math.min(7, Math.floor((t - lo) / (hi - lo || 1) * 8)));
  const calor = h('div.tabla.calor', { style: 'max-height:none' }, h('table', null, h('thead', null, h('tr', null, h('th', null, 'Entidad'), cat.plazos.map(p => h('th', null, p.nombre)))),
    h('tbody', null, top.map(x => h('tr', null, h('th', null, x.nombre), cat.plazos.map(p => { const c = r.mapa[x.ent]?.[p.sub]; if (!c) return h('td', { style: 'color:#97a0ad' }, '·'); const n = niv(c[0]); return h('td', { title: `${x.nombre}, ${p.nombre}: ${pct(c[0])} sobre ${monto(c[1])}`, style: `background:${RAMPA[n]};color:${n > 4 ? '#fff' : C.tinta}` }, nf(c[0], 1)); }))))));
  return {
    t: 'Entidades', s: `Quién capta, a qué tasa y en qué plazos, del ${fch(r.desde)} al ${fch(r.hasta)}.`,
    n: [h('section.carta', null, h('div.filtros', null, campo('Periodo', chips(rangos(['5D', '1M', '3M', '1A']), s.r, v => poner('ent', { r: v }), 'Periodo')), campo('Referencia', selec(PERFIL, s.perfil, v => poner('ent', { perfil: v }))),
      campo('Tipo', selec([['', 'Todos'], ...Object.entries(cat.tipos)], s.tipo, v => poner('ent', { tipo: v }))), campo('Plazo o canal', selec([['total', 'Todos los plazos'], ['910', 'Canal tesorería'], ['900', 'Canal red de oficinas'], ...cat.plazos.map(p => [p.sub, p.nombre])], s.sub, v => poner('ent', { sub: v }))))),
    !r.ranking.length ? h('section.carta', null, h('div.vacio', null, h('strong', null, 'Sin captaciones con estos filtros'), 'Amplía el periodo o cambia el plazo.')) : null,
    r.ranking.length ? h('div.fila.mitad', null, carta('Comparativo', 'Toca una entidad para ver su evolución', tabla([{ t: 'Entidad', v: x => x.nombre }, { t: 'Tasa', n: 1, v: x => pct(x.tasa) }, { t: 'Mín. y máx.', n: 1, v: x => `${nf(x.min)} a ${nf(x.max)}` }, { t: 'Monto', n: 1, v: x => monto(x.monto) }, { t: 'Parte', n: 1, v: x => pct(x.parte * 100, 1) }], r.ranking, { toca: x => poner('ent', { sel: x.ent }), clase: x => '.toca' + (x.ent === s.sel ? '.sel' : '') })),
      h('div.fila', { style: 'align-content:start' }, carta(sel.nombre, `${sel.tipo}. Promedio semanal del último año`, enTiempo([linea('Mercado', d.mercado.map(x => [x[0], x[1]]), C.gris), linea(sel.nombre, (d.ents[s.sel] || []).map(x => [x[0], x[1]]), s.sel === cat.propia?.ent ? C.naranja : C.vivo, { showSymbol: true, symbol: 'circle', symbolSize: 6 })], 'Evolución de ' + sel.nombre, 300)),
        carta('En el periodo elegido', null, h('dl', null, [['Tasa ponderada', pct(sel.tasa)], ['Monto captado', monto(sel.monto)], ['Días con captación', sel.dias], ['Última captación', fch(sel.ultima)]].map(([a, b]) => [h('dt', null, a), h('dd', null, b)]))))) : null,
    r.ranking.length ? carta('Mapa de tasas por plazo', 'Las 18 entidades con más monto. Más oscuro es una tasa más alta; el punto indica que no hubo captación.', calor) : null].filter(Boolean),
  };
};

/* ---------- historial ---------- */
V.historial = async () => {
  const s = S.his; s.hasta ||= est.hasta; s.desde ||= menos(est.hasta, 91);
  const f = { desde: s.desde, hasta: s.hasta, sub: s.sub, tipo: s.tipo, ents: s.ent };
  const [r, d] = await Promise.all([api('historial?' + qs({ ...f, salto: s.salto })), api('serie?' + qs({ ...f, sub: s.sub || 'total', agr: s.agr }))]);
  const nom = cat.entidades.find(e => e.ent === s.ent)?.nombre, base = s.ent ? d.ents[s.ent] || [] : d.mercado;
  const cambia = o => poner('his', { salto: 0, ...o });
  const fecha = k => h('input', { type: 'date', value: s[k], min: est.desde, max: est.hasta, onchange: e => e.target.value && cambia({ [k]: e.target.value }) });
  const baja = x => h('a.boton.sec', { href: '/api/historial?' + qs({ ...f, formato: x }), style: 'text-decoration:none' }, x === 'xlsx' ? 'Descargar Excel' : 'Descargar CSV');
  return {
    t: 'Historial', s: `${nf(est.dias, 0)} reportes diarios desde el ${fch(est.desde)}.`,
    n: [h('section.carta', null, h('div.filtros', null, campo('Desde', fecha('desde')), campo('Hasta', fecha('hasta')), campo('Plazo o canal', selec([['', 'Todos los plazos'], ['910', 'Canal tesorería'], ['900', 'Canal red de oficinas'], ...cat.plazos.map(p => [p.sub, p.nombre])], s.sub, v => cambia({ sub: v }))),
      campo('Entidad', selec([['', 'Todas'], ...cat.entidades.map(e => [e.ent, e.nombre])], s.ent, v => cambia({ ent: v }))), campo('Tipo', selec([['', 'Todos'], ...Object.entries(cat.tipos)], s.tipo, v => cambia({ tipo: v }))), campo('Agrupar por', selec([['dia', 'Día'], ['semana', 'Semana'], ['mes', 'Mes']], s.agr, v => cambia({ agr: v })))),
      h('div.chips', { style: 'margin-top:14px' }, rangos(['1M', '3M', '1A', '3A', 'Todo']).map(([k, t]) => h('button.chip', { 'aria-pressed': String(s.hasta === est.hasta && s.desde === desdeDe(k)), onclick: () => cambia({ desde: desdeDe(k), hasta: est.hasta, agr: k === 'Todo' || k === '3A' ? 'mes' : 'dia' }) }, t)))),
    h('div.fila.mitad', null, carta('Tasa', 'Efectiva anual ponderada por monto', base.length ? enTiempo([s.ent && linea('Mercado', d.mercado.map(x => [x[0], x[1]]), C.gris), linea(nom || 'Mercado', base.map(x => [x[0], x[1]]), s.ent === cat.propia?.ent ? C.naranja : C.vivo, s.ent && base.length < 120 ? { showSymbol: true, symbol: 'circle', symbolSize: 6 } : {})].filter(Boolean), 'Tasa histórica', 280) : h('div.vacio', null, 'Sin captaciones con estos filtros.')),
      carta('Monto captado', nom || 'Mercado', graf({ desc: 'Monto captado', animationDuration: 300, grid: { left: 74, right: 12, top: 14, bottom: 28 }, xAxis: { type: 'time', ...eje, splitLine: { show: false } }, yAxis: { type: 'value', axisLabel: { color: C.tinta2, formatter: v => v >= 1e6 ? nf(v / 1e6, v % 1e6 ? 1 : 0) + ' bill.' : !v ? '0' : v >= 1000 ? nf(v / 1000, 0) + ' mil M' : nf(v, 0) + ' M' }, splitLine: { lineStyle: { color: C.linea } } },
        tooltip: tip(ps => cajaTip(fch(iso(new Date(ps[0].value[0]))), [{ c: C.vivo, v: monto(ps[0].value[1]), n: 'captados' }])), series: [{ type: 'bar', data: base.map(x => [x[0], x[2]]), itemStyle: { color: C.vivo, borderRadius: [3, 3, 0, 0] }, barMaxWidth: 24 }] }, 280))),
    h('section.carta', null, h('div.cab', null, h('div', null, h('h2', null, `${nf(r.total, 0)} registros`), h('p.nota', null, r.total ? `${pct(r.tasa)} ponderada sobre ${monto(r.monto)}` : 'Prueba con otro rango o plazo.')), h('div.chips', null, baja('xlsx'), baja('csv'))),
      r.total ? tabla([{ t: 'Emisión', v: x => fch(x[0]) }, { t: 'Entidad', v: x => x[1] }, { t: 'Tipo', v: x => x[2] }, { t: 'Plazo o canal', v: x => x[3] }, { t: 'Vence', v: x => rangoVence(x[4], x[5]) }, { t: 'Tasa E.A.', n: 1, v: x => pct(x[6]) }, { t: 'Monto', n: 1, v: x => monto(x[7]) }], r.filas) : null,
      r.total > 100 ? h('div.pie', null, h('span.nota', null, `${nf(s.salto + 1, 0)} a ${nf(Math.min(s.salto + 100, r.total), 0)}`), h('button.boton.sec', { disabled: !s.salto, onclick: () => poner('his', { salto: s.salto - 100 }) }, 'Anteriores'), h('button.boton.sec', { disabled: s.salto + 100 >= r.total, onclick: () => poner('his', { salto: s.salto + 100 }) }, 'Siguientes')) : null)],
  };
};

/* ---------- asesorar ---------- */
const CLIENTES = [['juridica', 'Empresa'], ['natural', 'Persona natural'], ['micro', 'Microfinanciera']];
V.asesorar = async () => {
  const q = S.ase, res = h('div.fila');
  let r, n = 0;   // n: solo se muestra la respuesta de la última consulta
  const cargar = async () => {
    if (!q.monto || !q.dias) { res.replaceChildren(h('section.carta', null, h('div.vacio', null, 'Escribe el monto y el plazo.'))); return; }
    const { nombre, ...p } = q, yo = ++n;   // el nombre del cliente no sale de esta pantalla
    try { const x = await api('asesorar?' + qs(p)); if (yo !== n) return; r = x; dibujar(); } catch (e) { res.replaceChildren(h('section.carta', null, h('div.vacio', null, h('strong', null, e.message)))); }
  };
  const pronto = espera(cargar);
  const dif = x => x.dif > 0 ? `${pesos(x.dif)} más` : x.dif < 0 ? `${pesos(-x.dif)} menos` : 'Igual';
  const texto = () => [`Propuesta de CDT${cat.propia ? ' ' + cat.propia.nombre : ''}${q.nombre ? ' para ' + q.nombre : ''}`, `${pesos(r.monto)} a ${r.dias} días, ${pct(r.tasa)} E.A.`, `Vence el ${fch(r.vence)} y recibes ${pesos(r.liquidacion.total)} después de retención.`, '',
    ...r.razones.map(x => `• ${x.t}. ${x.d}`), `• ${r.liquidez}`, '', LEGAL()].join('\n');
  const LEGAL = () => `Cifras indicativas, sujetas a confirmación. Las tasas de otras entidades son promedios ponderados reportados a la Superintendencia Financiera entre el ${fch(r.desde)} y el ${fch(r.corte)}, y pueden diferir de la oferta que recibas. Retención en la fuente estimada: ${nf(r.rete, r.rete % 1 ? 1 : 0)} %.`;
  const dibujar = () => {
    if (r.sin_datos) { res.replaceChildren(h('section.carta', null, h('div.vacio', null, h('strong', null, `Sin datos recientes a ${r.plazo}`), 'Escribe la tasa que vas a ofrecer para continuar.'))); return; }
    const L = r.liquidacion, filas = [{ nombre: cat.propia?.nombre || 'Esta oferta', tasa: r.tasa, neto: L.neto, mia: 1 }, ...(r.promedio ? [r.promedio] : []), ...r.tabla];
    const quien = q.nombre.trim();
    res.replaceChildren(
      h('section.carta.noprint', null, h('div.cab', null, h('div', null, h('h2', null, 'Solo para ti'), h('p.nota', null, `Cliente: ${r.perfil}${r.uvt ? `, según el Decreto 957 de 2019 y la UVT ${r.uvt}` : ''}. ${q.propia ? `Ofreces ${pct(r.tasa)}` : `Usa la tasa sugerida, ${pct(r.tasa)}`}.`)),
        h('div.chips', null, h('button.boton', { onclick: () => print() }, 'Imprimir o guardar PDF'), h('button.boton.sec', { onclick: () => navigator.clipboard.writeText(texto()).then(() => avisar('Argumentos copiados'), () => avisar('El navegador no permitió copiar.')) }, 'Copiar texto'))),
        h('div.avisos', null, r.notas.map(n => h('div.ojo', null, n)))),
      h('section.carta.hoja', null, h('div.membrete', null, h('img', { src: '/static/marca.svg', alt: 'Radar CDT' }), h('span.nota', null, fch(iso(new Date())))),
        h('div', null, h('h2', null, `${quien ? quien + ', tu' : 'Tu'} inversión de ${pesos(r.monto)} puede llegar a ${pesos(L.total)}`), h('p', { style: 'margin-top:8px' }, r.liquidez)),
        h('div.pago', null, [['Tasa efectiva anual', pct(r.tasa)], ['Plazo', `${r.dias} días`], ['Vence', fch(r.vence)], ['Intereses', pesos(L.interes)], ['Retención estimada', pesos(L.retencion)], ['Ganancia neta', pesos(L.neto)]].map(([a, b]) => h('div', null, a, h('strong', null, b)))),
        h('div', null, h('h3', null, cat.propia ? `Por qué con ${cat.propia.nombre}` : 'Por qué esta oferta'), h('div.razones', null, r.razones.map(x => h('div', null, h('strong', null, x.t), x.d, h('small', null, 'Fuente: ' + x.f))))),
        h('div', null, h('h3', null, `Lo mismo en otras entidades, plazo de referencia: ${r.plazo}`),
          tabla([{ t: 'Entidad', v: x => x.nombre }, { t: 'Tasa E.A.', n: 1, v: x => pct(x.tasa) }, { t: 'Ganancia neta', n: 1, v: x => pesos(x.neto) }, { t: cat.propia ? `Con ${cat.propia.nombre} recibes` : 'Con esta oferta recibes', n: 1, v: x => x.mia ? '' : dif(x) }], filas, { clase: x => x.mia ? '.mia' : '' }),
          h('p.nota', { style: 'margin-top:8px' }, 'Son las entidades que más captaron en ese plazo, paguen más o menos que esta oferta.')),
        h('p.legal', null, LEGAL())));
  };
  const vt = h('span', null);
  const sector = campo('Sector', selec([['manufactura', 'Manufactura'], ['servicios', 'Servicios'], ['comercio', 'Comercio']], q.sector, v => { q.sector = v; cargar(); }));
  const segun = () => { sector.hidden = q.tipo !== 'juridica'; vt.textContent = q.tipo === 'natural' ? 'Ingresos anuales' : 'Ventas anuales'; tipos.querySelectorAll('.chip').forEach((c, i) => c.setAttribute('aria-pressed', String(CLIENTES[i][0] === q.tipo))); };
  const tipos = chips(CLIENTES, q.tipo, v => { q.tipo = v; segun(); cargar(); }, 'Tipo de cliente');
  const form = h('section.carta.form.noprint', null, campo('Nombre del cliente', h('input', { value: q.nombre, placeholder: 'Opcional', maxLength: 80, oninput: e => { q.nombre = e.target.value; if (r) dibujar(); } })),
    h('div', null, h('p.nota', { style: 'margin-bottom:6px' }, 'Tipo de cliente'), tipos), h('label.campo', null, vt, entradaMonto(q.ventas, v => { q.ventas = v; pronto(); })), sector,
    campo('Monto a invertir', entradaMonto(q.monto, v => { q.monto = v; pronto(); }), '.grande'),
    campo('Plazo en días', h('input', { type: 'number', min: 1, max: 7300, value: q.dias, oninput: e => { q.dias = +e.target.value; pronto(); } })),
    campo('Dónde invierte hoy', selec([['', 'No sé, usar el promedio bancario'], ...cat.entidades.filter(e => e.ent !== cat.propia?.ent).map(e => [e.ent, e.nombre])], q.rival, v => { q.rival = v; cargar(); })),
    campo('Tasa que le ofreces (E.A. %)', h('input', { type: 'number', step: 'any', min: 0, max: 60, value: q.propia, placeholder: 'Usar la sugerida', oninput: e => { q.propia = e.target.value; pronto(); } })));
  segun(); await cargar();
  return { t: 'Asesorar a un cliente', s: 'Argumentos con cifras según quién es y cuánto vende.', n: [h('div.fila.cotiza', { style: 'align-items:start' }, form, res)] };
};

/* ---------- vencimientos ---------- */
V.vencimientos = async () => {
  const s = S.ven, r = await api('vencimientos?' + qs(s)), T = r.total, corto = s.dias <= 14;
  const barra = (n, k, color, arriba) => ({ name: n, type: 'bar', stack: 'v', data: r.calendario.map(x => x[k]), barMaxWidth: 24, itemStyle: { color, borderColor: '#fff', borderWidth: 1, borderRadius: arriba ? [4, 4, 0, 0] : 0 } });
  const et = v => corto ? fch(v, { day: 'numeric', month: 'short' }) : 'Semana del ' + fch(v, { day: 'numeric', month: 'short' });
  return {
    t: 'Vencimientos', s: `CDT del mercado que vencen entre el ${fch(r.desde)} y el ${fch(r.hasta)}: dinero que busca dónde reinvertirse.`,
    n: [h('section.carta', null, h('div.filtros', null, campo('Vencen en los próximos', chips([[7, '7 días'], [30, '30 días'], [90, '90 días'], [180, '180 días']], s.dias, v => poner('ven', { dias: v }), 'Periodo')),
      campo('Entidad', selec([['', 'Todas'], ...cat.entidades.map(e => [e.ent, e.nombre])], s.ent, v => poner('ven', { ent: v }))))),
    !T.n ? h('section.carta', null, h('div.vacio', null, h('strong', null, 'Nada vence en este periodo'), 'Amplía los días o elige otra entidad.')) : null,
    ...(T.n ? [h('div.fila.tres', null, [['Monto que vence', monto(T.m), 'Sin contar lo emitido a más de 360 días'], ['Con fecha exacta', pct(T.ex / T.m * 100, 0), 'Del monto; el resto se estima'], ['Tasa a la que está', pct(T.t), 'Ponderada por monto']].map(([a, b, c]) => h('section.carta.ficha', null, h('p.nota', null, a), h('div.v', null, b), h('p.nota', null, c)))),
      h('div.fila.dos', null, carta('Cuándo vence', corto ? 'Monto por día' : 'Monto por semana', graf({ desc: 'Monto que vence por fecha', animationDuration: 300, grid: { left: 74, right: 10, top: 40, bottom: 30 }, legend: { left: 0, top: 0, icon: 'roundRect', itemWidth: 14, itemHeight: 10, textStyle: { color: C.tinta2, fontSize: 13 } },
        xAxis: { type: 'category', data: r.calendario.map(x => x.k), ...eje, axisLabel: { ...eje.axisLabel, formatter: v => fch(v, { day: 'numeric', month: 'short' }) } },
        yAxis: { type: 'value', axisLabel: { color: C.tinta2, formatter: v => !v ? '0' : v >= 1e6 ? nf(v / 1e6, v % 1e6 ? 1 : 0) + ' bill.' : v >= 1000 ? nf(v / 1000, 0) + ' mil M' : nf(v, 0) + ' M' }, splitLine: { lineStyle: { color: C.linea } } },
        tooltip: tip(ps => cajaTip(et(ps[0].axisValue), ps.map(p => ({ c: p.color, v: monto(p.value), n: p.seriesName })))), series: [barra('Fecha exacta', 'exacto', C.vivo), barra('Fecha estimada', 'estimado', C.naranja, 1)] }, innerWidth < 1120 ? 360 : 640)),
      carta('A quién se le vence', 'Entidad, monto y tasa vigente', barras(r.entidades, x => x.nombre, x => monto(x.monto), x => [`Al ${pct(x.tasa)}`, pct(x.monto / T.m * 100, 0) + ' del total'], x => x.monto))),
      h('section.carta', null, h('div.cab', null, h('div', null, h('h2', null, 'Detalle'), h('p.nota', null, `${T.n > 200 ? `Los 200 primeros de ${nf(T.n, 0)}; el Excel los trae todos. ` : ''}En los plazos por rango, el vencimiento cae entre las dos fechas y el calendario usa el punto medio.`)), h('a.boton.sec', { href: '/api/vencimientos?' + qs({ ...s, formato: 'xlsx' }), style: 'text-decoration:none' }, 'Descargar Excel')),
        tabla([{ t: 'Emisión', v: x => fch(x.fecha) }, { t: 'Entidad', v: x => x.nombre }, { t: 'Plazo', v: x => x.plazo }, { t: 'Vence', v: x => rangoVence(x.desde, x.hasta) }, { t: 'Tasa E.A.', n: 1, v: x => pct(x.tasa) }, { t: 'Monto', n: 1, v: x => monto(x.monto) }], r.filas))] : [])].filter(Boolean),
  };
};

/* ---------- datos ---------- */
V.datos = async () => {
  const [b, tk] = await Promise.all([api('bitacora'), api('token')]), hm = s => s ? new Date(s).toLocaleString('es-CO', { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' }) : '–';
  const fila = ([a, c]) => [h('dt', null, a), h('dd', null, c)];
  return {
    t: 'Datos', s: 'De dónde sale cada cifra y cuándo se actualizó.',
    n: [h('div.fila.mitad', null,
      carta('Superintendencia Financiera', 'Formato 441, portal de datos abiertos', h('dl', null, [['Último reporte', fch(est.hasta)], ['Primer reporte', fch(est.desde)], ['Reportes diarios', nf(est.dias, 0)], ['Registros', nf(est.filas, 0)], ['Última revisión', hm(est.revision)], ['Próxima revisión', 'Cada 30 minutos, sola'], ['Excel diarios', est.excel_faltan ? `Generando, faltan ${nf(est.excel_faltan, 0)}` : `${nf(est.dias, 0)} listos`], ['Carpeta', h('span.ruta', null, cat.reportes)]].map(fila)),
        h('div.pie', { style: 'justify-content:flex-start' }, h('button.boton', { onclick: buscar }, 'Buscar reportes nuevos'), h('button.boton.sec', { onclick: () => api('carpeta', { method: 'POST' }).catch(e => avisar(e.message)) }, 'Abrir carpeta de Excel'), h('a.mini', { href: 'https://www.datos.gov.co/d/axk9-g2nh', target: '_blank', rel: 'noopener', style: 'text-decoration:none' }, 'Ver la fuente'))),
      carta('Cómo leer las cifras', null, h('ul.pasos', null, ['Las tasas son efectivas anuales. Los promedios se ponderan por monto: pesa más quien captó más.', 'Cada dato es el promedio del día de una entidad en un rango de plazo, no un título individual.', 'La fuente publica con uno o dos días hábiles de rezago y excluye festivos.', 'El vencimiento es la fecha de emisión más el plazo, movido al siguiente día hábil. Los plazos de 30, 45, 60, 90, 120, 180 y 360 días dan una fecha; los rangos dan una mínima y una máxima.', 'Como fecha de emisión se toma el día de captación que reportó la entidad.', 'Las tres opciones del cotizador son los percentiles 25, 50 y 75 del monto captado. Ninguna entidad pesa más de 25 % del total observado, para que una sola no fije la tasa.', 'La fuente rotula dos rangos como "a 30 días"; el segundo se muestra como "46 a 59" por el orden de los plazos.', 'Si una entidad corrige un día ya publicado, ese día se vuelve a descargar.'].map(x => h('li', null, x))))),
    h('div.fila.mitad', null, cartaEntidad(), cartaToken(tk)),
    carta('Actividad', null, tabla([{ t: 'Cuándo', v: x => hm(x.ts) }, { t: 'Qué pasó', v: x => (x.nivel === 'error' ? '⚠ ' : '') + x.texto }], b)),
      h('div.pie', { style: 'justify-content:flex-start;margin:0' }, h('button.boton.sec', { onclick: cerrar }, 'Cerrar la aplicación'))],
  };
};
function cartaSigue() {
  return carta('Sigue a tu entidad', 'Opcional', h('div.vacio', null, h('strong', null, 'Elige tu entidad en Datos'),
    'Verás aquí sus últimas colocaciones, saldrá de las tasas de referencia y la hoja para clientes llevará su nombre.'),
    h('div.pie', { style: 'justify-content:center;margin:0' }, h('a.boton.sec', { href: '#datos', style: 'text-decoration:none' }, 'Elegir entidad')));
}
function cartaEntidad() {
  const guardar = async ent => {
    try { await api('entidad', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ent }) }); cat = await api('catalogo'); avisar(ent ? 'Entidad guardada' : 'Sin entidad propia'); await pintar(); }
    catch (e) { avisar(e.message); }
  };
  const s = selec([['', 'Ninguna: comparo como inversionista'], ...cat.entidades.map(e => [e.ent, e.nombre])], cat.propia?.ent || '', guardar);
  s.disabled = cat.propia_origen === 'variable';
  return carta('Tu entidad', 'Opcional. Si trabajas en una entidad que emite CDT, elígela: sale de las tasas de referencia, ves sus colocaciones en Inicio y la hoja para clientes lleva su nombre.',
    campo('Entidad', s), s.disabled ? h('p.nota', null, 'Viene de la variable de entorno CDT_ENTIDAD; se cambia allí.') : null);
}
function cartaToken(tk) {
  const estado = tk.rechazado ? `⚠ datos.gov.co rechazó el token que termina en ${tk.fin}. Se está consultando sin token.`
    : tk.origen ? `Activo, termina en ${tk.fin}.` : 'Sin token. Funciona igual, con menos cupo de consultas.';
  const nota = 'Opcional. Con él, datos.gov.co da más cupo de consultas. Se crea gratis en la configuración de desarrollador de tu cuenta en datos.gov.co.';
  if (tk.origen === 'variable') return carta('Token de aplicación de Socrata', nota, h('p', null, estado + ' Viene de la variable de entorno SOCRATA_APP_TOKEN; se cambia allí.'));
  const campo = h('input', { type: 'password', placeholder: 'Pega aquí el token', autocomplete: 'off', spellcheck: false });
  const guardar = async t => {
    try { await api('token', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ token: t }) }); avisar(t ? 'Token guardado' : 'Token quitado'); await pintar(); }
    catch (e) { avisar(e.message); }
  };
  return carta('Token de aplicación de Socrata', nota, h('p', null, estado),
    h('div.pie', { style: 'justify-content:flex-start' }, h('label.campo', { style: 'flex:1;min-width:220px;margin:0' }, campo),
      h('button.boton', { onclick: () => campo.value.trim() ? guardar(campo.value.trim()) : avisar('Pega el token primero') }, tk.origen ? 'Cambiar' : 'Guardar'),
      tk.origen && h('button.boton.sec', { onclick: () => guardar('') }, 'Quitar')));
}
async function cerrar() { try { await api('cerrar', { method: 'POST' }); } catch { /* ya se cerró */ } clearTimeout(latido.t); cerrar.ya = true; document.body.replaceChildren(h('div.vacio', { style: 'margin:auto' }, h('strong', null, 'La aplicación se cerró'), 'Ya puedes cerrar esta ventana.')); }
async function buscar() { try { await api('actualizar', { method: 'POST' }); avisar('Buscando reportes nuevos'); buscar.yo = true; setTimeout(latido, 600); } catch (e) { avisar(e.message); } }

/* ---------- arranque y refresco ---------- */
async function latido() {
  clearTimeout(latido.t);
  if (cerrar.ya) return;
  const b = $('#frescura');
  try {
    const antes = est; est = await api('estado');
    b.className = est.error ? 'mal' : est.descargando ? 'baja' : '';
    b.lastChild.textContent = est.error ? 'Sin conexión a la fuente' : est.descargando && est.avance ? est.avance : est.hasta ? `Al día, reporte del ${fch(est.hasta, { day: 'numeric', month: 'short' })}` : 'Iniciando';
    if (buscar.yo && antes.descargando && !est.descargando) { buscar.yo = false; if (est.version === version) avisar(est.error || `No hay reportes nuevos. El último es del ${fch(est.hasta)}.`); }
    if (est.version !== version) {
      const primera = version === null; version = est.version; cat = await api('catalogo');
      if (!primera && antes.hasta && est.hasta > antes.hasta) { avisar(`Llegó el reporte del ${fch(est.hasta)}`); if (S.his.hasta === antes.hasta) S.his.hasta = est.hasta; }
      if (!['cotizar', 'asesorar'].includes(vista) || primera) await pintar();
    } else if (!est.dias || (vista === 'datos' && (antes.revision !== est.revision || antes.excel_faltan !== est.excel_faltan))) await pintar();
  } catch (e) { b.className = 'mal'; b.lastChild.textContent = 'Aplicación cerrada'; if (version === null) { $('#titulo').textContent = 'Radar CDT'; $('#subtitulo').textContent = e.message; } }
  latido.t = setTimeout(latido, est.descargando ? 1500 : 10000);
}
function ruta() { const v = location.hash.slice(1); vista = V[v] ? v : 'inicio'; scrollTo(0, 0); if (cat) pintar(); }
addEventListener('hashchange', ruta);
$('#frescura').onclick = buscar;
ruta(); latido();
