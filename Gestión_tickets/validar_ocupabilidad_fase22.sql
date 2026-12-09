-- CANVIA Fase 2.2: octubre a 4 diciembre; solo tablas temporales.
SET STATISTICS TIME ON;
DECLARE @grupo nvarchar(150)=N'BASE DE DATOS Y EBS',
        @grupo_n1 nvarchar(150)=N'N1 Cross Enterprise Data & SAP Platforms',
        @desde date='2026-10-01', @hasta_exclusiva date='2026-12-05', @ventana int=120;

SET NOCOUNT ON;
DROP TABLE IF EXISTS #cv_oc_base;
DROP TABLE IF EXISTS #cv_oc_decision;
DROP TABLE IF EXISTS #cv_oc_pairs;
DROP TABLE IF EXISTS #cv_oc_manual;
DROP TABLE IF EXISTS #cv_oc_auto;
DROP TABLE IF EXISTS #cv_oc_tickets;
DROP TABLE IF EXISTS #cv_oc_bd;
-- Historial independiente de fechas y proyectos seleccionados.
SELECT n.Resolutor, MIN(r.Action_Start_Date) AS PrimeraBD
INTO #cv_oc_bd
FROM dbo.tickets_report_times r
CROSS APPLY (VALUES (CAST(NULLIF(LTRIM(RTRIM(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE((COALESCE(r.Nombre_Resolutor, N'') COLLATE Latin1_General_100_BIN2), NCHAR(8203), N''), NCHAR(8204), N''), NCHAR(8205), N''), NCHAR(65279), N''), NCHAR(160), N' '), NCHAR(9), N' '), NCHAR(10), N' '), NCHAR(13), N' '), N'  ', N' '), N'  ', N' '))), N'') AS nvarchar(301)) COLLATE Latin1_General_100_CI_AI)) n(Resolutor)
WHERE r.Grupo_Resolutor = @grupo AND n.Resolutor IS NOT NULL
GROUP BY n.Resolutor;
CREATE UNIQUE CLUSTERED INDEX ix_cv_bd ON #cv_oc_bd(Resolutor);

-- Semillas por fecha; recuperar historia completa de esos tickets.
SELECT s.Ticket_ID INTO #cv_oc_tickets FROM (
    SELECT r.Ticket_ID COLLATE DATABASE_DEFAULT AS Ticket_ID
    FROM dbo.tickets_report_times r
    WHERE r.Grupo_Resolutor IN (@grupo, @grupo_n1)
      AND r.Action_Start_Date >= @desde AND r.Action_Start_Date < @hasta_exclusiva
      AND (r.Ticket_ID LIKE '100-%' OR r.Ticket_ID LIKE '300-%' OR r.Ticket_ID LIKE '500-%')
    UNION
    SELECT m.Ticket_ID COLLATE DATABASE_DEFAULT
    FROM dbo.tickets_manual_updates m
    WHERE m.Grupo_Resolutor IN (@grupo, @grupo_n1)
      AND m.Date_Work_Created >= @desde AND m.Date_Work_Created < @hasta_exclusiva
      AND (m.Ticket_ID LIKE '100-%' OR m.Ticket_ID LIKE '300-%' OR m.Ticket_ID LIKE '500-%')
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
CROSS APPLY (VALUES (CAST(NULLIF(LTRIM(RTRIM(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE((COALESCE(r.Nombre_Resolutor, N'') COLLATE Latin1_General_100_BIN2), NCHAR(8203), N''), NCHAR(8204), N''), NCHAR(8205), N''), NCHAR(65279), N''), NCHAR(160), N' '), NCHAR(9), N' '), NCHAR(10), N' '), NCHAR(13), N' '), N'  ', N' '), N'  ', N' '))), N'') AS nvarchar(301)) COLLATE Latin1_General_100_CI_AI)) n(Resolutor)
LEFT JOIN #cv_oc_bd b ON b.Resolutor = n.Resolutor
WHERE r.Grupo_Resolutor = @grupo OR
      (r.Grupo_Resolutor = @grupo_n1 AND b.PrimeraBD < r.Action_Start_Date);
