/* CANVIA - Fase 2: validación de la misma población SQL que los endpoints.
   Solo lectura; no altera tablas ni datos. Hasta es EXCLUSIVO.
   Comparar KPI, volumen mensual y dimensiones sin filtros locales.
   Los registros manuales candidatos se reportan aparte, no se borran.
*/
DECLARE @grupo nvarchar(150) = N'BASE DE DATOS Y EBS';
DECLARE @desde date = '2026-11-01';
DECLARE @hasta_exclusiva date = '2026-12-01';
IF @desde >= @hasta_exclusiva THROW 50001, 'Rango de fechas inválido', 1;

WITH ReportIdentidad AS (
    SELECT r.Report_Time_ID, r.Ticket_ID, r.Proyecto,
           r.Action_Start_Date, r.Action_End_Date,
           CAST(COALESCE(r.Segundos, r.Horas * 3600) AS decimal(28,8)) AS Segundos,
           CAST(CASE WHEN NULLIF(LTRIM(RTRIM(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE((COALESCE(r.Resolutor_Nombre, N'') COLLATE Latin1_General_100_BIN2), NCHAR(8203), N''), NCHAR(8204), N''), NCHAR(8205), N''), NCHAR(65279), N''), NCHAR(160), N' '), NCHAR(9), N' '), NCHAR(10), N' '), NCHAR(13), N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '))), N'') IS NOT NULL AND NULLIF(LTRIM(RTRIM(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE((COALESCE(r.Resolutor_Apellido, N'') COLLATE Latin1_General_100_BIN2), NCHAR(8203), N''), NCHAR(8204), N''), NCHAR(8205), N''), NCHAR(65279), N''), NCHAR(160), N' '), NCHAR(9), N' '), NCHAR(10), N' '), NCHAR(13), N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '))), N'') IS NOT NULL THEN CONCAT(NULLIF(LTRIM(RTRIM(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE((COALESCE(r.Resolutor_Nombre, N'') COLLATE Latin1_General_100_BIN2), NCHAR(8203), N''), NCHAR(8204), N''), NCHAR(8205), N''), NCHAR(65279), N''), NCHAR(160), N' '), NCHAR(9), N' '), NCHAR(10), N' '), NCHAR(13), N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '))), N''), N' ', NULLIF(LTRIM(RTRIM(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE((COALESCE(r.Resolutor_Apellido, N'') COLLATE Latin1_General_100_BIN2), NCHAR(8203), N''), NCHAR(8204), N''), NCHAR(8205), N''), NCHAR(65279), N''), NCHAR(160), N' '), NCHAR(9), N' '), NCHAR(10), N' '), NCHAR(13), N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '))), N'')) ELSE CASE WHEN CHARINDEX(N',', NULLIF(LTRIM(RTRIM(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE((COALESCE(r.Nombre_Resolutor, N'') COLLATE Latin1_General_100_BIN2), NCHAR(8203), N''), NCHAR(8204), N''), NCHAR(8205), N''), NCHAR(65279), N''), NCHAR(160), N' '), NCHAR(9), N' '), NCHAR(10), N' '), NCHAR(13), N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '))), N'')) > 0 THEN CONCAT(LTRIM(RTRIM(SUBSTRING(NULLIF(LTRIM(RTRIM(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE((COALESCE(r.Nombre_Resolutor, N'') COLLATE Latin1_General_100_BIN2), NCHAR(8203), N''), NCHAR(8204), N''), NCHAR(8205), N''), NCHAR(65279), N''), NCHAR(160), N' '), NCHAR(9), N' '), NCHAR(10), N' '), NCHAR(13), N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '))), N''), CHARINDEX(N',', NULLIF(LTRIM(RTRIM(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE((COALESCE(r.Nombre_Resolutor, N'') COLLATE Latin1_General_100_BIN2), NCHAR(8203), N''), NCHAR(8204), N''), NCHAR(8205), N''), NCHAR(65279), N''), NCHAR(160), N' '), NCHAR(9), N' '), NCHAR(10), N' '), NCHAR(13), N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '))), N'')) + 1, 300))), N' ', LTRIM(RTRIM(LEFT(NULLIF(LTRIM(RTRIM(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE((COALESCE(r.Nombre_Resolutor, N'') COLLATE Latin1_General_100_BIN2), NCHAR(8203), N''), NCHAR(8204), N''), NCHAR(8205), N''), NCHAR(65279), N''), NCHAR(160), N' '), NCHAR(9), N' '), NCHAR(10), N' '), NCHAR(13), N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '))), N''), CASE WHEN CHARINDEX(N',', NULLIF(LTRIM(RTRIM(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE((COALESCE(r.Nombre_Resolutor, N'') COLLATE Latin1_General_100_BIN2), NCHAR(8203), N''), NCHAR(8204), N''), NCHAR(8205), N''), NCHAR(65279), N''), NCHAR(160), N' '), NCHAR(9), N' '), NCHAR(10), N' '), NCHAR(13), N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '))), N'')) > 0 THEN CHARINDEX(N',', NULLIF(LTRIM(RTRIM(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE((COALESCE(r.Nombre_Resolutor, N'') COLLATE Latin1_General_100_BIN2), NCHAR(8203), N''), NCHAR(8204), N''), NCHAR(8205), N''), NCHAR(65279), N''), NCHAR(160), N' '), NCHAR(9), N' '), NCHAR(10), N' '), NCHAR(13), N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '))), N'')) - 1 ELSE 0 END)))) ELSE NULLIF(LTRIM(RTRIM(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE((COALESCE(r.Nombre_Resolutor, N'') COLLATE Latin1_General_100_BIN2), NCHAR(8203), N''), NCHAR(8204), N''), NCHAR(8205), N''), NCHAR(65279), N''), NCHAR(160), N' '), NCHAR(9), N' '), NCHAR(10), N' '), NCHAR(13), N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '))), N'') END END AS nvarchar(301)) COLLATE Latin1_General_100_CI_AI AS Clave
    FROM dbo.tickets_report_times r
    WHERE r.Grupo_Resolutor = @grupo
),
Roster AS (
    SELECT Clave, MIN(Clave) AS Resolutor
    FROM ReportIdentidad WHERE Clave IS NOT NULL
    GROUP BY Clave
),
ManualIdentidad AS (
    SELECT m.Actualizacion_ID, m.Ticket_ID, m.Proyecto, m.Date_Work_Created,
           m.created_by_contact_id,
           CAST(m.work_time_spent_mins * 60 AS decimal(28,8)) AS Segundos,
           CAST(CASE WHEN NULLIF(LTRIM(RTRIM(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE((COALESCE(m.work_by_first_name, N'') COLLATE Latin1_General_100_BIN2), NCHAR(8203), N''), NCHAR(8204), N''), NCHAR(8205), N''), NCHAR(65279), N''), NCHAR(160), N' '), NCHAR(9), N' '), NCHAR(10), N' '), NCHAR(13), N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '))), N'') IS NOT NULL AND NULLIF(LTRIM(RTRIM(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE((COALESCE(m.work_by_last_name, N'') COLLATE Latin1_General_100_BIN2), NCHAR(8203), N''), NCHAR(8204), N''), NCHAR(8205), N''), NCHAR(65279), N''), NCHAR(160), N' '), NCHAR(9), N' '), NCHAR(10), N' '), NCHAR(13), N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '))), N'') IS NOT NULL THEN CONCAT(NULLIF(LTRIM(RTRIM(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE((COALESCE(m.work_by_first_name, N'') COLLATE Latin1_General_100_BIN2), NCHAR(8203), N''), NCHAR(8204), N''), NCHAR(8205), N''), NCHAR(65279), N''), NCHAR(160), N' '), NCHAR(9), N' '), NCHAR(10), N' '), NCHAR(13), N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '))), N''), N' ', NULLIF(LTRIM(RTRIM(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE((COALESCE(m.work_by_last_name, N'') COLLATE Latin1_General_100_BIN2), NCHAR(8203), N''), NCHAR(8204), N''), NCHAR(8205), N''), NCHAR(65279), N''), NCHAR(160), N' '), NCHAR(9), N' '), NCHAR(10), N' '), NCHAR(13), N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '), N'  ', N' '))), N'')) ELSE NULL END AS nvarchar(301)) COLLATE Latin1_General_100_CI_AI AS Clave
    FROM dbo.tickets_manual_updates m
    WHERE m.Grupo_Resolutor = @grupo
),
AutoresAmbiguos AS (
    SELECT Clave FROM ManualIdentidad WHERE Clave IS NOT NULL
    GROUP BY Clave HAVING COUNT(DISTINCT created_by_contact_id) > 1
),
ReportEventos AS (
    SELECT CAST('REPORT_TIMES' AS varchar(20)) AS Fuente,
           r.Report_Time_ID AS Evento_ID, r.Ticket_ID, p.Padre,
           r.Action_Start_Date AS Inicio, r.Action_End_Date AS Fin,
           COALESCE(ro.Resolutor, N'Sin especificar') COLLATE Latin1_General_100_CI_AI AS Resolutor,
           COALESCE(NULLIF(LTRIM(RTRIM(r.Proyecto)),N''), NULLIF(LTRIM(RTRIM(t.Proyecto)),N''), NULLIF(LTRIM(RTRIM(i.Proyecto)),N''), NULLIF(LTRIM(RTRIM(q.Proyecto)),N''), N'Sin especificar') AS Proyecto, r.Segundos,
           CAST('INCLUIDO' AS varchar(30)) AS Estado
    FROM ReportIdentidad r
    
    LEFT JOIN dbo.task_consolidated t
      ON t.Ticket_ID = r.Ticket_ID AND r.Ticket_ID LIKE '500-%'
    CROSS APPLY (VALUES (CASE WHEN r.Ticket_ID LIKE '500-%'
         THEN t.Ticket_Padre ELSE r.Ticket_ID END)) p(Padre)
    LEFT JOIN dbo.incident_consolidated i ON i.Ticket_ID = p.Padre
    LEFT JOIN dbo.requirement_consolidated q ON q.Ticket_ID = p.Padre
    
    LEFT JOIN Roster ro ON ro.Clave = r.Clave
    WHERE (r.Ticket_ID LIKE '100-%' OR r.Ticket_ID LIKE '300-%'
        OR (r.Ticket_ID LIKE '500-%' AND
            (p.Padre LIKE '100-%' OR p.Padre LIKE '300-%'))) AND r.Segundos >= 0
      AND r.Action_Start_Date < @hasta_exclusiva
      AND (r.Action_Start_Date >= @desde OR r.Action_End_Date > @desde)
),
ManualEventos AS (
    SELECT CAST('MANUAL_UPDATES' AS varchar(20)) AS Fuente,
           m.Actualizacion_ID AS Evento_ID, m.Ticket_ID, p.Padre,
           m.Date_Work_Created AS Inicio, CAST(NULL AS datetime2(0)) AS Fin,
           COALESCE(ro.Resolutor, m.Clave, N'Sin especificar') COLLATE Latin1_General_100_CI_AI AS Resolutor,
           COALESCE(NULLIF(LTRIM(RTRIM(m.Proyecto)),N''), NULLIF(LTRIM(RTRIM(t.Proyecto)),N''), NULLIF(LTRIM(RTRIM(i.Proyecto)),N''), NULLIF(LTRIM(RTRIM(q.Proyecto)),N''), N'Sin especificar') AS Proyecto, m.Segundos,
           CAST(CASE WHEN a.Clave IS NOT NULL THEN 'IDENTIDAD_AMBIGUA'
                WHEN ro.Clave IS NULL THEN 'SIN_EVIDENCIA_GRUPO'
                WHEN EXISTS (
                   SELECT 1 FROM ReportIdentidad r
                   WHERE r.Ticket_ID = m.Ticket_ID AND r.Clave = m.Clave
                     AND r.Action_Start_Date >= DATEADD(day, -1, CAST(m.Date_Work_Created AS date))
                     AND r.Action_Start_Date < DATEADD(day, 2, CAST(m.Date_Work_Created AS date))
                     AND ABS(r.Segundos - m.Segundos) <= 60
                ) THEN 'PENDIENTE_DUPLICIDAD'
                ELSE 'INCLUIDO' END AS varchar(30)) AS Estado
    FROM ManualIdentidad m
    
    LEFT JOIN dbo.task_consolidated t
      ON t.Ticket_ID = m.Ticket_ID AND m.Ticket_ID LIKE '500-%'
    CROSS APPLY (VALUES (CASE WHEN m.Ticket_ID LIKE '500-%'
         THEN t.Ticket_Padre ELSE m.Ticket_ID END)) p(Padre)
    LEFT JOIN dbo.incident_consolidated i ON i.Ticket_ID = p.Padre
    LEFT JOIN dbo.requirement_consolidated q ON q.Ticket_ID = p.Padre
    
    LEFT JOIN Roster ro ON ro.Clave = m.Clave
    LEFT JOIN AutoresAmbiguos a ON a.Clave = m.Clave
    WHERE (m.Ticket_ID LIKE '100-%' OR m.Ticket_ID LIKE '300-%'
        OR (m.Ticket_ID LIKE '500-%' AND
            (p.Padre LIKE '100-%' OR p.Padre LIKE '300-%'))) AND m.Segundos >= 0
      AND m.Date_Work_Created >= @desde AND m.Date_Work_Created < @hasta_exclusiva
),
EventosSinFiltro AS (
    SELECT * FROM ReportEventos UNION ALL SELECT * FROM ManualEventos
),
Eventos AS (
    SELECT * FROM EventosSinFiltro WHERE 1=1 
),
Limites AS (
    SELECT MIN(CASE WHEN Inicio < @desde THEN CAST(@desde AS date) ELSE CAST(Inicio AS date) END) AS DiaMin,
           MAX(CASE WHEN Fin > Inicio THEN
               CAST(DATEADD(second,-1,CASE WHEN Fin > @hasta_exclusiva THEN CAST(@hasta_exclusiva AS datetime2(0)) ELSE Fin END) AS date)
               ELSE CAST(Inicio AS date) END) AS DiaMax
    FROM Eventos WHERE Estado = 'INCLUIDO'
),
Calendario AS (
    SELECT DiaMin AS Dia, DiaMax FROM Limites WHERE DiaMin IS NOT NULL AND DiaMin <= DiaMax
    UNION ALL
    SELECT DATEADD(day,1,Dia), DiaMax FROM Calendario WHERE Dia < DiaMax
),
Base AS (
    SELECT e.Fuente,e.Evento_ID,e.Ticket_ID,e.Padre,e.Resolutor,e.Proyecto,c.Dia,
        CAST(CASE WHEN e.Fin > e.Inicio THEN e.Segundos *
          CAST(CAST(DATEDIFF_BIG(second,
             CASE WHEN e.Inicio > CAST(c.Dia AS datetime2(0)) THEN e.Inicio ELSE CAST(c.Dia AS datetime2(0)) END,
             CASE WHEN e.Fin < DATEADD(day,1,CAST(c.Dia AS datetime2(0))) THEN e.Fin ELSE DATEADD(day,1,CAST(c.Dia AS datetime2(0))) END
          ) AS decimal(19,0)) /
          NULLIF(CAST(DATEDIFF_BIG(second,e.Inicio,e.Fin) AS decimal(19,0)),0) AS decimal(20,12))
          ELSE e.Segundos END AS decimal(28,8)) AS Segundos
    FROM Eventos e JOIN Calendario c ON
      (e.Fin > e.Inicio AND e.Inicio < DATEADD(day,1,CAST(c.Dia AS datetime2(0))) AND e.Fin > CAST(c.Dia AS datetime2(0)))
      OR ((e.Fin IS NULL OR e.Fin <= e.Inicio) AND CAST(e.Inicio AS date) = c.Dia)
    WHERE e.Estado = 'INCLUIDO'
)

