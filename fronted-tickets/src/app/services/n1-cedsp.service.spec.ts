import { HttpClient, HttpParams } from '@angular/common/http';
import { of } from 'rxjs';
import { describe, expect, it, vi } from 'vitest';
import { N1CedspService } from './n1-cedsp.service';

function preparar() {
  const get = vi.fn((_url: string, _options: { params: HttpParams }) => of({}));
  return { get, service: new N1CedspService({ get } as unknown as HttpClient) };
}

describe('N1 CEDSP — contrato HTTP', () => {
  it('usa las seis rutas GET independientes y ambas torres por defecto', () => {
    const { get, service } = preparar();
    service.obtenerFiltros(); service.obtenerKpis(); service.obtenerVolumenMensual();
    service.obtenerTiemposResolutoresMatriz(); service.obtenerTiemposProyectosMatriz(); service.obtenerExplorador({});
    expect(get.mock.calls.map(c => c[0])).toEqual([
      'api/n1-cedsp/filters', 'api/n1-cedsp/kpis', 'api/n1-cedsp/volumen-mensual',
      'api/n1-cedsp/tiempos-resolutores-matriz', 'api/n1-cedsp/tiempos-proyectos-matriz', 'api/n1-cedsp/explorador-tickets',
    ]);
    for (const [, { params }] of get.mock.calls) {
      expect(params.getAll('grupo_resolutor')).toEqual(['APLICACIONES SAP', 'BASE DE DATOS Y EBS']);
      expect(params.get('todos_proyectos')).toBe('true');
      expect(params.has('proyectos')).toBe(false);
    }
  });
  it('envía parámetros repetidos y canonicaliza selecciones equivalentes', () => {
    const { get, service } = preparar();
    service.obtenerKpis({ desde: '2026-01-01', hasta: '2026-12-13', grupo_resolutor: ['BASE DE DATOS Y EBS', 'APLICACIONES SAP'], proyectos: ['B & SAP', ' A ', 'B & SAP'] });
    const p = get.mock.calls[0][1].params;
    expect(p.getAll('grupo_resolutor')).toEqual(['APLICACIONES SAP', 'BASE DE DATOS Y EBS']);
    expect(p.getAll('proyectos')).toEqual(['A', 'B & SAP']);
    expect(p.get('todos_proyectos')).toBe('false');
    expect(p.get('desde')).toBe('2026-01-01');
    expect(p.get('hasta')).toBe('2026-12-13');
    expect(p.toString()).toContain('B%20%26%20SAP');
  });
  it('no transforma selecciones vacías o contradictorias en todo el catálogo', () => {
    const { get, service } = preparar();
    expect(() => service.obtenerKpis({ grupo_resolutor: [] })).toThrow();
    expect(() => service.obtenerKpis({ proyectos: [], todos_proyectos: false })).toThrow();
    expect(() => service.obtenerKpis({ proyectos: ['X'], todos_proyectos: true })).toThrow();
    expect(get).not.toHaveBeenCalled();
  });
  it('envía filtros locales del explorador sin alterar los globales', () => {
    const { get, service } = preparar();
    service.obtenerExplorador({ grupo_resolutor: ['BASE DE DATOS Y EBS'], todos_proyectos: true }, { resolutor_id: 11, periodo: '2026-10', buscar_ticket: ' 100-1 ', pagina: 2, tamano: 50 });
    const p = get.mock.calls[0][1].params;
    expect(p.getAll('grupo_resolutor')).toEqual(['BASE DE DATOS Y EBS']);
    expect(p.get('resolutor_id')).toBe('11'); expect(p.get('periodo')).toBe('2026-10');
    expect(p.get('buscar_ticket')).toBe('100-1'); expect(p.get('pagina')).toBe('2'); expect(p.get('tamano')).toBe('50');
  });
});
