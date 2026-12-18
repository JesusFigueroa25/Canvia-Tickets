/** Paleta compartida de los gráficos interactivos CANVIA.
 * No usar en los componentes de los reportes descargables.
 */
export function getCanviaChartPalette(dark: boolean) {
  return dark
    ? {
        text: '#CBD5E1',
        title: '#F1F5F9',
        grid: 'rgba(148, 163, 184, .15)',
        border: '#354152',
        tooltipBackground: '#132B24',
        tooltipText: '#F1F5F9'
      }
    : {
        text: '#475467',
        title: '#344054',
        grid: 'rgba(16, 24, 40, .07)',
        border: '#E5E9EE',
        tooltipBackground: '#12392C',
        tooltipText: '#FFFFFF'
      };
}

type OptionsRecord = Record<string, unknown>;

function asRecord(value: unknown): OptionsRecord | undefined {
  if (typeof value !== 'object' || value === null || Array.isArray(value)) {
    return undefined;
  }

  return value as OptionsRecord;
}

/** Reemplaza colores estáticos sin mutar opciones ni sobrescribir callbacks. */
function withColor(value: unknown, color: string): unknown {
  if (value === false) {
    return value;
  }

  const record = asRecord(value);
  if (!record && value !== undefined) {
    return value;
  }

  const originalColor = record?.['color'];
  if (originalColor !== undefined && typeof originalColor !== 'string') {
    return value;
  }

  return { ...record, color };
}

/**
 * Recibe siempre las opciones originales del gráfico en modo claro.
 * Mantiene el tipo concreto (ChartOptions<'bar'>, 'line', etc.).
 * No modifica datasets, escalas numéricas, callbacks ni Chart.defaults.
 * Las opciones de tooltip y datalabels se conservan para revisión individual.
 */
export function withCanviaChartTheme<T extends object>(options: T, dark: boolean): T {
  if (!dark) {
    return options;
  }

  const palette = getCanviaChartPalette(true);
  const source = options as unknown as OptionsRecord;
  const result: OptionsRecord = { ...source };
  const scales = asRecord(source['scales']);

  if (scales) {
    const themedScales: OptionsRecord = {};

    for (const [key, value] of Object.entries(scales)) {
      const scale = asRecord(value);
      if (!scale) {
        themedScales[key] = value;
        continue;
      }

      const themedScale: OptionsRecord = {
        ...scale,
        ticks: withColor(scale['ticks'], palette.text),
        grid: withColor(scale['grid'], palette.grid)
      };

      // Las escalas radiales no comparten todas las opciones cartesianas.
      if (key !== 'r' && scale['type'] !== 'radialLinear') {
        themedScale['title'] = withColor(scale['title'], palette.text);
        themedScale['border'] = withColor(scale['border'], palette.border);
      }

      for (const group of ['pointLabels', 'angleLines']) {
        if (scale[group] !== undefined) {
          themedScale[group] = withColor(
            scale[group], group === 'pointLabels' ? palette.text : palette.grid
          );
        }
      }

      themedScales[key] = themedScale;
    }

    result['scales'] = themedScales;
  }

  const plugins = asRecord(source['plugins']);
  if (plugins || source['plugins'] === undefined) {
    const themedPlugins: OptionsRecord = { ...plugins };
    const legend = asRecord(plugins?.['legend']);

    if (legend || plugins?.['legend'] === undefined) {
      themedPlugins['legend'] = {
        ...legend,
        labels: withColor(legend?.['labels'], palette.text)
      };
    }

    for (const group of ['title', 'subtitle']) {
      if (plugins?.[group] !== undefined) {
        themedPlugins[group] = withColor(plugins[group], palette.title);
      }
    }

    result['plugins'] = themedPlugins;
  }

  return result as unknown as T;
}
