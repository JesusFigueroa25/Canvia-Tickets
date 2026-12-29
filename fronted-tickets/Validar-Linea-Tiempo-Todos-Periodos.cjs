// Ejecutar desde fronted-tickets con: node .\Validar-Linea-Tiempo-Todos-Periodos.cjs
// Control de presentación: cruces reales proporcionados para el 28/12/2026;
// fechas completas de acciones y Report_Time_ID sintéticos, no datos de SQL.
const assert = require('node:assert/strict');
const { test } = require('node:test');
const fs = require('node:fs');
const path = require('node:path');
const ts = require('typescript');
require('@angular/compiler');

const charts = path.join(__dirname, 'src/app/components/charts');
const base = path.join(charts, 'Paralelos/parallel-ticket-timeline-chart');

function load(file, imports = {}) {
  const source = fs.readFileSync(file, 'utf8');
  const js = ts.transpileModule(source, {
    compilerOptions: {
      module: ts.ModuleKind.CommonJS,
      target: ts.ScriptTarget.ES2022,
      experimentalDecorators: true
    }
  }).outputText;
  const module = { exports: {} };
  new Function('require', 'module', 'exports', js)(
    name => Object.hasOwn(imports, name) ? imports[name] : require(name),
    module, module.exports
  );
  return module.exports;
}

const utils = load(path.join(base, 'parallel-ticket-timeline.utils.ts'));
const theme = load(path.join(charts, 'chart-theme.ts'));
const { ParallelTicketTimelineChart: Timeline } = load(
  path.join(base, 'parallel-ticket-timeline-chart.ts'),
  { './parallel-ticket-timeline.utils': utils, '../../chart-theme': theme }
);

const A = '300-369676', B = '300-370699', C = '300-369938', D = '100-385644';
const fecha = hora => '2026-12-28T' + hora;
const ms = hora => utils.fechaMs(fecha(hora));
const accion = (ticket, id, inicio, fin) => ({
  ticket_origen: ticket, report_time_id: id, tipo_origen: ticket.startsWith('100') ? 'Service Request' : 'Incident',
  inicio_original: fecha(inicio), fin_original: fecha(fin)
});
const a1 = accion(A, 1, '09:26:42', '09:26:55');
const a2 = accion(A, 2, '10:40:00', '10:56:00');
const b1 = accion(B, 3, '09:20:00', '09:35:00');
const c1 = accion(C, 4, '09:27:05', '09:27:16');
const d1 = accion(D, 5, '10:47:03', '10:47:41');

function fixture(pares) {
  const detalles = new Map();
  for (const [a, b, inicio, fin] of pares) {
    // La API puede devolver cada cruce en los detalles de ambos tickets.
    for (const [origen, relacionado] of [[a, b], [b, a]]) {
      const id = origen.ticket_origen;
      if (!detalles.has(id)) {
        detalles.set(id, { ticket: { ticket_id: id, proyecto: 'Proyecto ' + id }, coincidencias: [] });
      }
      detalles.get(id).coincidencias.push({
        ticket_relacionado: relacionado.ticket_origen,
        proyecto_relacionado: 'Proyecto ' + relacionado.ticket_origen,
        inicio_paralelo: fecha(inicio), fin_paralelo: fecha(fin),
        evidencia: [
          { ...origen, rol: 'Seleccionado' },
          { ...relacionado, rol: 'Relacionado' }
        ]
      });
    }
  }
  return [...detalles.values()];
}

const control = () => fixture([
  [a1, b1, '09:26:42', '09:26:55'],
  [c1, b1, '09:27:05', '09:27:16'],
  [a2, d1, '10:47:03', '10:47:41']
]);
const cambiar = (t, n) => t.cambiarEpisodio({ target: { value: String(n) } });
function crear(datos = control()) {
  const t = new Timeline();
  t.datosCelda = datos;
  t.ngOnChanges();
  return t;
}
const segmentosEsperados = [
  [ms('09:26:42'), ms('09:26:55')],
  [ms('09:27:05'), ms('09:27:16')],
  [ms('10:47:03'), ms('10:47:41')]
];