, ResumenValidacion AS (
    SELECT N'MANUAL_CONCILIACION' AS Seccion, Estado AS Concepto,
           COUNT_BIG(*) AS Registros, COUNT(DISTINCT Ticket_ID) AS Tickets,
           SUM(Segundos) AS Segundos
    FROM Eventos WHERE Fuente='MANUAL_UPDATES' GROUP BY Estado
    UNION ALL
    SELECT N'FUENTE_TIPO', CONCAT(Fuente, N' / ', LEFT(Ticket_ID,3)),
           COUNT_BIG(DISTINCT Evento_ID), COUNT(DISTINCT Ticket_ID), SUM(Segundos)
    FROM Base GROUP BY Fuente, LEFT(Ticket_ID,3)
    UNION ALL
    SELECT N'KPI', N'TOTAL', COUNT_BIG(DISTINCT CONCAT(Fuente, ':',Evento_ID)),
           COUNT(DISTINCT Padre), COALESCE(SUM(Segundos),0) FROM Base
    UNION ALL
    SELECT N'MENSUAL', CONVERT(char(7),Dia,23),
           COUNT_BIG(DISTINCT CONCAT(Fuente, ':',Evento_ID)), COUNT(DISTINCT Padre), SUM(Segundos)
    FROM Base GROUP BY CONVERT(char(7),Dia,23)
    UNION ALL
    SELECT N'CONCILIACION', N'RESOLUTORES', NULL, NULL, COALESCE(SUM(Segundos),0)
    FROM (SELECT Resolutor,SUM(Segundos) AS Segundos FROM Base GROUP BY Resolutor) r
    UNION ALL
    SELECT N'CONCILIACION', N'PROYECTOS', NULL, NULL, COALESCE(SUM(Segundos),0)
    FROM (SELECT Proyecto,SUM(Segundos) AS Segundos FROM Base GROUP BY Proyecto) p
    UNION ALL
    SELECT N'MANUAL_POR_AUTOR', CONCAT(Estado,N' / ',Resolutor), COUNT_BIG(*),
           COUNT(DISTINCT Ticket_ID), SUM(Segundos)
    FROM Eventos WHERE Fuente='MANUAL_UPDATES' GROUP BY Estado, Resolutor
)
SELECT Seccion, Concepto, Registros, Tickets, Segundos,
       CAST(Segundos / 3600.0 AS decimal(28,2)) AS Horas
FROM ResumenValidacion ORDER BY Seccion, Concepto
OPTION (MAXRECURSION 0);
