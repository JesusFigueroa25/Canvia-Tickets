'use strict';
/** Pruebas de integración estática y lógica local. No requiere Angular en ejecución. */
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const test = require('node:test');
const cp = require('node:child_process');
let ts;
try { ts = require('typescript'); }
catch { 
  const npm = cp.execFileSync(process.platform === 'win32' ? 'where' : 'which',
    [process.platform === 'win32' ? 'tsc.cmd' : 'tsc'], {encoding:'utf8'}).split(/\r?\n/)[0];
  ts = require(path.join(path.dirname(npm), '..', 'lib', 'typescript.js'));
}
const root = path.join(__dirname, 'src', 'app');
const read = p => fs.readFileSync(path.join(root, p), 'utf8');
const model = read('models/tickets-manual-updates.ts');
const service = read('services/tickets-manual-updates.service.ts');
const parent = read('components/pages/tickets-parallel-analysis/tickets-parallel-analysis.ts');
const parentHtml = read('components/pages/tickets-parallel-analysis/tickets-parallel-analysis.html');
const moduleSource = read('app-module.ts');
const comp = 'components/charts/Paralelos/parallel-resolver-duration-table/';
const code = read(comp + 'parallel-resolver-duration-table.ts');
const html = read(comp + 'parallel-resolver-duration-table.html');

function parseTS(code, name) {
  const sf = ts.createSourceFile(name, code, ts.ScriptTarget.ES2022, true, ts.ScriptKind.TS);
  assert.equal(sf.parseDiagnostics.length, 0, `Error sintáctico TS ${name}: ${sf.parseDiagnostics.map(x => x.messageText)}`);
}

test('Los TS nuevos y modificados no tienen errores sintácticos', () => {
  for (const f of ['app-module.ts','models/tickets-manual-updates.ts','services/tickets-manual-updates.service.ts',
   'components/pages/tickets-parallel-analysis/tickets-parallel-analysis.ts', comp+'parallel-resolver-duration-table.ts']) parseTS(read(f),f);
});
test('El contrato HTTP coincide con el backend de la Fase 2', () => {
  assert.match(service,/paralelos-resolutores-duracion/);
  for (const item of ['duracion_min_segundos','duracion_max_segundos']) assert.ok(service.includes(item));
  for (const item of ['tickets_distintos','coincidencias','periodos_unicos','segundos_minimo','segundos_maximo','segundos_totales','primera_coincidencia','ultima_coincidencia']) assert.ok(model.includes(item), item);
});
test('El componente está declarado y conectado al padre', () => {
  assert.match(moduleSource,/ParallelResolverDurationTable/);
  assert.match(parentHtml, /<app-parallel-resolver-duration-table/);
  assert.match(parentHtml, /\(rangoChange\)="cambiarRangoDuraciones\(\$event\)"/);
  assert.match(parent,/agregar\('duraciones'/);
  assert.match(parent,/duracionesSub\?\.unsubscribe\(\)/);
  assert.ok(!html.includes('Vigencia') && !html.includes('vigencia"'), 'No debe existir selector de vigencia');
});
test('El HTML contempla búsqueda, rango, datos, errores y paginación', () => {
  for (const t of ['buscar($event)','cambiarRango($event)','aplicarPersonalizado()', 'tickets_distintos','coincidencias','periodos_unicos','segundos_minimo','segundos_maximo','segundos_totales','reintentar.emit()']) assert.ok(html.includes(t), t);
});

class Emitter { constructor() { this.values=[]; } emit(v) {this.values.push(v);} }
function instantiate() {
  const result = ts.transpileModule(code, { compilerOptions: { module:ts.ModuleKind.CommonJS, target:ts.ScriptTarget.ES2022, experimentalDecorators:true }, reportDiagnostics:true});
  assert.equal((result.diagnostics || []).filter(d=>d.category===ts.DiagnosticCategory.Error).length,0);
  const module = {exports:{}};
  const stubCore = {Component:() => cls => cls, Input:()=>()=>{}, Output:()=>()=>{}, EventEmitter:Emitter};
  const requireStub = key => {if (key === '@angular/core') return stubCore; throw Error('Unexpected module: '+key);};
  Function('require','module','exports',result.outputText)(requireStub,module,module.exports);
  return new module.exports.ParallelResolverDurationTable();
}
test('Las duraciones del caso Nemberk se expresan sin perder segundos', () => {
  const c=instantiate();
  assert.equal(c.duracion(124855),'34 h 40 min 55 s');
  assert.equal(c.duracion(101769),'28 h 16 min 9 s');
  assert.equal(c.duracion(315),'5 min 15 s');
  assert.equal(c.duracion(0),'0 s');
});
test('La búsqueda ignora acentos, pagina y ordena por tiempo total', () => {
  const c=instantiate();
  c.datos={total:2,pagina:1,tamano:100,items:[
    {resolutor:'Nemberk Jesús Jara Figueroa',segundos_totales:124855},
    {resolutor:'Neil Angelo Osorio Alvarez',segundos_totales:138599}]};
  assert.equal(c.filasVisibles[0].resolutor,'Neil Angelo Osorio Alvarez');
  c.buscar({target:{value:'nemberk jesus'}});
  assert.equal(c.totalFilas,1);
  assert.equal(c.filasVisibles[0].resolutor,'Nemberk Jesús Jara Figueroa');
});
test('Los rangos emiten parámetros backend inclusivos de 1min a 1h', () => {
  const c=instantiate();
  c.cambiarRango({target:{value:'1a60'}});
  assert.deepEqual(c.rangoChange.values.at(-1), {minimoSegundos:60,maximoSegundos:3600});
  c.cambiarRango({target:{value:'personalizado'}});
  c.minimoPersonalizado='15'; c.maximoPersonalizado='45';
  c.aplicarPersonalizado();
  assert.deepEqual(c.rangoChange.values.at(-1), {minimoSegundos:900,maximoSegundos:2700});
  c.minimoPersonalizado='50'; c.maximoPersonalizado='40';
  c.aplicarPersonalizado();
  assert.match(c.errorPersonalizado, /mínimo/);
});
