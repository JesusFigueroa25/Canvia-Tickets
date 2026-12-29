"""Ocupabilidad Fase 2.3: padrón activo, regularización por evento, fecha original.

El parámetro grupo conserva el alcance BD histórico; N1 es una extensión
condicionada a actividad BD anterior. Los vínculos temporales son inferidos,
no un identificador de regularización provisto por Serviceaide.
"""
from __future__ import annotations
from datetime import date, timedelta
from sqlalchemy import bindparam, text
from sqlalchemy.orm import Session

GRUPO_OCUPABILIDAD = "BASE DE DATOS Y EBS"
GRUPO_N1 = "N1 Cross Enterprise Data & SAP Platforms"
SIN_ESPECIFICAR = "Sin especificar"
VENTANA_SEGUNDOS = 120  # criterio operativo: incluye cierres observados a 86 y 93 s
FECHA_MIN = date(1900, 1, 1)
FECHA_MAX_EXCLUSIVA = date(2100, 1, 1)


def limites(filtros, *, aplicar_periodo=True, semana_desde=None):
    desde = filtros.desde or FECHA_MIN
    hasta = filtros.hasta + timedelta(days=1) if filtros.hasta else FECHA_MAX_EXCLUSIVA
    if aplicar_periodo and filtros.periodo:
        a, m = map(int, filtros.periodo.split('-'))
        ini = date(a, m, 1)
        fin = date(a + 1, 1, 1) if m == 12 else date(a, m + 1, 1)
        desde, hasta = max(desde, ini), min(hasta, fin)
    if semana_desde is not None:
        desde, hasta = max(desde, semana_desde), min(hasta, semana_desde + timedelta(days=7))
    return desde, hasta


# Identidad de presentación de Report Times; autor efectivo de Manual Updates.
# Misma normalización para ambos orígenes, sin reconstruir nombres automáticos.
def _nombre(expr):
    s = f"(COALESCE({expr}, N'') COLLATE Latin1_General_100_BIN2)"
    for c in (8203, 8204, 8205, 65279):
        s = f"REPLACE({s}, NCHAR({c}), N'')"
    for c in (160, 9, 10, 13):
        s = f"REPLACE({s}, NCHAR({c}), N' ')"
    for _ in range(2):
        s = f"REPLACE({s}, N'  ', N' ')"
    return f"CAST(NULLIF(LTRIM(RTRIM({s})), N'') AS nvarchar(301)) COLLATE Latin1_General_100_CI_AI"


def _autor(alias):
    return _nombre(f"CASE WHEN NULLIF(LTRIM(RTRIM({alias}.work_by_first_name)), N'') IS NOT NULL AND NULLIF(LTRIM(RTRIM({alias}.work_by_last_name)), N'') IS NOT NULL THEN CONCAT(LTRIM(RTRIM({alias}.work_by_first_name)), N' ', LTRIM(RTRIM({alias}.work_by_last_name))) END")


def _tipo(a):
    return f"({a}.Ticket_ID LIKE '100-%' OR {a}.Ticket_ID LIKE '300-%' OR {a}.Ticket_ID LIKE '500-%')"


_TABLAS = ('base', 'decision', 'pairs', 'manual', 'auto', 'tickets', 'bd')
_LIMPIEZA = '\n'.join(f'DROP TABLE IF EXISTS #cv_oc_{n};' for n in _TABLAS)


