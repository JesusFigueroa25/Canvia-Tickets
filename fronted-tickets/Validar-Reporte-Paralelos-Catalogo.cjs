// node .\Validar-Reporte-Paralelos-Catalogo.cjs [--base-url http://127.0.0.1:8080]
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const ts = require('typescript');
require('@angular/compiler');
const { FormBuilder } = require('@angular/forms');
const { of, Subject } = require('rxjs');
const src = 'src/app/';
const utilsPath = src + 'components/charts/Paralelos/parallel-resolver-report/parallel-resolver-report.utils.ts';
function load(rel, overrides = {}) {
  const out = ts.transpileModule(fs.readFileSync(path.join(__dirname, rel), 'utf8'), {
    fileName: rel, reportDiagnostics: true, compilerOptions: {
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
const utils = load(utilsPath);
const { TicketsManualUpdatesService: Service } = load(src + 'services/tickets-manual-updates.service.ts');
let capturas = [], descargas = [], parent;
const { TicketsParallelAnalysis: Parent } = load(
  src + 'components/pages/tickets-parallel-analysis/tickets-parallel-analysis.ts', {
  'html-to-image': {
    toPng: async () => {
      capturas.push(structuredClone(parent.datosReportePng)); return 'data:image/png;base64,TEST';
    }
  },
  '../../charts/Paralelos/parallel-resolver-report/parallel-resolver-report.utils': utils,
  '../../charts/Paralelos/parallel-resolver-ticket-explorer-dialog/parallel-resolver-ticket-explorer-dialog.utils': {},
  '../../../services/theme.service': {},
  '../../charts/chart-theme': { withCanviaChartTheme: x => x },
  '../../charts/aurora-soft-chart': { auroraSoftChart: () => ({}) },
  '../../../services/tickets-manual-updates.service': { TicketsManualUpdatesService: Service }
});
const filtros = {
  desde: '2026-11-30', hasta: '2026-12-01', grupo_resolutor: 'BASE DE DATOS Y EBS',
  incluir_tareas: false, todos_proyectos: false, proyectos: ['P1', 'P2'], prioridad: '3-Medium', motivo: 'Realizada'
};
const periodos = modo => modo === 'mensual' ?
  ['2026-11', '2026-12'].map((periodo, i) => ({ periodo, en_rango: true, desde: i ? filtros.hasta : filtros.desde, hasta: i ? filtros.hasta : filtros.desde, dia_semana: null })) :
  Array.from({ length: 7 }, (_, i) => ({
    periodo: i === 0 ? '2026-11-30' : '2026-12-0' + i,
    en_rango: i < 2, desde: i < 2 ? (i ? filtros.hasta : filtros.desde) : null, hasta: i < 2 ? (i ? filtros.hasta : filtros.desde) : null, dia_semana: i + 1
  }));
const met = s => ({ segundos_totales: s, tickets_paralelos: s ? 2 : 0 });
const fila = (id, nombre, s, modo) => ({
  usuario_id: id, resolutor: nombre, total: met(s),
  celdas: periodos(modo).map((p, i) => ({ periodo: p.periodo, metricas: met(i === 0 ? s : 0) }))
});
function matriz(modo = 'semanal', incluir = false, pagina = 1, sinCruces = false) {
  const filas = [...(sinCruces ? [] : [fila(6, 'Luis Benito Valderrama Santos', 600, modo)]),
  ...(incluir ? [fila(9, 'Hitalo Castillo Berrú', 0, modo), fila(2, 'Gerardo Cueva Andagua', 0, modo)] : [])];
  const segundos = sinCruces ? 0 : 600;
  return {
    vista: modo, semana: modo === 'semanal' ? filtros.desde : null, semanas: [],
    desde: filtros.desde, hasta: filtros.hasta, periodo_visible_desde: filtros.desde, periodo_visible_hasta: filtros.hasta,
    periodos: periodos(modo), items: filas.slice((pagina - 1) * 2, pagina * 2), total: filas.length, pagina, tamano: 2,
    total_general: met(segundos), total_rango: met(segundos),
    totales_periodos: periodos(modo).map((p, i) => ({ periodo: p.periodo, metricas: met(i === 0 ? segundos : 0) }))
  };
}
function setup(modo = 'semanal', sinCruces = false, responder) {
  const calls = []; capturas = []; descargas = [];
  global.document = { fonts: { ready: Promise.resolve() }, createElement: () => ({ click() { descargas.push(this.download); } }) };
  global.requestAnimationFrame = cb => { cb(); return 1; };
  const service = {
    obtenerReporteParalelosResolutores(f, o) {
      calls.push({ f, o }); return responder ? responder(f, o) : of(matriz(o.vista, !!o.incluir_resolutores_sin_paralelismo, o.pagina, sinCruces));
    }
  };
  const p = parent = new Parent(new FormBuilder(), service, { markForCheck() { }, detectChanges() { } });
  p.filtrosEfectivos = { ...filtros };
  p.reportePng = { nativeElement: { scrollWidth: 1000, scrollHeight: 1000 } };
  p.aceptarReporte(matriz(modo, false, 1, sinCruces));
  return { p, calls };
}
test('HTTP: flag optativo, solo para el reporte, conserva filtros', () => {
  const calls = [];
  const s = new Service({ get(url, { params }) { calls.push({ url, params }); return of({}); } });
  const flag = 'incluir_resolutores_sin_paralelismo';
  s.obtenerReporteParalelosResolutores(filtros);
  assert.equal(calls.at(-1).params.has(flag), false);
  s.obtenerReporteParalelosResolutores(filtros, { incluir_resolutores_sin_paralelismo: false });
  assert.equal(calls.at(-1).params.has(flag), false);
  s.obtenerReporteParalelosResolutores(filtros, { vista: 'semanal', semana: filtros.desde, incluir_resolutores_sin_paralelismo: true, pagina: 2 });
  const { url, params } = calls.at(-1);
  assert.ok(url.endsWith('/paralelos-resolutores-reporte'));
  assert.equal(params.get(flag), 'true');
  assert.equal(params.get('semana'), filtros.desde);
  assert.equal(params.get('pagina'), '2');
  assert.equal(params.get('incluir_tareas'), 'false');
  assert.equal(params.get('prioridad'), filtros.prioridad);
  assert.equal(params.get('motivo'), filtros.motivo);
  s.obtenerKpis(filtros); assert.equal(calls.at(-1).params.has(flag), false);
});
test('PNG semanal: solicita todas las páginas, conserva matriz interactiva y totales', async () => {
  const { p, calls } = setup();
  const anterior = p.datosReporte;
  await p.descargarReporteParalelos();
  assert.equal(p.errorExportacion, null);
  assert.equal(calls.length, 2);
  assert.deepEqual(calls.map(c => c.o.pagina), [1, 2]);
  assert.ok(calls.every(c => c.o.incluir_resolutores_sin_paralelismo && c.o.semana === filtros.desde));
  assert.ok(calls.every(c => JSON.stringify(c.f) === JSON.stringify(filtros)));
  assert.equal(capturas[0].items.length, 3);
  assert.equal(capturas[0].total_general.segundos_totales, 600);
  assert.equal(descargas.length, 1);
  assert.strictEqual(p.datosReporte, anterior);
  assert.equal(p.datosReporte.total, 1);
  assert.equal(p.datosReportePng, null);
});
test('PNG mensual: búsqueda y orden conservados, incluso para especialista sin cruces', async () => {
  const { p, calls } = setup('mensual');
  p.opcionesReporte = { ...p.opcionesReporte, resolutor_busqueda: 'castillo berru', orden: 'resolutor', direccion: 'asc' };
  p.actualizarVistaReporte();
  assert.equal(p.datosReporte.total, 0);
  assert.equal(p.puedeDescargarReporte, true);
  await p.descargarReporteParalelos();
  assert.equal(p.errorExportacion, null);
  assert.ok(calls.every(c => c.o.vista === 'mensual' && c.o.semana === null));
  assert.deepEqual(capturas[0].items.map(f => f.usuario_id), [9]);
  assert.equal(capturas[0].total_general.segundos_totales, 0);
  assert.equal(descargas.length, 1);
});
test('Rango sin cruces: descarga habilitada y celdas 0s / — según descriptor', async () => {
  const { p } = setup('semanal', true);
  assert.equal(p.datosReporte.total, 0);
  assert.ok(p.puedeDescargarReporte);
  await p.descargarReporteParalelos();
  assert.equal(p.errorExportacion, null);
  const r = capturas[0];
  assert.equal(r.items.length, 2);
  for (const f of r.items) {
    assert.deepEqual(r.periodos.map(p => utils.horasUnicas(utils.metricaCelda(f.celdas, p)?.segundos_totales)),
      ['0s', '0s', '—', '—', '—', '—', '—']);
  }
  assert.equal(descargas.length, 1);
});
test('Consulta interactiva no envía el nuevo parámetro', async () => {
  const { p, calls } = setup();
  const { firstValueFrom } = require('rxjs');
  await firstValueFrom(p.obtenerMatrizReporte(filtros, p.opcionesReporte));
  assert.equal(Object.hasOwn(calls[0].o, 'incluir_resolutores_sin_paralelismo'), false);
});
test('Cambio de filtros cancela la petición PNG sin publicar una descarga obsoleta', async () => {
  const pendiente = new Subject();
  const { p } = setup('semanal', false, () => pendiente);
  const prom = p.descargarReporteParalelos();
  assert.ok(pendiente.observed);
  p.invalidarExportacion();
  await prom;
  assert.equal(pendiente.observed, false);
  assert.equal(p.errorExportacion, null);
  assert.equal(p.exportandoReporte, false);
  assert.equal(descargas.length, 0);
});
const idx = process.argv.indexOf('--base-url');
if (idx >= 0) {
  const base = process.argv[idx + 1]?.replace(/\/$/, '');
  assert.ok(base, 'Especifica --base-url');
  test('API real: Swagger, noviembre semanal/mensual, roster, ceros y totales intactos', async () => {
    const spec = await fetch(base + '/openapi.json').then(r => { assert.ok(r.ok); return r.json(); });
    const endpoint = '/tickets-manual-updates/paralelos-resolutores-reporte';
    const flag = 'incluir_resolutores_sin_paralelismo';
    const param = spec.paths[endpoint].get.parameters.find(p => p.name === flag);
    assert.equal(param.schema.default, false);
    async function get(q) {
      const params = new URLSearchParams({
        desde: '2026-11-01', hasta: '2026-11-30', grupo_resolutor: 'BASE DE DATOS Y EBS',
        todos_proyectos: 'true', incluir_tareas: 'true', tamano: '100', ...q
      });
      const r = await fetch(base + endpoint + '?' + params);
      assert.ok(r.ok, await r.clone().text());
      return r.json();
    }
    for (const q of [{ vista: 'mensual' }, { vista: 'semanal', semana: '2026-10-26' }, { vista: 'semanal', semana: '2026-11-16' }]) {
      const a = await get(q), b = await get({ ...q, [flag]: 'true' });
      const ids = new Set(b.items.map(f => f.usuario_id));
      assert.equal(ids.size, b.total);
      // 26 especialistas en el catálogo actual; 1/18 se incluyen solo
      // si existen cruces reales, comprobados contra la respuesta habitual.
      assert.equal(b.total, 26 + a.items.filter(f => [1, 18].includes(f.usuario_id)).length);
      for (const k of ['total_general', 'total_rango', 'totales_periodos', 'periodos', 'semanas']) assert.deepEqual(a[k], b[k], k);
      for (const f of a.items) assert.deepEqual(b.items.find(x => x.usuario_id === f.usuario_id), f);
      for (const f of b.items.filter(f => !a.items.some(x => x.usuario_id === f.usuario_id))) {
        assert.ok(![1, 18].includes(f.usuario_id)); assert.equal(f.total.segundos_totales, 0);
        assert.ok(f.celdas.every(c => c.metricas.segundos_totales === 0));
      }
    }
  });
}