CREATE UNIQUE CLUSTERED INDEX ix_cv_auto_id ON #cv_oc_auto(Report_Time_ID);
CREATE INDEX ix_cv_auto_par ON #cv_oc_auto(Ticket_ID, Resolutor, Inicio);

SELECT m.Actualizacion_ID, m.Ticket_ID COLLATE DATABASE_DEFAULT AS Ticket_ID,
       n.Resolutor, NULLIF(LTRIM(RTRIM(m.Proyecto)), N'') COLLATE DATABASE_DEFAULT AS Proyecto,
       m.Date_Work_Created AS FechaManual,
       CAST(m.work_time_spent_mins * 60 AS decimal(28,8)) AS Segundos
INTO #cv_oc_manual
FROM dbo.tickets_manual_updates m
JOIN #cv_oc_tickets t ON t.Ticket_ID = m.Ticket_ID COLLATE DATABASE_DEFAULT
CROSS APPLY (VALUES (CAST(NULLIF(LTRIM(RTRIM(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE((COALESCE(CASE WHEN NULLIF(LTRIM(RTRIM(m.work_by_first_name)), N'') IS NOT NULL AND NULLIF(LTRIM(RTRIM(m.work_by_last_name)), N'') IS NOT NULL THEN CONCAT(LTRIM(RTRIM(m.work_by_first_name)), N' ', LTRIM(RTRIM(m.work_by_last_name))) END, N'') COLLATE Latin1_General_100_BIN2), NCHAR(8203), N''), NCHAR(8204), N''), NCHAR(8205), N''), NCHAR(65279), N''), NCHAR(160), N' '), NCHAR(9), N' '), NCHAR(10), N' '), NCHAR(13), N' '), N'  ', N' '), N'  ', N' '))), N'') AS nvarchar(301)) COLLATE Latin1_General_100_CI_AI)) n(Resolutor)
LEFT JOIN #cv_oc_bd b ON b.Resolutor = n.Resolutor
WHERE m.Date_Work_Created IS NOT NULL AND m.work_time_spent_mins > 0 AND
      (m.Grupo_Resolutor = @grupo OR
       (m.Grupo_Resolutor = @grupo_n1 AND b.PrimeraBD < m.Date_Work_Created));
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
           AND DATEDIFF_BIG(second,a.Fin,m.FechaManual) <= @ventana THEN 1
         WHEN m.FechaManual < a.Inicio AND CAST(m.FechaManual AS date)=CAST(a.Inicio AS date)
           AND DATEDIFF_BIG(second,m.FechaManual,a.Inicio) <= @ventana THEN 1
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
    WHERE a.Segundos >= 0 AND a.Inicio >= @desde AND a.Inicio < @hasta_exclusiva
      AND NOT EXISTS (SELECT 1 FROM #cv_oc_decision m WHERE m.IdCandidato=a.Report_Time_ID)
    UNION ALL
    SELECT 'MANUAL_UPDATES', m.Actualizacion_ID,m.Ticket_ID,COALESCE(m.Resolutor,N'Sin especificar'),
           m.ProyectoEfectivo, m.Dia,m.Segundos
    FROM #cv_oc_decision m WHERE m.Dia >= @desde AND m.Dia < @hasta_exclusiva
) e;


-- 1. Cambios de fecha, misma intervención y mismo tiempo.
SELECT d.Ticket_ID,d.Resolutor,d.Actualizacion_ID,d.FechaManual,
       d.IdCandidato,p.Inicio,p.EnPrioridad,p.PrimerDia,p.UltimoDia,
       CAST(d.FechaManual AS date) AS Dia_Fase21,d.Dia AS Dia_Fase22,
       ROUND(d.Segundos/3600.0,4) AS Horas