test('Neil: cuatro tickets, tres episodios y exactamente 62 segundos únicos', () => {
  const t = crear();
  assert.equal(t.indice, 0);
  assert.equal(t.episodios.length, 3);
  assert.equal(t.duracion, 13000);
  cambiar(t, -1);
  assert.equal(t.todosPeriodos, true);
  assert.equal(t.cantidadTickets, 4);
  assert.equal(t.duracion, 62000);
  assert.equal(t.tiempo(t.duracion), '1 min 2 s');
  assert.deepEqual(t.chartData.labels.slice().sort(), [A, B, C, D].sort());
  assert.equal(t.episodioActual.inicio, ms('09:26:42'));
  assert.equal(t.episodioActual.fin, ms('10:47:41'));
  assert.equal(t.episodioActual.cruces.length, 3);
  assert.equal(t.maximo, 2);
});

test('Sombreado: los tres intervalos exactos, sin pintar los huecos', () => {
  const t = crear();
  cambiar(t, -1);
  const dibujados = [];
  // El plugin recibe una escala lineal simulada; captura los rectángulos reales.
  const desplazamiento = ms('09:00:00');
  const ctx = {
    save() { }, beginPath() { }, rect() { }, clip() { }, restore() { },
    fillRect(x, y, w, h) { dibujados.push([x + desplazamiento, x + w + desplazamiento]); }
  };
  t.chartPlugins[0].beforeDatasetsDraw({
    scales: { x: { getPixelForValue: v => v - desplazamiento } },
    chartArea: { left: 0, top: 0, width: 10000000, height: 260 }, ctx
  });
  assert.deepEqual(dibujados, segmentosEsperados);
});

test('Acciones originales y barras independientes; una evidencia repetida se dibuja una sola vez', () => {
  const t = crear();
  cambiar(t, -1);
  const puntos = t.chartData.datasets.flatMap(d => d.data);
  assert.equal(puntos.length, 5);
  assert.equal(new Set(puntos.map(p => p.original.id)).size, 5);
  assert.deepEqual(puntos.filter(p => p.y === A).map(p => p.x), [
    [ms('09:26:42'), ms('09:26:55')],
    [ms('10:40:00'), ms('10:56:00')]
  ]);
  assert.deepEqual(puntos.filter(p => p.y === B).map(p => p.x),
    [[ms('09:20:00'), ms('09:35:00')]]);
  assert.equal(t.incompleto, false);
  assert.deepEqual(t.faltantes, []);
});

test('Las opciones individuales conservan las etiquetas, tickets, tramos y tiempos', () => {
  const t = crear();
  const esperado = [
    ['300-369676, 300-370699', 13000],
    ['300-369938, 300-370699', 11000],
    ['100-385644, 300-369676', 38000]
  ];
  cambiar(t, -1);
  for (let i = 0; i < 3; i++) {
    cambiar(t, i);
    assert.equal(t.todosPeriodos, false);
    assert.equal(t.etiquetaEpisodio(t.episodioActual, i), esperado[i][0]);
    assert.equal(t.duracion, esperado[i][1]);
    assert.equal(t.cantidadTickets, 2);
  }
  cambiar(t, -1);
  assert.equal(t.duracion, 62000);
});