def _preparar():
    return f"""
SET NOCOUNT ON;
{_LIMPIEZA}
-- Historial independiente de fechas y proyectos seleccionados.
SELECT n.Resolutor, MIN(r.Action_Start_Date) AS PrimeraBD
INTO #cv_oc_bd
FROM dbo.tickets_report_times r
CROSS APPLY (VALUES ({_nombre('r.Nombre_Resolutor')})) n(Resolutor)
WHERE r.Grupo_Resolutor = :grupo AND n.Resolutor IS NOT NULL
GROUP BY n.Resolutor;
CREATE UNIQUE CLUSTERED INDEX ix_cv_bd ON #cv_oc_bd(Resolutor);

-- Semillas por fecha; recuperar historia completa de esos tickets.
SELECT s.Ticket_ID INTO #cv_oc_tickets FROM (
    SELECT r.Ticket_ID COLLATE DATABASE_DEFAULT AS Ticket_ID
    FROM dbo.tickets_report_times r
    WHERE r.Grupo_Resolutor IN (:grupo, :grupo_n1)
      AND r.Action_Start_Date >= :desde AND r.Action_Start_Date < :hasta_exclusiva
      AND {_tipo('r')}
    UNION
    SELECT m.Ticket_ID COLLATE DATABASE_DEFAULT
    FROM dbo.tickets_manual_updates m
    WHERE m.Grupo_Resolutor IN (:grupo, :grupo_n1)
      AND m.Date_Work_Created >= :desde AND m.Date_Work_Created < :hasta_exclusiva
      AND {_tipo('m')}
) s;
CREATE UNIQUE CLUSTERED INDEX ix_cv_tickets ON #cv_oc_tickets(Ticket_ID);

-- Materializar identidad solo una vez por fila de las fuentes.
SELECT r.Report_Time_ID, r.Ticket_ID COLLATE DATABASE_DEFAULT AS Ticket_ID,
       n.Resolutor, NULLIF(LTRIM(RTRIM(r.Proyecto)), N'') COLLATE DATABASE_DEFAULT AS Proyecto,
       r.Action_Start_Date AS Inicio, r.Action_End_Date AS Fin,
       CAST(COALESCE(r.Segundos, r.Horas * 3600) AS decimal(28,8)) AS Segundos
INTO #cv_oc_auto
FROM dbo.tickets_report_times r
JOIN #cv_oc_tickets t ON t.Ticket_ID = r.Ticket_ID COLLATE DATABASE_DEFAULT
CROSS APPLY (VALUES ({_nombre('r.Nombre_Resolutor')})) n(Resolutor)
LEFT JOIN #cv_oc_bd b ON b.Resolutor = n.Resolutor
WHERE r.Grupo_Resolutor = :grupo OR
      (r.Grupo_Resolutor = :grupo_n1 AND b.PrimeraBD < r.Action_Start_Date);
CREATE UNIQUE CLUSTERED INDEX ix_cv_auto_id ON #cv_oc_auto(Report_Time_ID);
CREATE INDEX ix_cv_auto_par ON #cv_oc_auto(Ticket_ID, Resolutor, Inicio);

SELECT m.Actualizacion_ID, m.Ticket_ID COLLATE DATABASE_DEFAULT AS Ticket_ID,
       n.Resolutor, NULLIF(LTRIM(RTRIM(m.Proyecto)), N'') COLLATE DATABASE_DEFAULT AS Proyecto,
       m.Date_Work_Created AS FechaManual,
       CAST(m.work_time_spent_mins * 60 AS decimal(28,8)) AS Segundos
INTO #cv_oc_manual
FROM dbo.tickets_manual_updates m
JOIN #cv_oc_tickets t ON t.Ticket_ID = m.Ticket_ID COLLATE DATABASE_DEFAULT
CROSS APPLY (VALUES ({_autor('m')})) n(Resolutor)
LEFT JOIN #cv_oc_bd b ON b.Resolutor = n.Resolutor
WHERE m.Date_Work_Created IS NOT NULL AND m.work_time_spent_mins > 0 AND
      (m.Grupo_Resolutor = :grupo OR
       (m.Grupo_Resolutor = :grupo_n1 AND b.PrimeraBD < m.Date_Work_Created));
CREATE UNIQUE CLUSTERED INDEX ix_cv_manual_id ON #cv_oc_manual(Actualizacion_ID);
CREATE INDEX ix_cv_manual_par ON #cv_oc_manual(Ticket_ID, Resolutor);

-- Buscar por ticket y autor. No excluir tiempos manuales por incertidumbre.
-- Prioridad: intervalo, proximidad de cierre/inicio, mismo día, previo.
-- Las acciones futuras lejanas de otro día no se sustituyen.
SELECT m.Actualizacion_ID, a.Report_Time_ID, a.Inicio, a.Proyecto,
       a.Segundos AS SegundosOriginales, v.Prioridad, v.Distancia,
       ROW_NUMBER() OVER (PARTITION BY m.Actualizacion_ID ORDER BY
          v.Prioridad, v.Distancia, a.Inicio DESC, a.Report_Time_ID DESC) AS Orden,
       COUNT_BIG(*) OVER (PARTITION BY m.Actualizacion_ID,v.Prioridad) AS EnPrioridad,
        MIN(CAST(a.Inicio AS date)) OVER (PARTITION BY m.Actualizacion_ID,v.Prioridad) AS PrimerDia,
        MAX(CAST(a.Inicio AS date)) OVER (PARTITION BY m.Actualizacion_ID,v.Prioridad) AS UltimoDia
INTO #cv_oc_pairs
FROM #cv_oc_manual m JOIN #cv_oc_auto a
  ON a.Ticket_ID = m.Ticket_ID AND a.Resolutor = m.Resolutor
CROSS APPLY (VALUES (
    CASE WHEN a.Fin >= a.Inicio AND m.FechaManual BETWEEN a.Inicio AND a.Fin THEN 0
         WHEN a.Fin >= a.Inicio AND m.FechaManual > a.Fin
           AND DATEDIFF_BIG(second,a.Fin,m.FechaManual) <= :ventana THEN 1
         WHEN m.FechaManual < a.Inicio AND CAST(m.FechaManual AS date)=CAST(a.Inicio AS date)
           AND DATEDIFF_BIG(second,m.FechaManual,a.Inicio) <= :ventana THEN 1
         WHEN CAST(m.FechaManual AS date)=CAST(a.Inicio AS date) THEN 2
         ELSE 3 END,
    CASE WHEN m.FechaManual < a.Inicio THEN DATEDIFF_BIG(second,m.FechaManual,a.Inicio)
         ELSE ABS(DATEDIFF_BIG(second,CASE WHEN a.Fin >= a.Inicio THEN a.Fin ELSE a.Inicio END,m.FechaManual)) END
)) v(Prioridad,Distancia)
WHERE a.Segundos >= 0 AND (a.Inicio <= m.FechaManual OR CAST(a.Inicio AS date)=CAST(m.FechaManual AS date));
CREATE UNIQUE CLUSTERED INDEX ix_cv_pairs ON #cv_oc_pairs(Actualizacion_ID, Orden);

-- Una decisión por manual. Si no hay candidato, el manual permanece autónomo.
-- Con evidencia temporal única (intervalo o proximidad) se conserva la fecha original.
-- Fase 2.2: en regularizaciones tardías (prioridad 3), también se conserva el
-- día original cuando todos los candidatos elegibles de esa prioridad empiezan
-- el mismo día. Esto resuelve fechas antiguas sin duplicar horas manuales.
-- Si hay candidatos de días distintos, se mantiene la fecha manual y la
-- sustitución determinista anterior. Sin candidato, se mantiene fecha manual.
SELECT m.*, p.Report_Time_ID AS IdCandidato,
       CASE WHEN (p.Prioridad IN (0,1) AND p.EnPrioridad=1)
                  OR (p.Prioridad=3 AND p.PrimerDia=p.UltimoDia)
              THEN CAST(p.Inicio AS date) ELSE CAST(m.FechaManual AS date) END AS Dia,
       COALESCE(p.Proyecto,m.Proyecto,N'Sin especificar') AS ProyectoEfectivo
INTO #cv_oc_decision
FROM #cv_oc_manual m LEFT JOIN #cv_oc_pairs p
  ON p.Actualizacion_ID=m.Actualizacion_ID AND p.Orden=1;
CREATE INDEX ix_cv_decision_candidato ON #cv_oc_decision(IdCandidato);

-- Cada automático se conserva o se sustituye una sola vez. Los manuales
-- positivos se suman por separado (incluidos los que comparten un candidato).
SELECT e.* INTO #cv_oc_base FROM (
    SELECT CAST('REPORT_TIMES' AS varchar(20)) AS Fuente, a.Report_Time_ID AS Evento_ID,
           a.Ticket_ID, COALESCE(a.Resolutor,N'Sin especificar') AS Resolutor,
           COALESCE(a.Proyecto,N'Sin especificar') AS Proyecto,
           CAST(a.Inicio AS date) AS Dia, a.Segundos
    FROM #cv_oc_auto a
    WHERE a.Segundos >= 0 AND a.Inicio >= :desde AND a.Inicio < :hasta_exclusiva
      AND NOT EXISTS (SELECT 1 FROM #cv_oc_decision m WHERE m.IdCandidato=a.Report_Time_ID)
    UNION ALL
    SELECT 'MANUAL_UPDATES', m.Actualizacion_ID,m.Ticket_ID,COALESCE(m.Resolutor,N'Sin especificar'),
           m.ProyectoEfectivo, m.Dia,m.Segundos
    FROM #cv_oc_decision m WHERE m.Dia >= :desde AND m.Dia < :hasta_exclusiva
) e;

"""


