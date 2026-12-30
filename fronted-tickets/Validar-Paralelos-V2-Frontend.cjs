// Ejecutar en fronted-tickets: node Validar-Paralelos-V2-Frontend.cjs
// Con FastAPI local: node Validar-Paralelos-V2-Frontend.cjs --base-url http://127.0.0.1:8080
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const ts = require('typescript');
require('@angular/compiler'); // JIT para las clases reales de Angular en Node.
const { HttpParams } = require('@angular/common/http');
const { FormBuilder } = require('@angular/forms');
const { of, Subject, firstValueFrom } = require('rxjs');
const root = __dirname;

function cargar(rel, overrides = {}) {
  const code = fs.readFileSync(path.join(root, rel), 'utf8');
  const out = ts.transpileModule(code, {
    fileName: rel, reportDiagnostics: true,
    compilerOptions: {
      module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022,
      experimentalDecorators: true, esModuleInterop: true, ignoreDeprecations: '6.0'
    }
  });
  assert.equal(out.diagnostics.filter(d => d.category === ts.DiagnosticCategory.Error).length, 0);
  const module = { exports: {} };
  const resolver = name => Object.hasOwn(overrides, name) ? overrides[name] : require(name);
  new Function('require', 'module', 'exports', out.outputText)(resolver, module, module.exports);
  return module.exports;
}

const { TicketsManualUpdatesService } = cargar('src/app/services/tickets-manual-updates.service.ts');
const utils = cargar('src/app/components/charts/Paralelos/parallel-resolver-report/parallel-resolver-report.utils.ts');
const ticketUtils = cargar('src/app/components/charts/Paralelos/parallel-ticket-view.utils.ts');
const { ParallelResolverMonthlyTable } = cargar('src/app/components/charts/Paralelos/parallel-resolver-monthly-table/parallel-resolver-monthly-table.ts', { '../parallel-resolver-report/parallel-resolver-report.utils': utils });
const { ParallelResolverTicketExplorerDialog } = cargar('src/app/components/charts/Paralelos/parallel-resolver-ticket-explorer-dialog/parallel-resolver-ticket-explorer-dialog.ts', { '../parallel-resolver-report/parallel-resolver-report.utils': utils, '../parallel-ticket-view.utils': ticketUtils });
let pngRenderer = async () => 'data:image/png;base64,AA==';
const { TicketsParallelAnalysis } = cargar('src/app/components/pages/tickets-parallel-analysis/tickets-parallel-analysis.ts', {
  'html-to-image': { toPng: (...args) => pngRenderer(...args) },
  '../../charts/Paralelos/parallel-resolver-report/parallel-resolver-report.utils': utils,
  '../../../services/theme.service': {},
  '../../charts/chart-theme': { withCanviaChartTheme: x => x },
  '../../charts/aurora-soft-chart': { auroraSoftChart: () => ({ id: 'fixture' }) },
  '../../../services/tickets-manual-updates.service': { TicketsManualUpdatesService }
});

