// Ejecutar desde fronted-tickets: node Validar-Busqueda-Ticket-Paralelo.cjs
// API real opcional: node Validar-Busqueda-Ticket-Paralelo.cjs --base-url http://127.0.0.1:8080
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const ts = require('typescript');
require('@angular/compiler');
const { FormBuilder } = require('@angular/forms');
const { of, Subject, throwError } = require('rxjs');
const app = 'src/app/';
const charts = app + 'components/charts/Paralelos/';
const padre = app + 'components/pages/tickets-parallel-analysis/tickets-parallel-analysis';
const hijo = charts + 'parallel-ticket-explorer-table/parallel-ticket-explorer-table';

function load(rel, overrides = {}) {
  const src = fs.readFileSync(path.join(__dirname, rel), 'utf8');
  const out = ts.transpileModule(src, {
    fileName: rel, reportDiagnostics: true,
    compilerOptions: {
      module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022,
      experimentalDecorators: true, esModuleInterop: true
    }
  });
  assert.equal(out.diagnostics.filter(d => d.category === ts.DiagnosticCategory.Error).length, 0);
  const m = { exports: {} };
  new Function('require', 'module', 'exports', out.outputText)(
    s => Object.hasOwn(overrides, s) ? overrides[s] : require(s), m, m.exports);
  return m.exports;
}
const { TicketsManualUpdatesService: Service } = load(app + 'services/tickets-manual-updates.service.ts');
const { ParallelTicketExplorerTable: Child } = load(hijo + '.ts', {
  '../parallel-ticket-view.utils': load(charts + 'parallel-ticket-view.utils.ts')
});
const { TicketsParallelAnalysis: Parent } = load(padre + '.ts', {
  'html-to-image': { toPng: () => { throw Error('No se debe exportar al buscar'); } },
  '../../charts/Paralelos/parallel-resolver-report/parallel-resolver-report.utils': {},
  '../../charts/Paralelos/parallel-resolver-ticket-explorer-dialog/parallel-resolver-ticket-explorer-dialog.utils': {},
  '../../../services/theme.service': {},
  '../../charts/chart-theme': { withCanviaChartTheme: x => x },
  '../../charts/aurora-soft-chart': { auroraSoftChart: () => ({}) },
  '../../../services/tickets-manual-updates.service': { TicketsManualUpdatesService: Service }
});
const filtros = {
  desde: '2026-11-01', hasta: '2026-11-30', grupo_resolutor: 'BASE DE DATOS Y EBS',
  todos_proyectos: true, incluir_tareas: true
};
const row = {
  ticket_id: '500-100937', ticket_type: 'Task Ticket', resolutor: 'Hitalo Castillo Berrú',
  usuario_id: 9, segundos_coincidencia_total: 39, otros_tickets_paralelos: 1, coincidencias: 1
};
const pagina = (items = [row], total = 1, n = 1, tamano = 25) => ({ items, total, pagina: n, tamano });
const cdr = { markForCheck() { } };
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
function setup(respond = () => of(pagina())) {
  const calls = [];
  // El servicio simulado solo expone el explorador. Una llamada a un KPI o
  // a otro endpoint durante la búsqueda haría fallar la prueba.
  const service = { obtenerParalelosTickets(...args) { calls.push(args); return respond(...args); } };
  const p = new Parent(new FormBuilder(), service, cdr);
  p.filtrosEfectivos = filtros;
  p.filtrosActuales = filtros;
  p.paginaTickets = 3; p.tamanoTickets = 25;
  p.datosTickets = pagina([row], 100, 3);
  p.tipoTicketLocal = 'Task Ticket'; p.resolutorBusqueda = 'Hitalo';
  return { p, calls };
}

test('HTTP: ticket_busqueda opcional, trim, encoding y filtros combinados; no contamina otros endpoints', () => {
  const calls = [];
  const s = new Service({ get(url, { params }) { calls.push({ url, params }); return of({}); } });
  s.obtenerParalelosTickets(filtros, 2, 25, 'Task Ticket', ' Hitalo ', ' 500-100 ');
  const c = calls.at(-1); assert.ok(c.url.endsWith('/paralelos-tickets'));
  assert.equal(c.params.get('ticket_busqueda'), '500-100');
  assert.equal(c.params.get('resolutor_busqueda'), 'Hitalo');
  assert.equal(c.params.get('tipo_ticket_local'), 'Task Ticket');
  assert.equal(c.params.get('pagina'), '2');
  assert.equal(c.params.get('desde'), filtros.desde);
  s.obtenerParalelosTickets(filtros, 1, 25, null, '', '  ');
  assert.equal(calls.at(-1).params.has('ticket_busqueda'), false);
  s.obtenerParalelosTickets(filtros);
  assert.equal(calls.at(-1).params.has('ticket_busqueda'), false);
  s.obtenerKpis(filtros); assert.equal(calls.at(-1).params.has('ticket_busqueda'), false);
  s.obtenerDetalleTicketParalelo(row.ticket_id, row.ticket_type, row.resolutor, filtros);
  assert.equal(calls.at(-1).params.has('ticket_busqueda'), false);
});

