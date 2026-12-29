-- CANVIA / PRD 16 / Fase 1 / SQL Server
-- Solo SELECT y tablas #temporales de sesión en tempdb. No modifica tablas de negocio.
-- Ejecutar en SSMS conectado a la BD CANVIA autorizada.
-- Seleccionar el bloque 0 completo hasta GO; luego cada bloque S01...S14 en la MISMA ventana.
-- La preparación reconstruye el motor exacto del adjunto 20261229-161503 (sin Estado).
-- Para catálogo histórico: cambiar @desde a '19000101' y @hasta_exclusiva a '21000101',
-- ejecutar 0 y S01; después restaurar fechas de diciembre y volver a ejecutar 0.
-- Para S14 repetir 0 con rangos pequeño/grande, opcional STATISTICS IO/TIME ON.
-- Si hay ETL concurrente, repetir durante ventana estable; los SELECT no garantizan snapshot transaccional.
-- BLOQUE 0 / PREPARACION
SET NOCOUNT ON;
DECLARE @desde date='20261201', @hasta_exclusiva date='20261229';
DECLARE @grupo nvarchar(200)=N'BASE DE DATOS Y EBS',
        @grupo_n1 nvarchar(200)=N'N1 Cross Enterprise Data & SAP Platforms',
        @ventana int=120;
IF @desde>=@hasta_exclusiva THROW 50000,'Rango inválido',1;
DROP TABLE IF EXISTS #p16_cfg,#p16_base,#p16_eff,#p16_orig_base,#p16_orig,#p16_dec,#p16_pairs,#p16_auto,#p16_personal,#p16_run;
SELECT @desde AS Desde,@hasta_exclusiva AS HastaExclusiva,@grupo AS Grupo,@grupo_n1 AS GrupoN1,@ventana AS Ventana INTO #p16_cfg;
CREATE TABLE #p16_run (Etapa nvarchar(100), Milisegundos bigint);
DECLARE @t datetime2(7)=SYSDATETIME();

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


;WITH Personal(Alias, Resolutor) AS (
    SELECT N'Walter Requejo Chaname', N'Walter Requejo Chaname'
    UNION ALL SELECT N'Gerardo Cesar Cueva Andagua', N'Gerardo Cesar Cueva Andagua'
    UNION ALL SELECT N'Gerardo Cueva Andagua', N'Gerardo Cesar Cueva Andagua'
    UNION ALL SELECT N'Joselito Vasquez Huamani', N'Joselito Vasquez Huamani'
    UNION ALL SELECT N'Henry Mendoza Requejo', N'Henry Mendoza Requejo'
    UNION ALL SELECT N'Luis Valderrama Santos', N'Luis Valderrama Santos'
    UNION ALL SELECT N'Luis Benito Valderrama Santos', N'Luis Valderrama Santos'
    UNION ALL SELECT N'Nicky Samuel Salvador Caceres', N'Nicky Samuel Salvador Caceres'
    UNION ALL SELECT N'Nicky Salvador Caceres', N'Nicky Samuel Salvador Caceres'
    UNION ALL SELECT N'Hitalo Castillo Berru', N'Hitalo Castillo Berru'
    UNION ALL SELECT N'Julio Baltazar Davila', N'Julio Baltazar Davila'
    UNION ALL SELECT N'Julio Cesar Baltazar Davila', N'Julio Baltazar Davila'
    UNION ALL SELECT N'Juan Alberto Moreno Albinagorta', N'Juan Alberto Moreno Albinagorta'
    UNION ALL SELECT N'Juan Moreno Albinagorta', N'Juan Alberto Moreno Albinagorta'
    UNION ALL SELECT N'Moises Delgado Valenzuela', N'Moises Delgado Valenzuela'
    UNION ALL SELECT N'Renzo Mendez Moreno', N'Renzo Mendez Moreno'
    UNION ALL SELECT N'Ursula Jimenez Zegarra', N'Ursula Jimenez Zegarra'
    UNION ALL SELECT N'Roller Meza Geri', N'Roller Meza Geri'
    UNION ALL SELECT N'Roller Elias Meza Geri', N'Roller Meza Geri'
    UNION ALL SELECT N'Royer De La Cruz Quispe', N'Royer De La Cruz Quispe'
    UNION ALL SELECT N'Josue Arrunategui Aguilar', N'Josue Arrunategui Aguilar'
    UNION ALL SELECT N'Renzo Omar Perez Huilca', N'Renzo Omar Perez Huilca'
    UNION ALL SELECT N'Renzo Perez Huilca', N'Renzo Omar Perez Huilca'
    UNION ALL SELECT N'Elvis Lopez Marcatinco', N'Elvis Lopez Marcatinco'
    UNION ALL SELECT N'Gladys Cabello Pasco', N'Gladys Cabello Pasco'
    UNION ALL SELECT N'Gladys Roxana Cabello Pasco', N'Gladys Cabello Pasco'
    UNION ALL SELECT N'Christian Casas Tasayco', N'Christian Casas Tasayco'
    UNION ALL SELECT N'Lisandro Reyes Cruz', N'Lisandro Reyes Cruz'
    UNION ALL SELECT N'Juan Diego Carrion Garcia', N'Juan Diego Carrion Garcia'
    UNION ALL SELECT N'Juan Carrion Garcia', N'Juan Diego Carrion Garcia'
    UNION ALL SELECT N'Neil Angelo Osorio Alvarez', N'Neil Angelo Osorio Alvarez'
    UNION ALL SELECT N'Neil Osorio Alvarez', N'Neil Angelo Osorio Alvarez'
    UNION ALL SELECT N'Ledy Fonseca Bustamante', N'Ledy Fonseca Bustamante'
    UNION ALL SELECT N'Estefany Santiago Rabines', N'Estefany Santiago Rabines'
    UNION ALL SELECT N'Pedro David Rey Valdiviezo', N'Pedro David Rey Valdiviezo'
    UNION ALL SELECT N'Pedro Rey Valdiviezo', N'Pedro David Rey Valdiviezo'
    UNION ALL SELECT N'Nemberk Jesús Jara Figueroa', N'Nemberk Jesús Jara Figueroa'
    UNION ALL SELECT N'Nemberk Jara Figueroa', N'Nemberk Jesús Jara Figueroa'
    UNION ALL SELECT N'Bruno Nuñez Rupay', N'Bruno Nuñez Rupay'
    UNION ALL SELECT N'Pedro Tello Rosales', N'Pedro Tello Rosales'
), Base AS (
    SELECT e.Fuente, e.Evento_ID, e.Ticket_ID,
           CAST(p.Resolutor AS nvarchar(301)) COLLATE Latin1_General_100_CI_AI AS Resolutor,
           e.Proyecto, e.Dia, e.Segundos
    FROM #cv_oc_base e
    INNER JOIN Personal p
      ON e.Resolutor COLLATE Latin1_General_100_CI_AI = p.Alias COLLATE Latin1_General_100_CI_AI
    
    
)
SELECT * INTO #p16_base FROM Base;

INSERT INTO #p16_run VALUES (N'Motor efectivo original + padrón',DATEDIFF_BIG(millisecond,@t,SYSDATETIME()));
SET @t=SYSDATETIME();
SELECT b.*, COALESCE(NULLIF(LTRIM(RTRIM(COALESCE(r.Estado,m.Estado))),N''),N'Sin especificar') COLLATE DATABASE_DEFAULT AS EstadoFiltro,
       r.Estado AS EstadoAuto, m.Estado AS EstadoManual, d.IdCandidato,
       COALESCE(NULLIF(LTRIM(RTRIM(r.Prioridad)),N''),N'Sin especificar') COLLATE DATABASE_DEFAULT AS Prioridad,
       CASE WHEN b.Fuente='REPORT_TIMES' THEN 'AUTOMATICA'
            WHEN d.IdCandidato IS NULL THEN 'MANUAL_AUTONOMA' ELSE 'MANUAL_REGULARIZADA' END AS TipoEvento
INTO #p16_eff
FROM #p16_base b
LEFT JOIN #cv_oc_decision d ON b.Fuente='MANUAL_UPDATES' AND b.Evento_ID=d.Actualizacion_ID
LEFT JOIN dbo.tickets_manual_updates m ON b.Fuente='MANUAL_UPDATES' AND b.Evento_ID=m.Actualizacion_ID
LEFT JOIN dbo.tickets_report_times r ON r.Report_Time_ID=CASE WHEN b.Fuente='REPORT_TIMES' THEN b.Evento_ID ELSE d.IdCandidato END;

