/** Contrato compartido por Incidentes, Requerimientos y Tareas Consolidados. */
export type GrupoResolutorFiltro = string | string[];

export function normalizarGruposResolutores(valor: GrupoResolutorFiltro | null | undefined): string[] {
  const grupos = typeof valor === 'string' ? [valor] : (valor ?? []);
  return [...new Set(grupos.map(grupo => grupo.trim()).filter(Boolean))].sort();
}

/** Mantiene el contrato histórico para un grupo; omite el filtro si está vacío. */
export function filtroGruposResolutores(valor: GrupoResolutorFiltro | null | undefined): GrupoResolutorFiltro | undefined {
  const grupos = normalizarGruposResolutores(valor);
  return grupos.length === 0 ? undefined : grupos.length === 1 ? grupos[0] : grupos;
}

/** Solo presentación: nunca utilizar la etiqueta combinada en una consulta HTTP. */
export function etiquetaGruposResolutores(valor: GrupoResolutorFiltro | null | undefined): string {
  const grupos = normalizarGruposResolutores(valor);
  return grupos.length === 0 ? 'Todos' : grupos.length === 1 ? grupos[0] : `${grupos.length} grupos seleccionados`;
}

/** Adaptador para los renderizadores PNG existentes, que reciben texto. */
export function filtrosVisualesReporte<T extends { grupo_resolutor?: GrupoResolutorFiltro }>(filtros: T):
  Omit<T, 'grupo_resolutor'> & { grupo_resolutor?: string } {
  const grupos = normalizarGruposResolutores(filtros.grupo_resolutor);
  return { ...filtros, grupo_resolutor: grupos.length ? grupos.join(' / ') : undefined };
}

/** Restaura los grupos originales para GET y POST, nunca la etiqueta visual. */
export function filtrosConsultaReporte<T extends { grupo_resolutor?: string }>(filtros: T,
  origen: GrupoResolutorFiltro | undefined): Omit<T, 'grupo_resolutor'> & { grupo_resolutor?: GrupoResolutorFiltro } {
  const grupos = normalizarGruposResolutores(origen);
  return grupos.length > 1 ? { ...filtros, grupo_resolutor: grupos } : { ...filtros };
}

/** Evita colisiones entre nombres que contienen el separador visual. */
export function claveReporteConGrupos(clave: string, valor: GrupoResolutorFiltro | undefined): string {
  const grupos = normalizarGruposResolutores(valor);
  return JSON.stringify([clave, grupos]);
}

/** Solo para el indicador especializado de Requerimientos. */
export function incluyeGrupoDBA(valor: GrupoResolutorFiltro | undefined): boolean {
  const grupos = normalizarGruposResolutores(valor);
  return !grupos.length || grupos.some(grupo => grupo.toUpperCase() === 'BASE DE DATOS Y EBS');
}

/** Los reportes conservan su contrato visual; el POST admite el filtro real. */
export type SolicitudReporteConGrupos<T extends { readonly filtros: object }> = Omit<T, 'filtros'> & {
  filtros: Omit<T['filtros'], 'grupo_resolutor'> & { grupo_resolutor?: GrupoResolutorFiltro };
};
