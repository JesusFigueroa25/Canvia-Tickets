// PRD16 Fase 3: métodos reales aislados; no requiere servidor ni repite pruebas SQL.
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const root = path.join(__dirname, '../src/app');
const read = p => fs.readFileSync(path.join(root,p),'utf8');
const svc = read('services/tickets-report-times.service.ts');
const parent = read('components/pages/ocupability/ocupability.ts');
const pageHtml = read('components/pages/ocupability/ocupability.html');
const reportHtml = read('components/charts/Ocupability/ocupability-report/ocupability-report.html');
const dialog = read('components/charts/Ocupability/ocupability-ticket-explorer-dialog/ocupability-ticket-explorer-dialog.ts');
let strip;
try {
  const ts = require('typescript');
  strip = code => {
    const r = ts.transpileModule(code, {compilerOptions:{target:ts.ScriptTarget.ES2022},reportDiagnostics:true});
    assert.equal(r.diagnostics.filter(d=>d.category===ts.DiagnosticCategory.Error).length,0);
    return r.outputText;
  };
} catch(e) {
  if (e.code!=='MODULE_NOT_FOUND') throw e;
  strip = require('node:module').stripTypeScriptTypes;
}
function fragment(s, a, b) {
  const i=s.indexOf(a), j=b===undefined?s.lastIndexOf('}'):s.indexOf(b,i);
  assert(i>=0 && j>i, a);
  return s.slice(i,j);
}
// HttpParams inmutable, emula la interfaz utilizada por los métodos productivos.
class HttpParams {
  constructor(entries=[]) {this.entries=entries;}
  set(k,v){return new HttpParams([...this.entries.filter(x=>x[0]!==k),[k,String(v)]]);}
  append(k,v){return new HttpParams([...this.entries,[k,String(v)]]);}
  get(k){return this.entries.find(x=>x[0]===k)?.[1]??null;}
  getAll(k){const v=this.entries.filter(x=>x[0]===k).map(x=>x[1]);return v.length?v:null;}
  toString(){return new URLSearchParams(this.entries).toString();}
}
const HttpService = new Function('HttpParams', strip('class HttpService {\n apiUrl="api/tickets-report-times";\n'+
  fragment(svc,'  private readonly ocupabilidadUrl')+'\n}')+'\nreturn HttpService;')(HttpParams);
function serviceFixture() {
  const service=new HttpService(), calls=[];
  service.http={get:(url,options)=>{const r={url,params:options.params};calls.push(r);return r;}};
  return {service,calls};
}
const globalFilters={desde:'2026-12-01',hasta:'2026-12-28',periodo:'2026-12',prioridad:'3-Medium',
  proyectos:[' A ','B','A'],todos_proyectos:false,estados:[' Resolved ','CLOSED','Closed','']};