INSERT INTO #p16_run VALUES (N'Añadir Estado y metadatos efectivos',DATEDIFF_BIG(millisecond,@t,SYSDATETIME()));
SELECT * INTO #p16_dec FROM #cv_oc_decision;
SELECT * INTO #p16_pairs FROM #cv_oc_pairs;
SELECT * INTO #p16_auto FROM #cv_oc_auto;
SET @t=SYSDATETIME();
;WITH Personal(Alias, Resolutor) AS (
    SELECT N'Walter Requejo Chaname', N'Walter Requejo Chaname'
    UNION ALL SELECT N'Gerardo Cesar Cueva Andagua', N'Gerardo Cesar Cueva Andagua'
    UNION ALL SELECT N'Gerardo Cueva Andagua', N'Gerardo Cesar Cueva Andagua'
    UNION ALL SELECT N'Joselito Vasquez Huamani', N'Joselito Vasquez Huamani'
    UNION ALL SELECT N'Henry Mendoza Requejo', N'Henry Mendoza Requejo'
    UNION ALL SELECT N'Luis Valderrama Santos', N'Luis Valderrama Santos'
    UNION ALL SELECT N'Luis Benito Valderrama Santos', N'Luis Valderrama Santos'
    UNION ALL SELECT N'Nicky Samuel Salvador Caceres', N'Nicky Samuel Salvador Caceres'
    UNION ALL SELECT N'Nicky Salvador Caceres', N'Nicky Samuel Salvador Caceres'
    UNION ALL SELECT N'Hitalo Castillo Berru', N'Hitalo Castillo Berru'
    UNION ALL SELECT N'Julio Baltazar Davila', N'Julio Baltazar Davila'
    UNION ALL SELECT N'Julio Cesar Baltazar Davila', N'Julio Baltazar Davila'
    UNION ALL SELECT N'Juan Alberto Moreno Albinagorta', N'Juan Alberto Moreno Albinagorta'
    UNION ALL SELECT N'Juan Moreno Albinagorta', N'Juan Alberto Moreno Albinagorta'
    UNION ALL SELECT N'Moises Delgado Valenzuela', N'Moises Delgado Valenzuela'
    UNION ALL SELECT N'Renzo Mendez Moreno', N'Renzo Mendez Moreno'
    UNION ALL SELECT N'Ursula Jimenez Zegarra', N'Ursula Jimenez Zegarra'
    UNION ALL SELECT N'Roller Meza Geri', N'Roller Meza Geri'
    UNION ALL SELECT N'Roller Elias Meza Geri', N'Roller Meza Geri'
    UNION ALL SELECT N'Royer De La Cruz Quispe', N'Royer De La Cruz Quispe'
    UNION ALL SELECT N'Josue Arrunategui Aguilar', N'Josue Arrunategui Aguilar'
    UNION ALL SELECT N'Renzo Omar Perez Huilca', N'Renzo Omar Perez Huilca'
    UNION ALL SELECT N'Renzo Perez Huilca', N'Renzo Omar Perez Huilca'
    UNION ALL SELECT N'Elvis Lopez Marcatinco', N'Elvis Lopez Marcatinco'
    UNION ALL SELECT N'Gladys Cabello Pasco', N'Gladys Cabello Pasco'
    UNION ALL SELECT N'Gladys Roxana Cabello Pasco', N'Gladys Cabello Pasco'
    UNION ALL SELECT N'Christian Casas Tasayco', N'Christian Casas Tasayco'
    UNION ALL SELECT N'Lisandro Reyes Cruz', N'Lisandro Reyes Cruz'
    UNION ALL SELECT N'Juan Diego Carrion Garcia', N'Juan Diego Carrion Garcia'
    UNION ALL SELECT N'Juan Carrion Garcia', N'Juan Diego Carrion Garcia'
    UNION ALL SELECT N'Neil Angelo Osorio Alvarez', N'Neil Angelo Osorio Alvarez'
    UNION ALL SELECT N'Neil Osorio Alvarez', N'Neil Angelo Osorio Alvarez'
    UNION ALL SELECT N'Ledy Fonseca Bustamante', N'Ledy Fonseca Bustamante'
    UNION ALL SELECT N'Estefany Santiago Rabines', N'Estefany Santiago Rabines'
    UNION ALL SELECT N'Pedro David Rey Valdiviezo', N'Pedro David Rey Valdiviezo'
    UNION ALL SELECT N'Pedro Rey Valdiviezo', N'Pedro David Rey Valdiviezo'
    UNION ALL SELECT N'Nemberk Jesús Jara Figueroa', N'Nemberk Jesús Jara Figueroa'
    UNION ALL SELECT N'Nemberk Jara Figueroa', N'Nemberk Jesús Jara Figueroa'
    UNION ALL SELECT N'Bruno Nuñez Rupay', N'Bruno Nuñez Rupay'
    UNION ALL SELECT N'Pedro Tello Rosales', N'Pedro Tello Rosales'
), BD AS (
    SELECT n.Resolutor, MIN(r.Action_Start_Date) AS PrimeraBD
    FROM dbo.tickets_report_times r
    CROSS APPLY (VALUES (CAST(NULLIF(LTRIM(RTRIM(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE((COALESCE(r.Nombre_Resolutor, N'') COLLATE Latin1_General_100_BIN2), NCHAR(8203), N''), NCHAR(8204), N''), NCHAR(8205), N''), NCHAR(65279), N''), NCHAR(160), N' '), NCHAR(9), N' '), NCHAR(10), N' '), NCHAR(13), N' '), N'  ', N' '), N'  ', N' '))), N'') AS nvarchar(301)) COLLATE Latin1_General_100_CI_AI)) n(Resolutor)
    WHERE r.Grupo_Resolutor = @grupo AND n.Resolutor IS NOT NULL
    GROUP BY n.Resolutor
), Base AS (
    SELECT r.Report_Time_ID, r.Ticket_ID COLLATE DATABASE_DEFAULT AS Ticket_ID,
           r.Action_Start_Date,
           CAST(p.Resolutor AS nvarchar(301)) COLLATE Latin1_General_100_CI_AI AS ResolutorCanonico,
           CAST(COALESCE(r.Segundos,r.Horas*3600) AS decimal(28,8)) AS SegundosCalculo,
           COALESCE(NULLIF(LTRIM(RTRIM(r.Prioridad)),N''),N'Sin especificar') COLLATE DATABASE_DEFAULT AS PrioridadFiltro
    FROM dbo.tickets_report_times r
    CROSS APPLY (VALUES (CAST(NULLIF(LTRIM(RTRIM(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE((COALESCE(r.Nombre_Resolutor, N'') COLLATE Latin1_General_100_BIN2), NCHAR(8203), N''), NCHAR(8204), N''), NCHAR(8205), N''), NCHAR(65279), N''), NCHAR(160), N' '), NCHAR(9), N' '), NCHAR(10), N' '), NCHAR(13), N' '), N'  ', N' '), N'  ', N' '))), N'') AS nvarchar(301)) COLLATE Latin1_General_100_CI_AI)) n(Resolutor)
    LEFT JOIN BD b ON b.Resolutor=n.Resolutor
    INNER JOIN Personal p ON n.Resolutor=p.Alias COLLATE Latin1_General_100_CI_AI
    WHERE r.Action_Start_Date >= @desde
      AND r.Action_Start_Date < @hasta_exclusiva
      AND (r.Ticket_ID LIKE '100-%' OR r.Ticket_ID LIKE '300-%' OR r.Ticket_ID LIKE '500-%')
      AND (r.Grupo_Resolutor = @grupo OR (r.Grupo_Resolutor = @grupo_n1 AND b.PrimeraBD < r.Action_Start_Date))
)
SELECT * INTO #p16_orig_base FROM Base;
INSERT INTO #p16_run VALUES (N'Explorador original base',DATEDIFF_BIG(millisecond,@t,SYSDATETIME()));
SET @t=SYSDATETIME();
SELECT b.*, COALESCE(NULLIF(LTRIM(RTRIM(r.Estado)),N''),N'Sin especificar') COLLATE DATABASE_DEFAULT AS EstadoFiltro,
       COALESCE(NULLIF(LTRIM(RTRIM(r.Ticket_type)),N''),N'Sin especificar') COLLATE DATABASE_DEFAULT AS TipoFiltro,
       COALESCE(NULLIF(LTRIM(RTRIM(r.Proyecto)),N''),N'Sin especificar') COLLATE DATABASE_DEFAULT AS ProyectoFiltro
