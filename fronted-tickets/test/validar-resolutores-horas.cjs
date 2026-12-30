// Ejecutar: node --test test/validar-resolutores-horas.cjs
// Pruebas de lógica y cableado con datos sintéticos; no requieren SQL ni HTTP real.
// Se ejecutan los métodos originales extraídos con AST de TypeScript; los efectos
// de Angular/HTTP ajenos a Resolutores se simulan. No reemplaza ng build o E2E.
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const ts = require('typescript');
const { Subject, takeUntil, of } = require('rxjs');
const app = path.join(__dirname, '..', 'src', 'app');
const modulos = ['incident-consolidated','requirement-consolidated','task-consolidated','change-consolidated','incident-sla','requirement-sla'];
const read = p => fs.readFileSync(path.join(app,p),'utf8');
function transpilar(src, globals = {}) {
  const js = ts.transpileModule(src, {compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS, experimentalDecorators: true }}).outputText;
  const exports = {};
  new Function('exports', ...Object.keys(globals), js)(exports,...Object.values(globals));
  return exports;
}
const util = transpilar(read('utils/resolutor-metrica.ts'));
function clase(p, miembros, globals = {}) {
  const src = ts.createSourceFile(p, read(p), ts.ScriptTarget.Latest, true);
  const c = src.statements.find(n => ts.isClassDeclaration(n) &&
    (!miembros || miembros.every(nombre => n.members.some(m => m.name?.getText(src) === nombre))));
  assert.ok(c, p);
  const seleccion = c.members.filter(m => m.name && (!miembros || miembros.includes(m.name.getText(src))));
  if (miembros) assert.equal(seleccion.length, miembros.length, p);
  // Preserva las implementaciones, elimina solo decoradores para ejecución aislada.
  const printer = ts.createPrinter();
  const code = seleccion.map(m => {
    const t = printer.printNode(ts.EmitHint.Unspecified,m,src);
    return t.replace(/^\s*@(Input|Output)\(\)\s*/gm,'');
  }).join('\n');
  return transpilar('export class Prueba {\n'+code+'\n}',globals).Prueba;
}
const autor = 'Ana Perez Soto', asignado = 'Perez Soto,Ana';
const id = {nombre_resolutor:autor,nombre_resolutor_asignado:asignado,estado_asignado:'unica',candidatos_asignados:[asignado]};
const mes = {periodo:'OCT-26',tickets:0,horas:1.2345,segundos:4444.2};
const fila = {nombre_resolutor:autor,total_tickets:0,total_horas:mes.horas,total_segundos:mes.segundos,mensual:[mes],identidad:id};
const horas = {metrica:'horas',periodos:[{periodo:'OCT-26',anio:2026,mes:10}],resolutores:[fila],
  totales_mensuales:[{...mes,horas:50,segundos:180000}],total_general:0,total_general_horas:50,total_general_segundos:180000,
  total_resolutores:9,pagina:1,tamano:5,total_paginas:2,limite:5,opciones_resolutores:[autor,'Otro autor'],
  identidades_resolutores:[id],estado_resolutor:'todos',resolutor_horas:null};
const tickets = {periodos:horas.periodos,resolutores:[{nombre_resolutor:asignado,total_tickets:31,mensual:[{periodo:'OCT-26',tickets:31}]}],
  totales_mensuales:[{periodo:'OCT-26',tickets:99}],total_general:99,total_resolutores:10,pagina:1,tamano:5,total_paginas:2,limite:5};