const F = {
  desde: '2026-11-01', hasta: '2026-11-30', grupo_resolutor: 'BASE DE DATOS Y EBS',
  todos_proyectos: true, incluir_tareas: true
};
const M = {
  acciones_originales: 3246, tickets_evaluados: 2502, tickets_paralelos: 558,
  incidentes_paralelos: 227, requerimientos_paralelos: 229, tareas_paralelas: 102, coincidencias: 408,
  periodos_unicos: 343, segundos_minimo: 3, segundos_maximo: 59087, segundos_totales: 360936,
  horas_simultaneidad: 100.26, max_simultaneos: 4, resolutores_evaluados: 26,
  resolutores_con_paralelismo: 22, porcentaje_paralelismo: 22.30
};
const K = { ...M, total_tickets_paralelos: 558, total_resolutores: 22, total_proyectos: 21 };
const MONTH = { periodo: '2026-11', desde: F.desde, hasta: F.hasta, en_rango: true, dia_semana: null };
const DAY = { periodo: '2026-11-19', desde: '2026-11-19', hasta: '2026-11-19', en_rango: true, dia_semana: 4 };
const row = { usuario_id: 9, resolutor: 'Hitalo Castillo Berrú', celdas: [], total: M };
const ticket = {
  ticket_id: '500-100890', ticket_type: 'Task Ticket', usuario_id: 9,
  resolutor: row.resolutor, segundos_coincidencia_total: 17, acciones_originales: 1
};
const page = (items = []) => ({ items, total: items.length, pagina: 1, tamano: 25 });
const reporte = opts => ({
  ...page([row]), vista: opts.vista ?? 'mensual', desde: F.desde, hasta: F.hasta,
  semana: opts.vista === 'semanal' ? opts.semana ?? '2026-11-16' : null, semanas: [],
  periodo_visible_desde: opts.vista === 'semanal' ? '2026-11-16' : F.desde,
  periodo_visible_hasta: opts.vista === 'semanal' ? '2026-11-22' : F.hasta,
  periodos: [opts.vista === 'semanal' ? DAY : MONTH], totales_periodos: [],
  total_general: M, total_rango: M
});
const monthly = [{
  periodo: '2026-11', incidentes_evaluados: 935, incidentes_paralelos: 227,
  requerimientos_evaluados: 1156, requerimientos_paralelos: 229, tareas_evaluadas: 411, tareas_paralelas: 102
}];

function httpCapture() {
  const calls = [];
  const http = {
    get(url, { params }) { assert.ok(params instanceof HttpParams); calls.push({ url, params }); return of({}); },
    post(url, body) { calls.push({ url, body }); return of({}); }
  };
  return { service: new TicketsManualUpdatesService(http), calls, last: () => calls.at(-1) };
}
function parentFixture(overrides = {}) {
  const calls = [];
  const fns = {
    obtenerKpis: () => K, obtenerResumenEjecutivoMensual: () => monthly,
    obtenerParalelosResolutores: () => [{
      periodo: '2026-11', resolutor: row.resolutor, total_paralelos: 25,
      incidentes_paralelos: 10, requerimientos_paralelos: 8, tareas_paralelas: 7
    }],
    obtenerDuracionParalelosResolutores: () => page(), obtenerParalelosProyectos: () => [],
    obtenerParalelosTickets: () => page([ticket]),
    obtenerReporteParalelosResolutores: (_, opts) => reporte(opts),
    obtenerDrilldownParalelosResolutores: (_, opts) => ({ ...page([ticket]), ...opts, resolutor: row.resolutor, metricas: M }),
    obtenerDetalleTicketParalelo: () => ({ ticket, coincidencias: [], acciones_originales: [{ report_time_id: 378709 }] })
  };
  const service = Object.fromEntries(Object.entries(fns).map(([name, fn]) => [name, (...args) => {
    calls.push({ name, args }); return overrides[name] ? overrides[name](...args) : of(fn(...args));
  }]));
  const parent = new TicketsParallelAnalysis(new FormBuilder(), service, { markForCheck() { } });
  parent.filtrosListos = true;
  parent.filtrosForm.patchValue({ desde: new Date(2026, 10, 1), hasta: new Date(2026, 10, 30) });
  return { parent, calls, last: name => calls.filter(c => c.name === name).at(-1) };
}

test('HTTP: filtros, exclusión explícita de tareas y proyectos repetidos', () => {
  const { service, last } = httpCapture();
  service.obtenerKpis({ ...F, incluir_tareas: false, proyectos: [' A ', 'B', 'A'], todos_proyectos: false });
  const { url, params } = last();
  assert.equal(url, 'api/tickets-manual-updates/kpis');
  assert.equal(params.get('incluir_tareas'), 'false');
  assert.deepEqual(params.getAll('proyectos'), ['A', 'B']);
  assert.equal(params.get('desde'), F.desde);
  assert.equal(params.get('hasta'), F.hasta);
  service.obtenerKpis({ ...F, incluir_tareas: undefined });
  assert.equal(last().params.has('incluir_tareas'), false);
});