INTO #p16_orig FROM #p16_orig_base b
JOIN dbo.tickets_report_times r ON r.Report_Time_ID=b.Report_Time_ID;
INSERT INTO #p16_run VALUES (N'Añadir Estado y tipo al explorador',DATEDIFF_BIG(millisecond,@t,SYSDATETIME()));
;WITH Personal(Alias, Resolutor) AS (
    SELECT N'Walter Requejo Chaname', N'Walter Requejo Chaname'
    UNION ALL SELECT N'Gerardo Cesar Cueva Andagua', N'Gerardo Cesar Cueva Andagua'
    UNION ALL SELECT N'Gerardo Cueva Andagua', N'Gerardo Cesar Cueva Andagua'
    UNION ALL SELECT N'Joselito Vasquez Huamani', N'Joselito Vasquez Huamani'
    UNION ALL SELECT N'Henry Mendoza Requejo', N'Henry Mendoza Requejo'
    UNION ALL SELECT N'Luis Valderrama Santos', N'Luis Valderrama Santos'
    UNION ALL SELECT N'Luis Benito Valderrama Santos', N'Luis Valderrama Santos'
    UNION ALL SELECT N'Nicky Samuel Salvador Caceres', N'Nicky Samuel Salvador Caceres'
    UNION ALL SELECT N'Nicky Salvador Caceres', N'Nicky Samuel Salvador Caceres'
    UNION ALL SELECT N'Hitalo Castillo Berru', N'Hitalo Castillo Berru'
    UNION ALL SELECT N'Julio Baltazar Davila', N'Julio Baltazar Davila'
    UNION ALL SELECT N'Julio Cesar Baltazar Davila', N'Julio Baltazar Davila'
    UNION ALL SELECT N'Juan Alberto Moreno Albinagorta', N'Juan Alberto Moreno Albinagorta'
    UNION ALL SELECT N'Juan Moreno Albinagorta', N'Juan Alberto Moreno Albinagorta'
    UNION ALL SELECT N'Moises Delgado Valenzuela', N'Moises Delgado Valenzuela'
    UNION ALL SELECT N'Renzo Mendez Moreno', N'Renzo Mendez Moreno'
    UNION ALL SELECT N'Ursula Jimenez Zegarra', N'Ursula Jimenez Zegarra'
    UNION ALL SELECT N'Roller Meza Geri', N'Roller Meza Geri'
    UNION ALL SELECT N'Roller Elias Meza Geri', N'Roller Meza Geri'
    UNION ALL SELECT N'Royer De La Cruz Quispe', N'Royer De La Cruz Quispe'
    UNION ALL SELECT N'Josue Arrunategui Aguilar', N'Josue Arrunategui Aguilar'
    UNION ALL SELECT N'Renzo Omar Perez Huilca', N'Renzo Omar Perez Huilca'
    UNION ALL SELECT N'Renzo Perez Huilca', N'Renzo Omar Perez Huilca'
    UNION ALL SELECT N'Elvis Lopez Marcatinco', N'Elvis Lopez Marcatinco'
    UNION ALL SELECT N'Gladys Cabello Pasco', N'Gladys Cabello Pasco'
    UNION ALL SELECT N'Gladys Roxana Cabello Pasco', N'Gladys Cabello Pasco'
    UNION ALL SELECT N'Christian Casas Tasayco', N'Christian Casas Tasayco'
    UNION ALL SELECT N'Lisandro Reyes Cruz', N'Lisandro Reyes Cruz'
    UNION ALL SELECT N'Juan Diego Carrion Garcia', N'Juan Diego Carrion Garcia'
    UNION ALL SELECT N'Juan Carrion Garcia', N'Juan Diego Carrion Garcia'
    UNION ALL SELECT N'Neil Angelo Osorio Alvarez', N'Neil Angelo Osorio Alvarez'
    UNION ALL SELECT N'Neil Osorio Alvarez', N'Neil Angelo Osorio Alvarez'
    UNION ALL SELECT N'Ledy Fonseca Bustamante', N'Ledy Fonseca Bustamante'
    UNION ALL SELECT N'Estefany Santiago Rabines', N'Estefany Santiago Rabines'
    UNION ALL SELECT N'Pedro David Rey Valdiviezo', N'Pedro David Rey Valdiviezo'
    UNION ALL SELECT N'Pedro Rey Valdiviezo', N'Pedro David Rey Valdiviezo'
    UNION ALL SELECT N'Nemberk Jesús Jara Figueroa', N'Nemberk Jesús Jara Figueroa'
    UNION ALL SELECT N'Nemberk Jara Figueroa', N'Nemberk Jesús Jara Figueroa'
    UNION ALL SELECT N'Bruno Nuñez Rupay', N'Bruno Nuñez Rupay'
    UNION ALL SELECT N'Pedro Tello Rosales', N'Pedro Tello Rosales'
)
SELECT Alias,Resolutor INTO #p16_personal FROM Personal;
SELECT * FROM #p16_cfg;
SELECT * FROM #p16_run;
GO

-- S01 / Catálogos. Esperado: seis estados automáticos brutos en evidencia previa;
-- estados elegibles pueden ser menos. Catálogo histórico = unión, no todos los estados de fuentes.
SELECT N'REPORT_TIMES' Fuente,COALESCE(NULLIF(LTRIM(RTRIM(Estado)),N''),N'Sin especificar') COLLATE DATABASE_DEFAULT Estado,COUNT_BIG(*) Acciones,COUNT(DISTINCT Ticket_ID) Tickets
FROM dbo.tickets_report_times GROUP BY COALESCE(NULLIF(LTRIM(RTRIM(Estado)),N''),N'Sin especificar') COLLATE DATABASE_DEFAULT
UNION ALL
SELECT N'MANUAL_UPDATES',COALESCE(NULLIF(LTRIM(RTRIM(Estado)),N''),N'Sin especificar') COLLATE DATABASE_DEFAULT,COUNT_BIG(*),COUNT(DISTINCT Ticket_ID)
FROM dbo.tickets_manual_updates GROUP BY COALESCE(NULLIF(LTRIM(RTRIM(Estado)),N''),N'Sin especificar') COLLATE DATABASE_DEFAULT;
SELECT N'Efectivo' Universo,EstadoFiltro,COUNT_BIG(*) Acciones,COUNT(DISTINCT Ticket_ID) Tickets,SUM(Segundos) Segundos
FROM #p16_eff GROUP BY EstadoFiltro
UNION ALL SELECT N'Original',EstadoFiltro,COUNT_BIG(*),COUNT(DISTINCT Ticket_ID),SUM(SegundosCalculo)
FROM #p16_orig GROUP BY EstadoFiltro;
SELECT EstadoFiltro AS Estado FROM #p16_eff UNION SELECT EstadoFiltro FROM #p16_orig ORDER BY Estado;
SELECT TipoFiltro,COUNT_BIG(*) Acciones,COUNT(DISTINCT Ticket_ID) Tickets FROM #p16_orig GROUP BY TipoFiltro ORDER BY TipoFiltro;
SELECT TABLE_NAME,COLUMN_NAME,COLLATION_NAME FROM INFORMATION_SCHEMA.COLUMNS
WHERE TABLE_SCHEMA='dbo' AND TABLE_NAME IN ('tickets_report_times','tickets_manual_updates')
AND COLUMN_NAME IN ('Estado','Ticket_type','Nombre_Resolutor','Ticket_ID');
SELECT N'REPORT_TIMES' Fuente,COUNT_BIG(*) Acciones,COUNT_BIG(CASE WHEN Estado IS NULL THEN 1 END) Nulos,
COUNT_BIG(CASE WHEN Estado IS NOT NULL AND LTRIM(RTRIM(Estado))=N'' THEN 1 END) Vacios,
COUNT_BIG(CASE WHEN DATALENGTH(Estado)<>DATALENGTH(LTRIM(RTRIM(Estado))) THEN 1 END) Espacios
FROM dbo.tickets_report_times
UNION ALL SELECT N'MANUAL_UPDATES',COUNT_BIG(*),COUNT_BIG(CASE WHEN Estado IS NULL THEN 1 END),
COUNT_BIG(CASE WHEN Estado IS NOT NULL AND LTRIM(RTRIM(Estado))=N'' THEN 1 END),
COUNT_BIG(CASE WHEN DATALENGTH(Estado)<>DATALENGTH(LTRIM(RTRIM(Estado))) THEN 1 END)
FROM dbo.tickets_manual_updates;
GO

