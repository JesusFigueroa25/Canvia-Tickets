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
const context = vm.createContext({setTimeout, clearTimeout});
vm.runInContext(strip(helperSource + '\nthis.format = duracionHHMMSS;'), context);
const format = context.format;
function fragment(s, start, end) {
  const a = s.indexOf(start), b = s.indexOf(end, a);
  assert.ok(a >= 0 && b > a, 'No se encontró el fragmento TypeScript');
  return s.slice(a, b);
}
// Ejecuta los métodos reales, aislados de Angular y de las solicitudes de red.
const methods = fragment(source, '  get filas():', '  alternarDetalleExpandido');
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
  let closes = 0;
  Object.assign(c, { datos: { items, total: 99, pagina: 2, tamano: 25 },
    consulta:{pagina:2,tamano:25,buscar_ticket:'ABC'}, buscar:'ABC', buscarResolutor:'', tipoTicket:'',
    tiposTicket:['Incident','Task Ticket','Service Request'], motivosTicket:['Resolved','Cierre técnico','Cierre tecnico','Sin especificar'], motivosSeleccionados:[], cargando:false, tamanosPagina:[10,25,50,100],
    cambio:{emit:v=>{emitted.push(v);c.consulta=v;}},
    cerrarDetalle:{emit:()=>{closes++;c.ticketSeleccionado=null;}} });
  return {c, emitted, closes:()=>closes};
}
const ids = c => Array.from(c.filas, t=>t.Ticket_ID);
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
test('resolutor remoto: debounce, última intención, página 1, sin filtrar la respuesta', async () => {
  const {c, emitted}=fixture();
  c.cambiarBusquedaResolutor('N'); c.cambiarBusquedaResolutor('Ne'); c.cambiarBusquedaResolutor('  Nem  ');
  assert.equal(emitted.length,0); assert.equal(c.busquedaPendiente,true);
  assert.deepEqual(ids(c),['A','B','C','D']);
  await sleep(380);
  assert.equal(emitted.length,1); assert.equal(emitted[0].buscar_resolutor,'Nem');
  assert.equal(emitted[0].pagina,1); assert.equal(emitted[0].buscar_ticket,'ABC');
  assert.equal(c.busquedaPendiente,false);
  c.cambiarBusquedaResolutor('Nem'); await sleep(330); assert.equal(emitted.length,1);
});
test('tipo inmediato combina texto pendiente aun durante carga, sin doble envío', async () => {
  const {c, emitted}=fixture(); c.cargando=true; c.cambiarBusquedaResolutor('nem');
  c.filtrarTipoTicket('Task Ticket'); assert.equal(emitted.length,1);
  assert.equal(emitted[0].tipo_ticket,'Task Ticket'); assert.equal(emitted[0].buscar_resolutor,'nem');
  await sleep(380); assert.equal(emitted.length,1);
});
test('limpieza de los tres criterios y cierre del detalle anterior', async () => {
  const {c,emitted,closes}=fixture(); c.ticketSeleccionado='D'; c.cambiarBusquedaResolutor('varios');
  assert.equal(closes(),1); c.limpiarBusqueda();
  assert.equal(emitted.length,1); assert.equal(emitted[0].buscar_ticket,'');
  assert.equal(emitted[0].buscar_resolutor,''); assert.equal(emitted[0].tipo_ticket,'');
  await sleep(380); assert.equal(emitted.length,1);
});
test('la API decide filas (incluye varios resolutores), catálogo independiente de la página', () => {
  const {c}=fixture(); c.filtrarTipoTicket('Incident');
  c.datos={items:[items[3]],total:99,pagina:3,tamano:25};
  assert.deepEqual(ids(c),['D']); assert.ok(c.tiposTicket.includes('Incident'));
  assert.equal(items.length,4); assert.equal(c.filas,c.datos.items);
  c.datos=null; assert.deepEqual(ids(c),[]); assert.ok(c.tiposTicket.includes('Incident'));
});
test('paginación original y límites; conserva los tres criterios', () => {
  const {c,emitted}=fixture(); assert.equal(c.totalPaginas,4);
  c.consulta={...c.consulta,buscar_resolutor:'nem',tipo_ticket:'Incident'};
  c.buscarResolutor='nem'; c.tipoTicket='Incident';
  c.irPagina(-1); c.irPagina(4); assert.equal(emitted.length,0);
  c.irPagina(3); assert.equal(emitted[0].pagina,4); assert.equal(emitted[0].buscar_ticket,'ABC');
  assert.equal(emitted[0].buscar_resolutor,'nem'); assert.equal(emitted[0].tipo_ticket,'Incident');
  c.cambiarTamano({target:{value:'50'}}); assert.equal(emitted[1].pagina,1); assert.equal(emitted[1].tamano,50);
});
test('texto Ticket ID también se envía tras debounce; destrucción cancela', async () => {
  const {c,emitted}=fixture(); c.cambiarBusquedaTicket('500-'); await sleep(380);
  assert.equal(emitted[0].buscar_ticket,'500-');
  c.cambiarBusquedaResolutor('nuevo'); c.cancelarBusquedaPendiente();
  await sleep(380); assert.equal(emitted.length,1);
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
    assert.equal((overview.match(/class="summary-item(?:\s[^"]*)?"/g)||[]).length,2);
    assert.match(overview,/Tiempo total/i); assert.match(overview,/Intervenciones|Acciones/i); assert.match(overview,/duracionHHMMSS/);
  }
  assert.match(htmlDialog,/Tickets distintos/);
});
test('plantillas: filtros solo en explorador general, paginadores y acciones intactas', () => {
  assert.match(html,/\[dataSource\]="filas"/); assert.match(html,/cambiarBusquedaResolutor/); assert.match(html,/filtrarTipoTicket/); assert.doesNotMatch(html,/coincidencias en esta página|No hay coincidencias\s+en esta página/);
  assert.match(html,/abrirDetalle\(fila\)/); assert.match(htmlDialog,/mostrarIntervenciones\(t\)/);
  for(const h of [html,htmlDialog]) { assert.doesNotMatch(h,/<mat-paginator/); assert.match(h,/irPagina\(0\)/); assert.match(h,/cambiarTamano\(\$event\)/); }
});