test('Vista completa, tooltips y modo oscuro conservan fechas y duraciones originales', () => {
  const t = crear();
  cambiar(t, -1);
  t.cambiarVista();
  assert.equal(t.completo, true);
  assert.equal(t.chartOptions.scales.x.min, ms('09:20:00'));
  assert.equal(t.chartOptions.scales.x.max, ms('10:56:00'));
  t.darkMode = true;
  assert.equal(t.chartOptions.scales.y.ticks.color, theme.getCanviaChartPalette(true).text);
  const p = t.chartData.datasets.flatMap(d => d.data).find(p => p.original.id === 2);
  const callbacks = t.chartOptions.plugins.tooltip.callbacks;
  assert.equal(callbacks.title([{ raw: p }]), A);
  assert.deepEqual(callbacks.label({ raw: p }).map(s => s.split(':')[0]), ['Inicio', 'Fin', 'Duración acción']);
  assert.equal(callbacks.label({ raw: p })[2], 'Duración acción: 16 min');
  t.cambiarVista();
  assert.equal(t.completo, false);
  assert.equal(t.duracion, 62000);
  assert.equal(t.todosPeriodos, true);
  assert.equal(t.chartOptions.responsive, true);
});

test('Cruces solapados: unión sin duplicación ni modificación de episodios', () => {
  const c2 = accion(C, 6, '09:26:50', '09:27:10');
  const detalles = fixture([
    [a1, b1, '09:26:42', '09:26:55'],
    [c2, b1, '09:26:50', '09:27:10'],
    [a1, c2, '09:26:50', '09:26:55']
  ]);
  const original = JSON.stringify(detalles);
  const t = crear(detalles);
  assert.equal(t.episodios.length, 1);
  const episodiosAntes = JSON.stringify(t.episodios);
  cambiar(t, -1);
  assert.equal(t.duracion, 28000);
  assert.equal(t.maximo, 3);
  assert.equal(t.cantidadTickets, 3);
  assert.equal(JSON.stringify(detalles), original);
  assert.equal(JSON.stringify(t.episodios), episodiosAntes);
});

test('Modal general: todos los periodos, colores y selección', () => {

  const t = new Timeline();

  t.datos = control().find(
    d => d.ticket.ticket_id === A
  );

  t.ngOnChanges();

  assert.equal(t.modoCelda, false);
  assert.equal(t.episodios.length, 2);

  cambiar(t, -1);

  assert.equal(t.indice, -1);
  assert.equal(t.todosPeriodos, true);
  assert.equal(t.duracion, 51000);

  assert.deepEqual(
    t.chartData.datasets.map(d => d.backgroundColor),
    ['#FF620F', '#16835B']
  );

  cambiar(t, 0);

  assert.equal(t.duracion, 13000);

  cambiar(t, 1);

  assert.equal(t.duracion, 38000);

});

test('Cambio de celda o datos vacíos: reinicia selección y no conserva el sombreado', () => {
  const t = crear();
  cambiar(t, -1);
  t.cambiarVista();
  t.datosCelda = [];
  t.ngOnChanges();
  assert.equal(t.indice, 0);
  assert.equal(t.completo, false);
  assert.equal(t.episodioActual, undefined);
  assert.equal(t.chartData.datasets.length, 0);
  cambiar(t, -1);
  assert.equal(t.indice, 0);
  t.datosCelda = control();
  t.ngOnChanges();
  assert.equal(t.duracion, 13000);
  assert.equal(t.todosPeriodos, false);
});

test('Plantilla: opción exclusiva de la celda y una sola instancia del gráfico', () => {
  const html = fs.readFileSync(path.join(base, 'parallel-ticket-timeline-chart.html'), 'utf8');
  assert.match(html, /<option\s+\*ngIf="modoCelda"\s+\[value\]="-1"\s+\[selected\]="todosPeriodos">Todos los periodos<\/option>/);
  assert.equal((html.match(/<canvas\b/g) || []).length, 1);
  const dialog = fs.readFileSync(path.join(charts, 'Paralelos/parallel-resolver-ticket-explorer-dialog/parallel-resolver-ticket-explorer-dialog.html'), 'utf8');
  assert.match(dialog, /<app-parallel-ticket-timeline-chart[\s\S]*?\[datosCelda\]="evidencia"/);
});
