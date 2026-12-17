// Ejecutar en la raíz de fronted-tickets:
// node .\Validar-Diseno-Modal-Paralelos.cjs
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const base = path.join(process.cwd(), 'src', 'app', 'components', 'charts', 'Paralelos', 'parallel-ticket-detail-dialog');
const html = fs.readFileSync(path.join(base, 'parallel-ticket-detail-dialog.html'), 'utf8');
const css = fs.readFileSync(path.join(base, 'parallel-ticket-detail-dialog.css'), 'utf8');
const ts = fs.readFileSync(path.join(base, 'parallel-ticket-detail-dialog.ts'), 'utf8');

test('Dialogo conserva apertura, cierre y modo pantalla completa', () => {
  for (const value of ['#dialogo', '[class.fullscreen-mode]="pantallaCompleta"', 'solicitarCierre()', 'alternarPantallaCompleta()']) assert.ok(html.includes(value), value);
  assert.match(css, /\.detail-dialog\.fullscreen-mode/);
});
test('Cabecera no repite los datos en diez recuadros', () => {
  assert.match(html, /<h2 id="parallel-detail-title">/);
  assert.match(html, /class="information-grid"/);
  assert.doesNotMatch(html, /class="ticket-grid"/);
  assert.match(css, /\.information-grid\s*\{/);
});
test('Se conserva el contenido y el origen de datos del ticket', () => {
  for (const value of ['t.descripcion', 't.proyecto', 't.alp', 't.prioridad', 't.motivo', 't.origen_atencion', 't.fuente_metadatos']) assert.ok(html.includes(value), value);
});
test('Duracion usa el dato de backend, nunca resta fecha final e inicial', () => {
  assert.match(html, /formatearDuracion\(t\.segundos_coincidencia_total \?\? 0\)/);
  assert.match(html, /t\.primera_coincidencia/);
  assert.match(html, /t\.ultima_coincidencia/);
  assert.doesNotMatch(html, /new Date\(/);
});
test('Linea de tiempo y grafico se conservan', () => {
  for (const value of ['alternarLineaTiempo()', 'mostrarLineaTiempo', 'app-parallel-ticket-timeline-chart', '[datos]="detalleLinea"']) assert.ok(html.includes(value), value);
});
test('Coincidencias se muestran en tarjetas fluidas, sin tabla de 1800px', () => {
  assert.match(html, /class="relations-grid"/);
  assert.match(html, /class="relation-card" \*ngFor=/);
  assert.match(css, /\.relations-grid\s*\{\s*display:\s*grid/);
  assert.doesNotMatch(html, /<table\b/);
  assert.doesNotMatch(css, /min-width:\s*1800px/);
});
test('La trazabilidad conserva los origenes, fechas y evidencias originales', () => {
  for (const value of ['c.ticket_relacionado', 'c.segundos_paralelo', 'c.inicio_paralelo', 'c.fin_paralelo', 'origenesPorCoincidencia[i]?.seleccionado', 'origenesPorCoincidencia[i]?.relacionado', 'alternarEvidencia(i)', 'c.evidencia']) assert.ok(html.includes(value), value);
  assert.match(ts, /alternarEvidencia\(indice: number\)/);
});
test('Hay ajustes responsive para tabletas y moviles', () => {
  assert.match(css, /@media \(max-width: 1080px\)/);
  assert.match(css, /@media \(max-width: 760px\)/);
  assert.match(css, /@media \(max-width: 520px\)/);
});
test('No se cambia la firma publica ni el TypeScript', () => {
  for (const value of ['@Input() ticket!', '@Input() datos:', '@Output() cerrar', '@Output() reintentar']) assert.ok(ts.includes(value), value);
});