FROM #cv_oc_decision d JOIN #cv_oc_pairs p ON p.Actualizacion_ID=d.Actualizacion_ID AND p.Orden=1
WHERE p.Prioridad=3 AND p.PrimerDia=p.UltimoDia
AND d.Dia<>CAST(d.FechaManual AS date)
AND ((d.Dia>=@desde AND d.Dia<@hasta_exclusiva) OR (d.FechaManual>=@desde AND d.FechaManual<@hasta_exclusiva))
ORDER BY d.Dia,d.Resolutor,d.Ticket_ID;

-- 2. Totales de ambas versiones con la misma selección de tickets.
;WITH Eventos21 AS (
    SELECT Dia,Ticket_ID,Resolutor,Segundos FROM #cv_oc_base WHERE Fuente='REPORT_TIMES'
    UNION ALL
    SELECT CASE WHEN p.Prioridad IN (0,1) AND p.EnPrioridad=1
        THEN CAST(p.Inicio AS date) ELSE CAST(m.FechaManual AS date) END,
        m.Ticket_ID,COALESCE(m.Resolutor,N'Sin especificar'),m.Segundos
    FROM #cv_oc_decision m LEFT JOIN #cv_oc_pairs p ON p.Actualizacion_ID=m.Actualizacion_ID AND p.Orden=1
), Ambos AS (
    SELECT '2.1' AS Version,Dia,Ticket_ID,Resolutor,Segundos FROM Eventos21 WHERE Dia>=@desde AND Dia<@hasta_exclusiva
    UNION ALL
    SELECT '2.2',Dia,Ticket_ID,Resolutor,Segundos FROM #cv_oc_base
)
SELECT Version,CONVERT(char(7),Dia,23) AS Periodo,COUNT(DISTINCT Ticket_ID) AS Tickets,
       COUNT(DISTINCT NULLIF(Resolutor,N'Sin especificar')) AS Resolutores,
       COUNT_BIG(*) AS Acciones,SUM(Segundos) AS Segundos,ROUND(SUM(Segundos)/3600.0,2) AS Horas
FROM Ambos GROUP BY Version,CONVERT(char(7),Dia,23) ORDER BY Periodo,Version;

-- 3. Validar los tres casos conocidos, junto a los controles de regresión.
SELECT Ticket_ID,Resolutor,Fuente,Evento_ID,Dia,Segundos,ROUND(Segundos/3600.0,4) AS Horas
FROM #cv_oc_base WHERE Ticket_ID IN ('100-372733','500-98025','100-360228','300-357376','500-101550','500-102334','500-102666','100-375767')
ORDER BY Ticket_ID,Resolutor,Dia,Evento_ID;

-- 4. Días de referencia. No se fuerza el resultado para igualar el Excel.
SELECT Resolutor,Dia,ROUND(SUM(Segundos)/3600.0,2) AS Horas
FROM #cv_oc_base WHERE
 (Resolutor=N'Pedro Tello Rosales' AND Dia IN ('2026-11-20','2026-11-23')) OR
 (Resolutor=N'Nemberk Jesús Jara Figueroa' AND Dia IN ('2026-10-26','2026-10-27','2026-11-25')) OR
 (Resolutor=N'Josue Arrunategui Aguilar' AND Dia IN ('2026-11-30','2026-12-01')) OR
 (Resolutor=N'Christian Casas Tasayco' AND Dia IN ('2026-11-23','2026-11-24','2026-11-26'))
GROUP BY Resolutor,Dia ORDER BY Resolutor,Dia;
DROP TABLE IF EXISTS #cv_oc_base;
DROP TABLE IF EXISTS #cv_oc_decision;
DROP TABLE IF EXISTS #cv_oc_pairs;
DROP TABLE IF EXISTS #cv_oc_manual;
DROP TABLE IF EXISTS #cv_oc_auto;
DROP TABLE IF EXISTS #cv_oc_tickets;
DROP TABLE IF EXISTS #cv_oc_bd;
SET NOCOUNT OFF; SET STATISTICS TIME OFF;
