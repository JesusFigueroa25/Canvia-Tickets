export type ModoAutomatizacion = 'validar' | 'importar';

export interface ConfiguracionAutomatizacion {
  id: number;
  enabled: 0 | 1;
  hour: string;
  mode: ModoAutomatizacion;
}

export interface GuardarConfiguracion {
  enabled: boolean;
  hour: string;
  mode: ModoAutomatizacion;
}

export interface SolicitudEjecucion {
  desde: string;
  hasta: string;
  mode: ModoAutomatizacion;
}

export interface EjecucionAceptada {
  id: number;
  estado: 'PENDIENTE';
}

export interface EjecucionAutomatizacion extends SolicitudEjecucion {
  id: number;
  created: string;
  updated: string;
  state: string;
  schedule_key: string | null;
  result: string | null;
}

export interface CoherenciaCache {
  pid: number;
  registro_id: string;
  identidad_configurada: boolean;
  generaciones: Record<string, string>;
  marcadores_pendientes: number;
  cache_habilitada: boolean;
  modulos: Record<string, Record<string, unknown>>;
}

export interface ResultadoReporte {
  tipo: string;
  estado: string;
  codigo?: number;
  filas_excel?: number;
  filas_procesadas?: number;
  filas_staging?: number;
  nuevos?: number;
  modificados?: number;
  sin_cambios?: number;
  filas_rechazadas?: number;
  tickets_distintos?: number;
  auditoria?: AuditoriaSql;
}

export interface ResultadoEjecucion {
  validacion: { proceso?: number; manual?: number };
  importacion: ResultadoReporte[];
  reportes: ResultadoReporte[];
  descarga?: string;
  error?: string;
  noReconocido: boolean;
}


export type AccionSesion = 'verificar' | 'login' | 'logout';

export interface EstadoWorker {
  worker: 'NO_INICIADO' | 'ACTIVO' | 'NO_DISPONIBLE';
  sesion: string;
  heartbeat: string | null;
  ultima_verificacion: string | null;
  actividad: string | null;
  importacion_habilitada: boolean;
  acciones_habilitadas: boolean;
  comando: { id: string; accion: AccionSesion; estado: string; actualizado: string } | null;
}

export interface AuditoriaSql {
  estado: 'CONFIRMADO_SQL' | 'NO_VERIFICADO' | 'NO_COINCIDE';
  id?: number;
  verificado_en?: string;
}