# Padrón de usuarios activos suministrado el 04/12/2026 (28 personas).
# Se aplica a todo periodo consultado, no representa vigencia histórica.
# Nombre canónico de Serviceaide; aliases explícitos del CSV de usuarios.
# Mantener este padrón al día cuando cambie el estado de un integrante.
PERSONAL_ACTIVO = (
    ('Walter Requejo Chaname', ()),
    ('Gerardo Cesar Cueva Andagua', ('Gerardo Cueva Andagua',)),
    ('Joselito Vasquez Huamani', ()),
    ('Henry Mendoza Requejo', ()),
    ('Luis Valderrama Santos', ('Luis Benito Valderrama Santos',)),
    ('Nicky Samuel Salvador Caceres', ('Nicky Salvador Caceres',)),
    ('Hitalo Castillo Berru', ()),
    ('Julio Baltazar Davila', ('Julio Cesar Baltazar Davila',)),
    ('Juan Alberto Moreno Albinagorta', ('Juan Moreno Albinagorta',)),
    ('Moises Delgado Valenzuela', ()),
    ('Renzo Mendez Moreno', ()),
    ('Ursula Jimenez Zegarra', ()),
    ('Roller Meza Geri', ('Roller Elias Meza Geri',)),
    ('Royer De La Cruz Quispe', ()),
    ('Josue Arrunategui Aguilar', ()),
    ('Renzo Omar Perez Huilca', ('Renzo Perez Huilca',)),
    ('Elvis Lopez Marcatinco', ()),
    ('Gladys Cabello Pasco', ('Gladys Roxana Cabello Pasco',)),
    ('Christian Casas Tasayco', ()),
    ('Lisandro Reyes Cruz', ()),
    ('Juan Diego Carrion Garcia', ('Juan Carrion Garcia',)),
    ('Neil Angelo Osorio Alvarez', ('Neil Osorio Alvarez',)),
    ('Ledy Fonseca Bustamante', ()),
    ('Estefany Santiago Rabines', ()),
    ('Pedro David Rey Valdiviezo', ('Pedro Rey Valdiviezo',)),
    ('Nemberk Jesús Jara Figueroa', ('Nemberk Jara Figueroa',)),
    ('Bruno Nuñez Rupay', ()),
    ('Pedro Tello Rosales', ()),
)