const local={pagina:3,tamano:25,buscar_ticket:' 500- ',buscar_resolutor:' Némber ',tipo_ticket:'Task Ticket'};
const matrix={granularidad:'semanal',semana_desde:'2026-12-21',pagina:2,tamano:50,buscar:'Pedro'};
const assertStates = p => assert.deepEqual(p.getAll('estados'),['closed','resolved']);
const assertNoLocal = p => {assert.equal(p.get('buscar_resolutor'),null);assert.equal(p.get('tipo_ticket'),null);};
test('los seis agregados serializan estados repetidos, sin criterios exclusivos',()=>{
  const {service:s,calls}=serviceFixture();
  s.obtenerKpisOcupabilidad(globalFilters);
  s.obtenerVolumenMensualOcupabilidad(globalFilters);
  s.obtenerOcupabilidadResolutores(globalFilters,matrix);
  s.obtenerOcupabilidadProyectos(globalFilters,matrix);
  s.obtenerOcupabilidadResolutoresGrafico(globalFilters);
  s.obtenerOcupabilidadProyectosGrafico(globalFilters);
  assert.equal(calls.length,6);
  for (const {params:p,url} of calls) {
    assertStates(p); assertNoLocal(p);
    assert.equal(p.get('desde'),globalFilters.desde); assert.equal(p.get('hasta'),globalFilters.hasta);
    assert.equal(p.get('prioridad'),'3-Medium');assert.deepEqual(p.getAll('proyectos'),['A','B']);
    assert.equal(p.get('periodo'),url.endsWith('/volumen-mensual')?null:'2026-12');
  }
  assert.equal(calls[2].params.get('semana_desde'),matrix.semana_desde);
  assert.equal(calls[2].params.get('buscar'),matrix.buscar);
});
test('catálogo sin filtros, estados vacíos omitidos, todos los proyectos intactos',()=>{
  const {service:s}=serviceFixture();
  assert.equal(s.obtenerFiltrosOcupabilidad().url,'api/tickets-report-times/ocupabilidad/filters-ocupabilidad');
  assert.equal(s.obtenerFiltrosOcupabilidad().params.getAll('estados'),null);
  const p=s.obtenerKpisOcupabilidad({...globalFilters,estados:[],todos_proyectos:true}).params;
  assert.equal(p.getAll('estados'),null); assert.equal(p.getAll('proyectos'),null);
  assert.equal(p.get('todos_proyectos'),'true');
  assert.equal(s.obtenerKpisOcupabilidad({}).params.getAll('estados'),null);
});
test('lista y detalle remoto comparten Estado, Resolutor y Tipo; ID parcial solo en lista',()=>{
  const {service:s}=serviceFixture();
  const a=s.obtenerTicketsOcupabilidad(globalFilters,local);
  const b=s.obtenerIntervencionesOcupabilidad(globalFilters,'500-123/1',local);
  for (const r of [a,b]) {
    assertStates(r.params); assert.equal(r.params.get('buscar_resolutor'),'Némber');
    assert.equal(r.params.get('tipo_ticket'),'Task Ticket');
  }
  assert.equal(a.params.get('buscar_ticket'),'500-');assert.equal(a.params.get('pagina'),'3');
  assert.equal(b.params.get('buscar_ticket'),null);assert.equal(b.params.get('pagina'),null);
  assert(b.url.endsWith('/tickets/500-123%2F1/intervenciones'));
  const p=s.obtenerTicketsOcupabilidad(globalFilters,{...local,tipo_ticket:'Todos',buscar_resolutor:' '}).params;
  assertNoLocal(p);
  assertNoLocal(s.obtenerIntervencionesOcupabilidad(globalFilters,'500-123').params);
});
test('drilldown ignora criterios exclusivos, conserva semana, fecha y búsqueda propia',()=>{
  const {service:s}=serviceFixture();
  const p=s.obtenerDrilldownOcupabilidad(globalFilters,{...local,resolutor:'Pedro',dia:'2026-12-28',semana_desde:'2026-12-28'}).params;
  assertStates(p);assertNoLocal(p);assert.equal(p.get('resolutor'),'Pedro');
  assert.equal(p.get('desde'),'2026-12-01');assert.equal(p.get('dia'),'2026-12-28');
  assert.equal(p.get('buscar_ticket'),'500-');assert.equal(p.get('semana_desde'),'2026-12-28');
});
test('serialización no muta arrays ni criterios; orden y duplicados equivalentes',()=>{
  const {service:s}=serviceFixture(), before=JSON.stringify([globalFilters,local]);
  const a=s.obtenerTicketsOcupabilidad(globalFilters,local).params.toString();
  const b=s.obtenerTicketsOcupabilidad({...globalFilters,estados:['closed','resolved']},local).params.toString();
  assert.equal(a,b);assert.equal(JSON.stringify([globalFilters,local]),before);
});
// Componente padre aislado: fake Observable permite simular entregas tardías y cancelación.
class Subscription {
  constructor(){this.closed=false;this.inner=[];}
  add(s){if(this.closed)s.unsubscribe();else this.inner.push(s);}
  unsubscribe(){this.closed=true;for(const s of this.inner)s.unsubscribe();}
}
const state=()=>({datos:null,cargando:false,error:null});
const Page = new Function('Subscription','estado','semanasDisponibles',strip('class Page {\n'+
  fragment(parent,'  private pedir<T>','  private invalidarDrilldown')+'\n}')+'\nreturn Page;')(Subscription,state,x=>x);
