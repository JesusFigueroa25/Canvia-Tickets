const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {test} = require('node:test');
const d = path.join(__dirname, 'src/app/components/charts/Paralelos/parallel-ticket-detail-dialog');
const h = fs.readFileSync(path.join(d, 'parallel-ticket-detail-dialog.html'), 'utf8');
const c = fs.readFileSync(path.join(d, 'parallel-ticket-detail-dialog.css'), 'utf8');
const summary = h.slice(h.indexOf('<!-- Solo esta sección cambia'), h.indexOf('<div *ngIf="cargando"'));
const relations = h.slice(h.indexOf('<!-- TABLA DE COINCIDENCIAS RESTAURADA'), h.indexOf('<p class="method-note">'));
test('ficha de ticket como referencia: badges, proyecto, descripción, metadatos',()=>{
 for(const k of ['ticket-profile--reference','t.ticket_type','t.prioridad','t.origen_atencion','t.proyecto','t.descripcion','t.alp','t.motivo','t.fuente_metadatos']) assert.ok(summary.includes(k), k);
 assert.ok(!summary.includes('t.estado'), 'No se inventa el Estado del consolidado');
});
test('cuatro métricas sin alterar el contrato',()=>{
 assert.equal((summary.match(/class="ticket-metric(?: ticket-metric--(?:time|date))?"/g)||[]).length,4);
 for(const k of ['t.segundos_coincidencia_total','t.coincidencias','t.primera_coincidencia','t.ultima_coincidencia']) assert.ok(summary.includes(k),k);
});
test('la tabla de coincidencias se conserva con las 11 columnas',()=>{
 assert.ok(relations.includes('<table class="relations-table">'));
 assert.equal((relations.match(/<th scope="col">/g)||[]).length,11);
 assert.ok(relations.includes('class="table-scroll"'));
 assert.ok(!relations.includes('class="relation-card"'));
});
test('fechas, intervención directa o por tareas y evidencias se mantienen',()=>{
 for(const k of ['origenesPorCoincidencia','c.inicio_paralelo','c.fin_paralelo','c.evidencia','alternarEvidencia(i)','e.report_time_id','e.estado_origen','e.motivo_origen']) assert.ok(relations.includes(k),k);
});
test('conserva acciones, manejo de errores y timeline',()=>{
 for(const k of ['alternarPantallaCompleta()','solicitarCierre()','solicitarReintento()','alternarLineaTiempo()','app-parallel-ticket-timeline-chart']) assert.ok(h.includes(k),k);
});
test('estilos acotados y responsive, tabla desplazable',()=>{
 for(const k of ['.overview-card .ticket-profile--reference','.overview-card .ticket-metrics-grid','.relations-section .table-scroll','.relations-section .relations-table','@media (max-width: 520px)']) assert.ok(c.includes(k),k);
});