const filtroBase = {desde:'2026-10-01',hasta:'2026-10-31',grupo_resolutor:'GRUPO A',proyecto:'PROY X',prioridad:'P2',ticket_id:'TEST-1',periodo:'2026-10'};
const members = ['metricaResolutores','identidadResolutorHoras','resolutorSeleccionado','resolutorVisible','opcionesResolutoresMetrica','avisoResolutorIdentidad','cambiarMetricaResolutores','cambiarResolutor','cargarRendimientoResolutores','cargarTicketsPorResolutor'];
function padre(m) {
  const C = clase('components/pages/'+m+'/'+m+'.ts',members,{...util,takeUntil});
  const p = new C();
  p.filtrosActuales = {...filtroBase};
  p.opcionesFiltros = {nombres_resolutores:[asignado,'Otro asignado']};
  p.paginaResolutores=3; p.tamanoResolutores=5; p.limiteTicketsPorResolutor=10;
  p.solicitudDashboard=1; p.solicitudRendimientoResolutores=0; p.solicitudTicketsPorResolutor=0;
  p.cancelarRendimientoResolutores$=new Subject(); p.cancelarTicketsPorResolutor$=new Subject();
  p.changeDetector={markForCheck(){}};
  p.reiniciarBusquedaDescripciones=()=>{}; p.reiniciarBusquedaDetalles=()=>{};
  p.cargarOpcionesProyectos=()=>{}; p.registrarError=()=>{};
  const llamadas=[]; let global=0; const pendiente=[];
  const servicio = {
    obtenerRendimientoResolutores(...args) { llamadas.push(['tabla',...args]); if(p.diferir){const s=new Subject();pendiente.push(s);return s;} return of(args[3]==='horas'?horas:tickets); },
    obtenerTicketsPorResolutor(...args) { llamadas.push(['grafico',...args]); if(p.diferir){const s=new Subject();pendiente.push(s);return s;} return of(args[2]==='horas'?horas:tickets); }
  };
  const camel=m.replace(/-([a-z])/g,(_,c)=>c.toUpperCase());
  p[camel+'Service']=servicio;
  p.cargarDashboard=()=>{global++;p.cargarRendimientoResolutores();p.cargarTicketsPorResolutor()};
  return {p,llamadas,pendiente,global:()=>global};
}
for(const m of modulos){
  test(m+' — filtro global, cambio sincronizado, Top y página',()=>{
    const {p,llamadas,global}=padre(m);
    assert.equal(p.metricaResolutores,'tickets');
    p.cambiarResolutor(asignado);
    assert.equal(global(),1);
    assert.equal(p.filtrosActuales.nombre_resolutor,asignado);
    p.cambiarMetricaResolutores('horas');
    assert.equal(global(),1);
    assert.equal(p.paginaResolutores,1);
    assert.equal(p.limiteTicketsPorResolutor,10);
    assert.equal(llamadas.at(-2)[4],'horas'); assert.equal(llamadas.at(-1)[3],'horas');
    assert.equal(llamadas.at(-1)[1].nombre_resolutor,asignado);
    // Simular selección a través del mismo evento global desde Horas
    p.cambiarResolutor(autor);
    assert.equal(global(),2);
    assert.equal(p.resolutorSeleccionado,asignado);
    assert.equal(p.resolutorVisible,autor);
    assert.equal(llamadas.at(-2)[1].nombre_resolutor,autor);
    assert.equal(llamadas.at(-1)[1].nombre_resolutor,autor);
    assert.equal(p.filtrosActuales.nombre_resolutor,asignado);
    p.cambiarMetricaResolutores('tickets');
    assert.equal(p.resolutorVisible,asignado);
    assert.equal(llamadas.at(-1)[1].nombre_resolutor,asignado);
    p.cambiarMetricaResolutores('horas');
    assert.equal(p.resolutorVisible,autor);
    assert.equal(llamadas.at(-1)[1].nombre_resolutor,autor);
    assert.deepEqual(p.opcionesResolutoresMetrica,horas.opciones_resolutores);
    p.cambiarResolutor(null);
    assert.equal(global(),3);
    assert.equal(p.resolutorVisible,null);
    assert.equal(llamadas.at(-1)[1].nombre_resolutor,undefined);
    const {nombre_resolutor,...resto}=p.filtrosActuales;
    assert.deepEqual(resto,filtroBase);
  });
  test(m+' — respuestas anteriores no reemplazan la métrica actual',()=>{
    const {p,pendiente}=padre(m);
    p.diferir=true;
    p.cargarRendimientoResolutores();p.cargarTicketsPorResolutor();
    p.cambiarMetricaResolutores('horas');
    pendiente[2].next(horas);pendiente[3].next(horas);
    pendiente[0].next(tickets);pendiente[1].next(tickets);
    assert.equal(p.rendimientoResolutores,horas);
    assert.equal(p.ticketsPorResolutor,horas);
  });
  test(m+' — ambos endpoints, parámetro métrica y bindings',()=>{
    class Params { constructor(v={}){this.v=v} set(k,v){return new Params({...this.v,[k]:v})} }
    const C=clase('services/'+m+'.service.ts',['obtenerRendimientoResolutores','obtenerTicketsPorResolutor']);
    const s=new C();
    s.apiUrl='api/'+m;s.servidor='api';s.recurso=m;
    s.construirParametros=f=>new Params(f);
    s.http=s.clienteHTTP={get:(url,{params})=>({url,params:params.v})};
    const filtro={...filtroBase,nombre_resolutor:asignado};
    assert.deepEqual(s.obtenerRendimientoResolutores(filtro,2,10,'horas'),{url:'api/'+m+'/rendimiento-resolutores',params:{...filtro,pagina:'2',tamano:'10',metrica:'horas'}});
    assert.deepEqual(s.obtenerTicketsPorResolutor(filtro,15,'horas'),{url:'api/'+m+'/tickets-por-resolutor',params:{...filtro,tamano:'15',metrica:'horas'}});
    assert.equal(s.obtenerRendimientoResolutores(filtro).params.metrica,'tickets');
    assert.equal(s.obtenerTicketsPorResolutor(filtro).params.metrica,'tickets');
    const html=read('components/pages/'+m+'/'+m+'.html');
    for(const selector of ['app-resolutor-performance-table','app-resolver-monthly-tickets']){
      const tag=html.match(new RegExp('<'+selector+'[\\s\\S]*?>'))[0];
      assert.ok(tag.includes('[metrica]="metricaResolutores"'));
      assert.ok(tag.includes('(metricaChange)="cambiarMetricaResolutores($event)"'));
      if(selector.includes('performance')){
        assert.ok(tag.includes('(resolutorChange)="cambiarResolutor($event)"'));
        assert.ok(tag.includes('[resolutorSeleccionado]="resolutorVisible"'));
      }
    }
  });
}
test('Identidad sin correspondencia o ambigua no se convierte en Todos ni combina nombres',()=>{
  for(const estado of ['ambigua','sin_correspondencia']){
    const ident={...id,estado_asignado:estado,nombre_resolutor_asignado:null};
    assert.equal(util.nombreAsignado(ident),autor);
    assert.equal(util.filtrosMetrica({nombre_resolutor:autor},'horas',ident).nombre_resolutor,autor);
    assert.ok(util.avisoIdentidad(ident,null));
  }
  assert.equal(util.seleccionVisible('horas',asignado,null,{resolutor_horas:autor}),autor);
  assert.deepEqual(util.opcionesMetrica('horas',[],{opciones_resolutores:[]},autor),[autor]);
});
test('Tabla: métricas, intensidad, footer global, duración y evento único fila/selector',()=>{
  class EventEmitter{emit(x){this.value=x}}
  const C=clase('components/charts/Consolidated/resolver-performance-table/resolver-performance-table.ts',null,{...util,EventEmitter});
  const t=new C();
  t.datos=tickets; assert.equal(t.totalGeneral,99);
  t.datos=horas;t.metrica='horas';
  assert.equal(t.totalGeneral,50);assert.equal(t.totalFila(fila),1.2345);
  assert.equal(t.valorMes(mes),1.2345);assert.equal(t.intensidad(fila,mes),1);
  assert.equal(t.formatoNumero,'1.2-2');
  assert.equal(t.tooltipDuracion(mes.segundos),'1 h 14 min 4.2 s');
  t.seleccionarFila(fila);assert.equal(t.resolutorChange.value,autor);
  t.seleccionarResolutor(null);assert.equal(t.resolutorChange.value,null);
  t.cambiarMetrica('tickets');assert.equal(t.metricaChange.value,'tickets');
});
test('Gráfico: agrupado y detallado con HH, tooltips exactos, volver a Tickets',()=>{
  class EventEmitter{emit(x){this.value=x}}
  const C=clase('components/charts/Consolidated/resolver-monthly-tickets/resolver-monthly-tickets.ts',null,
    {...util,EventEmitter,auroraSoftChart:()=>({}),ChartDataLabels:{},withCanviaChartTheme:x=>x});
  const c=new C();
  c.datos=horas;c.metrica='horas';
  for(const detallado of [false,true]){
    c.mostrarMesesEnEjeX=detallado;c.ngOnChanges({datos:{}});
    assert.equal(c.chartData.datasets[0].data[0],1.2345);
    assert.equal(c.chartOptions.scales.y.title.text,'Horas (HH)');
    const tooltip=c.chartOptions.plugins.tooltip.callbacks.label({parsed:{y:1.2345},dataIndex:0,dataset:{label:'OCT-26'}});
    assert.match(tooltip,/1\.23 HH \(1 h 14 min 4\.2 s\)/);
  }
  c.datos=tickets;c.metrica='tickets';c.ngOnChanges({metrica:{}});
  assert.equal(c.chartData.datasets[0].data[0],31);
  assert.equal(c.chartOptions.scales.y.title.text,'Número de tickets');
});