-- S02 / Baseline original y enriquecido; igualdad por universo, no entre universos.
SELECT N'Efectivo original' Universo,COUNT_BIG(*) Acciones,COUNT(DISTINCT Ticket_ID) Tickets,COUNT(DISTINCT Resolutor) Resolutores,COALESCE(SUM(Segundos),0) Segundos FROM #p16_base
UNION ALL SELECT N'Efectivo enriquecido',COUNT_BIG(*),COUNT(DISTINCT Ticket_ID),COUNT(DISTINCT Resolutor),COALESCE(SUM(Segundos),0) FROM #p16_eff
UNION ALL SELECT N'Explorador original',COUNT_BIG(*),COUNT(DISTINCT Ticket_ID),COUNT(DISTINCT ResolutorCanonico),COALESCE(SUM(SegundosCalculo),0) FROM #p16_orig_base
UNION ALL SELECT N'Explorador enriquecido',COUNT_BIG(*),COUNT(DISTINCT Ticket_ID),COUNT(DISTINCT ResolutorCanonico),COALESCE(SUM(SegundosCalculo),0) FROM #p16_orig;
SELECT CONVERT(char(7),Dia,23) Periodo,COUNT_BIG(*) Acciones,COUNT(DISTINCT Ticket_ID) Tickets,SUM(Segundos) Segundos FROM #p16_eff GROUP BY CONVERT(char(7),Dia,23);
GO

-- S03 / Automáticas. Estado propio y exclusión por otro estado.
SELECT TOP(10) Fuente,Evento_ID,Ticket_ID,Resolutor,Dia,Segundos,EstadoAuto,EstadoFiltro,
  CASE WHEN EstadoFiltro=COALESCE(NULLIF(LTRIM(RTRIM(EstadoAuto)),N''),N'Sin especificar') COLLATE DATABASE_DEFAULT THEN 'OK' ELSE 'ERROR' END Precedencia,
  CASE WHEN EstadoFiltro=N'Closed' THEN 1 ELSE 0 END CoincideClosed,
  CASE WHEN EstadoFiltro=N'__PRD16_NO_EXISTE__' THEN 1 ELSE 0 END CoincideInexistente
FROM #p16_eff WHERE TipoEvento='AUTOMATICA' ORDER BY Evento_ID;
GO

-- S04 / Manual autónoma. Sin candidato, fecha manual y segundos intactos.
SELECT TOP(20) e.Evento_ID,e.Ticket_ID,e.Dia,d.FechaManual,e.Segundos,d.Segundos SegundosManual,e.EstadoManual,e.EstadoFiltro,
  CASE WHEN e.IdCandidato IS NULL AND e.Dia=CAST(d.FechaManual AS date) AND e.Segundos=d.Segundos
       AND e.EstadoFiltro=COALESCE(NULLIF(LTRIM(RTRIM(e.EstadoManual)),N''),N'Sin especificar') COLLATE DATABASE_DEFAULT THEN 'OK' ELSE 'ERROR' END Resultado
FROM #p16_eff e JOIN #p16_dec d ON d.Actualizacion_ID=e.Evento_ID
WHERE e.TipoEvento='MANUAL_AUTONOMA' ORDER BY e.Evento_ID;
GO

-- S05 / Regularización con estados discordantes. El automático no debe reaparecer.
SELECT TOP(30) e.Evento_ID,e.Ticket_ID,e.IdCandidato,e.EstadoAuto,e.EstadoManual,e.EstadoFiltro,e.Dia,d.Dia DiaMotor,e.Segundos,d.Segundos SegundosMotor,
  CASE WHEN e.EstadoFiltro=COALESCE(NULLIF(LTRIM(RTRIM(COALESCE(e.EstadoAuto,e.EstadoManual))),N''),N'Sin especificar') COLLATE DATABASE_DEFAULT THEN 'OK' ELSE 'ERROR' END Precedencia,
  CASE WHEN EXISTS(SELECT 1 FROM #p16_eff a WHERE a.Fuente='REPORT_TIMES' AND a.Evento_ID=e.IdCandidato) THEN 'ERROR' ELSE 'OK' END AutoNoReaparece,
  CASE WHEN e.EstadoFiltro=COALESCE(NULLIF(LTRIM(RTRIM(e.EstadoManual)),N''),N'Sin especificar') COLLATE DATABASE_DEFAULT THEN 1 ELSE 0 END CoincideEstadoManual
FROM #p16_eff e JOIN #p16_dec d ON d.Actualizacion_ID=e.Evento_ID
WHERE e.TipoEvento='MANUAL_REGULARIZADA' AND COALESCE(NULLIF(LTRIM(RTRIM(e.EstadoAuto)),N''),N'Sin especificar') COLLATE DATABASE_DEFAULT<>COALESCE(NULLIF(LTRIM(RTRIM(e.EstadoManual)),N''),N'Sin especificar') COLLATE DATABASE_DEFAULT
ORDER BY e.Evento_ID;
SELECT COUNT_BIG(*) AutomaticosSustituidosQueReaparecen FROM #p16_eff e
WHERE e.Fuente='REPORT_TIMES' AND EXISTS(SELECT 1 FROM #p16_dec d WHERE d.IdCandidato=e.Evento_ID);
GO

-- S06 / Fixture aislado: aprobar todas las filas, no modificar datos reales.
;WITH F AS (SELECT * FROM (VALUES
 (1,CAST(NULL AS nvarchar(50)),N'Resolved',N'Resolved'),
 (2,N'',N'Resolved',N'Sin especificar'),
 (3,N'   ',N'Resolved',N'Sin especificar'),
 (4,NULL,NULL,N'Sin especificar'),
 (5,NULL,N'   ',N'Sin especificar'),
 (6,N' Closed ',N'Resolved',N'Closed'),
 (7,N'Active',NULL,N'Active')
) v(Caso,EstadoAuto,EstadoManual,Esperado))
SELECT *,x.Obtenido,CASE WHEN x.Obtenido=Esperado THEN 'OK' ELSE 'ERROR' END Resultado
FROM F CROSS APPLY(VALUES(COALESCE(NULLIF(LTRIM(RTRIM(COALESCE(EstadoAuto,EstadoManual))),N''),N'Sin especificar') COLLATE DATABASE_DEFAULT)) x(Obtenido);
GO

-- S07 / Estados A y B. Acciones y segundos aditivos; tickets por unión.
DECLARE @a nvarchar(50)=N'Closed',@b nvarchar(50)=N'Resolved';
;WITH e AS (
SELECT N'Efectivo' Universo,Ticket_ID,EstadoFiltro,Segundos FROM #p16_eff
UNION ALL SELECT N'Original',Ticket_ID,EstadoFiltro,SegundosCalculo FROM #p16_orig),
g AS (SELECT Universo,EstadoFiltro,COUNT_BIG(*) Acciones,COUNT(DISTINCT Ticket_ID) Tickets,SUM(Segundos) Segundos FROM e WHERE EstadoFiltro IN (@a,@b) GROUP BY Universo,EstadoFiltro),
u AS (SELECT Universo,COUNT_BIG(*) Acciones,COUNT(DISTINCT Ticket_ID) Tickets,SUM(Segundos) Segundos FROM e WHERE EstadoFiltro IN (@a,@b) GROUP BY Universo)
SELECT u.Universo,SUM(g.Acciones) SumaAcciones,u.Acciones AccionesUnion,SUM(g.Segundos) SumaSegundos,u.Segundos SegundosUnion,SUM(g.Tickets) SumaTickets,u.Tickets TicketsUnion,SUM(g.Tickets)-u.Tickets TicketsCompartidos
FROM u JOIN g ON g.Universo=u.Universo GROUP BY u.Universo,u.Acciones,u.Segundos,u.Tickets;
GO

-- S08 / Estado y filtros globales. Periodo/semana requieren reconstruir el motor
-- con intersección efectiva (ver S13). Aquí comparar proyecto/prioridad sobre el rango base.
DECLARE @proyecto nvarchar(400)=(SELECT TOP(1) Proyecto FROM #p16_eff WHERE EstadoFiltro=N'Closed' AND Prioridad<>N'Sin especificar' GROUP BY Proyecto ORDER BY COUNT_BIG(*) DESC,Proyecto);
DECLARE @prioridad nvarchar(50)=N'3-Medium';
SELECT @proyecto Proyecto,@prioridad Prioridad;
SELECT EstadoFiltro,Prioridad,Proyecto,MIN(Dia) PrimeraFecha,MAX(Dia) UltimaFecha,COUNT_BIG(*) Acciones,COUNT(DISTINCT Ticket_ID) Tickets,SUM(Segundos) Segundos
FROM #p16_eff WHERE EstadoFiltro IN(N'Closed',N'Resolved') AND Proyecto=@proyecto AND Prioridad=@prioridad GROUP BY EstadoFiltro,Prioridad,Proyecto;
SELECT EstadoFiltro,PrioridadFiltro,ProyectoFiltro,COUNT_BIG(*) Acciones,COUNT(DISTINCT Ticket_ID) Tickets,SUM(SegundosCalculo) Segundos
FROM #p16_orig WHERE EstadoFiltro IN(N'Closed',N'Resolved') AND ProyectoFiltro=@proyecto AND PrioridadFiltro=@prioridad GROUP BY EstadoFiltro,PrioridadFiltro,ProyectoFiltro;
GO

-- S09 / Multiresolutor, alias, tildes, mayúsculas. Buscar acciones, no tickets completos.
DECLARE @ticket varchar(50),@canon nvarchar(301),@alias nvarchar(301);
SELECT TOP(1) @ticket=o.Ticket_ID,@canon=o.ResolutorCanonico,@alias=p.Alias
FROM #p16_orig o JOIN #p16_personal p ON p.Resolutor COLLATE Latin1_General_100_CI_AI=o.ResolutorCanonico
WHERE p.Alias COLLATE Latin1_General_100_BIN2<>p.Resolutor COLLATE Latin1_General_100_BIN2
AND EXISTS(SELECT 1 FROM #p16_orig x WHERE x.Ticket_ID=o.Ticket_ID AND x.ResolutorCanonico<>o.ResolutorCanonico)
ORDER BY CASE WHEN o.ResolutorCanonico LIKE N'Nember%' THEN 0 ELSE 1 END,o.Ticket_ID,o.ResolutorCanonico,p.Alias;
SELECT @ticket Ticket,@canon Canonico,@alias Alias;
;WITH Busquedas AS (SELECT * FROM (VALUES (N'Todos',CAST(NULL AS nvarchar(301))),(N'Canónico',@canon),(N'Alias',@alias),(N'Mayúsculas',UPPER(@alias)),(N'Sin tildes',TRANSLATE(@canon,N'áéíóúÁÉÍÓÚñÑ',N'aeiouAEIOUnN')),(N'Espacios y carácter invisible',CONCAT(N'  ',NCHAR(8203),@alias,N'  ')),(N'Sin coincidencia',N'__PRD16_NO_EXISTE__'),(N'Literal %',N'%')) v(Caso,Termino))
SELECT b.Caso,b.Termino,COUNT_BIG(o.Report_Time_ID) Acciones,COUNT(DISTINCT o.ResolutorCanonico) Resolutores,COALESCE(SUM(o.SegundosCalculo),0) Segundos
FROM Busquedas b LEFT JOIN #p16_orig o ON o.Ticket_ID=@ticket AND (b.Caso=N'Todos' OR EXISTS(
 SELECT 1 FROM #p16_personal p WHERE p.Resolutor COLLATE Latin1_General_100_CI_AI=o.ResolutorCanonico
 AND CHARINDEX(CAST(NULLIF(LTRIM(RTRIM(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE((COALESCE(b.Termino, N'') COLLATE Latin1_General_100_BIN2), NCHAR(8203), N''), NCHAR(8204), N''), NCHAR(8205), N''), NCHAR(65279), N''), NCHAR(160), N' '), NCHAR(9), N' '), NCHAR(10), N' '), NCHAR(13), N' '), N'  ', N' '), N'  ', N' '))), N'') AS nvarchar(301)) COLLATE Latin1_General_100_CI_AI,p.Alias COLLATE Latin1_General_100_CI_AI)>0))
