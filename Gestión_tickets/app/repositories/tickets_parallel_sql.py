"""SQL Server: extracción, identificación del padre y consolidación temporal."""

SQL_BASE = r"""
DECLARE @Desde datetime2(0) = CAST(:desde AS datetime2(0));
DECLARE @Hasta datetime2(0) = CAST(:hasta_exclusiva AS datetime2(0));
DECLARE @Grupo nvarchar(150) = :grupo;
DECLARE @IncluirDirectosSinConsolidado bit = 1;


-- ============================================================
-- ETAPA 1. EXTRACCION Y NORMALIZACION INICIAL
-- ============================================================

SELECT
    r.Report_Time_ID,
    r.Ticket_ID AS Ticket_Origen,
    r.Ticket_type AS Tipo_Origen,

    CAST(
        LTRIM(RTRIM(
            REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(
                r.Nombre_Resolutor COLLATE Latin1_General_100_BIN2,
                NCHAR(8203), N''),
                NCHAR(8204), N''),
                NCHAR(8205), N''),
                NCHAR(65279), N''),
                NCHAR(160), N' ')
        ))
        AS nvarchar(300)
    ) COLLATE DATABASE_DEFAULT AS Resolutor,

    r.Proyecto AS Proyecto_Origen,
    r.Prioridad AS Prioridad_Origen,
    r.Motivo AS Motivo_Origen,
    r.Descripcion AS Descripcion_Origen,

    r.Action_Start_Date AS Inicio_Original,
    r.Action_End_Date AS Fin_Original,

    CASE
        WHEN r.Action_Start_Date < @Desde THEN @Desde
        ELSE r.Action_Start_Date
    END AS Inicio,

    CASE
        WHEN r.Action_End_Date > @Hasta THEN @Hasta
        ELSE r.Action_End_Date
    END AS Fin

INTO #canvia_pa_Base

FROM dbo.tickets_report_times r

WHERE (@Grupo IS NULL OR r.Grupo_Resolutor = @Grupo)
  AND r.Ticket_type IN (
      N'Incident',
      N'Service Request',
      N'Task Ticket'
  )
  AND r.Action_Start_Date < @Hasta
  AND r.Action_End_Date > @Desde
  AND r.Action_End_Date > r.Action_Start_Date

OPTION (RECOMPILE);


WHILE EXISTS (
    SELECT 1
    FROM #canvia_pa_Base
    WHERE CHARINDEX(
        N'  ',
        Resolutor COLLATE Latin1_General_100_BIN2
    ) > 0
)
BEGIN
    UPDATE #canvia_pa_Base
    SET Resolutor = REPLACE(
        Resolutor COLLATE Latin1_General_100_BIN2,
        N'  ',
        N' '
    )
    WHERE CHARINDEX(
        N'  ',
        Resolutor COLLATE Latin1_General_100_BIN2
    ) > 0;
END;


DELETE FROM #canvia_pa_Base
WHERE NULLIF(Resolutor, N'') IS NULL;





-- ============================================================
-- ETAPA 2. NORMALIZACION DE ACTORES
-- ============================================================

SELECT
    MIN(
        Resolutor COLLATE Latin1_General_100_BIN2
    ) COLLATE DATABASE_DEFAULT AS Resolutor_Canonico

INTO #canvia_pa_Actores
FROM #canvia_pa_Base
GROUP BY Resolutor;


UPDATE b
SET Resolutor = a.Resolutor_Canonico
FROM #canvia_pa_Base b
INNER JOIN #canvia_pa_Actores a
    ON b.Resolutor = a.Resolutor_Canonico;


CREATE INDEX IX_Base_Origen
ON #canvia_pa_Base (
    Ticket_Origen,
    Tipo_Origen
);





-- ============================================================
-- ETAPA 3. IDENTIFICACION DE TICKETS AMBIGUOS
-- ============================================================

SELECT Ticket_Origen
INTO #canvia_pa_DirectosAmbiguos
FROM #canvia_pa_Base

WHERE Tipo_Origen IN (
    N'Incident',
    N'Service Request'
)

GROUP BY Ticket_Origen
HAVING COUNT(DISTINCT Tipo_Origen) > 1;


CREATE UNIQUE INDEX IX_DirectosAmbiguos
ON #canvia_pa_DirectosAmbiguos (
    Ticket_Origen
);





-- ============================================================
-- ETAPA 4. MAPEO DE TICKETS PADRE
-- ============================================================

-- Resolver tareas una sola vez por fila y conservar únicamente claves y fechas.
SELECT
    b.Report_Time_ID,
    b.Ticket_Origen,
    b.Tipo_Origen,
    b.Resolutor,
    b.Inicio_Original,
    b.Fin_Original,
    b.Inicio,
    b.Fin,
    t.Ticket_ID AS Tarea_ID,
    CASE WHEN b.Tipo_Origen = N'Task Ticket'
         THEN t.Ticket_Padre ELSE b.Ticket_Origen END AS Ticket_Padre
INTO #canvia_pa_OrigenPadre
FROM #canvia_pa_Base b
LEFT JOIN dbo.task_consolidated t
    ON b.Tipo_Origen = N'Task Ticket'
    AND t.Ticket_ID = b.Ticket_Origen;

-- Consultar los consolidados por padre distinto, no por registro de trabajo.
SELECT DISTINCT Ticket_Padre
INTO #canvia_pa_Candidatos
FROM #canvia_pa_OrigenPadre
WHERE Ticket_Padre IS NOT NULL;

CREATE UNIQUE CLUSTERED INDEX IX_Candidatos
ON #canvia_pa_Candidatos (Ticket_Padre);

-- Una sola lectura lógica de cada consolidado en el lote. Conservar los
-- campos de ambos tipos para mantener las expresiones CASE de negocio.
SELECT
    k.Ticket_Padre,
    i.Ticket_ID AS Incidente_ID,
    q.Ticket_ID AS Requerimiento_ID,
    i.Proyecto AS I_Proyecto,
    q.Proyecto AS Q_Proyecto,
    i.ALP AS I_ALP,
    q.ALP AS Q_ALP,
    i.Prioridad AS I_Prioridad,
    q.Prioridad AS Q_Prioridad,
    i.Motivo_Estado AS I_Motivo,
    q.Motivo_Estado AS Q_Motivo,
    i.Descripcion AS I_Descripcion,
    q.Descripcion AS Q_Descripcion,
    i.Nombre_Resolutor AS I_Resolutor,
    q.Nombre_Resolutor AS Q_Resolutor
INTO #canvia_pa_CatalogoPadres
FROM #canvia_pa_Candidatos k
LEFT JOIN dbo.incident_consolidated i
    ON i.Ticket_ID = k.Ticket_Padre
LEFT JOIN dbo.requirement_consolidated q
    ON q.Ticket_ID = k.Ticket_Padre
OPTION (RECOMPILE);

-- Los modelos de consolidados declaran Ticket_ID como PK. No ocultar
-- duplicados si el esquema real no cumple ese contrato.
CREATE UNIQUE CLUSTERED INDEX IX_CatalogoPadres
ON #canvia_pa_CatalogoPadres (Ticket_Padre);

CREATE INDEX IX_CatalogoClasificacion
ON #canvia_pa_CatalogoPadres (Ticket_Padre)
INCLUDE (Incidente_ID, Requerimiento_ID);

SELECT
    b.Report_Time_ID,
    b.Ticket_Padre,
    b.Ticket_Origen,
    b.Tipo_Origen,
    b.Resolutor,
    b.Inicio_Original,
    b.Fin_Original,
    b.Inicio,
    b.Fin,

    CASE
        WHEN c.Incidente_ID IS NOT NULL
             AND c.Requerimiento_ID IS NULL
             AND b.Tipo_Origen IN (
                 N'Incident',
                 N'Task Ticket'
             )
        THEN N'Incident'

        WHEN c.Requerimiento_ID IS NOT NULL
             AND c.Incidente_ID IS NULL
             AND b.Tipo_Origen IN (
                 N'Service Request',
                 N'Task Ticket'
             )
        THEN N'Service Request'

        WHEN @IncluirDirectosSinConsolidado = 1
             AND b.Tipo_Origen IN (
                 N'Incident',
                 N'Service Request'
             )
             AND c.Incidente_ID IS NULL
             AND c.Requerimiento_ID IS NULL
             AND da.Ticket_Origen IS NULL
        THEN b.Tipo_Origen

    END AS Tipo_Padre,

    CASE
        WHEN c.Incidente_ID IS NOT NULL
             AND c.Requerimiento_ID IS NULL
             AND b.Tipo_Origen IN (
                 N'Incident',
                 N'Task Ticket'
             )
        THEN N'Consolidado'

        WHEN c.Requerimiento_ID IS NOT NULL
             AND c.Incidente_ID IS NULL
             AND b.Tipo_Origen IN (
                 N'Service Request',
                 N'Task Ticket'
             )
        THEN N'Consolidado'

        WHEN b.Tipo_Origen = N'Task Ticket'
             AND b.Tarea_ID IS NULL
        THEN N'Tarea no encontrada'

        WHEN b.Tipo_Origen = N'Task Ticket'
             AND NULLIF(
                 LTRIM(RTRIM(b.Ticket_Padre)),
                 ''
             ) IS NULL
        THEN N'Tarea sin padre'

        WHEN c.Incidente_ID IS NOT NULL
             OR c.Requerimiento_ID IS NOT NULL
        THEN N'Padre ambiguo o tipo incompatible'

        WHEN b.Tipo_Origen = N'Task Ticket'
        THEN N'Tarea con padre no confirmado'

        WHEN da.Ticket_Origen IS NOT NULL
        THEN N'Directo con tipo ambiguo'

        WHEN @IncluirDirectosSinConsolidado = 1
        THEN N'Report Times (respaldo)'

        ELSE N'Directo sin consolidado (excluido)'

    END AS Fuente_Clasificacion


INTO #canvia_pa_Mapeo
FROM #canvia_pa_OrigenPadre b
LEFT JOIN #canvia_pa_CatalogoPadres c
    ON c.Ticket_Padre = b.Ticket_Padre
LEFT JOIN #canvia_pa_DirectosAmbiguos da
    ON da.Ticket_Origen = b.Ticket_Origen;

CREATE INDEX IX_Mapeo_Padre
ON #canvia_pa_Mapeo (
    Ticket_Padre,
    Tipo_Padre
);





-- ============================================================
-- ETAPA 5. METADATOS Y NORMALIZACION DE PROYECTOS
-- ============================================================

-- Separar claves y ranking de respaldo: no ordenar descripciones NVARCHAR(MAX).
SELECT DISTINCT Ticket_Padre, Tipo_Padre
INTO #canvia_pa_Claves
FROM #canvia_pa_Mapeo
WHERE Tipo_Padre IS NOT NULL;

CREATE UNIQUE CLUSTERED INDEX IX_Claves
ON #canvia_pa_Claves (Ticket_Padre, Tipo_Padre);

WITH UltimoDirecto AS (
    SELECT
        Ticket_Padre,
        Tipo_Padre,
        Report_Time_ID,
        ROW_NUMBER() OVER (
            PARTITION BY Ticket_Padre, Tipo_Padre
            ORDER BY Fin_Original DESC, Inicio_Original DESC, Report_Time_ID DESC
        ) AS rn
    FROM #canvia_pa_Mapeo
    WHERE Fuente_Clasificacion = N'Report Times (respaldo)'
      AND Tipo_Padre IS NOT NULL
)
SELECT Ticket_Padre, Tipo_Padre, Report_Time_ID
INTO #canvia_pa_Respaldo
FROM UltimoDirecto
WHERE rn = 1;

CREATE UNIQUE CLUSTERED INDEX IX_Respaldo
ON #canvia_pa_Respaldo (Ticket_Padre, Tipo_Padre);

-- Report_Time_ID es la PK de origen; recuperar metadatos de respaldo desde
-- la misma extracción, sin leer de nuevo tickets_report_times.
CREATE UNIQUE INDEX IX_Base_ReportTime
ON #canvia_pa_Base (Report_Time_ID);


SELECT
    c.Ticket_Padre,
    c.Tipo_Padre,

    NULLIF(LTRIM(RTRIM(CASE
        WHEN c.Tipo_Padre = N'Incident' AND cat.Incidente_ID IS NOT NULL THEN cat.I_Resolutor
        WHEN c.Tipo_Padre = N'Service Request' AND cat.Requerimiento_ID IS NOT NULL THEN cat.Q_Resolutor
        ELSE NULL
    END)), N'') AS Resolutor_Padre,

    NULLIF(
        LTRIM(RTRIM(
            CASE
                WHEN (c.Tipo_Padre = N'Incident' AND cat.Incidente_ID IS NOT NULL) THEN cat.I_Proyecto
                WHEN (c.Tipo_Padre = N'Service Request' AND cat.Requerimiento_ID IS NOT NULL) THEN cat.Q_Proyecto
                ELSE u.Proyecto_Origen
            END
        )),
        N''
    ) AS Proyecto,

    CASE
        WHEN (c.Tipo_Padre = N'Incident' AND cat.Incidente_ID IS NOT NULL) THEN cat.I_ALP
        WHEN (c.Tipo_Padre = N'Service Request' AND cat.Requerimiento_ID IS NOT NULL) THEN cat.Q_ALP
        ELSE NULL
    END AS ALP,

    NULLIF(
        LTRIM(RTRIM(
            CASE
                WHEN (c.Tipo_Padre = N'Incident' AND cat.Incidente_ID IS NOT NULL) THEN cat.I_Prioridad
                WHEN (c.Tipo_Padre = N'Service Request' AND cat.Requerimiento_ID IS NOT NULL) THEN cat.Q_Prioridad
                ELSE u.Prioridad_Origen
            END
        )),
        N''
    ) AS Prioridad,

    NULLIF(
        LTRIM(RTRIM(
            CASE
                WHEN (c.Tipo_Padre = N'Incident' AND cat.Incidente_ID IS NOT NULL) THEN cat.I_Motivo
                WHEN (c.Tipo_Padre = N'Service Request' AND cat.Requerimiento_ID IS NOT NULL) THEN cat.Q_Motivo
                ELSE u.Motivo_Origen
            END
        )),
        N''
    ) AS Motivo,

    CASE
        WHEN (c.Tipo_Padre = N'Incident' AND cat.Incidente_ID IS NOT NULL) THEN cat.I_Descripcion
        WHEN (c.Tipo_Padre = N'Service Request' AND cat.Requerimiento_ID IS NOT NULL) THEN cat.Q_Descripcion
        ELSE u.Descripcion_Origen
    END AS Descripcion,

    CASE
        WHEN (c.Tipo_Padre = N'Incident' AND cat.Incidente_ID IS NOT NULL)
             OR (c.Tipo_Padre = N'Service Request' AND cat.Requerimiento_ID IS NOT NULL)
        THEN N'Consolidado'
        ELSE N'Report Times (respaldo)'
    END AS Fuente_Metadatos

INTO #canvia_pa_Padres

FROM #canvia_pa_Claves c
LEFT JOIN #canvia_pa_CatalogoPadres cat
    ON cat.Ticket_Padre = c.Ticket_Padre
LEFT JOIN #canvia_pa_Respaldo r
    ON r.Ticket_Padre = c.Ticket_Padre
    AND r.Tipo_Padre = c.Tipo_Padre
LEFT JOIN #canvia_pa_Base u
    ON u.Report_Time_ID = r.Report_Time_ID
OPTION (RECOMPILE);

-- Canonicalizar proyectos por denominacion completa, no por ALP.

SELECT
    MIN(
        Proyecto COLLATE Latin1_General_100_BIN2
    ) COLLATE DATABASE_DEFAULT AS Proyecto_Canonico

INTO #canvia_pa_Clientes

FROM #canvia_pa_Padres

WHERE Proyecto IS NOT NULL

GROUP BY Proyecto;


UPDATE p
SET Proyecto = c.Proyecto_Canonico

FROM #canvia_pa_Padres p

INNER JOIN #canvia_pa_Clientes c
    ON p.Proyecto = c.Proyecto_Canonico;


CREATE UNIQUE INDEX IX_Padres
ON #canvia_pa_Padres (
    Ticket_Padre,
    Tipo_Padre
);





-- ============================================================
-- ETAPA 6. PREPARACION DE INTERVALOS
-- ============================================================
-- Solo claves y limites: las evidencias completas se consultan por ID.

SELECT
    m.Report_Time_ID,
    m.Ticket_Padre,
    m.Tipo_Padre,
    m.Ticket_Origen,
    m.Tipo_Origen,
    m.Resolutor,
    m.Inicio,
    m.Fin

INTO #canvia_pa_Intervalos

FROM #canvia_pa_Mapeo m

INNER JOIN #canvia_pa_Padres p
    ON p.Ticket_Padre = m.Ticket_Padre
    AND p.Tipo_Padre = m.Tipo_Padre
WHERE p.Fuente_Metadatos = N'Consolidado'
  AND p.Resolutor_Padre IS NOT NULL;
-- La igualdad nominal responsable/actor se verifica en ParallelSnapshot
-- antes del barrido. No usar comparaciones parciales ni duplicar normalización.


CREATE INDEX IX_Intervalos_Padre
ON #canvia_pa_Intervalos (
    Ticket_Padre,
    Tipo_Padre,
    Resolutor,
    Inicio,
    Fin,
    Report_Time_ID
);





-- ============================================================
-- ETAPA 7. CONSOLIDACION DE INTERVALOS
-- ============================================================

WITH Ordenados AS (

    SELECT
        Ticket_Padre,
        Tipo_Padre,
        Resolutor,
        Inicio,
        Fin,
        Report_Time_ID,

        MAX(Fin) OVER (
            PARTITION BY
                Ticket_Padre,
                Tipo_Padre,
                Resolutor

            ORDER BY
                Inicio,
                Fin,
                Report_Time_ID

            ROWS BETWEEN
                UNBOUNDED PRECEDING
                AND 1 PRECEDING

        ) AS Fin_Max_Anterior

    FROM #canvia_pa_Intervalos

),

Marcados AS (

    SELECT
        Ticket_Padre,
        Tipo_Padre,
        Resolutor,
        Inicio,
        Fin,
        Report_Time_ID,

        CASE
            WHEN Fin_Max_Anterior IS NULL
                 OR Inicio > Fin_Max_Anterior
            THEN 1
            ELSE 0
        END AS Nuevo_Bloque

    FROM Ordenados

),

Agrupados AS (

    SELECT
        Ticket_Padre,
        Tipo_Padre,
        Resolutor,
        Inicio,
        Fin,

        SUM(Nuevo_Bloque) OVER (
            PARTITION BY
                Ticket_Padre,
                Tipo_Padre,
                Resolutor

            ORDER BY
                Inicio,
                Fin,
                Report_Time_ID

            ROWS UNBOUNDED PRECEDING

        ) AS Bloque

    FROM Marcados

)

SELECT
    Ticket_Padre,
    Tipo_Padre,
    Resolutor,
    MIN(Inicio) AS Inicio,
    MAX(Fin) AS Fin,
    COUNT_BIG(*) AS Intervalos_Origen

INTO #canvia_pa_IntervalosConsolidados

FROM Agrupados

GROUP BY
    Ticket_Padre,
    Tipo_Padre,
    Resolutor,
    Bloque;



"""


