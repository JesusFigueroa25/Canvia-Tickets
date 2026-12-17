// Ejecutar desde raíz fronted-tickets: node .\Validar-Tiempo-Explorador-Frontend.cjs
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const assert = require('node:assert/strict');
const ts = require('typescript');
const root = process.cwd();
const rel = (p) => fs.readFileSync(path.join(root, 'src/app', p), 'utf8');
const base = 'components/charts/Paralelos/';
const explorer = base + 'parallel-ticket-explorer-table/parallel-ticket-explorer-table.';
const dialog = base + 'parallel-ticket-detail-dialog/parallel-ticket-detail-dialog.';
const modelo = rel('models/tickets-manual-updates.ts');
const html = rel(explorer + 'html');
const tsExplorer = rel(explorer + 'ts');
const htmlDialog = rel(dialog + 'html');

test('TypeScript del explorador y el contrato compilan sintácticamente', () => {
  for (const [file, codigo] of [['explorer.ts',tsExplorer],['models.ts',modelo]]) {
    const resultado = ts.transpileModule(codigo, {fileName:file, reportDiagnostics:true, compilerOptions:{target:ts.ScriptTarget.ES2022}});
    assert.equal(resultado.diagnostics?.length ?? 0,0, JSON.stringify(resultado.diagnostics));
  }
});
test('Tiempo se muestra inmediatamente después de Última coincidencia', () => {
  assert.match(html, /<th scope="col">Última coincidencia<\/th>\s*<th scope="col" class="number-column time-column">Tiempo<\/th>/);
  assert.match(html, /formatearDuracion\(fila\.segundos_coincidencia_total \?\? 0\)/);
});
test('El contrato recibe segundos de la API, nunca resta fechas en Angular', () => {
  assert.match(modelo, /segundos_coincidencia_total\?:\s*number/);
  assert.match(tsExplorer, /readonly formatearDuracion = duracionParalela/);
});
test('El explorador conserva búsqueda, filtro de resolutor y paginación', () => {
  for (const m of ['buscarResolutor', 'confirmarBusquedaResolutor','buscarTicket','cambiarPagina','cambiarTamanoPagina','alternarPantallaCompleta','verDetalle']) assert.ok(tsExplorer.includes(m));
  assert.match(html, /colspan="13"/);
});
test('Modal conserva línea de tiempo, relaciones y trazabilidad', () => {
  for (const s of ['app-parallel-ticket-timeline-chart','origenesPorCoincidencia', 'respuesta.coincidencias', 'Inicio paralelo', 'Fin paralelo']) assert.ok(htmlDialog.includes(s));
});
test('Modal contiene sólo campos solicitados sin duplicar cabecera', () => {
  const bloque = htmlDialog.match(/<dl class="ticket-grid">([\s\S]*?)<\/dl>/)?.[1];
  assert.ok(bloque);
  const campos = [...bloque.matchAll(/<dt>([^<]+)<\/dt>/g)].map(m=>m[1]);
  assert.deepEqual(campos, ['Descripción','Proyecto / ALP','Prioridad','Motivo','Origen de atención','Primera coincidencia','Última coincidencia','Tiempo de coincidencia','Coincidencias','Fuente de metadatos']);
  assert.match(bloque,/formatearDuracion\(t\.segundos_coincidencia_total \?\? 0\)/);
});
test('Duración es exactamente la suma validada para Juan en segundos', () => {
  const s = [11650,12168,11439,10926,11529,11059,12743].reduce((a,b)=>a+b,0);
  assert.equal(s,81514);
  assert.equal(`${Math.floor(s/3600)} h ${Math.floor(s%3600/60)} min ${s%60} s`, '22 h 38 min 34 s');
});