test('HTTP: ranking, explorador, duración y detalle heredado conservan firmas', () => {
  const { service, last } = httpCapture();
  service.obtenerParalelosResolutores(F); assert.equal(last().params.has('pagina'), false);
  service.obtenerParalelosResolutoresPaginados(F, 2, 5); assert.equal(last().params.get('pagina'), '2');
  service.obtenerParalelosTickets(F, 1, 25, 'Task Ticket', ' Hitalo ');
  assert.equal(last().params.get('tipo_ticket_local'), 'Task Ticket');
  assert.equal(last().params.get('resolutor_busqueda'), 'Hitalo');
  service.obtenerDuracionParalelosResolutores(F, 1, 100, 0, 3600);
  assert.equal(last().params.get('duracion_min_segundos'), '0');
  service.obtenerDetalleTicketParalelo('500-1', 'Task Ticket', row.resolutor, F);
  assert.ok(last().url.endsWith('/500-1/detalle'));
  assert.equal(last().params.has('periodo_desde'), false);
});

test('HTTP: reporte semanal/mensual, orden, búsqueda y paginación', () => {
  const { service, last } = httpCapture();
  service.obtenerReporteParalelosResolutores(F, {
    vista: 'semanal', semana: '2026-11-16', pagina: 2, tamano: 5,
    orden: 'segundos', direccion: 'asc', resolutor_busqueda: ' Hitalo '
  });
  assert.ok(last().url.endsWith('/paralelos-resolutores-reporte'));
  for (const [k, v] of Object.entries({
    vista: 'semanal', semana: '2026-11-16', pagina: '2', tamano: '5',
    orden: 'segundos', direccion: 'asc', resolutor_busqueda: 'Hitalo'
  })) assert.equal(last().params.get(k), v);
  service.obtenerReporteParalelosResolutores(F, { vista: 'mensual', semana: '2026-11-16' });
  assert.equal(last().params.has('semana'), false);
});

test('HTTP: drilldown y detalle respetan el contexto sin estrechar filtros globales', () => {
  const { service, last } = httpCapture();
  const ctx = { periodo_desde: DAY.desde, periodo_hasta: DAY.hasta };
  service.obtenerDrilldownParalelosResolutores(F, { ...ctx, usuario_id: 9, ticket_busqueda: ' 500-100890 ', orden: 'ticket', pagina: 2 });
  assert.ok(last().url.endsWith('/paralelos-resolutores-drilldown'));
  assert.equal(last().params.get('usuario_id'), '9'); assert.equal(last().params.get('ticket_busqueda'), '500-100890');
  assert.equal(last().params.get('desde'), F.desde); assert.equal(last().params.get('hasta'), F.hasta);
  service.obtenerDetalleTicketParalelo(ticket.ticket_id, ticket.ticket_type, ticket.resolutor, F, ctx);
  for (const [k, v] of Object.entries(ctx)) assert.equal(last().params.get(k), v);
  assert.equal(last().params.get('tipo_ticket'), 'Task Ticket');
});