test('Hijo: sin filtro local, total remoto, eventos de escritura y limpieza, controles durante búsqueda', () => {
  const c = new Child(cdr); c.datos = pagina([row], 42, 2, 25); c.busquedaTicket = 'OTRO';
  assert.deepEqual(c.filas, [row]); assert.equal(c.totalTicketsEncontrados, 42);
  assert.equal(c.primerRegistro, 26); assert.equal(c.ultimoRegistro, 26); assert.equal(c.totalPaginas, 2);
  const eventos = []; c.busquedaTicketChange.subscribe(v => eventos.push(v));
  c.buscarTicket({ target: { value: 'X'.repeat(25) } });
  c.limpiarBusquedaTicket();
  c.cargando = true; c.buscandoTicket = true; c.datos = null;
  assert.equal(c.busquedaTicketDeshabilitada, false); assert.equal(c.controlesDeshabilitados, true);
  c.buscarTicket({ target: { value: '500' } }); c.limpiarBusquedaTicket();
  c.buscandoTicket = false; c.buscarTicket({ target: { value: 'NO' } });
  assert.deepEqual(eventos, ['X'.repeat(20), '', '500', '']);
});

test('Padre: debounce 300 ms, deduplicación, página 1 y conservación de filtros', async () => {
  const { p, calls } = setup();
  try {
    p.cambiarTicketBusqueda('5');
    await sleep(80); p.cambiarTicketBusqueda('50');
    await sleep(80); p.cambiarTicketBusqueda('500-ABC');
    await sleep(180); assert.equal(calls.length, 0);
    p.cambiarTicketBusqueda(' 500-abc '); // Mismo criterio; no reinicia debounce.
    await sleep(150);
    assert.equal(calls.length, 1);
    assert.deepEqual(calls[0].slice(0, 5), [filtros, 1, 25, 'Task Ticket', 'Hitalo']);
    assert.equal(calls[0][5].trim().toLowerCase(), '500-abc');
    assert.equal(p.paginaTickets, 1); assert.equal(p.buscandoTicket, false);
    assert.equal(p.datosTickets.items[0].segundos_coincidencia_total, 39);
    p.cambiarTicketBusqueda('500-ABC'); await sleep(330); assert.equal(calls.length, 1);
  } finally { p.ngOnDestroy(); }
});

test('Padre: petición anterior cancelada inmediatamente; solo la última publica filas', async () => {
  const first = new Subject(), second = new Subject();
  let n = 0; const { p, calls } = setup(() => (++n === 1 ? first : second));
  try {
    p.cambiarTicketBusqueda('500'); await sleep(340);
    assert.equal(first.observed, true);
    p.cambiarTicketBusqueda('500-100937');
    assert.equal(first.observed, false);
    first.next(pagina([{ ...row, ticket_id: 'OBSOLETO' }]));
    assert.equal(p.datosTickets, null);
    await sleep(340); assert.equal(calls.length, 2);
    second.next(pagina([row])); second.complete();
    assert.deepEqual(p.datosTickets.items, [row]); assert.equal(p.buscandoTicket, false);
  } finally { p.ngOnDestroy(); }
});

test('Padre: paginación y filtros retienen el criterio; al limpiar recupera resultados originales', async () => {
  const { p, calls } = setup((f, pg, sz, tipo, res, q) => of(pagina([row], q.trim() ? 40 : 100, pg, sz)));
  try {
    p.cambiarTicketBusqueda('500'); await sleep(340);
    p.cambiarPaginaTickets({ pagina: 2, tamano: 25 });
    assert.deepEqual(calls.at(-1).slice(1), [2, 25, 'Task Ticket', 'Hitalo', '500']);
    p.cambiarTipoTicketLocal(null);
    assert.deepEqual(calls.at(-1).slice(1), [1, 25, null, 'Hitalo', '500']);
    p.cambiarResolutorBusqueda('Luis');
    assert.deepEqual(calls.at(-1).slice(1), [1, 25, null, 'Luis', '500']);
    p.cambiarPaginaTickets({ pagina: 2, tamano: 25 });
    p.cambiarTicketBusqueda(''); await sleep(340);
    assert.deepEqual(calls.at(-1).slice(1), [1, 25, null, 'Luis', '']);
    assert.equal(p.datosTickets.total, 100);
    assert.equal(p.datosTickets.items[0].segundos_coincidencia_total, 39);
  } finally { p.ngOnDestroy(); }
});

