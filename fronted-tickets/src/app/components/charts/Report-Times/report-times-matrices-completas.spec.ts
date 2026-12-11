import { SimpleChange } from '@angular/core';
import { describe, expect, it } from 'vitest';
import {
  TicketsReportTimesProjectMatriz,
  TicketsReportTimesResolverMatriz,
  TicketsReportTimesResumen,
} from '../../../models/tickets-report-times';
import { ReportTimesResolverTable } from './report-times-resolver-table/report-times-resolver-table';
import { ReportTimesProjectTable } from './report-times-project-table/report-times-project-table';

const resumen: TicketsReportTimesResumen = {
  tickets_distintos: 1,
  acciones: 1,
  horas_totales: 1,
  segundos_totales: 3600,
  proyectos_distintos: 1,
  resolutores_distintos: 1,
};

function mesesConEneroAlFinal(cantidad: number) {
  return Array.from({ length: cantidad }, (_, i) => {
    // Simula la API paginada anterior: los primeros 100 corresponden a may-dic,
    // y las filas que introducen ene-abr llegan después de la posición 100.
    const mes = i < 100 ? 5 + (i % 8) : 1 + (i % 4);
    return {
      anio: 2026,
      mes,
      periodo: `2026-${String(mes).padStart(2, '0')}`,
      tickets: 1,
      acciones: 1,
      horas_totales: 1,
      segundos_totales: 3600,
    };
  });
}

describe('Report Times — matrices mensuales completas', () => {
  it('Resolutores: contiene enero-diciembre y suma las 165 filas', () => {
    const items = mesesConEneroAlFinal(165).map((item, i) => ({
      ...item,
      resolutor: `Especialista ${i % 10}`,
    }));
    const datos: TicketsReportTimesResolverMatriz = { resumen, items, total: items.length };
    const componente = new ReportTimesResolverTable();
    componente.datos = datos;
    componente.ngOnChanges({ datos: new SimpleChange(null, datos, true) });
    expect(componente.periodos).toHaveLength(12);
    expect(componente.periodos[0]).toBe('2026-01');
    expect(componente.periodos.at(-1)).toBe('2026-12');
    expect(componente.totalRegistros).toBe(165);
    expect(componente.totalVisibleSegundos).toBe(165 * 3600);
  });

  it('Proyectos: contiene enero-diciembre y suma las 173 filas', () => {
    const items = mesesConEneroAlFinal(173).map((item, i) => ({
      ...item,
      proyecto: `103855 PROYECTO ${i % 12}`,
      resolutores_distintos: 1,
    }));
    const datos: TicketsReportTimesProjectMatriz = { resumen, items, total: items.length };
    const componente = new ReportTimesProjectTable();
    componente.datos = datos;
    componente.ngOnChanges({ datos: new SimpleChange(null, datos, true) });
    expect(componente.periodos).toHaveLength(12);
    expect(componente.periodos[0]).toBe('2026-01');
    expect(componente.periodos.at(-1)).toBe('2026-12');
    expect(componente.totalRegistros).toBe(173);
    expect(componente.totalVisibleSegundos).toBe(173 * 3600);
  });
});