test('Padre: aplica tres tipos y sin tareas; mantiene los consumidores heredados', () => {
  const { parent, last } = parentFixture();
  parent.aplicarFiltros();
  assert.equal(parent.kpis.total_tickets_paralelos, 558);
  assert.equal(parent.datosReporte.total_rango.segundos_totales, 360936);
  assert.equal(parent.datosResolutores[0].tareas_paralelas, 7);
  assert.equal(parent.datosTickets.items[0].ticket_type, 'Task Ticket');
  assert.equal(parent.cargandoDashboard, false);
  assert.equal(last('obtenerKpis').args[0].incluir_tareas, true);
  parent.filtrosForm.controls.ticket_type.setValue('sin_tareas'); parent.aplicarFiltros();
  assert.equal(last('obtenerKpis').args[0].incluir_tareas, false);
  assert.equal(last('obtenerReporteParalelosResolutores').args[0].ticket_type, null);
  assert.match(parent.etiquetaTipoAplicado, /sin tareas/);
  parent.filtrosForm.controls.ticket_type.setValue('Task Ticket'); parent.aplicarFiltros();
  assert.equal(last('obtenerKpis').args[0].ticket_type, 'Task Ticket');
  assert.equal(parent.etiquetaTipoAplicado, 'Tareas');
  parent.ngOnDestroy();
});

test('Padre: seis series ejecutivas con tareas sin cambiar los valores', () => {
  const { parent } = parentFixture();
  parent.chart = { data: { datasets: Array.from({ length: 6 }, () => ({})) }, update() { }, destroy() { } };
  parent.aplicarFiltros();
  assert.deepEqual(parent.chart.data.datasets.map(d => d.data[0]), [935, 227, 1156, 229, 411, 102]);
  parent.resumenMensual = [{ ...monthly[0], incidentes_evaluados: 0, requerimientos_evaluados: 0 }];
  assert.equal(parent.hayResumen, true);
  parent.ngOnDestroy();
});

test('Padre: semana, celdas, total visible, paginación y segundo detalle', () => {
  const { parent, last, calls } = parentFixture();
  parent.aplicarFiltros();
  parent.cambiarOpcionesReporte({ vista: 'semanal', semana: '2026-11-16' });
  assert.equal(parent.datosReporte.semana, '2026-11-16');
  parent.cambiarOpcionesReporte({ pagina: 2 });
  assert.equal(last('obtenerReporteParalelosResolutores').args[1].pagina, 2);
  parent.cambiarOpcionesReporte({ resolutor_busqueda: 'Hitalo' });
  assert.equal(last('obtenerReporteParalelosResolutores').args[1].pagina, 1);
  const n = calls.length;
  parent.abrirCeldaReporte(9, { ...DAY, periodo: 'fuera' });
  parent.abrirCeldaReporte(1, DAY);
  assert.equal(calls.length, n);
  parent.abrirCeldaReporte(9, DAY);
  const [f, q] = last('obtenerDrilldownParalelosResolutores').args;
  assert.equal(f.desde, F.desde); assert.equal(q.periodo_desde, DAY.desde);
  parent.cambiarOpcionesDrilldown({ pagina: 2 });
  parent.cambiarOpcionesDrilldown({ ticket_busqueda: '500-100890' });
  assert.equal(last('obtenerDrilldownParalelosResolutores').args[1].pagina, 1);
  parent.abrirDetalleReporte(ticket);
  assert.equal(last('obtenerDetalleTicketParalelo').args[4].periodo_desde, DAY.desde);
  assert.equal(parent.detalleReporte.acciones_originales[0].report_time_id, 378709);
  parent.cerrarDrilldown(); assert.equal(parent.detalleReporte, null);
  parent.abrirTotalReporte(9);
  assert.equal(last('obtenerDrilldownParalelosResolutores').args[1].periodo_desde, '2026-11-16');
  parent.ngOnDestroy();
});

test('Padre: descarta respuestas anteriores y reinicia el contexto al aplicar filtros', () => {
  const pending = new Subject();
  const { parent } = parentFixture({ obtenerDrilldownParalelosResolutores: () => pending });
  parent.aplicarFiltros(); parent.abrirCeldaReporte(9, MONTH);
  assert.equal(parent.estados.drilldown.cargando, true);
  parent.aplicarFiltros();
  pending.next({ ...page([ticket]), metricas: M }); pending.complete();
  assert.equal(parent.datosDrilldown, null);
  assert.equal(parent.consultaDrilldown, null);
  assert.equal(parent.estados.drilldown.cargando, false);
  parent.ngOnDestroy();
});