def _literal_personal(valor: str) -> str:
    # Exclusivo para constantes del padrón; no recibe filtros de la API.
    return "N'" + valor.replace("'", "''") + "'"


def _personal_cte():
    # El motor de Fase 2.2 permanece intacto. Filtrar su salida efectiva
    # antes de TODAS las agregaciones, no solo la dimensión de resolutor.
    # La colación coincide con la normalización de ambos orígenes.
    filas = [
        f"SELECT {_literal_personal(alias)}, {_literal_personal(nombre)}"
        for nombre, aliases in PERSONAL_ACTIVO
        for alias in (nombre, *aliases)
    ]
    padron = "\n    UNION ALL ".join(filas)
    return f"""Personal(Alias, Resolutor) AS (
    {padron}
)"""


def _prioridad(expr):
    return f"COALESCE(NULLIF(LTRIM(RTRIM({expr})),N''),N'Sin especificar') COLLATE DATABASE_DEFAULT"


def _estado(expr):
    # La colación CI_AS de Estado en ambas fuentes se comprobó en Fase 1.
    return f"COALESCE(NULLIF(LTRIM(RTRIM({expr})),N''),N'Sin especificar') COLLATE SQL_Latin1_General_CP1_CI_AS"


def _estado_efectivo(auto, manual):
    # COALESCE antes de trim: una referencia vacía NO cae al manual.
    return _estado(f"COALESCE({auto}, {manual})")