test('Padre: error permite cambiar búsqueda y reintentar; destruir cancela debounce', async () => {
  let n = 0; const { p, calls } = setup(() => ++n === 1 ? throwError(() => Error('fixture')) : of(pagina()));
  p.cambiarTicketBusqueda('500'); await sleep(340);
  assert.ok(p.estados.tickets.error); assert.equal(p.buscandoTicket, false);
  p.cambiarTicketBusqueda(''); await sleep(340);
  assert.equal(p.estados.tickets.error, null);
  p.cambiarTicketBusqueda('300'); p.ngOnDestroy(); await sleep(340);
  assert.equal(calls.length, 2);
});

test('Padre: cancelar una consulta por cambio de contexto impide publicar la búsqueda anterior', async () => {
  const pendiente = new Subject();
  const { p, calls } = setup(() => pendiente);
  try {
    p.cambiarTicketBusqueda('500'); await sleep(340);
    assert.equal(pendiente.observed, true);
    p.cancelarConsultas();
    assert.equal(pendiente.observed, false);
    assert.equal(p.buscandoTicket, false);
    pendiente.next(pagina([row]));
    assert.equal(p.datosTickets, null); assert.equal(calls.length, 1);
  } finally { p.ngOnDestroy(); }
});

test('Plantillas: buscador remoto enlazado, longitud, paginación completa y skeleton no bloquea la escritura', () => {
  const p = fs.readFileSync(path.join(__dirname, padre + '.html'), 'utf8');
  const h = fs.readFileSync(path.join(__dirname, hijo + '.html'), 'utf8');
  assert.match(p, /\[busquedaTicket\]="ticketBusqueda"/);
  assert.match(p, /\(busquedaTicketChange\)="cambiarTicketBusqueda\(\$event\)"/);
  assert.match(p, /\[buscandoTicket\]="buscandoTicket"/);
  const seccion = p.slice(p.indexOf('<section id="pa-explorador-tickets"'), p.indexOf('</section>', p.indexOf('<section id="pa-explorador-tickets"')));
  assert.equal((seccion.match(/!buscandoTicket/g) || []).length, 3);
  assert.match(h, /id="buscar-ticket-paralelo"[\s\S]*?maxlength="20"/);
  assert.match(h, /\[disabled\]="busquedaTicketDeshabilitada"/);
  assert.doesNotMatch(h, /en esta página|en la página actual/);
  assert.match(h, /{{ totalRegistros \| number:'1.0-0' }}/);
});

const i = process.argv.indexOf('--base-url');
if (i >= 0) {
  const base = (process.argv[i + 1] || '').replace(/\/$/, '');
  test('API real (noviembre): ticket fuera de la primera página, búsqueda parcial, combinación, limpieza y KPIs', async () => {
    assert.ok(base, 'Falta URL de FastAPI');
    const get = async (endpoint, extra = {}) => {
      const q = new URLSearchParams({ ...filtros, ...extra });
      const r = await fetch(base + '/tickets-manual-updates/' + endpoint + '?' + q);
      assert.equal(r.status, 200, await r.clone().text()); return r.json();
    };
    const antes = await get('kpis');
    const first = await get('paralelos-tickets', { pagina: 1, tamano: 10 });
    const segunda = await get('paralelos-tickets', { pagina: 2, tamano: 10 });
    const ids = new Set(first.items.map(x => x.ticket_id));
    const ticket = segunda.items.find(x => !ids.has(x.ticket_id));
    assert.ok(ticket, 'Se requiere un Ticket ID fuera de la página 1 en el rango de noviembre');
    const remoto = await get('paralelos-tickets', { ticket_busqueda: ticket.ticket_id, tamano: 100 });
    const exacta = remoto.items.find(x => x.ticket_id === ticket.ticket_id && x.resolutor === ticket.resolutor);
    assert.deepEqual(exacta, ticket);
    assert.ok(remoto.total >= 1);
    const parcial = await get('paralelos-tickets', { ticket_busqueda: ticket.ticket_id.slice(0, -2), tamano: 10 });
    assert.ok(parcial.total >= remoto.total);
    const filtrado = await get('paralelos-tickets', {
      ticket_busqueda: ticket.ticket_id,
      tipo_ticket_local: ticket.ticket_type, resolutor_busqueda: ticket.resolutor, tamano: 100
    });
    assert.ok(filtrado.items.some(x => x.ticket_id === ticket.ticket_id && x.resolutor === ticket.resolutor));
    assert.deepEqual(filtrado.items.find(x => x.ticket_id === ticket.ticket_id && x.resolutor === ticket.resolutor), ticket);
    assert.deepEqual(await get('paralelos-tickets', { pagina: 1, tamano: 10, ticket_busqueda: '' }), first);
    assert.deepEqual(await get('kpis'), antes);
    console.log('Ticket fuera de página 1 validado:', ticket.ticket_id, '| segundos:', ticket.segundos_coincidencia_total);
  });
} else console.log('API real omitida: usar --base-url cuando FastAPI esté iniciado.');