GROUP BY b.Caso,b.Termino;
SELECT Report_Time_ID,ResolutorCanonico,EstadoFiltro,TipoFiltro,SegundosCalculo FROM #p16_orig WHERE Ticket_ID=@ticket ORDER BY Action_Start_Date,Report_Time_ID;
GO

-- S10 / AND entre Estado, tipo, Ticket ID y resolutor. Selección natural reproducible.
DECLARE @ticket varchar(50),@tipo nvarchar(50),@estado nvarchar(50),@res nvarchar(301);
SELECT TOP(1) @ticket=Ticket_ID,@tipo=TipoFiltro,@estado=EstadoFiltro,@res=ResolutorCanonico
FROM #p16_orig ORDER BY CASE WHEN ResolutorCanonico LIKE N'Nember%' THEN 0 ELSE 1 END,Report_Time_ID;
SELECT @ticket Ticket,@tipo Tipo,@estado Estado,@res Resolutor;
;WITH Casos AS (SELECT * FROM (VALUES
 (N'Combinados',@tipo,@estado),(N'Tipo inexistente',N'__PRD16_NO_EXISTE__',@estado),
 (N'Tipo nulo/vacío normalizado',N'Sin especificar',@estado),(N'Todos tipos',NULL,@estado)
) v(Caso,Tipo,Estado))
SELECT c.Caso,COUNT_BIG(o.Report_Time_ID) Acciones,COUNT(DISTINCT o.Ticket_ID) Tickets,COALESCE(SUM(o.SegundosCalculo),0) Segundos
FROM Casos c LEFT JOIN #p16_orig o ON CHARINDEX(@ticket,o.Ticket_ID)>0 AND o.EstadoFiltro=c.Estado
AND (c.Tipo IS NULL OR o.TipoFiltro=c.Tipo) AND EXISTS(SELECT 1 FROM #p16_personal p
WHERE p.Resolutor COLLATE Latin1_General_100_CI_AI=o.ResolutorCanonico
AND CHARINDEX(@res COLLATE Latin1_General_100_CI_AI,p.Alias COLLATE Latin1_General_100_CI_AI)>0)
GROUP BY c.Caso;
SELECT TOP(20) Ticket_ID,COUNT(DISTINCT TipoFiltro) Tipos,COUNT(DISTINCT EstadoFiltro) Estados,COUNT_BIG(*) Acciones
FROM #p16_orig GROUP BY Ticket_ID HAVING COUNT(DISTINCT TipoFiltro)>1 OR COUNT(DISTINCT EstadoFiltro)>1 ORDER BY Tipos DESC,Estados DESC,Ticket_ID;
-- Fixture: el representante más reciente NO debe excluir una acción válida más antigua.
;WITH f AS (SELECT * FROM (VALUES (1,N'Task Ticket',N'Closed'),(2,N'Incident',N'Resolved'),(3,NULL,N'Closed')) v(Id,Tipo,Estado))
SELECT Id,Tipo,Estado FROM f WHERE COALESCE(NULLIF(LTRIM(RTRIM(Tipo)),N''),N'Sin especificar') COLLATE DATABASE_DEFAULT=N'Task Ticket' AND Estado=N'Closed';
GO

-- S11 / Paginación sobre conjunto completo; representante después de filtros.
DROP TABLE IF EXISTS #p16_fil,#p16_tickets;
DECLARE @res nvarchar(301)=N'Nember',@tipo nvarchar(50)=NULL;
SELECT o.* INTO #p16_fil FROM #p16_orig o WHERE o.EstadoFiltro IN(N'Closed',N'Resolved')
AND (@tipo IS NULL OR o.TipoFiltro=@tipo) AND EXISTS(
 SELECT 1 FROM #p16_personal p WHERE p.Resolutor COLLATE Latin1_General_100_CI_AI=o.ResolutorCanonico
 AND CHARINDEX(@res COLLATE Latin1_General_100_CI_AI,p.Alias COLLATE Latin1_General_100_CI_AI)>0);