def _base_personal(con_proyectos=False, *, con_prioridad=False, incluir_prioridad=False,
                   con_estados=False, incluir_estado=False):
    # La conciliación precede a cualquier filtro de prioridad. Sin filtro,
    # mantener la consulta histórica salvo el catálogo de opciones.
    incluir_prioridad = incluir_prioridad or con_prioridad
    incluir_estado = incluir_estado or con_estados
    prioridad = _prioridad('r.Prioridad')
    columna = f', {prioridad} AS Prioridad' if incluir_prioridad else ''
    estado = _estado_efectivo('r.Estado', 'mu.Estado')
    if incluir_estado:
        columna += f', {estado} AS Estado'
    joins = """LEFT JOIN #cv_oc_decision m ON e.Fuente='MANUAL_UPDATES' AND e.Evento_ID=m.Actualizacion_ID
    LEFT JOIN dbo.tickets_report_times r ON r.Report_Time_ID=CASE WHEN e.Fuente='REPORT_TIMES' THEN e.Evento_ID ELSE m.IdCandidato END""" if incluir_prioridad or incluir_estado else ''
    if incluir_estado:
        joins += "\n    LEFT JOIN dbo.tickets_manual_updates mu ON e.Fuente='MANUAL_UPDATES' AND e.Evento_ID=mu.Actualizacion_ID"
    condiciones = []
    if con_proyectos:
        condiciones.append('e.Proyecto IN :proyectos')
    if con_prioridad:
        condiciones.append(f'({prioridad}) = :prioridad')
    if con_estados:
        condiciones.append(f'({estado}) IN :estados')
    where = 'WHERE ' + ' AND '.join(condiciones) if condiciones else ''
    return f"""WITH {_personal_cte()}, Base AS (
    SELECT e.Fuente, e.Evento_ID, e.Ticket_ID,
           CAST(p.Resolutor AS nvarchar(301)) COLLATE Latin1_General_100_CI_AI AS Resolutor,
           e.Proyecto, e.Dia, e.Segundos{columna}
    FROM #cv_oc_base e
    INNER JOIN Personal p
      ON e.Resolutor COLLATE Latin1_General_100_CI_AI = p.Alias COLLATE Latin1_General_100_CI_AI
    {joins}
    {where}
)"""


