// Pruebas aisladas de los componentes reales, sin navegador ni SQL Server.
const assert = require('node:assert/strict');
const { test } = require('node:test');
const fs = require('node:fs');
const path = require('node:path');
const ts = require('typescript');
const root = path.join(__dirname,'../src/app/components');
const child = path.join(root,'charts/Ocupability/ocupability-resolver-table/ocupability-resolver-table');
const parent = path.join(root,'pages/ocupability/ocupability');
class Emitter { constructor(){this.values=[];} emit(value){this.values.push(value);} }
class Subject { next(){} complete(){} }
class Dialog {}
const decorator = () => () => {};
function load(file){
 const transpiled = ts.transpileModule(fs.readFileSync(file+'.ts','utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022,experimentalDecorators:true},reportDiagnostics:true});
 assert.equal(transpiled.diagnostics?.filter(d=>d.category===ts.DiagnosticCategory.Error).length,0);
 const mod={exports:{}};
 new Function('require','module','exports',transpiled.outputText)(name=>{
   if(name==='@angular/core')return {Component:decorator,Input:decorator,Output:decorator,HostListener:decorator,ViewChild:decorator,Optional:decorator,EventEmitter:Emitter};
   if(name==='rxjs')return {Subject};
   if(name.endsWith('/ocupability-ticket-explorer-dialog'))return {OcupabilityTicketExplorerDialog:Dialog};
   if(name.endsWith('/ocupability.utils'))return {numero:String,entero:String,nombreMes:String,nombreDia:String,normalizar:String};
   if(name.endsWith('/formatear-tiempo'))return {formatearTiempo:String};
   if(name==='html-to-image'||name.endsWith('/ocupability-report.utils'))return {};
   throw Error(name);
 },mod,mod.exports);return mod.exports;
}
const {OcupabilityResolverTable:Table}=load(child);
const {Ocupability:Page}=load(parent);
const day='2026-12-14', week=day, nextDay='2026-12-15';
function fixture(){
 const filtros={desde:'2026-12-01',hasta:'2026-12-15',periodo:'2026-12',prioridad:'2-High',grupo_resolutor:'BASE DE DATOS Y EBS',proyectos:['A','B'],estados:['Closed','Resolved'],todos_proyectos:false};
 const consulta={granularidad:'semanal',semana_desde:week,pagina:2,tamano:25,buscar:'Christian'};
 const fila={nombre:'Christian Casas Tasayco',segundos:{[day]:37317,[nextDay]:13,'2026-12-16':3600,'2026-12-17':0},valores:{[day]:10.37,[nextDay]:0,'2026-12-16':1,'2026-12-17':0},segundos_totales:40930,horas_totales:11.37};
 const datos={granularidad:'semanal',semana_desde:week,columnas:[day,nextDay,'2026-12-16','2026-12-17'],items:[fila]};
 const celda={resolutor:fila.nombre,dia:day,semana_desde:week,segundosCelda:37317};
 return {filtros,consulta,fila,datos,celda};
}
function table(){const f=fixture(),t=new Table();Object.assign(t,{filtros:f.filtros,consulta:f.consulta,datos:f.datos});t.ngOnChanges({datos:{},consulta:{}});return {...f,t};}
function page(){const f=fixture(),calls=[],refs=[];const p=new Page({},{markForCheck(){}},{open(component,config){calls.push({component,config});let callback;const ref={close(){this.closed=true;callback?.();},afterClosed(){return {subscribe(fn){callback=fn;}}}};refs.push(ref);return ref;}});p.aplicados=f.filtros;p.consultaResolutor=f.consulta;p.resolutor.datos=f.datos;global.document={fullscreenElement:null};return {...f,p,calls,refs};}
test('selección semanal emite identidad y segundos efectivos',()=>{const {t,fila,celda}=table();assert(t.puedeAbrirCelda(fila,day));t.abrirCelda(fila,day);assert.deepEqual(t.celdaSeleccionada.values,[celda]);});
test('0.00 horas redondeadas con segundos positivos sigue siendo clicable',()=>{const {t,fila}=table();assert(t.puedeAbrirCelda(fila,nextDay));t.abrirCelda(fila,nextDay);assert.equal(t.celdaSeleccionada.values[0].segundosCelda,13);});
test('cero efectivo, fuera de fechas, totales y meses no abren',()=>{const {t,fila}=table();t.filtros.hasta='2026-12-17';for(const d of ['2026-12-17','2026-12-18','total','2026-12'])assert.equal(t.puedeAbrirCelda(fila,d),false);t.filtros.hasta=nextDay;assert.equal(t.puedeAbrirCelda(fila,'2026-12-16'),false);t.consulta.granularidad='mensual';assert.equal(t.puedeAbrirCelda(fila,day),false);});
test('no emite durante carga, error, semana obsoleta ni fila ajena',()=>{const {t,fila}=table();t.cargando=true;t.abrirCelda(fila,day);t.cargando=false;t.error='error';t.abrirCelda(fila,day);t.error=null;t.consulta.semana_desde='2026-12-07';t.abrirCelda(fila,day);t.consulta.semana_desde=week;t.abrirCelda({...fila},day);assert.equal(t.celdaSeleccionada.values.length,0);});
test('respeta periodo activo y mantiene ordenamiento original',()=>{const {t,fila}=table();t.filtros.periodo='2026-11';assert.equal(t.puedeAbrirCelda(fila,day),false);t.ordenar('nombre');assert.equal(t.filas[0],fila);});
test('padre abre MatDialog con snapshot completo y sin búsqueda de matriz',async()=>{const {p,celda,filtros,calls}=page();await p.abrirDrilldownResolutor(celda);assert.equal(calls.length,1);const {component,config}=calls[0];assert.equal(component,Dialog);assert.deepEqual(config.data,{filtros,...celda});assert.notEqual(config.data.filtros,filtros);assert.notEqual(config.data.filtros.proyectos,filtros.proyectos);filtros.proyectos.push('C');assert.deepEqual(config.data.filtros.proyectos,['A','B']);assert.notEqual(config.data.filtros.estados,filtros.estados);filtros.estados.push('Active');assert.deepEqual(config.data.filtros.estados,['Closed','Resolved']);assert.equal(config.restoreFocus,true);assert.equal(p.consultaResolutor.buscar,'Christian');});
test('padre rechaza datos obsoletos y días fuera del filtro',async()=>{const {p,celda,calls}=page();for(const c of [{...celda,segundosCelda:0},{...celda,resolutor:'Otro'},{...celda,semana_desde:'2026-12-07'},{...celda,dia:'2026-12-16',segundosCelda:3600}])await p.abrirDrilldownResolutor(c);p.consultaResolutor.granularidad='mensual';await p.abrirDrilldownResolutor(celda);assert.equal(calls.length,0);});
test('doble clic no duplica el diálogo y después del cierre puede abrirse',async()=>{const {p,celda,calls,refs}=page();await p.abrirDrilldownResolutor(celda);await p.abrirDrilldownResolutor(celda);assert.equal(calls.length,1);refs[0].close();await p.abrirDrilldownResolutor(celda);assert.equal(calls.length,2);});
test('sale de fullscreen antes de abrir y protege apertura simultánea',async()=>{const {p,celda,calls}=page();let terminar;document.fullscreenElement={};document.exitFullscreen=()=>new Promise(r=>{terminar=()=>{document.fullscreenElement=null;r();};});const pending=p.abrirDrilldownResolutor(celda);await p.abrirDrilldownResolutor(celda);assert.equal(calls.length,0);terminar();await pending;assert.equal(calls.length,1);});
test('si cambia la matriz durante la salida fullscreen no abre datos obsoletos',async()=>{const {p,celda,calls}=page();let terminar;document.fullscreenElement={};document.exitFullscreen=()=>new Promise(r=>{terminar=()=>{document.fullscreenElement=null;r();};});const pending=p.abrirDrilldownResolutor(celda);p.invalidarDrilldown();terminar();await pending;assert.equal(calls.length,0);});
test('fallo de fullscreen se informa y permite reintentar',async()=>{const {p,celda,calls}=page();document.fullscreenElement={};document.exitFullscreen=async()=>{throw Error('denegado');};await p.abrirDrilldownResolutor(celda);assert(p.errorDrilldown);assert.equal(calls.length,0);document.fullscreenElement=null;await p.abrirDrilldownResolutor(celda);assert.equal(calls.length,1);assert.equal(p.errorDrilldown,'');});
test('recarga y destrucción cierran únicamente el diálogo de la matriz',async()=>{const {p,celda,calls,refs}=page();await p.abrirDrilldownResolutor(celda);p.invalidarDrilldown();assert(refs[0].closed);await p.abrirDrilldownResolutor(celda);p.ngOnDestroy();assert(refs[1].closed);await p.abrirDrilldownResolutor(celda);assert.equal(calls.length,2);});
test('plantillas enlazan el evento solo en celdas semanales, no en totales ni PNG',()=>{const h=fs.readFileSync(child+'.html','utf8'),p=fs.readFileSync(parent+'.html','utf8');assert.match(h,/\*ngIf="puedeAbrirCelda\(f,p\); else celdaSinDetalle"/);assert.equal((h.match(/\(click\)="abrirCelda/g)||[]).length,1);assert(!h.split('<tfoot>')[1].includes('abrirCelda'));assert.equal((p.match(/\(celdaSeleccionada\)="abrirDrilldownResolutor\(\$event\)"/g)||[]).length,1);});
