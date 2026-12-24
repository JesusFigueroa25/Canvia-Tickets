import type { EstadoNavegador } from '../../../models/remote-browser';

export function urlWebSocketNavegador(base: string, origin: string): string {
  const url = new URL('api/automatizaciones/navegador/ws', base);
  // No permitir credenciales en URL, otro origen, ni transporte no cifrado.
  if (url.origin !== origin || url.protocol !== 'https:' || url.username || url.password) {
    throw new Error('El visor requiere HTTPS y el mismo origen de CANVIA.');
  }
  url.protocol = 'wss:';
  return url.href;
}

export function visorOcupado(estado: EstadoNavegador | null): boolean {
  return !!estado?.habilitado && (estado.visor_conectado || ['OCUPADO', 'CONECTADO'].includes(estado.estado));
}

export function puedeAbrirVisor(estado: EstadoNavegador | null): boolean {
  return !!estado?.habilitado && estado.disponible && estado.puede_abrir && !visorOcupado(estado);
}