def construir_consulta(tipo, *, con_proyectos=False, con_prioridad=False, con_estados=False, dimension=None, granularidad='mensual'):
    base = _base_personal(con_proyectos, con_prioridad=con_prioridad, incluir_prioridad=tipo in ('opciones', 'catalogo'),
                          con_estados=con_estados, incluir_estado=tipo == 'catalogo')
    if tipo == 'catalogo':
        final = 'SELECT Proyecto AS proyecto, MIN(Dia) AS fecha_min, MAX(Dia) AS fecha_max, Prioridad AS prioridad, Estado AS estado FROM Base GROUP BY GROUPING SETS ((Proyecto),(Prioridad),(Estado)) ORDER BY Proyecto, Prioridad, Estado'
    elif tipo == 'opciones':
        final = 'SELECT Proyecto AS proyecto, MIN(Dia) AS fecha_min, MAX(Dia) AS fecha_max, Prioridad AS prioridad FROM Base GROUP BY GROUPING SETS ((Proyecto),(Prioridad)) ORDER BY Proyecto, Prioridad'
    elif tipo == 'volumen':
        final = '''SELECT YEAR(Dia) AS anio, MONTH(Dia) AS mes, COUNT(DISTINCT Ticket_ID) AS tickets,
          COUNT_BIG(*) AS acciones, SUM(Segundos) AS segundos FROM Base GROUP BY YEAR(Dia),MONTH(Dia) ORDER BY anio,mes'''
    elif tipo == 'dimension':
        if dimension not in ('resolutor','proyecto') or granularidad not in ('semanal','mensual'):
            raise ValueError('Dimensión o granularidad inválida')
        campo = {'resolutor':'Resolutor','proyecto':'Proyecto'}[dimension]
        periodo = 'CONVERT(char(10),Dia,23)' if granularidad == 'semanal' else 'CONVERT(char(7),Dia,23)'
        final = f'SELECT {campo} AS nombre,{periodo} AS periodo,SUM(Segundos) AS segundos FROM Base GROUP BY {campo},{periodo} ORDER BY nombre,periodo'
    elif tipo == 'resumen':
        final = """SELECT GROUPING(YEAR(Dia)) AS es_total,YEAR(Dia) AS anio,MONTH(Dia) AS mes,
          COUNT(DISTINCT Ticket_ID) AS tickets,COUNT_BIG(*) AS acciones,
          COUNT(DISTINCT NULLIF(Resolutor,N'Sin especificar')) AS resolutores,
          COALESCE(SUM(Segundos),0) AS segundos
          FROM Base GROUP BY GROUPING SETS ((),(YEAR(Dia),MONTH(Dia)))
          ORDER BY es_total DESC,anio,mes"""
    else:
        raise ValueError('Consulta de ocupabilidad inválida')
    return _preparar() + '\n;' + base + '\n' + final + ';'


def consultar(db: Session, filtros, tipo: str, *, aplicar_periodo=True, semana_desde=None, dimension=None, granularidad='mensual'):
    desde,hasta = limites(filtros, aplicar_periodo=aplicar_periodo, semana_desde=semana_desde)
    if desde >= hasta:
        return []
    proyectos = [] if filtros.todos_proyectos else list(dict.fromkeys(filtros.proyectos))
    prioridad = getattr(filtros, "prioridad", None)
    estados = getattr(filtros, 'estados', [])
    sql = text(construir_consulta(tipo, con_proyectos=bool(proyectos), con_prioridad=bool(prioridad), con_estados=bool(estados), dimension=dimension, granularidad=granularidad))
    params = {'grupo':filtros.grupo_resolutor,'grupo_n1':GRUPO_N1,'desde':desde,'hasta_exclusiva':hasta,'ventana':VENTANA_SEGUNDOS}
    if prioridad:
        params['prioridad'] = prioridad
    if proyectos:
        sql = sql.bindparams(bindparam('proyectos', expanding=True))
        params['proyectos'] = proyectos
    if estados:
        sql = sql.bindparams(bindparam('estados', expanding=True))
        params['estados'] = estados
    # Todas las operaciones temporales y el SELECT ocurren en la misma conexión.
    # NOCOUNT evita conjuntos intermedios de recuento de filas en pyodbc.
    # Si el lote falla, la sesión de FastAPI debe revertirse/cerrarse como de costumbre.
    try:
        filas = [dict(fila) for fila in db.execute(sql,params).mappings().all()]
    except Exception:
        # No ocultar el error original; la sesión puede quedar invalidada.
        try:
            db.execute(text(_LIMPIEZA + '\nSET NOCOUNT OFF;'))
        except Exception:
            pass
        raise
    db.execute(text(_LIMPIEZA + '\nSET NOCOUNT OFF;'))
    return filas
