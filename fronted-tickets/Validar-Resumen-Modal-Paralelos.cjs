const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { test } = require('node:test');
const dir = path.join(__dirname, 'src/app/components/charts/Paralelos/parallel-ticket-detail-dialog');
const html = fs.readFileSync(path.join(dir, 'parallel-ticket-detail-dialog.html'), 'utf8');
const css = fs.readFileSync(path.join(dir, 'parallel-ticket-detail-dialog.css'), 'utf8');
const slice = (start, end) => html.slice(html.indexOf(start), html.indexOf(end));
test('resumen inicial: ficha compacta con datos reales', () => {
  const h = slice('<!-- ÚNICO BLOQUE REDISEÑADO', '<div *ngIf="cargando"');
  for (const value of ['ticket-profile', 't.proyecto', 't.descripcion', 't.prioridad', 't.origen_atencion', 't.motivo', 't.fuente_metadatos', 't.segundos_coincidencia_total', 't.coincidencias', 't.primera_coincidencia', 't.ultima_coincidencia']) assert.ok(h.includes(value), value);
  assert.ok(!h.includes('t.estado'), 'No se inventa el campo Estado');
});
test('coincidencias siguen como TABLA y no tarjetas', () => {
  const h = slice('<!-- TABLA DE COINCIDENCIAS', '<p class="method-note">');
  assert.ok(h.includes('<table class="relations-table">'));
  assert.ok(!h.includes('class="relation-card"'));
  assert.ok(h.includes('class="table-scroll"'));
  assert.equal((h.match(/<th scope="col">/g) || []).length, 11);
});
test('coincidencias: mantiene trazabilidad, fechas y duración', () => {
  const h = slice('<!-- TABLA DE COINCIDENCIAS', '<p class="method-note">');
  for (const k of ['c.ticket_relacionado', 'c.tipo_relacionado', 'c.segundos_paralelo', 'c.proyecto_relacionado', 'c.alp_relacionado', 'c.prioridad_relacionada', 'c.resolutor', 'c.inicio_paralelo', 'c.fin_paralelo', 'origenesPorCoincidencia']) assert.ok(h.includes(k), k);
});
test('evidencia expandible sin cambios TS', () => {
  for (const k of ['alternarEvidencia(i)', 'expandidos.has(i)', 'identificarEvidencia', 'e.report_time_id', 'e.estado_origen', 'e.motivo_origen']) assert.ok(html.includes(k), k);
});
test('pantalla completa, cierre y línea de tiempo conservados', () => {
  for (const k of ['alternarPantallaCompleta()', 'solicitarCierre()', 'alternarLineaTiempo()', 'app-parallel-ticket-timeline-chart', 'solicitarReintento()']) assert.ok(html.includes(k), k);
});
test('CSS mantiene tabla desplazable y fichas responsive', () => {
  for (const k of ['.ticket-profile-project', '.relations-section .table-scroll', '.relations-section .relations-table', '@media (max-width: 760px)']) assert.ok(css.includes(k), k);
});
