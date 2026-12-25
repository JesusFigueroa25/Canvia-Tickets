const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const base = path.join(__dirname, '../src/app/components/charts/Ocupability');
const read = f => fs.readFileSync(path.join(base, f), 'utf8');
const component = 'ocupability-ticket-explorer';
const dialog = 'ocupability-ticket-explorer-dialog';
const source = read(component + '/' + component + '.ts');
const sourceDialog = read(dialog + '/' + dialog + '.ts');
const html = read(component + '/' + component + '.html');
const htmlDialog = read(dialog + '/' + dialog + '.html');
let strip;
try {
  const ts = require('typescript');
  strip = code => ts.transpileModule(code, { compilerOptions: { target: ts.ScriptTarget.ES2022 } }).outputText;
} catch (_) {
  strip = require('node:module').stripTypeScriptTypes;
}
const utils = read('ocupability.utils.ts');
const helperSource = utils.split('\n').filter(l => l.startsWith('export const normalizar'))[0].replace('export ', '') + '\n' +
  utils.slice(utils.indexOf('export function duracionHHMMSS')).replace('export ', '');
const context = vm.createContext({});
vm.runInContext(strip(helperSource + '\nthis.format = duracionHHMMSS;'), context);
const format = context.format;
function fragment(s, start, end) {
  const a = s.indexOf(start), b = s.indexOf(end, a);
  assert.ok(a >= 0 && b > a, 'No se encontró el fragmento TypeScript');
  return s.slice(a, b);
}
// Ejecuta los métodos reales, aislados de Angular y de las solicitudes de red.
const methods = fragment(source, '  actualizarFilasLocales():', '  abrirDetalle(');
const drillMethods = fragment(sourceDialog, '  cambiarTamano(', '  get diferenciaCelda');
vm.runInContext(strip('class Local {\n' + methods + '\n}\nthis.Local=Local;\nclass Drill {\n' + drillMethods + '\n}\nthis.Drill=Drill;'), context);
const items = [
  { Ticket_ID:'A', Nombre_Resolutor:'Némberk Jesús', Ticket_type:'Task Ticket', Total_Resolutores:1 },
  { Ticket_ID:'B', Nombre_Resolutor:'Nemberk Jesús', Ticket_type:'Incident', Total_Resolutores:1 },
  { Ticket_ID:'C', Nombre_Resolutor:'Pedro Tello', Ticket_type:'Task Ticket', Total_Resolutores:1 },
  { Ticket_ID:'D', Nombre_Resolutor:null, Ticket_type:null, Total_Resolutores:2 }
];
function fixture() {
  const c = new context.Local();
  const emitted = [];
  Object.assign(c, { datos: { items, total: 99, pagina: 2, tamano: 25 }, consulta:{pagina:2,tamano:25,buscar_ticket:'ABC'}, buscarResolutor:'', tipoTicket:'', cargando:false, tamanosPagina:[10,25,50,100], cambio:{emit:v=>emitted.push(v)} });
  c.actualizarFilasLocales();
  return {c, emitted};
}
const ids = c => Array.from(c.filas, t=>t.Ticket_ID);
test('búsqueda instantánea, parcial, sin tildes ni mayúsculas', () => {
  const {c, emitted}=fixture(); c.buscarResolutorLocal('  NEM  ');
  assert.deepEqual(ids(c), ['A','B']); assert.equal(emitted.length,0);
});
test('tipo exacto y combinación de filtros', () => {
  const {c, emitted}=fixture(); c.filtrarTipoLocal('Task Ticket'); assert.deepEqual(ids(c),['A','C']);
  c.buscarResolutorLocal('nem'); assert.deepEqual(ids(c),['A']); assert.equal(emitted.length,0);
});
test('limpieza, casos nulos, varios resolutores', () => {
  const {c}=fixture(); c.buscarResolutorLocal('varios'); assert.deepEqual(ids(c),['D']);
  c.filtrarTipoLocal('Sin especificar'); assert.deepEqual(ids(c),['D']);
  c.buscarResolutorLocal(''); c.filtrarTipoLocal(''); assert.deepEqual(ids(c),['A','B','C','D']);
});
test('página nueva conserva filtro, opción y datos originales', () => {
  const {c}=fixture(); c.filtrarTipoLocal('Incident'); c.datos={items:[items[2]],total:99,pagina:3,tamano:25};
  c.actualizarFilasLocales(); assert.deepEqual(ids(c),[]); assert.ok(c.tiposTicket.includes('Incident'));
  assert.equal(items.length,4); assert.equal(c.datos.items[0],items[2]);
  c.datos=null; c.actualizarFilasLocales(); assert.deepEqual(ids(c),[]);
});
test('paginación original y límites; conserva Ticket ID', () => {
  const {c, emitted}=fixture(); assert.equal(c.totalPaginas,4);
  c.irPagina(-1); c.irPagina(4); assert.equal(emitted.length,0);
  c.irPagina(3); assert.equal(emitted[0].pagina,4); assert.equal(emitted[0].buscar_ticket,'ABC');
  c.cambiarTamano({target:{value:'50'}}); assert.equal(emitted[1].pagina,1); assert.equal(emitted[1].tamano,50);
});
test('paginador drilldown conserva carga, límites y tamaño', () => {
  const c=new context.Drill(); let cargas=0;
  Object.assign(c,{datos:{items,total:99,total_paginas:4,pagina:2,tamano:25},pagina:2,tamano:25,cargando:false,tamanosPagina:[10,25,50,100],cargar:()=>cargas++});
  c.irPagina(4); assert.equal(cargas,0); c.irPagina(0); assert.equal(c.pagina,1); assert.equal(cargas,1);
  c.cambiarTamano({target:{value:'100'}}); assert.equal(c.tamano,100); assert.equal(c.pagina,1); assert.equal(cargas,2);
});
test('HH:mm:ss: segundos, minutos, horas y más de 24 horas', () => {
  for (const [n,s] of [[0,'00:00:00'],[10,'00:00:10'],[80,'00:01:20'],[3600,'01:00:00'],[5907,'01:38:27'],[90061,'25:01:01'],[80.9,'00:01:20']]) assert.equal(format(n),s);
  for (const n of [null,undefined,-1,NaN,Infinity]) assert.equal(format(n),'—');
});
test('solo dos tarjetas en cada modal, sin tocar los KPI del explorador semanal', () => {
  for(const h of [html,htmlDialog]) {
    const overview=fragment(h,'class="detail-overview"',h===html?'class="table-container detail-scroll"':'class="table-scroll intervention-scroll"');
    assert.equal((overview.match(/class="summary-item"/g)||[]).length,2);
    assert.match(overview,/Tiempo Total/); assert.match(overview,/Intervenciones/); assert.match(overview,/duracionHHMMSS/);
  }
  assert.match(htmlDialog,/Tickets distintos/);
});
test('plantillas: filtros solo en explorador general, paginadores y acciones intactas', () => {
  assert.match(html,/\[dataSource\]="filas"/); assert.match(html,/buscarResolutorLocal/); assert.match(html,/filtrarTipoLocal/); assert.match(html,/coincidencias en esta página/);
  assert.match(html,/abrirDetalle\(fila\)/); assert.match(htmlDialog,/mostrarIntervenciones\(t\)/);
  for(const h of [html,htmlDialog]) { assert.doesNotMatch(h,/<mat-paginator/); assert.match(h,/irPagina\(0\)/); assert.match(h,/cambiarTamano\(\$event\)/); }
});