test('Plantilla: tipos V2, matriz y explorador conectados', () => {
  const html = fs.readFileSync(path.join(root, 'src/app/components/pages/tickets-parallel-analysis/tickets-parallel-analysis.html'), 'utf8');
  assert.match(html, /nombreTipoFiltro\(tipo\)/);
  assert.match(html, /value="sin_tareas"/);
  assert.match(html, /reporte\.total_rango\.tickets_paralelos/);
  assert.match(html, /app-parallel-resolver-monthly-table[\s\S]*?\[datos\]="datosReporte"/);
  assert.match(html, /app-parallel-ticket-explorer-table[\s\S]*?\[datos\]="datosTickets"/);
});

test('Matriz: periodos en rango, horas sin redondear y acciones de consulta', () => {
  const c = new ParallelResolverMonthlyTable();
  c.opciones = { vista: 'mensual', pagina: 1, tamano: 5, direccion: 'desc' };
  c.datos = { ...reporte({}), total: 22, tamano: 5, items: Array(5).fill(row) };
  assert.equal(c.paginas, 5);
  assert.equal(c.fin, 5);
  const emitted = []; c.opcionesChange.subscribe(v => emitted.push(v));
  c.cambiarVista('semanal'); c.cambiarOrden('segundos'); c.cambiarPagina(2); c.busqueda = ' Hitalo '; c.buscar();
  assert.deepEqual(emitted, [{ vista: 'semanal', semana: null }, { orden: 'segundos' }, { pagina: 2 }, { resolutor_busqueda: 'Hitalo' }]);
  assert.equal(utils.horasUnicas(360936), '100 h 15 min 36 s');
  assert.equal(utils.horasUnicas(29), '0 h 0 min 29 s');
  assert.equal(utils.etiquetaPeriodo(DAY), 'Jue 19/11');
  assert.equal(utils.etiquetaPeriodo(MONTH), 'Nov 2026');
  assert.equal(utils.metricaCelda([{ periodo: DAY.periodo, metricas: M }], { ...DAY, en_rango: false }), undefined);
  assert.equal(utils.metricaCelda([{ periodo: DAY.periodo, metricas: M }], DAY), M);
  assert.equal(ticketUtils.tipoParalelo('Task Ticket'), 'Tarea');
});
test('Explorador de celda: búsqueda, orden y detalle con identidad intacta', () => {
  const c = new ParallelResolverTicketExplorerDialog();
  c.consulta = { usuario_id: 9, periodo_desde: DAY.desde, periodo_hasta: DAY.hasta, tamano: 5 };
  c.datos = { ...page([ticket]), total: 12, tamano: 5 };
  assert.equal(c.paginas, 3);
  const queries = []; c.opcionesChange.subscribe(q => queries.push(q));
  c.busqueda = ' 500-100890 '; c.buscar(); c.orden('coincidencias');
  assert.deepEqual(queries, [{ ticket_busqueda: '500-100890' }, { orden: 'coincidencias' }]);
  let result; c.verDetalle.subscribe(t => result = t); c.verDetalle.emit(ticket);
  assert.equal(result.usuario_id, 9);
});
test('PNG: recopila todas las páginas y conserva los totales del backend', async () => {
  const all = Array.from({ length: 205 }, (_, i) => ({ ...row, usuario_id: i + 1 }));
  const pedidos = [];
  const completo = await utils.cargarReporteCompleto(async pagina => {
    pedidos.push(pagina);
    return { ...reporte({}), pagina, tamano: 100, total: 205, items: all.slice((pagina - 1) * 100, pagina * 100) };
  });
  assert.deepEqual(pedidos, [1, 2, 3]); assert.equal(completo.items.length, 205);
  assert.equal(completo.total_general.tickets_paralelos, 558); assert.equal(completo.total_general.segundos_totales, 360936);
  await assert.rejects(utils.cargarReporteCompleto(async pagina => ({ ...reporte({}), pagina, tamano: 1, total: 2, items: [row] })), /repetidos/);
  await assert.rejects(utils.cargarReporteCompleto(async pagina => ({ ...reporte({}), pagina, tamano: 1, total: 2, items: [{ ...row, usuario_id: pagina }], total_general: { ...M, tickets_paralelos: pagina } })), /cambió/);
});
test('Padre: explorador general pide acciones originales sin estrechar rango global', () => {
  const { parent, last } = parentFixture(); parent.aplicarFiltros(); parent.abrirDetalle(ticket);
  assert.deepEqual(last('obtenerDetalleTicketParalelo').args[4], { periodo_desde: F.desde, periodo_hasta: F.hasta });
  parent.ngOnDestroy();
});
test('PNG: cancela respuestas obsoletas y no descarga si cambia el contexto', async () => {
  const pending = new Subject(); const { parent } = parentFixture({ obtenerReporteParalelosResolutores: (_, o) => o.tamano === 100 ? pending : of(reporte(o)) });
  parent.aplicarFiltros(); const prom = parent.descargarReporteParalelos(); assert.equal(parent.exportandoReporte, true);
  parent.cambiarOpcionesReporte({ vista: 'semanal' }); await prom;
  assert.equal(parent.exportandoReporte, false); assert.equal(parent.datosReportePng, null); assert.equal(parent.errorExportacion, null);
  parent.ngOnDestroy();
});
test('PNG: flujo de render y descarga con matriz completa (DOM y captura simulados)', async () => {
  const { parent, last } = parentFixture(); parent.aplicarFiltros();
  let clicked = false; let renderOptions; const originalDoc = global.document, originalRaf = global.requestAnimationFrame;
  const element = { scrollWidth: 1200, scrollHeight: 800 };
  const link = { click() { clicked = true; } };
  global.document = { fonts: { ready: Promise.resolve() }, createElement: () => link };
  global.requestAnimationFrame = cb => { queueMicrotask(cb); return 1; };
  parent.cdr.detectChanges = () => { parent.reportePng = { nativeElement: element }; };
  pngRenderer = async (el, opts) => { assert.equal(el, element); renderOptions = opts; assert.equal(parent.datosReportePng.items.length, 1); return 'data:image/png;base64,AA=='; };
  try {
    await parent.descargarReporteParalelos();
    assert.equal(clicked, true); assert.match(link.download, /CANVIA-Tickets-Paralelos-mensual/); assert.equal(renderOptions.pixelRatio, 2);
    assert.equal(last('obtenerReporteParalelosResolutores').args[1].tamano, 100);
    assert.equal(parent.datosReportePng, null); assert.equal(parent.exportandoReporte, false);
  } finally { global.document = originalDoc; global.requestAnimationFrame = originalRaf; parent.ngOnDestroy(); }
});
test('Plantillas: matriz, acciones, tareas y reporte sin referencias obsoletas', () => {
  const prefix = 'src/app/components/charts/Paralelos/';
  const read = n => fs.readFileSync(path.join(root, prefix, n + '/' + n + '.html'), 'utf8');
  const m = read('parallel-resolver-monthly-table');
  assert.match(m, /r\.total_general\.tickets_paralelos/); assert.match(m, /celda\.emit/); assert.match(m, /r\.totales_periodos/);
  assert.match(read('parallel-ticket-explorer-table'), /value="Task Ticket"/);
  assert.doesNotMatch(read('parallel-ticket-explorer-table'), /Origen de atención|tickets propios/i);
  assert.match(read('parallel-ticket-detail-dialog'), /Report Time ID/); assert.match(read('parallel-ticket-detail-dialog'), /respuesta\.acciones_originales/);
  assert.match(read('parallel-resolver-report'), /datos\.items/); assert.match(read('parallel-resolver-report'), /datos\.total_general/);
});

