export interface EstadoNavegador {
  habilitado: boolean;
  disponible: boolean;
  estado: 'DESHABILITADO' | 'DISPONIBLE' | 'NO_DISPONIBLE' | 'OCUPADO' | 'CONECTADO';
  visor_conectado: boolean;
  puede_abrir: boolean;
}

export interface ReservaNavegador {
  estado: 'RESERVADO';
  vence_en_segundos: number;
}