function pageFixture(){
  const p=new Page(), calls=[];
  const recursos=['filtros','kpis','volumen','graficoResolutor','graficoProyecto','resolutor','proyecto','explorador','intervenciones'];
  for(const recurso of recursos)p[recurso]=state();
  Object.assign(p,{subs:new Map(),cdr:{markForCheck(){}},aplicados:{...globalFilters},
    consultaExplorador:{...local,buscar_ticket:'500-',buscar_resolutor:'Némber'},consultaResolutor:{...matrix},
    consultaProyecto:{...matrix},grupo:'BASE DE DATOS Y EBS',invalidarDrilldown(){},invalidarReporteOcupabilidad(){},
    sincronizarFechas(){},desde:'2026-12-01',hasta:'2026-12-28',prioridad:'3-Medium',proyectos:['A'],
    estados:['Closed','Resolved'],busquedaProyecto:''});
  p.filtros.datos={estados:['Closed','Resolved'],prioridades:['3-Medium'],fecha_min:p.desde,fecha_max:p.hasta,semanas:[]};
  p.servicio=new Proxy({}, {get:(_,name)=>(...args)=>({subscribe:o=>{
    const sub=new Subscription();calls.push({name,args,sub,next:v=>{if(!sub.closed)o.next(v);},error:()=>{if(!sub.closed)o.error();}});
    return sub;
  }})});
  return {p,calls};
}
test('aplicar Estado recarga globales y explorador, sin perder criterios exclusivos',()=>{
  const {p,calls}=pageFixture();p.aplicarFiltros();
  assert.equal(calls.length,7);assert.deepEqual(p.aplicados.estados,['Closed','Resolved']);assert.notEqual(p.estados,p.aplicados.estados);
  assert.equal(p.consultaExplorador.pagina,1);assert.equal(p.consultaExplorador.buscar_resolutor,'Némber');
  assert.equal(p.consultaExplorador.tipo_ticket,'Task Ticket');
  p.limpiarFiltros();assert.deepEqual(p.aplicados.estados,[]);assert.equal(calls.length,14);
});
test('criterios del explorador solo recargan lista; solicitud obsoleta y detalle se cancelan',()=>{
  const {p,calls}=pageFixture();
  p.explorador.datos={items:[{Ticket_ID:'500-1'}]};
  p.abrirDetalleExplorador('500-1');
  assert.equal(calls[0].args[2].buscar_resolutor,'Némber');
  p.cambiarConsultaExplorador({...p.consultaExplorador,buscar_resolutor:'Pedro'});
  assert(calls[0].sub.closed);assert.equal(p.ticketSeleccionado,null);assert.equal(p.consultaExplorador.pagina,1);
  p.cambiarConsultaExplorador({...p.consultaExplorador,buscar_resolutor:'Neil'});
  assert(calls[1].sub.closed);calls[1].next({items:[{Ticket_ID:'obsoleto'}],total_paginas:1});
  assert.equal(p.explorador.datos,null);
  const result={items:[{Ticket_ID:'500-2'}],total_paginas:1};calls[2].next(result);
  assert.equal(p.explorador.datos,result);
  p.cambiarConsultaExplorador({...p.consultaExplorador});assert.equal(calls.length,3);
  assert(calls.slice(1).every(x=>x.name==='obtenerTicketsOcupabilidad'));
  p.abrirDetalleExplorador('500-2');assert.equal(calls[3].args[2].buscar_resolutor,'Neil');
  assert.notEqual(calls[3].args[2],p.consultaExplorador);
});
test('ajuste de página fuera de rango, error y reintento mantienen filtros',()=>{
  const {p,calls}=pageFixture();p.cargarExplorador();
  calls[0].next({items:[],total_paginas:2});assert.equal(p.consultaExplorador.pagina,2);assert.equal(calls.length,2);
  calls[1].error();assert(p.explorador.error);p.cargarExplorador();assert.equal(calls[2].args[1].tipo_ticket,'Task Ticket');
  calls[2].next({items:[],total_paginas:0});assert.equal(p.consultaExplorador.pagina,1);
  calls[3].next({items:[],total_paginas:0});assert.equal(calls.length,4);
});
test('selector multiestado, catálogo remoto y snapshots de Estado del PNG/drilldown',()=>{
  assert.match(pageHtml,/<mat-select id="oc-estados" multiple/);
  assert.match(pageHtml,/filtros\.datos\?\.estados/);
  assert.match(pageHtml,/\[tiposTicket\]="filtros\.datos\?\.tipos_ticket/);
  assert.match(parent,/estados: \[\.\.\.f\.estados\]/);
  assert.match(parent,/estados: \[\.\.\.this\.aplicados\.estados\]/);
  assert.match(parent,/pagina: 1, tamano: 100, buscar: ''/);
  assert.match(dialog,/estados: \[\.\.\.contexto\.filtros\.estados\]/);
  assert.match(reportHtml,/<b>Estado:<\/b>/);
  assert.match(reportHtml,/\(d\.filtros\.estados \?\? \[\]\)\.join/);
});

test('Motivo viaja repetido solo al listado y detalle; vacío se omite',()=>{
  const {service:s}=serviceFixture();
  const q={...local,motivos:[' Cierre técnico ','Resolved','Cierre tecnico','Resolved',' ','Sin especificar']};
  const before=JSON.stringify(q);
  for(const r of [s.obtenerTicketsOcupabilidad(globalFilters,q),s.obtenerIntervencionesOcupabilidad(globalFilters,'500-1',q)]){
    assertStates(r.params); assert.equal(r.params.get('tipo_ticket'),'Task Ticket');
    assert.deepEqual(r.params.getAll('motivos'),['Cierre tecnico','Cierre técnico','Resolved','Sin especificar']);
  }
  assert.equal(JSON.stringify(q),before);
  assert.equal(s.obtenerTicketsOcupabilidad(globalFilters,{...q,motivos:[]}).params.getAll('motivos'),null);
  assert.equal(s.obtenerIntervencionesOcupabilidad(globalFilters,'500-1').params.getAll('motivos'),null);
  assert.equal(s.obtenerKpisOcupabilidad({...globalFilters,motivos:q.motivos}).params.getAll('motivos'),null);
  assert.equal(s.obtenerOcupabilidadResolutores(globalFilters,{...matrix,motivos:q.motivos}).params.getAll('motivos'),null);
  assert.equal(s.obtenerDrilldownOcupabilidad(globalFilters,{...q,resolutor:'Pedro',dia:'2026-12-28',semana_desde:'2026-12-28'}).params.getAll('motivos'),null);
});
test('padre reinicia página, cancela solicitudes anteriores y conserva selección en detalle',()=>{
  const {p,calls}=pageFixture();
  const elegido=['Resolved','Closed','Resolved'];
  p.cambiarConsultaExplorador({...p.consultaExplorador,motivos:elegido});
  assert.equal(p.consultaExplorador.pagina,1);
  assert.deepEqual(p.consultaExplorador.motivos,['Closed','Resolved']);
  elegido.pop(); elegido.pop(); assert.deepEqual(p.consultaExplorador.motivos,['Closed','Resolved']);
  assert.equal(calls.length,1);
  p.cambiarConsultaExplorador({...p.consultaExplorador,motivos:['Resolved','Closed']});assert.equal(calls.length,1);
  p.cambiarConsultaExplorador({...p.consultaExplorador,pagina:2});
  assert(calls[0].sub.closed);
  assert.deepEqual(calls[1].args[1].motivos,['Closed','Resolved']);
  calls[1].next({items:[{Ticket_ID:'500-2'}],total_paginas:3});
  p.abrirDetalleExplorador('500-2');
  assert.deepEqual(calls[2].args[2].motivos,['Closed','Resolved']);
  assert.notEqual(calls[2].args[2].motivos,p.consultaExplorador.motivos);
  p.cambiarConsultaExplorador({...p.consultaExplorador,motivos:[]});
  assert.equal(p.consultaExplorador.pagina,1);assert.equal(p.consultaExplorador.motivos,undefined);
  assert(calls[2].sub.closed); assert.equal(calls[3].name,'obtenerTicketsOcupabilidad');
  assert.match(pageHtml,/\[motivosTicket\]="filtros\.datos\?\.motivos_ticket/);
});
