import { Component, EventEmitter, Input, Output, OnChanges, SimpleChanges } from '@angular/core';
import { N1CedspMatrizOut, N1CedspMatrizFila, N1CedspMetrica, N1CedspDetalleResolutor } from '../../../../models/n1-cedsp';
import { formatearTiempo } from '../../../../utils/formatear-tiempo';
import { mesN1, numeroN1, normalizarN1 } from '../n1-cedsp-chart.utils';
@Component({selector:'app-n1-cedsp-resolver-table',standalone:false,templateUrl:'./n1-cedsp-resolver-table.html',styleUrl:'./n1-cedsp-resolver-table.css'})
export class N1CedspResolverTable implements OnChanges {
  @Input() datos: N1CedspMatrizOut | null = null;
  @Input() cargando = false;
  @Input() error: string | null = null;
  @Output() detalleResolutor = new EventEmitter<N1CedspDetalleResolutor>();
  @Output() reintentar = new EventEmitter<void>();
  metrica: N1CedspMetrica = 'horas_totales';
  busqueda = ''; columnaOrden = 'total'; ordenDescendente = true;
  periodos: string[] = []; filasVisibles: N1CedspMatrizFila[] = [];
  readonly formatearPeriodo = mesN1; readonly formatearNumero = numeroN1;
  ngOnChanges(changes: SimpleChanges): void {
    if (changes['datos']) {
      this.periodos = [...(this.datos?.periodos ?? [])];
      if (!['nombre','total',...this.periodos].includes(this.columnaOrden)) this.columnaOrden='total';
      this.actualizar();
    }
  }
  buscar(e: Event): void { this.busqueda=(e.target as HTMLInputElement).value; this.actualizar(); }
  limpiarBusqueda(): void { this.busqueda=''; this.actualizar(); }
  cambiarMetrica(e: Event): void {
    const v=(e.target as HTMLSelectElement).value;
    if (v==='horas_totales'||v==='tickets') {this.metrica=v;this.columnaOrden='total';this.ordenDescendente=true;this.actualizar();}
  }
  ordenar(c: string): void { if(this.columnaOrden===c) this.ordenDescendente=!this.ordenDescendente; else {this.columnaOrden=c;this.ordenDescendente=c!=='nombre';}this.actualizar(); }
  indicadorOrden(c: string): string {return c!==this.columnaOrden?'↕':this.ordenDescendente?'↓':'↑';}
  private actualizar(): void {
    const q=normalizarN1(this.busqueda);
    this.filasVisibles=(this.datos?.filas ?? []).filter(f=>normalizarN1(`${f.nombre} ${f.torre_operativa ?? ''}`).includes(q)).sort((a,b)=>{
      const n=this.columnaOrden==='nombre'?a.nombre.localeCompare(b.nombre,'es',{sensitivity:'base'}):this.valorOrden(a)-this.valorOrden(b);
      return (this.ordenDescendente?-n:n)||a.nombre.localeCompare(b.nombre,'es');
    });
  }
  private valorOrden(f:N1CedspMatrizFila):number {return this.columnaOrden==='total'?this.obtenerTotal(f):this.obtenerValor(f,this.columnaOrden);}
  obtenerValor(f:N1CedspMatrizFila,p:string):number {const c=f.mensual.find(m=>m.periodo===p);return this.metrica==='tickets'?(c?.tickets??0):(c?.segundos_totales??0)/3600;}
  tieneIntervenciones(f:N1CedspMatrizFila,p:string):boolean {return (f.mensual.find(m=>m.periodo===p)?.acciones??0)>0;}
  obtenerSegundos(f:N1CedspMatrizFila,p:string):number {return f.mensual.find(m=>m.periodo===p)?.segundos_totales??0;}
  obtenerTotal(f:N1CedspMatrizFila):number {return this.metrica==='tickets'?f.total.tickets_distintos:f.total.segundos_totales/3600;}
  obtenerTotalSegundos(f:N1CedspMatrizFila):number {return f.total.segundos_totales;}
  intensidad(f:N1CedspMatrizFila,p:string):number {
    // Proporción del acumulado mensual: tickets repetidos entre meses no son aditivos respecto al DISTINCT.
    const den=this.metrica==='tickets'?f.tickets_acumulados_mes:f.total.segundos_totales;
    const num=this.metrica==='tickets'?this.obtenerValor(f,p):this.obtenerSegundos(f,p);
    return den>0?Math.min(1,num/den):0;
  }
  get todasVisibles():boolean {return this.filasVisibles.length===(this.datos?.filas.length??0);}
  get etiquetaTotal():string {return this.metrica==='tickets'?(this.todasVisibles?'TOTAL ÚNICO':'SUMA POR RESOLUTOR'):'TOTAL VISIBLE';}
  totalMes(p:string):number {
    if(this.metrica==='tickets' && this.todasVisibles) return this.datos?.totales_mensuales.find(m=>m.periodo===p)?.tickets??0;
    return this.filasVisibles.reduce((s,f)=>s+this.obtenerValor(f,p),0);
  }
  totalMesSegundos(p:string):number {return this.filasVisibles.reduce((s,f)=>s+this.obtenerSegundos(f,p),0);}
  get totalVisible():number {
    if(this.metrica==='tickets' && this.todasVisibles) return this.datos?.resumen.tickets_distintos??0;
    return this.filasVisibles.reduce((s,f)=>s+this.obtenerTotal(f),0);
  }
  get totalVisibleSegundos():number {return this.filasVisibles.reduce((s,f)=>s+f.total.segundos_totales,0);}
  formatearValor(v:number,s:number):string {return this.metrica==='tickets'?numeroN1(v):formatearTiempo(s);}
  abrirDetalleResolutor(f:N1CedspMatrizFila,periodo?:string):void {
    if(!this.cargando && !this.error && f.resolutor_id!==null) this.detalleResolutor.emit({resolutor_id:f.resolutor_id,...(periodo?{periodo}:{})});
  }
  identificarFila(_i:number,f:N1CedspMatrizFila):string {return f.clave;}
  identificarPeriodo(_i:number,p:string):string {return p;}
}