;WITH Ordenadas AS (
 SELECT *,ROW_NUMBER() OVER(PARTITION BY Ticket_ID ORDER BY Action_Start_Date DESC,Report_Time_ID DESC) rn FROM #p16_fil
), Agrupadas AS (
 SELECT Ticket_ID,COUNT_BIG(*) Acciones,COUNT(DISTINCT ResolutorCanonico) Resolutores,
 SUM(SegundosCalculo) Segundos,MIN(Action_Start_Date) Primera,MAX(Action_Start_Date) Ultima,
 MAX(CASE WHEN rn=1 THEN Report_Time_ID END) Representante FROM Ordenadas GROUP BY Ticket_ID
)
SELECT *,ROW_NUMBER() OVER(ORDER BY Ultima DESC,Ticket_ID ASC) Posicion INTO #p16_tickets FROM Agrupadas;
SELECT COUNT(DISTINCT Ticket_ID) Tickets,COUNT_BIG(*) Acciones,COUNT(DISTINCT ResolutorCanonico) Resolutores,COALESCE(SUM(SegundosCalculo),0) Segundos FROM #p16_fil;
SELECT t.*,o.EstadoFiltro,o.TipoFiltro,o.ResolutorCanonico FROM #p16_tickets t JOIN #p16_fil o ON o.Report_Time_ID=t.Representante ORDER BY Posicion OFFSET 0 ROWS FETCH NEXT 5 ROWS ONLY;
SELECT t.*,o.EstadoFiltro,o.TipoFiltro,o.ResolutorCanonico FROM #p16_tickets t JOIN #p16_fil o ON o.Report_Time_ID=t.Representante ORDER BY Posicion OFFSET 5 ROWS FETCH NEXT 5 ROWS ONLY;
SELECT t.*,o.EstadoFiltro,o.TipoFiltro,o.ResolutorCanonico FROM #p16_tickets t JOIN #p16_fil o ON o.Report_Time_ID=t.Representante ORDER BY Posicion OFFSET 0 ROWS FETCH NEXT 10 ROWS ONLY;
;WITH Tam AS (SELECT * FROM (VALUES(5),(10),(25),(100)) v(Tamano)), Pag AS (
 SELECT t.Tamano,(p.Posicion-1)/t.Tamano+1 Pagina,COUNT_BIG(*) Tickets,SUM(p.Acciones) Acciones,SUM(p.Segundos) Segundos
 FROM #p16_tickets p CROSS JOIN Tam t GROUP BY t.Tamano,(p.Posicion-1)/t.Tamano+1
)
SELECT Tamano,COUNT_BIG(*) Paginas,SUM(Tickets) Tickets,SUM(Acciones) Acciones,SUM(Segundos) Segundos FROM Pag GROUP BY Tamano;
SELECT COUNT_BIG(*) RepresentantesIncorrectos FROM #p16_tickets t WHERE NOT EXISTS(
 SELECT 1 FROM #p16_fil f WHERE f.Report_Time_ID=t.Representante AND f.Ticket_ID=t.Ticket_ID AND f.Action_Start_Date=t.Ultima
 AND NOT EXISTS(SELECT 1 FROM #p16_fil x WHERE x.Ticket_ID=f.Ticket_ID AND x.Action_Start_Date=f.Action_Start_Date AND x.Report_Time_ID>f.Report_Time_ID));
GO

-- S12 / Identidad exacta y precisión. Todos los recuentos de diferencias deben ser cero.
SELECT N'Efectivo duplicado' Prueba,COUNT_BIG(*) Diferencias FROM (SELECT Fuente,Evento_ID FROM #p16_eff GROUP BY Fuente,Evento_ID HAVING COUNT_BIG(*)>1) d
UNION ALL SELECT N'Original duplicado',COUNT_BIG(*) FROM (SELECT Report_Time_ID FROM #p16_orig GROUP BY Report_Time_ID HAVING COUNT_BIG(*)>1) d
UNION ALL SELECT N'Efectivo perdido/cambiado',COUNT_BIG(*) FROM (SELECT Fuente,Evento_ID,Ticket_ID,Resolutor,Proyecto,Dia,Segundos FROM #p16_base EXCEPT SELECT Fuente,Evento_ID,Ticket_ID,Resolutor,Proyecto,Dia,Segundos FROM #p16_eff) d
UNION ALL SELECT N'Efectivo añadido/cambiado',COUNT_BIG(*) FROM (SELECT Fuente,Evento_ID,Ticket_ID,Resolutor,Proyecto,Dia,Segundos FROM #p16_eff EXCEPT SELECT Fuente,Evento_ID,Ticket_ID,Resolutor,Proyecto,Dia,Segundos FROM #p16_base) d
UNION ALL SELECT N'Original perdido/cambiado',COUNT_BIG(*) FROM (SELECT Report_Time_ID,Ticket_ID,Action_Start_Date,ResolutorCanonico,SegundosCalculo,PrioridadFiltro FROM #p16_orig_base EXCEPT SELECT Report_Time_ID,Ticket_ID,Action_Start_Date,ResolutorCanonico,SegundosCalculo,PrioridadFiltro FROM #p16_orig) d
UNION ALL SELECT N'Original añadido/cambiado',COUNT_BIG(*) FROM (SELECT Report_Time_ID,Ticket_ID,Action_Start_Date,ResolutorCanonico,SegundosCalculo,PrioridadFiltro FROM #p16_orig EXCEPT SELECT Report_Time_ID,Ticket_ID,Action_Start_Date,ResolutorCanonico,SegundosCalculo,PrioridadFiltro FROM #p16_orig_base) d
UNION ALL SELECT N'Manual candidato/día/segundos alterado',COUNT_BIG(*) FROM #p16_eff e LEFT JOIN #p16_dec d ON e.Evento_ID=d.Actualizacion_ID WHERE e.Fuente='MANUAL_UPDATES' AND
(d.Actualizacion_ID IS NULL OR e.Dia<>d.Dia OR e.Segundos<>d.Segundos OR ISNULL(e.IdCandidato,-1)<>ISNULL(d.IdCandidato,-1))
UNION ALL SELECT N'Automático sustituido reinsertado',COUNT_BIG(*) FROM #p16_eff e WHERE e.Fuente='REPORT_TIMES' AND EXISTS(SELECT 1 FROM #p16_dec d WHERE d.IdCandidato=e.Evento_ID);
SELECT COUNT_BIG(*) Pares,COUNT(DISTINCT Actualizacion_ID) ManualesConPares FROM #p16_pairs;
SELECT COUNT_BIG(*) Decisiones,COUNT_BIG(IdCandidato) ConCandidato FROM #p16_dec;
GO

-- S13 / Reejecución REAL del motor con intersección de mes y semana.
-- Por defecto semana parcial lunes 28/12 (rango hasta 28 inclusive). Para semana completa usar 20261214.
DECLARE @semana date='20261228',@mes date='20261201';
DECLARE @desde date,@hasta_exclusiva date,@grupo nvarchar(200),@grupo_n1 nvarchar(200),@ventana int;
SELECT @desde=Desde,@hasta_exclusiva=HastaExclusiva,@grupo=Grupo,@grupo_n1=GrupoN1,@ventana=Ventana FROM #p16_cfg;
IF DATEDIFF(day,CONVERT(date,'19000101'),@semana)%7<>0 THROW 50001,'Semana debe iniciar lunes',1;
IF DAY(@mes)<>1 THROW 50002,'Mes debe iniciar día 1',1;
IF @desde<@mes SET @desde=@mes;
IF @desde<@semana SET @desde=@semana;
IF @hasta_exclusiva>DATEADD(month,1,@mes) SET @hasta_exclusiva=DATEADD(month,1,@mes);
IF @hasta_exclusiva>DATEADD(day,7,@semana) SET @hasta_exclusiva=DATEADD(day,7,@semana);
IF @desde>=@hasta_exclusiva THROW 50003,'Intersección vacía: elegir semana/mes del rango base',1;
SELECT @desde DesdeEfectivo,@hasta_exclusiva HastaExclusiva;
DROP TABLE IF EXISTS #p16_wbase,#p16_weff,#p16_wcell;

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


;WITH Personal(Alias, Resolutor) AS (
    SELECT N'Walter Requejo Chaname', N'Walter Requejo Chaname'
    UNION ALL SELECT N'Gerardo Cesar Cueva Andagua', N'Gerardo Cesar Cueva Andagua'
    UNION ALL SELECT N'Gerardo Cueva Andagua', N'Gerardo Cesar Cueva Andagua'
    UNION ALL SELECT N'Joselito Vasquez Huamani', N'Joselito Vasquez Huamani'
    UNION ALL SELECT N'Henry Mendoza Requejo', N'Henry Mendoza Requejo'
    UNION ALL SELECT N'Luis Valderrama Santos', N'Luis Valderrama Santos'
    UNION ALL SELECT N'Luis Benito Valderrama Santos', N'Luis Valderrama Santos'
    UNION ALL SELECT N'Nicky Samuel Salvador Caceres', N'Nicky Samuel Salvador Caceres'
    UNION ALL SELECT N'Nicky Salvador Caceres', N'Nicky Samuel Salvador Caceres'
    UNION ALL SELECT N'Hitalo Castillo Berru', N'Hitalo Castillo Berru'
    UNION ALL SELECT N'Julio Baltazar Davila', N'Julio Baltazar Davila'
    UNION ALL SELECT N'Julio Cesar Baltazar Davila', N'Julio Baltazar Davila'
    UNION ALL SELECT N'Juan Alberto Moreno Albinagorta', N'Juan Alberto Moreno Albinagorta'
    UNION ALL SELECT N'Juan Moreno Albinagorta', N'Juan Alberto Moreno Albinagorta'
    UNION ALL SELECT N'Moises Delgado Valenzuela', N'Moises Delgado Valenzuela'
    UNION ALL SELECT N'Renzo Mendez Moreno', N'Renzo Mendez Moreno'
    UNION ALL SELECT N'Ursula Jimenez Zegarra', N'Ursula Jimenez Zegarra'
    UNION ALL SELECT N'Roller Meza Geri', N'Roller Meza Geri'
    UNION ALL SELECT N'Roller Elias Meza Geri', N'Roller Meza Geri'
    UNION ALL SELECT N'Royer De La Cruz Quispe', N'Royer De La Cruz Quispe'
    UNION ALL SELECT N'Josue Arrunategui Aguilar', N'Josue Arrunategui Aguilar'
    UNION ALL SELECT N'Renzo Omar Perez Huilca', N'Renzo Omar Perez Huilca'
    UNION ALL SELECT N'Renzo Perez Huilca', N'Renzo Omar Perez Huilca'
    UNION ALL SELECT N'Elvis Lopez Marcatinco', N'Elvis Lopez Marcatinco'
    UNION ALL SELECT N'Gladys Cabello Pasco', N'Gladys Cabello Pasco'
    UNION ALL SELECT N'Gladys Roxana Cabello Pasco', N'Gladys Cabello Pasco'
    UNION ALL SELECT N'Christian Casas Tasayco', N'Christian Casas Tasayco'
    UNION ALL SELECT N'Lisandro Reyes Cruz', N'Lisandro Reyes Cruz'
    UNION ALL SELECT N'Juan Diego Carrion Garcia', N'Juan Diego Carrion Garcia'
    UNION ALL SELECT N'Juan Carrion Garcia', N'Juan Diego Carrion Garcia'
    UNION ALL SELECT N'Neil Angelo Osorio Alvarez', N'Neil Angelo Osorio Alvarez'
    UNION ALL SELECT N'Neil Osorio Alvarez', N'Neil Angelo Osorio Alvarez'
    UNION ALL SELECT N'Ledy Fonseca Bustamante', N'Ledy Fonseca Bustamante'
    UNION ALL SELECT N'Estefany Santiago Rabines', N'Estefany Santiago Rabines'
    UNION ALL SELECT N'Pedro David Rey Valdiviezo', N'Pedro David Rey Valdiviezo'
    UNION ALL SELECT N'Pedro Rey Valdiviezo', N'Pedro David Rey Valdiviezo'
    UNION ALL SELECT N'Nemberk Jesús Jara Figueroa', N'Nemberk Jesús Jara Figueroa'
    UNION ALL SELECT N'Nemberk Jara Figueroa', N'Nemberk Jesús Jara Figueroa'
    UNION ALL SELECT N'Bruno Nuñez Rupay', N'Bruno Nuñez Rupay'
    UNION ALL SELECT N'Pedro Tello Rosales', N'Pedro Tello Rosales'
), Base AS (
    SELECT e.Fuente, e.Evento_ID, e.Ticket_ID,
           CAST(p.Resolutor AS nvarchar(301)) COLLATE Latin1_General_100_CI_AI AS Resolutor,
           e.Proyecto, e.Dia, e.Segundos
    FROM #cv_oc_base e
    INNER JOIN Personal p
      ON e.Resolutor COLLATE Latin1_General_100_CI_AI = p.Alias COLLATE Latin1_General_100_CI_AI
    
    
)
SELECT * INTO #p16_wbase FROM Base;
SELECT b.*, COALESCE(NULLIF(LTRIM(RTRIM(COALESCE(r.Estado,m.Estado))),N''),N'Sin especificar') COLLATE DATABASE_DEFAULT AS EstadoFiltro,
       r.Estado AS EstadoAuto, m.Estado AS EstadoManual, d.IdCandidato,
       COALESCE(NULLIF(LTRIM(RTRIM(r.Prioridad)),N''),N'Sin especificar') COLLATE DATABASE_DEFAULT AS Prioridad,
       CASE WHEN b.Fuente='REPORT_TIMES' THEN 'AUTOMATICA'
            WHEN d.IdCandidato IS NULL THEN 'MANUAL_AUTONOMA' ELSE 'MANUAL_REGULARIZADA' END AS TipoEvento
INTO #p16_weff
FROM #p16_wbase b
LEFT JOIN #cv_oc_decision d ON b.Fuente='MANUAL_UPDATES' AND b.Evento_ID=d.Actualizacion_ID
LEFT JOIN dbo.tickets_manual_updates m ON b.Fuente='MANUAL_UPDATES' AND b.Evento_ID=m.Actualizacion_ID
LEFT JOIN dbo.tickets_report_times r ON r.Report_Time_ID=CASE WHEN b.Fuente='REPORT_TIMES' THEN b.Evento_ID ELSE d.IdCandidato END;

DECLARE @res nvarchar(301),@dia date,@proyecto nvarchar(400)=NULL,@prioridad nvarchar(50)=NULL;
SELECT TOP(1) @res=Resolutor,@dia=Dia FROM #p16_weff WHERE EstadoFiltro IN(N'Closed',N'Resolved')
GROUP BY Resolutor,Dia ORDER BY CASE WHEN Resolutor LIKE N'Christian Casas%' THEN 0 ELSE 1 END,SUM(Segundos) DESC,Resolutor,Dia;
SELECT @res Resolutor,@dia Dia,@proyecto Proyecto,@prioridad Prioridad;
DECLARE @matriz decimal(38,8)=(
 SELECT COALESCE(SUM(Segundos),0) FROM #p16_weff WHERE Resolutor=@res COLLATE Latin1_General_100_CI_AI AND Dia=@dia
 AND EstadoFiltro IN(N'Closed',N'Resolved') AND (@proyecto IS NULL OR Proyecto=@proyecto) AND (@prioridad IS NULL OR Prioridad=@prioridad));
-- Ruta de detalle: mismos joins y COALESCE que construir_consulta del drilldown.
;WITH Personal(Alias, Resolutor) AS (
    SELECT N'Walter Requejo Chaname', N'Walter Requejo Chaname'
    UNION ALL SELECT N'Gerardo Cesar Cueva Andagua', N'Gerardo Cesar Cueva Andagua'
    UNION ALL SELECT N'Gerardo Cueva Andagua', N'Gerardo Cesar Cueva Andagua'
    UNION ALL SELECT N'Joselito Vasquez Huamani', N'Joselito Vasquez Huamani'
    UNION ALL SELECT N'Henry Mendoza Requejo', N'Henry Mendoza Requejo'
    UNION ALL SELECT N'Luis Valderrama Santos', N'Luis Valderrama Santos'
    UNION ALL SELECT N'Luis Benito Valderrama Santos', N'Luis Valderrama Santos'
    UNION ALL SELECT N'Nicky Samuel Salvador Caceres', N'Nicky Samuel Salvador Caceres'
    UNION ALL SELECT N'Nicky Salvador Caceres', N'Nicky Samuel Salvador Caceres'
    UNION ALL SELECT N'Hitalo Castillo Berru', N'Hitalo Castillo Berru'
    UNION ALL SELECT N'Julio Baltazar Davila', N'Julio Baltazar Davila'
    UNION ALL SELECT N'Julio Cesar Baltazar Davila', N'Julio Baltazar Davila'
    UNION ALL SELECT N'Juan Alberto Moreno Albinagorta', N'Juan Alberto Moreno Albinagorta'
    UNION ALL SELECT N'Juan Moreno Albinagorta', N'Juan Alberto Moreno Albinagorta'
    UNION ALL SELECT N'Moises Delgado Valenzuela', N'Moises Delgado Valenzuela'
    UNION ALL SELECT N'Renzo Mendez Moreno', N'Renzo Mendez Moreno'
    UNION ALL SELECT N'Ursula Jimenez Zegarra', N'Ursula Jimenez Zegarra'
    UNION ALL SELECT N'Roller Meza Geri', N'Roller Meza Geri'
    UNION ALL SELECT N'Roller Elias Meza Geri', N'Roller Meza Geri'
    UNION ALL SELECT N'Royer De La Cruz Quispe', N'Royer De La Cruz Quispe'
    UNION ALL SELECT N'Josue Arrunategui Aguilar', N'Josue Arrunategui Aguilar'
    UNION ALL SELECT N'Renzo Omar Perez Huilca', N'Renzo Omar Perez Huilca'
    UNION ALL SELECT N'Renzo Perez Huilca', N'Renzo Omar Perez Huilca'
    UNION ALL SELECT N'Elvis Lopez Marcatinco', N'Elvis Lopez Marcatinco'
    UNION ALL SELECT N'Gladys Cabello Pasco', N'Gladys Cabello Pasco'
    UNION ALL SELECT N'Gladys Roxana Cabello Pasco', N'Gladys Cabello Pasco'
    UNION ALL SELECT N'Christian Casas Tasayco', N'Christian Casas Tasayco'
    UNION ALL SELECT N'Lisandro Reyes Cruz', N'Lisandro Reyes Cruz'
    UNION ALL SELECT N'Juan Diego Carrion Garcia', N'Juan Diego Carrion Garcia'
    UNION ALL SELECT N'Juan Carrion Garcia', N'Juan Diego Carrion Garcia'
    UNION ALL SELECT N'Neil Angelo Osorio Alvarez', N'Neil Angelo Osorio Alvarez'
    UNION ALL SELECT N'Neil Osorio Alvarez', N'Neil Angelo Osorio Alvarez'
    UNION ALL SELECT N'Ledy Fonseca Bustamante', N'Ledy Fonseca Bustamante'
    UNION ALL SELECT N'Estefany Santiago Rabines', N'Estefany Santiago Rabines'
    UNION ALL SELECT N'Pedro David Rey Valdiviezo', N'Pedro David Rey Valdiviezo'
    UNION ALL SELECT N'Pedro Rey Valdiviezo', N'Pedro David Rey Valdiviezo'
    UNION ALL SELECT N'Nemberk Jesús Jara Figueroa', N'Nemberk Jesús Jara Figueroa'
    UNION ALL SELECT N'Nemberk Jara Figueroa', N'Nemberk Jesús Jara Figueroa'
    UNION ALL SELECT N'Bruno Nuñez Rupay', N'Bruno Nuñez Rupay'
    UNION ALL SELECT N'Pedro Tello Rosales', N'Pedro Tello Rosales'
), Base AS (
    SELECT e.Fuente, e.Evento_ID, e.Ticket_ID,
           CAST(p.Resolutor AS nvarchar(301)) COLLATE Latin1_General_100_CI_AI AS Resolutor,
           e.Proyecto, e.Dia, e.Segundos, COALESCE(NULLIF(LTRIM(RTRIM(r.Prioridad)),N''),N'Sin especificar') COLLATE DATABASE_DEFAULT AS Prioridad
    FROM #cv_oc_base e
    INNER JOIN Personal p
      ON e.Resolutor COLLATE Latin1_General_100_CI_AI = p.Alias COLLATE Latin1_General_100_CI_AI
    LEFT JOIN #cv_oc_decision m ON e.Fuente='MANUAL_UPDATES' AND e.Evento_ID=m.Actualizacion_ID
    LEFT JOIN dbo.tickets_report_times r ON r.Report_Time_ID=CASE WHEN e.Fuente='REPORT_TIMES' THEN e.Evento_ID ELSE m.IdCandidato END
    
)
SELECT b.Fuente,b.Evento_ID,b.Ticket_ID,b.Resolutor,b.Proyecto,b.Dia,b.Segundos,b.Prioridad,
 COALESCE(NULLIF(LTRIM(RTRIM(COALESCE(r.Estado,m.Estado))),N''),N'Sin especificar') COLLATE DATABASE_DEFAULT AS EstadoFiltro
INTO #p16_wcell FROM Base b
LEFT JOIN #cv_oc_decision d ON b.Fuente='MANUAL_UPDATES' AND b.Evento_ID=d.Actualizacion_ID
LEFT JOIN dbo.tickets_manual_updates m ON b.Fuente='MANUAL_UPDATES' AND b.Evento_ID=m.Actualizacion_ID
LEFT JOIN dbo.tickets_report_times r ON r.Report_Time_ID=CASE WHEN b.Fuente='REPORT_TIMES' THEN b.Evento_ID ELSE d.IdCandidato END
WHERE b.Resolutor=@res COLLATE Latin1_General_100_CI_AI AND b.Dia=@dia
AND COALESCE(NULLIF(LTRIM(RTRIM(COALESCE(r.Estado,m.Estado))),N''),N'Sin especificar') COLLATE DATABASE_DEFAULT IN(N'Closed',N'Resolved')
AND (@proyecto IS NULL OR b.Proyecto=@proyecto) AND (@prioridad IS NULL OR b.Prioridad=@prioridad);
DECLARE @buscar varchar(50)=(SELECT TOP(1) Ticket_ID FROM #p16_wcell ORDER BY Ticket_ID);
SELECT @matriz SegundosMatriz,COALESCE(SUM(Segundos),0) SegundosCelda,COUNT_BIG(*) Acciones,COUNT(DISTINCT Ticket_ID) Tickets,
 CASE WHEN @res IS NULL THEN 'SIN CASO NATURAL' WHEN @matriz=COALESCE(SUM(Segundos),0) THEN 'OK' ELSE 'ERROR' END Resultado FROM #p16_wcell;
SELECT @buscar BuscarTicket,@matriz SegundosMatrizInvariables,COUNT_BIG(*) AccionesFiltradas,COUNT(DISTINCT Ticket_ID) TicketsFiltrados,COALESCE(SUM(Segundos),0) SegundosFiltrados
FROM #p16_wcell WHERE CHARINDEX(@buscar,Ticket_ID)>0;
SELECT * FROM #p16_wcell ORDER BY Ticket_ID,Fuente,Evento_ID;
SELECT COUNT_BIG(*) FueraDeRango FROM #p16_weff WHERE Dia<@desde OR Dia>=@hasta_exclusiva;
GO

-- S14 / Rendimiento orientativo. Repetir bloque 0 para rango pequeño y grande.
-- Activar plan de ejecución real en SSMS antes del bloque 0 si autorizado.
-- Las mediciones son por lote, no equivalen a latencia API. No limpiar cachés globales.
SELECT * FROM #p16_cfg;
SELECT * FROM #p16_run;
SET STATISTICS TIME ON;
SET STATISTICS IO ON;
DECLARE @t datetime2(7)=SYSDATETIME();
SELECT COUNT_BIG(*) Acciones,COUNT(DISTINCT Ticket_ID) Tickets,SUM(Segundos) Segundos FROM #p16_base;
SELECT N'Agregado baseline efectivo' Etapa,DATEDIFF_BIG(millisecond,@t,SYSDATETIME()) ms;
SET @t=SYSDATETIME();
SELECT COUNT_BIG(*) Acciones,COUNT(DISTINCT Ticket_ID) Tickets,SUM(Segundos) Segundos FROM #p16_eff WHERE EstadoFiltro IN(N'Closed',N'Resolved');
SELECT N'Agregado Estado efectivo' Etapa,DATEDIFF_BIG(millisecond,@t,SYSDATETIME()) ms;
SET @t=SYSDATETIME();
SELECT COUNT_BIG(*) Acciones,COUNT(DISTINCT Ticket_ID) Tickets,SUM(SegundosCalculo) Segundos FROM #p16_orig_base;
SELECT N'Agregado baseline original' Etapa,DATEDIFF_BIG(millisecond,@t,SYSDATETIME()) ms;
SET @t=SYSDATETIME();
SELECT COUNT_BIG(*) Acciones,COUNT(DISTINCT Ticket_ID) Tickets,SUM(SegundosCalculo) Segundos FROM #p16_orig o
WHERE EstadoFiltro IN(N'Closed',N'Resolved') AND TipoFiltro=N'Task Ticket'
AND EXISTS(SELECT 1 FROM #p16_personal p WHERE p.Resolutor COLLATE Latin1_General_100_CI_AI=o.ResolutorCanonico
AND CHARINDEX(N'Nember' COLLATE Latin1_General_100_CI_AI,p.Alias COLLATE Latin1_General_100_CI_AI)>0);
SELECT N'Agregado original filtros combinados' Etapa,DATEDIFF_BIG(millisecond,@t,SYSDATETIME()) ms;
SET STATISTICS IO OFF;
SET STATISTICS TIME OFF;
GO
-- FIN. Cerrar sesión para descartar tablas temporales. No ejecutar limpieza de caché global.