const idx = process.argv.indexOf('--base-url');
if (idx !== -1) {
  const base = process.argv[idx + 1];
  assert.ok(base, 'Proporciona --base-url http://127.0.0.1:8080');
  const { from } = require('rxjs');
  const http = {
    get(url, { params }) {
      const full = base.replace(/\/$/, '') + '/' + url.replace(/^api\//, '') + '?' + params.toString();
      return from(fetch(full, { signal: AbortSignal.timeout(120000) }).then(async response => {
        if (!response.ok) throw new Error('HTTP ' + response.status + ' ' + full + ' ' + (await response.text()).slice(0, 200));
        return response.json();
      }));
    }
  };
  const svc = new TicketsManualUpdatesService(http);
  test('API real: noviembre V2, reportes, tipos, drilldown, detalle original', async () => {
    const k = await firstValueFrom(svc.obtenerKpis(F));
    assert.equal(k.total_tickets_paralelos, 558); assert.equal(k.total_resolutores, 22);
    assert.equal(k.segundos_totales, 360936);
    const mensual = await firstValueFrom(svc.obtenerReporteParalelosResolutores(F, { vista: 'mensual', tamano: 5 }));
    assert.equal(mensual.total_general.tickets_paralelos, 558);
    assert.equal(mensual.total_general.segundos_totales, 360936); assert.equal(mensual.items.length, 5);
    const completo = await utils.cargarReporteCompleto(pagina => firstValueFrom(svc.obtenerReporteParalelosResolutores(F, { vista: 'mensual', tamano: 5, pagina })));
    assert.equal(completo.items.length, 22); assert.equal(completo.total_general.tickets_paralelos, 558);
    assert.equal(completo.total_general.segundos_totales, 360936);
    const domingo = await firstValueFrom(svc.obtenerReporteParalelosResolutores(F, { vista: 'semanal', semana: '2026-10-26', tamano: 100 }));
    assert.equal(domingo.periodos.length, 7);
    assert.equal(domingo.periodos.filter(p => p.en_rango).length, 1);
    assert.equal(domingo.periodos[6].periodo, '2026-11-01');
    const semanal = await firstValueFrom(svc.obtenerReporteParalelosResolutores(F, { vista: 'semanal', semana: '2026-11-16', tamano: 100 }));
    assert.equal(semanal.periodos.length, 7); assert.equal(semanal.total_rango.segundos_totales, 360936);
    const h = semanal.items.find(r => r.usuario_id === 9);
    assert.ok(h); assert.equal(h.total.tickets_paralelos, 12); assert.equal(h.total.segundos_totales, 1928);
    const cell = h.celdas.find(c => c.periodo === DAY.periodo);
    assert.equal(cell.metricas.tickets_paralelos, 4); assert.equal(cell.metricas.segundos_totales, 1533);
    const ctx = { periodo_desde: DAY.desde, periodo_hasta: DAY.hasta };
    const drill = await firstValueFrom(svc.obtenerDrilldownParalelosResolutores(F, { ...ctx, usuario_id: 9, tamano: 100 }));
    assert.equal(drill.total, 4); assert.equal(drill.metricas.segundos_totales, 1533);
    const t = drill.items.find(x => x.ticket_type === 'Task Ticket');
    assert.ok(t);
    const detalle = await firstValueFrom(svc.obtenerDetalleTicketParalelo(t.ticket_id, t.ticket_type, t.resolutor, F, ctx));
    assert.ok(detalle.acciones_originales.length > 0); assert.ok(detalle.coincidencias.length > 0);
    const sin = await firstValueFrom(svc.obtenerKpis({ ...F, incluir_tareas: false }));
    assert.equal(sin.total_tickets_paralelos, 385); assert.equal(sin.segundos_totales, 263010);
  });
} else {
  console.log('API real omitida: ejecutar con --base-url cuando FastAPI esté iniciado.');
}