test('Motivo múltiple: inmediato, combina el texto pendiente y conserva categorías distintas', async () => {
  const {c, emitted}=fixture();
  c.cargando=true;
  c.cambiarBusquedaResolutor('Nem');
  c.alternarMotivo('Cierre técnico',true);
  c.alternarMotivo('Cierre tecnico',true);
  assert.equal(emitted.length,2);
  assert.equal(emitted[1].pagina,1);
  assert.equal(emitted[1].buscar_ticket,'ABC');
  assert.equal(emitted[1].buscar_resolutor,'Nem');
  assert.deepEqual(Array.from(emitted[1].motivos),['Cierre tecnico','Cierre técnico']);
  assert.deepEqual(Array.from(emitted[0].motivos),['Cierre técnico']);
  c.alternarMotivo('Cierre técnico',true);
  await sleep(350); assert.equal(emitted.length,2);
  assert.equal(c.busquedaPendiente,false);
});
test('Motivo permanece al paginar, abrir detalle y se limpia sin conservar parámetros', () => {
  const {c, emitted}=fixture();
  c.alternarMotivo('Sin especificar',true);
  c.filtrarTipoTicket('Incident');
  c.irPagina(2);
  assert.equal(emitted[2].pagina,3);
  assert.deepEqual(Array.from(emitted[2].motivos),['Sin especificar']);
  let ticket; c.verDetalle={emit:v=>ticket=v}; c.abrirDetalle(items[0]); assert.equal(ticket,'A');
  c.limpiarMotivos();
  assert.equal(emitted[3].pagina,1);
  assert.equal(emitted[3].motivos,undefined);
  assert.equal(emitted[3].tipo_ticket,'Incident');
  c.alternarMotivo('Resolved',true);
  c.limpiarBusqueda();
  assert.equal(emitted.at(-1).motivos,undefined);
  assert.equal(emitted.at(-1).buscar_ticket,'');
  assert.equal(emitted.at(-1).tipo_ticket,'');
  assert.deepEqual(ids(c),['A','B','C','D']);
});
test('Motivo se ubica después de tipo, con opciones remotas y sin afectar drilldown', () => {
  const tipo=html.indexOf('filtrarTipoTicket'), motivo=html.indexOf('class="motivo-menu"');
  assert.ok(tipo>=0 && motivo>tipo && motivo<html.indexOf('limpiarBusqueda()'));
  assert.match(html,/let motivo of motivosTicket/);
  assert.match(html,/alternarMotivo\(motivo,/);
  assert.match(html,/consulta\.motivos\?\.length/);
  assert.doesNotMatch(htmlDialog,/motivosTicket|alternarMotivo/);
});