TEMP_TABLES = (
    '#canvia_pa_Base',
    '#canvia_pa_Actores',
    '#canvia_pa_DirectosAmbiguos',
    '#canvia_pa_OrigenPadre',
    '#canvia_pa_Candidatos',
    '#canvia_pa_CatalogoPadres',
    '#canvia_pa_Mapeo',
    '#canvia_pa_Claves',
    '#canvia_pa_Respaldo',
    '#canvia_pa_Padres',
    '#canvia_pa_Clientes',
    '#canvia_pa_Intervalos',
    '#canvia_pa_IntervalosConsolidados'
)



# Solo para diagnóstico local: los tiempos se acumulan en una tabla variable.
# La consulta de métricas se ejecuta después de los tres conjuntos de negocio.
PROFILE_SELECT = "SELECT etapa AS canvia_profile_stage, elapsed_us AS canvia_profile_us FROM @CanviaProfile ORDER BY etapa;\n"


def profiled_sql_base() -> str:
    import re

    marks = list(re.finditer(r"(?m)^-- ETAPA ([1-7])\.", SQL_BASE))
    if [int(m.group(1)) for m in marks] != list(range(1, 8)):
        raise RuntimeError("No se identificaron las siete etapas SQL esperadas.")
    declaration = (
        "DECLARE @CanviaProfile TABLE (etapa int NOT NULL, elapsed_us bigint NOT NULL);\n"
        "DECLARE @CanviaStageStart datetime2(7) = SYSUTCDATETIME();\n"
        "DECLARE @CanviaStageEnd datetime2(7);\n"
    )

    def checkpoint(stage: int) -> str:
        return (
            "\nSET @CanviaStageEnd = SYSUTCDATETIME();\n"
            f"INSERT INTO @CanviaProfile VALUES ({stage}, "
            "DATEDIFF_BIG(MICROSECOND, @CanviaStageStart, @CanviaStageEnd));\n"
            "SET @CanviaStageStart = SYSUTCDATETIME();\n"
        )

    chunks = [SQL_BASE[:marks[0].start()], declaration]
    for index, mark in enumerate(marks):
        end = marks[index + 1].start() if index + 1 < len(marks) else len(SQL_BASE)
        chunks.extend((SQL_BASE[mark.start():end], checkpoint(index + 1)))
    return "".join(chunks)


