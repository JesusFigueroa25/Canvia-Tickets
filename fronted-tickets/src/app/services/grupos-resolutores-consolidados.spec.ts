import { HttpClient, HttpParams } from '@angular/common/http';
import { of } from 'rxjs';
import { describe, expect, it, vi } from 'vitest';
import { IncidentConsolidatedService } from './incident-consolidated.service';
import { RequirementConsolidatedService } from './requirement-consolidated.service';
import { TaskConsolidatedService } from './task-consolidated.service';
import { normalizarGruposResolutores, filtroGruposResolutores, etiquetaGruposResolutores,
  filtrosVisualesReporte, filtrosConsultaReporte, claveReporteConGrupos, incluyeGrupoDBA } from '../utils/grupos-resolutores';

const BD = 'BASE DE DATOS Y EBS';
const N1 = 'N1 Cross Enterprise Data & SAP Platforms';
const SAP = 'APLICACIONES SAP';

describe('Filtro múltiple de grupos resolutores', () => {
  it('normaliza sin modificar la selección original ni separar nombres por comas', () => {
    const valor = [N1, ` ${BD} `, N1, '', 'Grupo, especial'];
    expect(normalizarGruposResolutores(valor)).toEqual([BD, 'Grupo, especial', N1]);
    expect(valor).toEqual([N1, ` ${BD} `, N1, '', 'Grupo, especial']);
    expect(filtroGruposResolutores([BD])).toBe(BD);
    expect(filtroGruposResolutores([])).toBeUndefined();
    expect(etiquetaGruposResolutores([BD, N1])).toBe('2 grupos seleccionados');
  });
  it('mantiene la etiqueta de impresión separada de los filtros enviados', () => {
    const visual = filtrosVisualesReporte({ grupo_resolutor: [N1, BD], desde: '2026-11-01' });
    expect(visual.grupo_resolutor).toBe(`${BD} / ${N1}`);
    expect(filtrosConsultaReporte(visual, [N1, BD]).grupo_resolutor).toEqual([BD, N1]);
    expect(filtrosConsultaReporte(visual, [N1, BD]).desde).toBe('2026-11-01');
    expect(claveReporteConGrupos('clave', [N1, BD, BD])).toBe(claveReporteConGrupos('clave', [BD, N1]));
    expect(claveReporteConGrupos('clave', [BD, N1])).not.toBe(claveReporteConGrupos('clave', [BD]));
  });
  it('conserva el alcance de Ocupabilidad DBA', () => {
    expect(incluyeGrupoDBA(undefined)).toBe(true);
    expect(incluyeGrupoDBA([BD, N1])).toBe(true);
    expect(incluyeGrupoDBA([N1, SAP])).toBe(false);
    expect(incluyeGrupoDBA(BD)).toBe(true);
  });
  for (const Servicio of [IncidentConsolidatedService, RequirementConsolidatedService, TaskConsolidatedService]) {
    it(`${Servicio.name}: parámetros repetidos, otros filtros y selección vacía`, () => {
      const get = vi.fn((_url: string, _opciones: { params: HttpParams }) => of({}));
      const servicio = new Servicio({ get } as unknown as HttpClient);
      servicio.obtenerKpis({ grupo_resolutor: [N1, BD, N1], desde: '2026-11-01', hasta: '2026-11-30',
        nombre_resolutor: 'Jara Figueroa,Nemberk Jesús', proyectos_excluidos: ['P1', 'P2'] });
      const params = get.mock.calls[0][1].params;
      expect(params.getAll('grupo_resolutor')).toEqual([BD, N1]);
      expect(params.get('desde')).toBe('2026-11-01');
      expect(params.get('hasta')).toBe('2026-11-30');
      expect(params.get('nombre_resolutor')).toBe('Jara Figueroa,Nemberk Jesús');
      expect(params.getAll('proyectos_excluidos')).toEqual(['P1', 'P2']);
      expect(new URLSearchParams(params.toString()).getAll('grupo_resolutor')).toEqual([BD, N1]);
      servicio.obtenerKpis({ grupo_resolutor: BD });
      expect(get.mock.calls[1][1].params.getAll('grupo_resolutor')).toEqual([BD]);
      servicio.obtenerKpis({ grupo_resolutor: [] });
      expect(get.mock.calls[2][1].params.has('grupo_resolutor')).toBe(false);
    });
  }
});
