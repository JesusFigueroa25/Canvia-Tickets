-- CANVIA PRD16 - S14 complementario; ejecutar en SSMS con la BD autorizada.
-- Ejecutar script completo. 3 rangos x 3 iteraciones x 6 consultas GET equivalentes.
-- 54 consultas: ejecutar sin ETL concurrente; puede tardar varios minutos.
-- No escribe tablas de negocio, no modifica índices permanentes ni vacía cachés.
-- Guardar Resultados (último resumen) y Mensajes (STATISTICS IO/TIME).
-- Primeras ejecuciones observadas, NO forzar caché fría.
-- Rango histórico usa límites del backend. Ajustar fechas si se necesita.
SET NOCOUNT ON;
DROP TABLE IF EXISTS #p16_s14_medicion;
CREATE TABLE #p16_s14_medicion(Rango nvarchar(20), Iteracion int, Escenario nvarchar(100), Microsegundos bigint);
DECLARE @r int=1,@i int,@desde date,@hasta_exclusiva date,@rango nvarchar(20),@t datetime2(7);
DECLARE @grupo nvarchar(200)=N'BASE DE DATOS Y EBS', @grupo_n1 nvarchar(200)=N'N1 Cross Enterprise Data & SAP Platforms',
 @ventana int=120,@offset int=0,@tamano int=25,@estado1 nvarchar(50)=N'closed',@estado2 nvarchar(50)=N'resolved',
 @buscar_resolutor nvarchar(301)=N'Nember',@tipo_ticket nvarchar(50)=N'Task Ticket';
SET STATISTICS IO ON;
SET STATISTICS TIME ON;
BEGIN TRY
WHILE @r<=3
BEGIN
  IF @r=1 SELECT @desde='20261228',@hasta_exclusiva='20261229',@rango=N'Día';
  IF @r=2 SELECT @desde='20261201',@hasta_exclusiva='20261229',@rango=N'Mensual';
  IF @r=3 SELECT @desde='19000101',@hasta_exclusiva='21000101',@rango=N'Histórico';
  SET @i=1;
  WHILE @i<=3
  BEGIN
    PRINT CONCAT(@rango,N' / ',@i,N' / Efectivo baseline anterior');
    DECLARE @sql1 nvarchar(max) = CAST(N'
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
CROSS APPLY (VALUES (CAST(NULLIF(LTRIM(RTRIM(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE((COALESCE(r.Nombre_Resolutor, N'''') COLLATE Latin1_General_100_BIN2), NCHAR(8203), N''''), NCHAR(8204), N''''), NCHAR(8205), N''''), NCHAR(65279), N''''), NCHAR(160), N'' ''), NCHAR(9), N'' ''), NCHAR(10), N'' ''), NCHAR(13), N'' ''), N''  '', N'' ''), N''  '', N'' ''))), N'''') AS nvarchar(301)) COLLATE Latin1_General_100_CI_AI)) n(Resolutor)
WHERE r.Grupo_Resolutor = @grupo AND n.Resolutor IS NOT NULL
GROUP BY n.Resolutor;
CREATE UNIQUE CLUSTERED INDEX ix_cv_bd ON #cv_oc_bd(Resolutor);

-- Semillas por fecha; recuperar historia completa de esos tickets.
SELECT s.Ticket_ID INTO #cv_oc_tickets FROM (
    SELECT r.Ticket_ID COLLATE DATABASE_DEFAULT AS Ticket_ID
    FROM dbo.tickets_report_times r
    WHERE r.Grupo_Resolutor IN (@grupo, @grupo_n1)
      AND r.Action_Start_Date >= @desde AND r.Action_Start_Date < @hasta_exclusiva
      AND (r.Ticket_ID LIKE ''100-%'' OR r.Ticket_ID LIKE ''300-%'' OR r.Ticket_ID LIKE ''500-%'')
    UNION
    SELECT m.Ticket_ID COLLATE DATABASE_DEFAULT
    FROM dbo.tickets_manual_updates m
    WHERE m.Grupo_Resolutor IN (@grupo, @grupo_n1)
      AND m.Date_Work_Created >= @desde AND m.Date_Work_Created < @hasta_exclusiva
      AND (m.Ticket_ID LIKE ''100-%'' OR m.Ticket_ID LIKE ''300-%'' OR m.Ticket_ID LIKE ''500-%'')
) s;
CREATE UNI' AS nvarchar(max))
 + N'QUE CLUSTERED INDEX ix_cv_tickets ON #cv_oc_tickets(Ticket_ID);

-- Materializar identidad solo una vez por fila de las fuentes.
SELECT r.Report_Time_ID, r.Ticket_ID COLLATE DATABASE_DEFAULT AS Ticket_ID,
       n.Resolutor, NULLIF(LTRIM(RTRIM(r.Proyecto)), N'''') COLLATE DATABASE_DEFAULT AS Proyecto,
       r.Action_Start_Date AS Inicio, r.Action_End_Date AS Fin,
       CAST(COALESCE(r.Segundos, r.Horas * 3600) AS decimal(28,8)) AS Segundos
INTO #cv_oc_auto
FROM dbo.tickets_report_times r
JOIN #cv_oc_tickets t ON t.Ticket_ID = r.Ticket_ID COLLATE DATABASE_DEFAULT
CROSS APPLY (VALUES (CAST(NULLIF(LTRIM(RTRIM(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE((COALESCE(r.Nombre_Resolutor, N'''') COLLATE Latin1_General_100_BIN2), NCHAR(8203), N''''), NCHAR(8204), N''''), NCHAR(8205), N''''), NCHAR(65279), N''''), NCHAR(160), N'' ''), NCHAR(9), N'' ''), NCHAR(10), N'' ''), NCHAR(13), N'' ''), N''  '', N'' ''), N''  '', N'' ''))), N'''') AS nvarchar(301)) COLLATE Latin1_General_100_CI_AI)) n(Resolutor)
LEFT JOIN #cv_oc_bd b ON b.Resolutor = n.Resolutor
WHERE r.Grupo_Resolutor = @grupo OR
      (r.Grupo_Resolutor = @grupo_n1 AND b.PrimeraBD < r.Action_Start_Date);
CREATE UNIQUE CLUSTERED INDEX ix_cv_auto_id ON #cv_oc_auto(Report_Time_ID);
CREATE INDEX ix_cv_auto_par ON #cv_oc_auto(Ticket_ID, Resolutor, Inicio);

SELECT m.Actualizacion_ID, m.Ticket_ID COLLATE DATABASE_DEFAULT AS Ticket_ID,
       n.Resolutor, NULLIF(LTRIM(RTRIM(m.Proyecto)), N'''') COLLATE DATABASE_DEFAULT AS Proyecto,
       m.Date_Work_Created AS FechaManual,
       CAST(m.work_time_spent_mins * 60 AS decimal(28,8)) AS Segundos
INTO #cv_oc_manual
FROM dbo.tickets_manual_updates m
JOIN #cv_oc_tickets t ON t.Ticket_ID = m.Ticket_ID COLLATE DATABASE_DEFAULT
CROSS APPLY (VALUES (CAST(NULLIF(LTRIM(RTRIM(REPLACE(REP'
 + N'LACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE((COALESCE(CASE WHEN NULLIF(LTRIM(RTRIM(m.work_by_first_name)), N'''') IS NOT NULL AND NULLIF(LTRIM(RTRIM(m.work_by_last_name)), N'''') IS NOT NULL THEN CONCAT(LTRIM(RTRIM(m.work_by_first_name)), N'' '', LTRIM(RTRIM(m.work_by_last_name))) END, N'''') COLLATE Latin1_General_100_BIN2), NCHAR(8203), N''''), NCHAR(8204), N''''), NCHAR(8205), N''''), NCHAR(65279), N''''), NCHAR(160), N'' ''), NCHAR(9), N'' ''), NCHAR(10), N'' ''), NCHAR(13), N'' ''), N''  '', N'' ''), N''  '', N'' ''))), N'''') AS nvarchar(301)) COLLATE Latin1_General_100_CI_AI)) n(Resolutor)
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
FROM #cv_'
 + N'oc_manual m JOIN #cv_oc_auto a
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
              THEN CAST(p.Inicio AS date) ELSE CAST(m.Fec'
 + N'haManual AS date) END AS Dia,
       COALESCE(p.Proyecto,m.Proyecto,N''Sin especificar'') AS ProyectoEfectivo
INTO #cv_oc_decision
FROM #cv_oc_manual m LEFT JOIN #cv_oc_pairs p
  ON p.Actualizacion_ID=m.Actualizacion_ID AND p.Orden=1;
CREATE INDEX ix_cv_decision_candidato ON #cv_oc_decision(IdCandidato);

-- Cada automático se conserva o se sustituye una sola vez. Los manuales
-- positivos se suman por separado (incluidos los que comparten un candidato).
SELECT e.* INTO #cv_oc_base FROM (
    SELECT CAST(''REPORT_TIMES'' AS varchar(20)) AS Fuente, a.Report_Time_ID AS Evento_ID,
           a.Ticket_ID, COALESCE(a.Resolutor,N''Sin especificar'') AS Resolutor,
           COALESCE(a.Proyecto,N''Sin especificar'') AS Proyecto,
           CAST(a.Inicio AS date) AS Dia, a.Segundos
    FROM #cv_oc_auto a
    WHERE a.Segundos >= 0 AND a.Inicio >= @desde AND a.Inicio < @hasta_exclusiva
      AND NOT EXISTS (SELECT 1 FROM #cv_oc_decision m WHERE m.IdCandidato=a.Report_Time_ID)
    UNION ALL
    SELECT ''MANUAL_UPDATES'', m.Actualizacion_ID,m.Ticket_ID,COALESCE(m.Resolutor,N''Sin especificar''),
           m.ProyectoEfectivo, m.Dia,m.Segundos
    FROM #cv_oc_decision m WHERE m.Dia >= @desde AND m.Dia < @hasta_exclusiva
) e;


;WITH Personal(Alias, Resolutor) AS (
    SELECT N''Walter Requejo Chaname'', N''Walter Requejo Chaname''
    UNION ALL SELECT N''Gerardo Cesar Cueva Andagua'', N''Gerardo Cesar Cueva Andagua''
    UNION ALL SELECT N''Gerardo Cueva Andagua'', N''Gerardo Cesar Cueva Andagua''
    UNION ALL SELECT N''Joselito Vasquez Huamani'', N''Joselito Vasquez Huamani''
    UNION ALL SELECT N''Henry Mendoza Requejo'', N''Henry Mendoza Requejo''
    UNION ALL SELECT N''Luis Valderrama Santos'', N''Luis Valderrama Santos''
    UNION ALL SELECT N''Luis Benito Valderrama Santos'', N''Luis Valderrama Santos''
    UNION'
 + N' ALL SELECT N''Nicky Samuel Salvador Caceres'', N''Nicky Samuel Salvador Caceres''
    UNION ALL SELECT N''Nicky Salvador Caceres'', N''Nicky Samuel Salvador Caceres''
    UNION ALL SELECT N''Hitalo Castillo Berru'', N''Hitalo Castillo Berru''
    UNION ALL SELECT N''Julio Baltazar Davila'', N''Julio Baltazar Davila''
    UNION ALL SELECT N''Julio Cesar Baltazar Davila'', N''Julio Baltazar Davila''
    UNION ALL SELECT N''Juan Alberto Moreno Albinagorta'', N''Juan Alberto Moreno Albinagorta''
    UNION ALL SELECT N''Juan Moreno Albinagorta'', N''Juan Alberto Moreno Albinagorta''
    UNION ALL SELECT N''Moises Delgado Valenzuela'', N''Moises Delgado Valenzuela''
    UNION ALL SELECT N''Renzo Mendez Moreno'', N''Renzo Mendez Moreno''
    UNION ALL SELECT N''Ursula Jimenez Zegarra'', N''Ursula Jimenez Zegarra''
    UNION ALL SELECT N''Roller Meza Geri'', N''Roller Meza Geri''
    UNION ALL SELECT N''Roller Elias Meza Geri'', N''Roller Meza Geri''
    UNION ALL SELECT N''Royer De La Cruz Quispe'', N''Royer De La Cruz Quispe''
    UNION ALL SELECT N''Josue Arrunategui Aguilar'', N''Josue Arrunategui Aguilar''
    UNION ALL SELECT N''Renzo Omar Perez Huilca'', N''Renzo Omar Perez Huilca''
    UNION ALL SELECT N''Renzo Perez Huilca'', N''Renzo Omar Perez Huilca''
    UNION ALL SELECT N''Elvis Lopez Marcatinco'', N''Elvis Lopez Marcatinco''
    UNION ALL SELECT N''Gladys Cabello Pasco'', N''Gladys Cabello Pasco''
    UNION ALL SELECT N''Gladys Roxana Cabello Pasco'', N''Gladys Cabello Pasco''
    UNION ALL SELECT N''Christian Casas Tasayco'', N''Christian Casas Tasayco''
    UNION ALL SELECT N''Lisandro Reyes Cruz'', N''Lisandro Reyes Cruz''
    UNION ALL SELECT N''Juan Diego Carrion Garcia'', N''Juan Diego Carrion Garcia''
    UNION ALL SELECT N''Juan Carrion Garcia'', N''Juan Diego Carrion Garcia''
    UNION ALL SELECT N''Neil Angelo Osorio Alvarez'', N''Neil Angelo Os'
 + N'orio Alvarez''
    UNION ALL SELECT N''Neil Osorio Alvarez'', N''Neil Angelo Osorio Alvarez''
    UNION ALL SELECT N''Ledy Fonseca Bustamante'', N''Ledy Fonseca Bustamante''
    UNION ALL SELECT N''Estefany Santiago Rabines'', N''Estefany Santiago Rabines''
    UNION ALL SELECT N''Pedro David Rey Valdiviezo'', N''Pedro David Rey Valdiviezo''
    UNION ALL SELECT N''Pedro Rey Valdiviezo'', N''Pedro David Rey Valdiviezo''
    UNION ALL SELECT N''Nemberk Jesús Jara Figueroa'', N''Nemberk Jesús Jara Figueroa''
    UNION ALL SELECT N''Nemberk Jara Figueroa'', N''Nemberk Jesús Jara Figueroa''
    UNION ALL SELECT N''Bruno Nuñez Rupay'', N''Bruno Nuñez Rupay''
    UNION ALL SELECT N''Pedro Tello Rosales'', N''Pedro Tello Rosales''
), Base AS (
    SELECT e.Fuente, e.Evento_ID, e.Ticket_ID,
           CAST(p.Resolutor AS nvarchar(301)) COLLATE Latin1_General_100_CI_AI AS Resolutor,
           e.Proyecto, e.Dia, e.Segundos
    FROM #cv_oc_base e
    INNER JOIN Personal p
      ON e.Resolutor COLLATE Latin1_General_100_CI_AI = p.Alias COLLATE Latin1_General_100_CI_AI


)
SELECT GROUPING(YEAR(Dia)) AS es_total,YEAR(Dia) AS anio,MONTH(Dia) AS mes,
          COUNT(DISTINCT Ticket_ID) AS tickets,COUNT_BIG(*) AS acciones,
          COUNT(DISTINCT NULLIF(Resolutor,N''Sin especificar'')) AS resolutores,
          COALESCE(SUM(Segundos),0) AS segundos
          FROM Base GROUP BY GROUPING SETS ((),(YEAR(Dia),MONTH(Dia)))
          ORDER BY es_total DESC,anio,mes;
DROP TABLE IF EXISTS #cv_oc_base;
DROP TABLE IF EXISTS #cv_oc_decision;
DROP TABLE IF EXISTS #cv_oc_pairs;
DROP TABLE IF EXISTS #cv_oc_manual;
DROP TABLE IF EXISTS #cv_oc_auto;
DROP TABLE IF EXISTS #cv_oc_tickets;
DROP TABLE IF EXISTS #cv_oc_bd;';
    SET @t=SYSDATETIME();
    EXEC sys.sp_executesql @sql1, N'@desde date,@hasta_exclusiva date,@grupo nvarchar(200),@grupo_n1 nvarchar(200),@ventana int,@offset int,@tamano int,@estado1 nvarchar(50),@estado2 nvarchar(50),@buscar_resolutor nvarchar(301),@tipo_ticket nvarchar(50)', @desde=@desde,@hasta_exclusiva=@hasta_exclusiva,@grupo=@grupo,@grupo_n1=@grupo_n1,@ventana=@ventana,@offset=@offset,@tamano=@tamano,@estado1=@estado1,@estado2=@estado2,@buscar_resolutor=@buscar_resolutor,@tipo_ticket=@tipo_ticket;
    INSERT INTO #p16_s14_medicion VALUES(@rango,@i,N'Efectivo baseline anterior',DATEDIFF_BIG(microsecond,@t,SYSDATETIME()));
    PRINT CONCAT(@rango,N' / ',@i,N' / Efectivo actual sin Estado');
    DECLARE @sql2 nvarchar(max) = CAST(N'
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
CROSS APPLY (VALUES (CAST(NULLIF(LTRIM(RTRIM(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE((COALESCE(r.Nombre_Resolutor, N'''') COLLATE Latin1_General_100_BIN2), NCHAR(8203), N''''), NCHAR(8204), N''''), NCHAR(8205), N''''), NCHAR(65279), N''''), NCHAR(160), N'' ''), NCHAR(9), N'' ''), NCHAR(10), N'' ''), NCHAR(13), N'' ''), N''  '', N'' ''), N''  '', N'' ''))), N'''') AS nvarchar(301)) COLLATE Latin1_General_100_CI_AI)) n(Resolutor)
WHERE r.Grupo_Resolutor = @grupo AND n.Resolutor IS NOT NULL
GROUP BY n.Resolutor;
CREATE UNIQUE CLUSTERED INDEX ix_cv_bd ON #cv_oc_bd(Resolutor);

-- Semillas por fecha; recuperar historia completa de esos tickets.
SELECT s.Ticket_ID INTO #cv_oc_tickets FROM (
    SELECT r.Ticket_ID COLLATE DATABASE_DEFAULT AS Ticket_ID
    FROM dbo.tickets_report_times r
    WHERE r.Grupo_Resolutor IN (@grupo, @grupo_n1)
      AND r.Action_Start_Date >= @desde AND r.Action_Start_Date < @hasta_exclusiva
      AND (r.Ticket_ID LIKE ''100-%'' OR r.Ticket_ID LIKE ''300-%'' OR r.Ticket_ID LIKE ''500-%'')
    UNION
    SELECT m.Ticket_ID COLLATE DATABASE_DEFAULT
    FROM dbo.tickets_manual_updates m
    WHERE m.Grupo_Resolutor IN (@grupo, @grupo_n1)
      AND m.Date_Work_Created >= @desde AND m.Date_Work_Created < @hasta_exclusiva
      AND (m.Ticket_ID LIKE ''100-%'' OR m.Ticket_ID LIKE ''300-%'' OR m.Ticket_ID LIKE ''500-%'')
) s;
CREATE UNI' AS nvarchar(max))
 + N'QUE CLUSTERED INDEX ix_cv_tickets ON #cv_oc_tickets(Ticket_ID);

-- Materializar identidad solo una vez por fila de las fuentes.
SELECT r.Report_Time_ID, r.Ticket_ID COLLATE DATABASE_DEFAULT AS Ticket_ID,
       n.Resolutor, NULLIF(LTRIM(RTRIM(r.Proyecto)), N'''') COLLATE DATABASE_DEFAULT AS Proyecto,
       r.Action_Start_Date AS Inicio, r.Action_End_Date AS Fin,
       CAST(COALESCE(r.Segundos, r.Horas * 3600) AS decimal(28,8)) AS Segundos
INTO #cv_oc_auto
FROM dbo.tickets_report_times r
JOIN #cv_oc_tickets t ON t.Ticket_ID = r.Ticket_ID COLLATE DATABASE_DEFAULT
CROSS APPLY (VALUES (CAST(NULLIF(LTRIM(RTRIM(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE((COALESCE(r.Nombre_Resolutor, N'''') COLLATE Latin1_General_100_BIN2), NCHAR(8203), N''''), NCHAR(8204), N''''), NCHAR(8205), N''''), NCHAR(65279), N''''), NCHAR(160), N'' ''), NCHAR(9), N'' ''), NCHAR(10), N'' ''), NCHAR(13), N'' ''), N''  '', N'' ''), N''  '', N'' ''))), N'''') AS nvarchar(301)) COLLATE Latin1_General_100_CI_AI)) n(Resolutor)
LEFT JOIN #cv_oc_bd b ON b.Resolutor = n.Resolutor
WHERE r.Grupo_Resolutor = @grupo OR
      (r.Grupo_Resolutor = @grupo_n1 AND b.PrimeraBD < r.Action_Start_Date);
CREATE UNIQUE CLUSTERED INDEX ix_cv_auto_id ON #cv_oc_auto(Report_Time_ID);
CREATE INDEX ix_cv_auto_par ON #cv_oc_auto(Ticket_ID, Resolutor, Inicio);

SELECT m.Actualizacion_ID, m.Ticket_ID COLLATE DATABASE_DEFAULT AS Ticket_ID,
       n.Resolutor, NULLIF(LTRIM(RTRIM(m.Proyecto)), N'''') COLLATE DATABASE_DEFAULT AS Proyecto,
       m.Date_Work_Created AS FechaManual,
       CAST(m.work_time_spent_mins * 60 AS decimal(28,8)) AS Segundos
INTO #cv_oc_manual
FROM dbo.tickets_manual_updates m
JOIN #cv_oc_tickets t ON t.Ticket_ID = m.Ticket_ID COLLATE DATABASE_DEFAULT
CROSS APPLY (VALUES (CAST(NULLIF(LTRIM(RTRIM(REPLACE(REP'
 + N'LACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE((COALESCE(CASE WHEN NULLIF(LTRIM(RTRIM(m.work_by_first_name)), N'''') IS NOT NULL AND NULLIF(LTRIM(RTRIM(m.work_by_last_name)), N'''') IS NOT NULL THEN CONCAT(LTRIM(RTRIM(m.work_by_first_name)), N'' '', LTRIM(RTRIM(m.work_by_last_name))) END, N'''') COLLATE Latin1_General_100_BIN2), NCHAR(8203), N''''), NCHAR(8204), N''''), NCHAR(8205), N''''), NCHAR(65279), N''''), NCHAR(160), N'' ''), NCHAR(9), N'' ''), NCHAR(10), N'' ''), NCHAR(13), N'' ''), N''  '', N'' ''), N''  '', N'' ''))), N'''') AS nvarchar(301)) COLLATE Latin1_General_100_CI_AI)) n(Resolutor)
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
FROM #cv_'
 + N'oc_manual m JOIN #cv_oc_auto a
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
              THEN CAST(p.Inicio AS date) ELSE CAST(m.Fec'
 + N'haManual AS date) END AS Dia,
       COALESCE(p.Proyecto,m.Proyecto,N''Sin especificar'') AS ProyectoEfectivo
INTO #cv_oc_decision
FROM #cv_oc_manual m LEFT JOIN #cv_oc_pairs p
  ON p.Actualizacion_ID=m.Actualizacion_ID AND p.Orden=1;
CREATE INDEX ix_cv_decision_candidato ON #cv_oc_decision(IdCandidato);

-- Cada automático se conserva o se sustituye una sola vez. Los manuales
-- positivos se suman por separado (incluidos los que comparten un candidato).
SELECT e.* INTO #cv_oc_base FROM (
    SELECT CAST(''REPORT_TIMES'' AS varchar(20)) AS Fuente, a.Report_Time_ID AS Evento_ID,
           a.Ticket_ID, COALESCE(a.Resolutor,N''Sin especificar'') AS Resolutor,
           COALESCE(a.Proyecto,N''Sin especificar'') AS Proyecto,
           CAST(a.Inicio AS date) AS Dia, a.Segundos
    FROM #cv_oc_auto a
    WHERE a.Segundos >= 0 AND a.Inicio >= @desde AND a.Inicio < @hasta_exclusiva
      AND NOT EXISTS (SELECT 1 FROM #cv_oc_decision m WHERE m.IdCandidato=a.Report_Time_ID)
    UNION ALL
    SELECT ''MANUAL_UPDATES'', m.Actualizacion_ID,m.Ticket_ID,COALESCE(m.Resolutor,N''Sin especificar''),
           m.ProyectoEfectivo, m.Dia,m.Segundos
    FROM #cv_oc_decision m WHERE m.Dia >= @desde AND m.Dia < @hasta_exclusiva
) e;


;WITH Personal(Alias, Resolutor) AS (
    SELECT N''Walter Requejo Chaname'', N''Walter Requejo Chaname''
    UNION ALL SELECT N''Gerardo Cesar Cueva Andagua'', N''Gerardo Cesar Cueva Andagua''
    UNION ALL SELECT N''Gerardo Cueva Andagua'', N''Gerardo Cesar Cueva Andagua''
    UNION ALL SELECT N''Joselito Vasquez Huamani'', N''Joselito Vasquez Huamani''
    UNION ALL SELECT N''Henry Mendoza Requejo'', N''Henry Mendoza Requejo''
    UNION ALL SELECT N''Luis Valderrama Santos'', N''Luis Valderrama Santos''
    UNION ALL SELECT N''Luis Benito Valderrama Santos'', N''Luis Valderrama Santos''
    UNION'
 + N' ALL SELECT N''Nicky Samuel Salvador Caceres'', N''Nicky Samuel Salvador Caceres''
    UNION ALL SELECT N''Nicky Salvador Caceres'', N''Nicky Samuel Salvador Caceres''
    UNION ALL SELECT N''Hitalo Castillo Berru'', N''Hitalo Castillo Berru''
    UNION ALL SELECT N''Julio Baltazar Davila'', N''Julio Baltazar Davila''
    UNION ALL SELECT N''Julio Cesar Baltazar Davila'', N''Julio Baltazar Davila''
    UNION ALL SELECT N''Juan Alberto Moreno Albinagorta'', N''Juan Alberto Moreno Albinagorta''
    UNION ALL SELECT N''Juan Moreno Albinagorta'', N''Juan Alberto Moreno Albinagorta''
    UNION ALL SELECT N''Moises Delgado Valenzuela'', N''Moises Delgado Valenzuela''
    UNION ALL SELECT N''Renzo Mendez Moreno'', N''Renzo Mendez Moreno''
    UNION ALL SELECT N''Ursula Jimenez Zegarra'', N''Ursula Jimenez Zegarra''
    UNION ALL SELECT N''Roller Meza Geri'', N''Roller Meza Geri''
    UNION ALL SELECT N''Roller Elias Meza Geri'', N''Roller Meza Geri''
    UNION ALL SELECT N''Royer De La Cruz Quispe'', N''Royer De La Cruz Quispe''
    UNION ALL SELECT N''Josue Arrunategui Aguilar'', N''Josue Arrunategui Aguilar''
    UNION ALL SELECT N''Renzo Omar Perez Huilca'', N''Renzo Omar Perez Huilca''
    UNION ALL SELECT N''Renzo Perez Huilca'', N''Renzo Omar Perez Huilca''
    UNION ALL SELECT N''Elvis Lopez Marcatinco'', N''Elvis Lopez Marcatinco''
    UNION ALL SELECT N''Gladys Cabello Pasco'', N''Gladys Cabello Pasco''
    UNION ALL SELECT N''Gladys Roxana Cabello Pasco'', N''Gladys Cabello Pasco''
    UNION ALL SELECT N''Christian Casas Tasayco'', N''Christian Casas Tasayco''
    UNION ALL SELECT N''Lisandro Reyes Cruz'', N''Lisandro Reyes Cruz''
    UNION ALL SELECT N''Juan Diego Carrion Garcia'', N''Juan Diego Carrion Garcia''
    UNION ALL SELECT N''Juan Carrion Garcia'', N''Juan Diego Carrion Garcia''
    UNION ALL SELECT N''Neil Angelo Osorio Alvarez'', N''Neil Angelo Os'
 + N'orio Alvarez''
    UNION ALL SELECT N''Neil Osorio Alvarez'', N''Neil Angelo Osorio Alvarez''
    UNION ALL SELECT N''Ledy Fonseca Bustamante'', N''Ledy Fonseca Bustamante''
    UNION ALL SELECT N''Estefany Santiago Rabines'', N''Estefany Santiago Rabines''
    UNION ALL SELECT N''Pedro David Rey Valdiviezo'', N''Pedro David Rey Valdiviezo''
    UNION ALL SELECT N''Pedro Rey Valdiviezo'', N''Pedro David Rey Valdiviezo''
    UNION ALL SELECT N''Nemberk Jesús Jara Figueroa'', N''Nemberk Jesús Jara Figueroa''
    UNION ALL SELECT N''Nemberk Jara Figueroa'', N''Nemberk Jesús Jara Figueroa''
    UNION ALL SELECT N''Bruno Nuñez Rupay'', N''Bruno Nuñez Rupay''
    UNION ALL SELECT N''Pedro Tello Rosales'', N''Pedro Tello Rosales''
), Base AS (
    SELECT e.Fuente, e.Evento_ID, e.Ticket_ID,
           CAST(p.Resolutor AS nvarchar(301)) COLLATE Latin1_General_100_CI_AI AS Resolutor,
           e.Proyecto, e.Dia, e.Segundos
    FROM #cv_oc_base e
    INNER JOIN Personal p
      ON e.Resolutor COLLATE Latin1_General_100_CI_AI = p.Alias COLLATE Latin1_General_100_CI_AI


)
SELECT GROUPING(YEAR(Dia)) AS es_total,YEAR(Dia) AS anio,MONTH(Dia) AS mes,
          COUNT(DISTINCT Ticket_ID) AS tickets,COUNT_BIG(*) AS acciones,
          COUNT(DISTINCT NULLIF(Resolutor,N''Sin especificar'')) AS resolutores,
          COALESCE(SUM(Segundos),0) AS segundos
          FROM Base GROUP BY GROUPING SETS ((),(YEAR(Dia),MONTH(Dia)))
          ORDER BY es_total DESC,anio,mes;
DROP TABLE IF EXISTS #cv_oc_base;
DROP TABLE IF EXISTS #cv_oc_decision;
DROP TABLE IF EXISTS #cv_oc_pairs;
DROP TABLE IF EXISTS #cv_oc_manual;
DROP TABLE IF EXISTS #cv_oc_auto;
DROP TABLE IF EXISTS #cv_oc_tickets;
DROP TABLE IF EXISTS #cv_oc_bd;';
    SET @t=SYSDATETIME();
    EXEC sys.sp_executesql @sql2, N'@desde date,@hasta_exclusiva date,@grupo nvarchar(200),@grupo_n1 nvarchar(200),@ventana int,@offset int,@tamano int,@estado1 nvarchar(50),@estado2 nvarchar(50),@buscar_resolutor nvarchar(301),@tipo_ticket nvarchar(50)', @desde=@desde,@hasta_exclusiva=@hasta_exclusiva,@grupo=@grupo,@grupo_n1=@grupo_n1,@ventana=@ventana,@offset=@offset,@tamano=@tamano,@estado1=@estado1,@estado2=@estado2,@buscar_resolutor=@buscar_resolutor,@tipo_ticket=@tipo_ticket;
    INSERT INTO #p16_s14_medicion VALUES(@rango,@i,N'Efectivo actual sin Estado',DATEDIFF_BIG(microsecond,@t,SYSDATETIME()));
    PRINT CONCAT(@rango,N' / ',@i,N' / Efectivo actual con Estado');
    DECLARE @sql3 nvarchar(max) = CAST(N'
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
CROSS APPLY (VALUES (CAST(NULLIF(LTRIM(RTRIM(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE((COALESCE(r.Nombre_Resolutor, N'''') COLLATE Latin1_General_100_BIN2), NCHAR(8203), N''''), NCHAR(8204), N''''), NCHAR(8205), N''''), NCHAR(65279), N''''), NCHAR(160), N'' ''), NCHAR(9), N'' ''), NCHAR(10), N'' ''), NCHAR(13), N'' ''), N''  '', N'' ''), N''  '', N'' ''))), N'''') AS nvarchar(301)) COLLATE Latin1_General_100_CI_AI)) n(Resolutor)
WHERE r.Grupo_Resolutor = @grupo AND n.Resolutor IS NOT NULL
GROUP BY n.Resolutor;
CREATE UNIQUE CLUSTERED INDEX ix_cv_bd ON #cv_oc_bd(Resolutor);

-- Semillas por fecha; recuperar historia completa de esos tickets.
SELECT s.Ticket_ID INTO #cv_oc_tickets FROM (
    SELECT r.Ticket_ID COLLATE DATABASE_DEFAULT AS Ticket_ID
    FROM dbo.tickets_report_times r
    WHERE r.Grupo_Resolutor IN (@grupo, @grupo_n1)
      AND r.Action_Start_Date >= @desde AND r.Action_Start_Date < @hasta_exclusiva
      AND (r.Ticket_ID LIKE ''100-%'' OR r.Ticket_ID LIKE ''300-%'' OR r.Ticket_ID LIKE ''500-%'')
    UNION
    SELECT m.Ticket_ID COLLATE DATABASE_DEFAULT
    FROM dbo.tickets_manual_updates m
    WHERE m.Grupo_Resolutor IN (@grupo, @grupo_n1)
      AND m.Date_Work_Created >= @desde AND m.Date_Work_Created < @hasta_exclusiva
      AND (m.Ticket_ID LIKE ''100-%'' OR m.Ticket_ID LIKE ''300-%'' OR m.Ticket_ID LIKE ''500-%'')
) s;
CREATE UNI' AS nvarchar(max))
 + N'QUE CLUSTERED INDEX ix_cv_tickets ON #cv_oc_tickets(Ticket_ID);

-- Materializar identidad solo una vez por fila de las fuentes.
SELECT r.Report_Time_ID, r.Ticket_ID COLLATE DATABASE_DEFAULT AS Ticket_ID,
       n.Resolutor, NULLIF(LTRIM(RTRIM(r.Proyecto)), N'''') COLLATE DATABASE_DEFAULT AS Proyecto,
       r.Action_Start_Date AS Inicio, r.Action_End_Date AS Fin,
       CAST(COALESCE(r.Segundos, r.Horas * 3600) AS decimal(28,8)) AS Segundos
INTO #cv_oc_auto
FROM dbo.tickets_report_times r
JOIN #cv_oc_tickets t ON t.Ticket_ID = r.Ticket_ID COLLATE DATABASE_DEFAULT
CROSS APPLY (VALUES (CAST(NULLIF(LTRIM(RTRIM(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE((COALESCE(r.Nombre_Resolutor, N'''') COLLATE Latin1_General_100_BIN2), NCHAR(8203), N''''), NCHAR(8204), N''''), NCHAR(8205), N''''), NCHAR(65279), N''''), NCHAR(160), N'' ''), NCHAR(9), N'' ''), NCHAR(10), N'' ''), NCHAR(13), N'' ''), N''  '', N'' ''), N''  '', N'' ''))), N'''') AS nvarchar(301)) COLLATE Latin1_General_100_CI_AI)) n(Resolutor)
LEFT JOIN #cv_oc_bd b ON b.Resolutor = n.Resolutor
WHERE r.Grupo_Resolutor = @grupo OR
      (r.Grupo_Resolutor = @grupo_n1 AND b.PrimeraBD < r.Action_Start_Date);
CREATE UNIQUE CLUSTERED INDEX ix_cv_auto_id ON #cv_oc_auto(Report_Time_ID);
CREATE INDEX ix_cv_auto_par ON #cv_oc_auto(Ticket_ID, Resolutor, Inicio);

SELECT m.Actualizacion_ID, m.Ticket_ID COLLATE DATABASE_DEFAULT AS Ticket_ID,
       n.Resolutor, NULLIF(LTRIM(RTRIM(m.Proyecto)), N'''') COLLATE DATABASE_DEFAULT AS Proyecto,
       m.Date_Work_Created AS FechaManual,
       CAST(m.work_time_spent_mins * 60 AS decimal(28,8)) AS Segundos
INTO #cv_oc_manual
FROM dbo.tickets_manual_updates m
JOIN #cv_oc_tickets t ON t.Ticket_ID = m.Ticket_ID COLLATE DATABASE_DEFAULT
CROSS APPLY (VALUES (CAST(NULLIF(LTRIM(RTRIM(REPLACE(REP'
 + N'LACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE((COALESCE(CASE WHEN NULLIF(LTRIM(RTRIM(m.work_by_first_name)), N'''') IS NOT NULL AND NULLIF(LTRIM(RTRIM(m.work_by_last_name)), N'''') IS NOT NULL THEN CONCAT(LTRIM(RTRIM(m.work_by_first_name)), N'' '', LTRIM(RTRIM(m.work_by_last_name))) END, N'''') COLLATE Latin1_General_100_BIN2), NCHAR(8203), N''''), NCHAR(8204), N''''), NCHAR(8205), N''''), NCHAR(65279), N''''), NCHAR(160), N'' ''), NCHAR(9), N'' ''), NCHAR(10), N'' ''), NCHAR(13), N'' ''), N''  '', N'' ''), N''  '', N'' ''))), N'''') AS nvarchar(301)) COLLATE Latin1_General_100_CI_AI)) n(Resolutor)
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
FROM #cv_'
 + N'oc_manual m JOIN #cv_oc_auto a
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
              THEN CAST(p.Inicio AS date) ELSE CAST(m.Fec'
 + N'haManual AS date) END AS Dia,
       COALESCE(p.Proyecto,m.Proyecto,N''Sin especificar'') AS ProyectoEfectivo
INTO #cv_oc_decision
FROM #cv_oc_manual m LEFT JOIN #cv_oc_pairs p
  ON p.Actualizacion_ID=m.Actualizacion_ID AND p.Orden=1;
CREATE INDEX ix_cv_decision_candidato ON #cv_oc_decision(IdCandidato);

-- Cada automático se conserva o se sustituye una sola vez. Los manuales
-- positivos se suman por separado (incluidos los que comparten un candidato).
SELECT e.* INTO #cv_oc_base FROM (
    SELECT CAST(''REPORT_TIMES'' AS varchar(20)) AS Fuente, a.Report_Time_ID AS Evento_ID,
           a.Ticket_ID, COALESCE(a.Resolutor,N''Sin especificar'') AS Resolutor,
           COALESCE(a.Proyecto,N''Sin especificar'') AS Proyecto,
           CAST(a.Inicio AS date) AS Dia, a.Segundos
    FROM #cv_oc_auto a
    WHERE a.Segundos >= 0 AND a.Inicio >= @desde AND a.Inicio < @hasta_exclusiva
      AND NOT EXISTS (SELECT 1 FROM #cv_oc_decision m WHERE m.IdCandidato=a.Report_Time_ID)
    UNION ALL
    SELECT ''MANUAL_UPDATES'', m.Actualizacion_ID,m.Ticket_ID,COALESCE(m.Resolutor,N''Sin especificar''),
           m.ProyectoEfectivo, m.Dia,m.Segundos
    FROM #cv_oc_decision m WHERE m.Dia >= @desde AND m.Dia < @hasta_exclusiva
) e;


;WITH Personal(Alias, Resolutor) AS (
    SELECT N''Walter Requejo Chaname'', N''Walter Requejo Chaname''
    UNION ALL SELECT N''Gerardo Cesar Cueva Andagua'', N''Gerardo Cesar Cueva Andagua''
    UNION ALL SELECT N''Gerardo Cueva Andagua'', N''Gerardo Cesar Cueva Andagua''
    UNION ALL SELECT N''Joselito Vasquez Huamani'', N''Joselito Vasquez Huamani''
    UNION ALL SELECT N''Henry Mendoza Requejo'', N''Henry Mendoza Requejo''
    UNION ALL SELECT N''Luis Valderrama Santos'', N''Luis Valderrama Santos''
    UNION ALL SELECT N''Luis Benito Valderrama Santos'', N''Luis Valderrama Santos''
    UNION'
 + N' ALL SELECT N''Nicky Samuel Salvador Caceres'', N''Nicky Samuel Salvador Caceres''
    UNION ALL SELECT N''Nicky Salvador Caceres'', N''Nicky Samuel Salvador Caceres''
    UNION ALL SELECT N''Hitalo Castillo Berru'', N''Hitalo Castillo Berru''
    UNION ALL SELECT N''Julio Baltazar Davila'', N''Julio Baltazar Davila''
    UNION ALL SELECT N''Julio Cesar Baltazar Davila'', N''Julio Baltazar Davila''
    UNION ALL SELECT N''Juan Alberto Moreno Albinagorta'', N''Juan Alberto Moreno Albinagorta''
    UNION ALL SELECT N''Juan Moreno Albinagorta'', N''Juan Alberto Moreno Albinagorta''
    UNION ALL SELECT N''Moises Delgado Valenzuela'', N''Moises Delgado Valenzuela''
    UNION ALL SELECT N''Renzo Mendez Moreno'', N''Renzo Mendez Moreno''
    UNION ALL SELECT N''Ursula Jimenez Zegarra'', N''Ursula Jimenez Zegarra''
    UNION ALL SELECT N''Roller Meza Geri'', N''Roller Meza Geri''
    UNION ALL SELECT N''Roller Elias Meza Geri'', N''Roller Meza Geri''
    UNION ALL SELECT N''Royer De La Cruz Quispe'', N''Royer De La Cruz Quispe''
    UNION ALL SELECT N''Josue Arrunategui Aguilar'', N''Josue Arrunategui Aguilar''
    UNION ALL SELECT N''Renzo Omar Perez Huilca'', N''Renzo Omar Perez Huilca''
    UNION ALL SELECT N''Renzo Perez Huilca'', N''Renzo Omar Perez Huilca''
    UNION ALL SELECT N''Elvis Lopez Marcatinco'', N''Elvis Lopez Marcatinco''
    UNION ALL SELECT N''Gladys Cabello Pasco'', N''Gladys Cabello Pasco''
    UNION ALL SELECT N''Gladys Roxana Cabello Pasco'', N''Gladys Cabello Pasco''
    UNION ALL SELECT N''Christian Casas Tasayco'', N''Christian Casas Tasayco''
    UNION ALL SELECT N''Lisandro Reyes Cruz'', N''Lisandro Reyes Cruz''
    UNION ALL SELECT N''Juan Diego Carrion Garcia'', N''Juan Diego Carrion Garcia''
    UNION ALL SELECT N''Juan Carrion Garcia'', N''Juan Diego Carrion Garcia''
    UNION ALL SELECT N''Neil Angelo Osorio Alvarez'', N''Neil Angelo Os'
 + N'orio Alvarez''
    UNION ALL SELECT N''Neil Osorio Alvarez'', N''Neil Angelo Osorio Alvarez''
    UNION ALL SELECT N''Ledy Fonseca Bustamante'', N''Ledy Fonseca Bustamante''
    UNION ALL SELECT N''Estefany Santiago Rabines'', N''Estefany Santiago Rabines''
    UNION ALL SELECT N''Pedro David Rey Valdiviezo'', N''Pedro David Rey Valdiviezo''
    UNION ALL SELECT N''Pedro Rey Valdiviezo'', N''Pedro David Rey Valdiviezo''
    UNION ALL SELECT N''Nemberk Jesús Jara Figueroa'', N''Nemberk Jesús Jara Figueroa''
    UNION ALL SELECT N''Nemberk Jara Figueroa'', N''Nemberk Jesús Jara Figueroa''
    UNION ALL SELECT N''Bruno Nuñez Rupay'', N''Bruno Nuñez Rupay''
    UNION ALL SELECT N''Pedro Tello Rosales'', N''Pedro Tello Rosales''
), Base AS (
    SELECT e.Fuente, e.Evento_ID, e.Ticket_ID,
           CAST(p.Resolutor AS nvarchar(301)) COLLATE Latin1_General_100_CI_AI AS Resolutor,
           e.Proyecto, e.Dia, e.Segundos, COALESCE(NULLIF(LTRIM(RTRIM(COALESCE(r.Estado, mu.Estado))),N''''),N''Sin especificar'') COLLATE SQL_Latin1_General_CP1_CI_AS AS Estado
    FROM #cv_oc_base e
    INNER JOIN Personal p
      ON e.Resolutor COLLATE Latin1_General_100_CI_AI = p.Alias COLLATE Latin1_General_100_CI_AI
    LEFT JOIN #cv_oc_decision m ON e.Fuente=''MANUAL_UPDATES'' AND e.Evento_ID=m.Actualizacion_ID
    LEFT JOIN dbo.tickets_report_times r ON r.Report_Time_ID=CASE WHEN e.Fuente=''REPORT_TIMES'' THEN e.Evento_ID ELSE m.IdCandidato END
    LEFT JOIN dbo.tickets_manual_updates mu ON e.Fuente=''MANUAL_UPDATES'' AND e.Evento_ID=mu.Actualizacion_ID
    WHERE (COALESCE(NULLIF(LTRIM(RTRIM(COALESCE(r.Estado, mu.Estado))),N''''),N''Sin especificar'') COLLATE SQL_Latin1_General_CP1_CI_AS) IN (@estado1,@estado2)
)
SELECT GROUPING(YEAR(Dia)) AS es_total,YEAR(Dia) AS anio,MONTH(Dia) AS mes,
          COUNT(DISTINCT Ticket_ID) AS tickets,COUNT_BI'
 + N'G(*) AS acciones,
          COUNT(DISTINCT NULLIF(Resolutor,N''Sin especificar'')) AS resolutores,
          COALESCE(SUM(Segundos),0) AS segundos
          FROM Base GROUP BY GROUPING SETS ((),(YEAR(Dia),MONTH(Dia)))
          ORDER BY es_total DESC,anio,mes;
DROP TABLE IF EXISTS #cv_oc_base;
DROP TABLE IF EXISTS #cv_oc_decision;
DROP TABLE IF EXISTS #cv_oc_pairs;
DROP TABLE IF EXISTS #cv_oc_manual;
DROP TABLE IF EXISTS #cv_oc_auto;
DROP TABLE IF EXISTS #cv_oc_tickets;
DROP TABLE IF EXISTS #cv_oc_bd;';
    SET @t=SYSDATETIME();
    EXEC sys.sp_executesql @sql3, N'@desde date,@hasta_exclusiva date,@grupo nvarchar(200),@grupo_n1 nvarchar(200),@ventana int,@offset int,@tamano int,@estado1 nvarchar(50),@estado2 nvarchar(50),@buscar_resolutor nvarchar(301),@tipo_ticket nvarchar(50)', @desde=@desde,@hasta_exclusiva=@hasta_exclusiva,@grupo=@grupo,@grupo_n1=@grupo_n1,@ventana=@ventana,@offset=@offset,@tamano=@tamano,@estado1=@estado1,@estado2=@estado2,@buscar_resolutor=@buscar_resolutor,@tipo_ticket=@tipo_ticket;
    INSERT INTO #p16_s14_medicion VALUES(@rango,@i,N'Efectivo actual con Estado',DATEDIFF_BIG(microsecond,@t,SYSDATETIME()));
    PRINT CONCAT(@rango,N' / ',@i,N' / Explorador baseline anterior');
    DECLARE @sql4 nvarchar(max) = CAST(N'WITH Personal(Alias, Resolutor) AS (
    SELECT N''Walter Requejo Chaname'', N''Walter Requejo Chaname''
    UNION ALL SELECT N''Gerardo Cesar Cueva Andagua'', N''Gerardo Cesar Cueva Andagua''
    UNION ALL SELECT N''Gerardo Cueva Andagua'', N''Gerardo Cesar Cueva Andagua''
    UNION ALL SELECT N''Joselito Vasquez Huamani'', N''Joselito Vasquez Huamani''
    UNION ALL SELECT N''Henry Mendoza Requejo'', N''Henry Mendoza Requejo''
    UNION ALL SELECT N''Luis Valderrama Santos'', N''Luis Valderrama Santos''
    UNION ALL SELECT N''Luis Benito Valderrama Santos'', N''Luis Valderrama Santos''
    UNION ALL SELECT N''Nicky Samuel Salvador Caceres'', N''Nicky Samuel Salvador Caceres''
    UNION ALL SELECT N''Nicky Salvador Caceres'', N''Nicky Samuel Salvador Caceres''
    UNION ALL SELECT N''Hitalo Castillo Berru'', N''Hitalo Castillo Berru''
    UNION ALL SELECT N''Julio Baltazar Davila'', N''Julio Baltazar Davila''
    UNION ALL SELECT N''Julio Cesar Baltazar Davila'', N''Julio Baltazar Davila''
    UNION ALL SELECT N''Juan Alberto Moreno Albinagorta'', N''Juan Alberto Moreno Albinagorta''
    UNION ALL SELECT N''Juan Moreno Albinagorta'', N''Juan Alberto Moreno Albinagorta''
    UNION ALL SELECT N''Moises Delgado Valenzuela'', N''Moises Delgado Valenzuela''
    UNION ALL SELECT N''Renzo Mendez Moreno'', N''Renzo Mendez Moreno''
    UNION ALL SELECT N''Ursula Jimenez Zegarra'', N''Ursula Jimenez Zegarra''
    UNION ALL SELECT N''Roller Meza Geri'', N''Roller Meza Geri''
    UNION ALL SELECT N''Roller Elias Meza Geri'', N''Roller Meza Geri''
    UNION ALL SELECT N''Royer De La Cruz Quispe'', N''Royer De La Cruz Quispe''
    UNION ALL SELECT N''Josue Arrunategui Aguilar'', N''Josue Arrunategui Aguilar''
    UNION ALL SELECT N''Renzo Omar Perez Huilca'', N''Renzo Omar Perez Huilca''
    UNION ALL SELECT N''Renzo Perez Huilca'', N''Renzo Omar Perez Huilca''
    UNION ' AS nvarchar(max))
 + N'ALL SELECT N''Elvis Lopez Marcatinco'', N''Elvis Lopez Marcatinco''
    UNION ALL SELECT N''Gladys Cabello Pasco'', N''Gladys Cabello Pasco''
    UNION ALL SELECT N''Gladys Roxana Cabello Pasco'', N''Gladys Cabello Pasco''
    UNION ALL SELECT N''Christian Casas Tasayco'', N''Christian Casas Tasayco''
    UNION ALL SELECT N''Lisandro Reyes Cruz'', N''Lisandro Reyes Cruz''
    UNION ALL SELECT N''Juan Diego Carrion Garcia'', N''Juan Diego Carrion Garcia''
    UNION ALL SELECT N''Juan Carrion Garcia'', N''Juan Diego Carrion Garcia''
    UNION ALL SELECT N''Neil Angelo Osorio Alvarez'', N''Neil Angelo Osorio Alvarez''
    UNION ALL SELECT N''Neil Osorio Alvarez'', N''Neil Angelo Osorio Alvarez''
    UNION ALL SELECT N''Ledy Fonseca Bustamante'', N''Ledy Fonseca Bustamante''
    UNION ALL SELECT N''Estefany Santiago Rabines'', N''Estefany Santiago Rabines''
    UNION ALL SELECT N''Pedro David Rey Valdiviezo'', N''Pedro David Rey Valdiviezo''
    UNION ALL SELECT N''Pedro Rey Valdiviezo'', N''Pedro David Rey Valdiviezo''
    UNION ALL SELECT N''Nemberk Jesús Jara Figueroa'', N''Nemberk Jesús Jara Figueroa''
    UNION ALL SELECT N''Nemberk Jara Figueroa'', N''Nemberk Jesús Jara Figueroa''
    UNION ALL SELECT N''Bruno Nuñez Rupay'', N''Bruno Nuñez Rupay''
    UNION ALL SELECT N''Pedro Tello Rosales'', N''Pedro Tello Rosales''
), BD AS (
    SELECT n.Resolutor, MIN(r.Action_Start_Date) AS PrimeraBD
    FROM dbo.tickets_report_times r
    CROSS APPLY (VALUES (CAST(NULLIF(LTRIM(RTRIM(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE((COALESCE(r.Nombre_Resolutor, N'''') COLLATE Latin1_General_100_BIN2), NCHAR(8203), N''''), NCHAR(8204), N''''), NCHAR(8205), N''''), NCHAR(65279), N''''), NCHAR(160), N'' ''), NCHAR(9), N'' ''), NCHAR(10), N'' ''), NCHAR(13), N'' ''), N''  '', N'' ''), N''  '', N'' ''))), N'''') AS nvarchar(301)) COLLATE Latin1_Ge'
 + N'neral_100_CI_AI)) n(Resolutor)
    WHERE r.Grupo_Resolutor = @grupo AND n.Resolutor IS NOT NULL
    GROUP BY n.Resolutor
), Base AS (
    SELECT r.Report_Time_ID, r.Ticket_ID COLLATE DATABASE_DEFAULT AS Ticket_ID,
           r.Action_Start_Date,
           CAST(p.Resolutor AS nvarchar(301)) COLLATE Latin1_General_100_CI_AI AS ResolutorCanonico,
           CAST(COALESCE(r.Segundos,r.Horas*3600) AS decimal(28,8)) AS SegundosCalculo,
           COALESCE(NULLIF(LTRIM(RTRIM(r.Prioridad)),N''''),N''Sin especificar'') COLLATE DATABASE_DEFAULT AS PrioridadFiltro
    FROM dbo.tickets_report_times r
    CROSS APPLY (VALUES (CAST(NULLIF(LTRIM(RTRIM(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE((COALESCE(r.Nombre_Resolutor, N'''') COLLATE Latin1_General_100_BIN2), NCHAR(8203), N''''), NCHAR(8204), N''''), NCHAR(8205), N''''), NCHAR(65279), N''''), NCHAR(160), N'' ''), NCHAR(9), N'' ''), NCHAR(10), N'' ''), NCHAR(13), N'' ''), N''  '', N'' ''), N''  '', N'' ''))), N'''') AS nvarchar(301)) COLLATE Latin1_General_100_CI_AI)) n(Resolutor)
    LEFT JOIN BD b ON b.Resolutor=n.Resolutor
    INNER JOIN Personal p ON n.Resolutor=p.Alias COLLATE Latin1_General_100_CI_AI
    WHERE r.Action_Start_Date >= @desde
      AND r.Action_Start_Date < @hasta_exclusiva
      AND (r.Ticket_ID LIKE ''100-%'' OR r.Ticket_ID LIKE ''300-%'' OR r.Ticket_ID LIKE ''500-%'')
      AND (r.Grupo_Resolutor = @grupo OR (r.Grupo_Resolutor = @grupo_n1 AND b.PrimeraBD < r.Action_Start_Date))
),
Ordenadas AS (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY Ticket_ID ORDER BY Action_Start_Date DESC, Report_Time_ID DESC) AS rn
    FROM Base
), Agrupadas AS (
    SELECT Ticket_ID,COUNT_BIG(*) AS Total_Intervenciones,
           COUNT(DISTINCT ResolutorCanonico) AS Total_Resolutores,
           CASE WHEN COUNT(DISTINCT Resolutor'
 + N'Canonico) = 1
                THEN MIN(ResolutorCanonico) ELSE NULL END AS Nombre_Resolutor,
           SUM(SegundosCalculo) AS Segundos_Totales,
           MIN(Action_Start_Date) AS Primera_Accion,MAX(Action_Start_Date) AS Ultimo_Inicio,
           MAX(CASE WHEN rn=1 THEN Report_Time_ID END) AS Report_Time_ID_Representante
    FROM Ordenadas GROUP BY Ticket_ID
), Resumen AS (
    SELECT COUNT(DISTINCT Ticket_ID) AS resumen_tickets,COUNT_BIG(*) AS resumen_intervenciones,
           COUNT(DISTINCT ResolutorCanonico) AS resumen_resolutores,
           COALESCE(SUM(SegundosCalculo),0) AS resumen_segundos FROM Base
), Pagina AS (
    SELECT * FROM Agrupadas ORDER BY Ultimo_Inicio DESC,Ticket_ID ASC
    OFFSET @offset ROWS FETCH NEXT @tamano ROWS ONLY
)
SELECT s.*,a.*, r.Ticket_type, r.Fecha_Creacion, r.Proyecto, r.Categorizacion_Nivel_1, r.Categorizacion_Nivel_2, r.Categorizacion_Nivel_3, r.Autor_created, r.Grupo_Resolutor, COALESCE(NULLIF(LTRIM(RTRIM(r.Prioridad)),N''''),N''Sin especificar'') COLLATE DATABASE_DEFAULT AS Prioridad, r.Descripcion, r.Estado, r.Motivo
FROM Resumen s LEFT JOIN Pagina a ON 1=1
LEFT JOIN dbo.tickets_report_times r ON r.Report_Time_ID=a.Report_Time_ID_Representante
ORDER BY a.Ultimo_Inicio DESC,a.Ticket_ID ASC;';
    SET @t=SYSDATETIME();
    EXEC sys.sp_executesql @sql4, N'@desde date,@hasta_exclusiva date,@grupo nvarchar(200),@grupo_n1 nvarchar(200),@ventana int,@offset int,@tamano int,@estado1 nvarchar(50),@estado2 nvarchar(50),@buscar_resolutor nvarchar(301),@tipo_ticket nvarchar(50)', @desde=@desde,@hasta_exclusiva=@hasta_exclusiva,@grupo=@grupo,@grupo_n1=@grupo_n1,@ventana=@ventana,@offset=@offset,@tamano=@tamano,@estado1=@estado1,@estado2=@estado2,@buscar_resolutor=@buscar_resolutor,@tipo_ticket=@tipo_ticket;
    INSERT INTO #p16_s14_medicion VALUES(@rango,@i,N'Explorador baseline anterior',DATEDIFF_BIG(microsecond,@t,SYSDATETIME()));
    PRINT CONCAT(@rango,N' / ',@i,N' / Explorador actual sin filtros nuevos');
    DECLARE @sql5 nvarchar(max) = CAST(N'WITH Personal(Alias, Resolutor) AS (
    SELECT N''Walter Requejo Chaname'', N''Walter Requejo Chaname''
    UNION ALL SELECT N''Gerardo Cesar Cueva Andagua'', N''Gerardo Cesar Cueva Andagua''
    UNION ALL SELECT N''Gerardo Cueva Andagua'', N''Gerardo Cesar Cueva Andagua''
    UNION ALL SELECT N''Joselito Vasquez Huamani'', N''Joselito Vasquez Huamani''
    UNION ALL SELECT N''Henry Mendoza Requejo'', N''Henry Mendoza Requejo''
    UNION ALL SELECT N''Luis Valderrama Santos'', N''Luis Valderrama Santos''
    UNION ALL SELECT N''Luis Benito Valderrama Santos'', N''Luis Valderrama Santos''
    UNION ALL SELECT N''Nicky Samuel Salvador Caceres'', N''Nicky Samuel Salvador Caceres''
    UNION ALL SELECT N''Nicky Salvador Caceres'', N''Nicky Samuel Salvador Caceres''
    UNION ALL SELECT N''Hitalo Castillo Berru'', N''Hitalo Castillo Berru''
    UNION ALL SELECT N''Julio Baltazar Davila'', N''Julio Baltazar Davila''
    UNION ALL SELECT N''Julio Cesar Baltazar Davila'', N''Julio Baltazar Davila''
    UNION ALL SELECT N''Juan Alberto Moreno Albinagorta'', N''Juan Alberto Moreno Albinagorta''
    UNION ALL SELECT N''Juan Moreno Albinagorta'', N''Juan Alberto Moreno Albinagorta''
    UNION ALL SELECT N''Moises Delgado Valenzuela'', N''Moises Delgado Valenzuela''
    UNION ALL SELECT N''Renzo Mendez Moreno'', N''Renzo Mendez Moreno''
    UNION ALL SELECT N''Ursula Jimenez Zegarra'', N''Ursula Jimenez Zegarra''
    UNION ALL SELECT N''Roller Meza Geri'', N''Roller Meza Geri''
    UNION ALL SELECT N''Roller Elias Meza Geri'', N''Roller Meza Geri''
    UNION ALL SELECT N''Royer De La Cruz Quispe'', N''Royer De La Cruz Quispe''
    UNION ALL SELECT N''Josue Arrunategui Aguilar'', N''Josue Arrunategui Aguilar''
    UNION ALL SELECT N''Renzo Omar Perez Huilca'', N''Renzo Omar Perez Huilca''
    UNION ALL SELECT N''Renzo Perez Huilca'', N''Renzo Omar Perez Huilca''
    UNION ' AS nvarchar(max))
 + N'ALL SELECT N''Elvis Lopez Marcatinco'', N''Elvis Lopez Marcatinco''
    UNION ALL SELECT N''Gladys Cabello Pasco'', N''Gladys Cabello Pasco''
    UNION ALL SELECT N''Gladys Roxana Cabello Pasco'', N''Gladys Cabello Pasco''
    UNION ALL SELECT N''Christian Casas Tasayco'', N''Christian Casas Tasayco''
    UNION ALL SELECT N''Lisandro Reyes Cruz'', N''Lisandro Reyes Cruz''
    UNION ALL SELECT N''Juan Diego Carrion Garcia'', N''Juan Diego Carrion Garcia''
    UNION ALL SELECT N''Juan Carrion Garcia'', N''Juan Diego Carrion Garcia''
    UNION ALL SELECT N''Neil Angelo Osorio Alvarez'', N''Neil Angelo Osorio Alvarez''
    UNION ALL SELECT N''Neil Osorio Alvarez'', N''Neil Angelo Osorio Alvarez''
    UNION ALL SELECT N''Ledy Fonseca Bustamante'', N''Ledy Fonseca Bustamante''
    UNION ALL SELECT N''Estefany Santiago Rabines'', N''Estefany Santiago Rabines''
    UNION ALL SELECT N''Pedro David Rey Valdiviezo'', N''Pedro David Rey Valdiviezo''
    UNION ALL SELECT N''Pedro Rey Valdiviezo'', N''Pedro David Rey Valdiviezo''
    UNION ALL SELECT N''Nemberk Jesús Jara Figueroa'', N''Nemberk Jesús Jara Figueroa''
    UNION ALL SELECT N''Nemberk Jara Figueroa'', N''Nemberk Jesús Jara Figueroa''
    UNION ALL SELECT N''Bruno Nuñez Rupay'', N''Bruno Nuñez Rupay''
    UNION ALL SELECT N''Pedro Tello Rosales'', N''Pedro Tello Rosales''
), BD AS (
    SELECT n.Resolutor, MIN(r.Action_Start_Date) AS PrimeraBD
    FROM dbo.tickets_report_times r
    CROSS APPLY (VALUES (CAST(NULLIF(LTRIM(RTRIM(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE((COALESCE(r.Nombre_Resolutor, N'''') COLLATE Latin1_General_100_BIN2), NCHAR(8203), N''''), NCHAR(8204), N''''), NCHAR(8205), N''''), NCHAR(65279), N''''), NCHAR(160), N'' ''), NCHAR(9), N'' ''), NCHAR(10), N'' ''), NCHAR(13), N'' ''), N''  '', N'' ''), N''  '', N'' ''))), N'''') AS nvarchar(301)) COLLATE Latin1_Ge'
 + N'neral_100_CI_AI)) n(Resolutor)
    WHERE r.Grupo_Resolutor = @grupo AND n.Resolutor IS NOT NULL
    GROUP BY n.Resolutor
), Base AS (
    SELECT r.Report_Time_ID, r.Ticket_ID COLLATE DATABASE_DEFAULT AS Ticket_ID,
           r.Action_Start_Date,
           CAST(p.Resolutor AS nvarchar(301)) COLLATE Latin1_General_100_CI_AI AS ResolutorCanonico,
           CAST(COALESCE(r.Segundos,r.Horas*3600) AS decimal(28,8)) AS SegundosCalculo,
           COALESCE(NULLIF(LTRIM(RTRIM(r.Prioridad)),N''''),N''Sin especificar'') COLLATE DATABASE_DEFAULT AS PrioridadFiltro,
           COALESCE(NULLIF(LTRIM(RTRIM(r.Estado)),N''''),N''Sin especificar'') COLLATE SQL_Latin1_General_CP1_CI_AS AS EstadoFiltro, COALESCE(NULLIF(LTRIM(RTRIM(r.Ticket_type)),N''''),N''Sin especificar'') COLLATE SQL_Latin1_General_CP1_CI_AS AS TipoFiltro
    FROM dbo.tickets_report_times r
    CROSS APPLY (VALUES (CAST(NULLIF(LTRIM(RTRIM(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE((COALESCE(r.Nombre_Resolutor, N'''') COLLATE Latin1_General_100_BIN2), NCHAR(8203), N''''), NCHAR(8204), N''''), NCHAR(8205), N''''), NCHAR(65279), N''''), NCHAR(160), N'' ''), NCHAR(9), N'' ''), NCHAR(10), N'' ''), NCHAR(13), N'' ''), N''  '', N'' ''), N''  '', N'' ''))), N'''') AS nvarchar(301)) COLLATE Latin1_General_100_CI_AI)) n(Resolutor)
    LEFT JOIN BD b ON b.Resolutor=n.Resolutor
    INNER JOIN Personal p ON n.Resolutor=p.Alias COLLATE Latin1_General_100_CI_AI
    WHERE r.Action_Start_Date >= @desde
      AND r.Action_Start_Date < @hasta_exclusiva
      AND (r.Ticket_ID LIKE ''100-%'' OR r.Ticket_ID LIKE ''300-%'' OR r.Ticket_ID LIKE ''500-%'')
      AND (r.Grupo_Resolutor = @grupo OR (r.Grupo_Resolutor = @grupo_n1 AND b.PrimeraBD < r.Action_Start_Date))
),
Ordenadas AS (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY Ticket_ID ORDER BY Acti'
 + N'on_Start_Date DESC, Report_Time_ID DESC) AS rn
    FROM Base
), Agrupadas AS (
    SELECT Ticket_ID,COUNT_BIG(*) AS Total_Intervenciones,
           COUNT(DISTINCT ResolutorCanonico) AS Total_Resolutores,
           CASE WHEN COUNT(DISTINCT ResolutorCanonico) = 1
                THEN MIN(ResolutorCanonico) ELSE NULL END AS Nombre_Resolutor,
           SUM(SegundosCalculo) AS Segundos_Totales,
           MIN(Action_Start_Date) AS Primera_Accion,MAX(Action_Start_Date) AS Ultimo_Inicio,
           MAX(CASE WHEN rn=1 THEN Report_Time_ID END) AS Report_Time_ID_Representante
    FROM Ordenadas GROUP BY Ticket_ID
), Resumen AS (
    SELECT COUNT(DISTINCT Ticket_ID) AS resumen_tickets,COUNT_BIG(*) AS resumen_intervenciones,
           COUNT(DISTINCT ResolutorCanonico) AS resumen_resolutores,
           COALESCE(SUM(SegundosCalculo),0) AS resumen_segundos FROM Base
), Pagina AS (
    SELECT * FROM Agrupadas ORDER BY Ultimo_Inicio DESC,Ticket_ID ASC
    OFFSET @offset ROWS FETCH NEXT @tamano ROWS ONLY
)
SELECT s.*,a.*, COALESCE(NULLIF(LTRIM(RTRIM(r.Ticket_type)),N''''),N''Sin especificar'') COLLATE SQL_Latin1_General_CP1_CI_AS AS Ticket_type, r.Fecha_Creacion, r.Proyecto, r.Categorizacion_Nivel_1, r.Categorizacion_Nivel_2, r.Categorizacion_Nivel_3, r.Autor_created, r.Grupo_Resolutor, COALESCE(NULLIF(LTRIM(RTRIM(r.Prioridad)),N''''),N''Sin especificar'') COLLATE DATABASE_DEFAULT AS Prioridad, r.Descripcion, COALESCE(NULLIF(LTRIM(RTRIM(r.Estado)),N''''),N''Sin especificar'') COLLATE SQL_Latin1_General_CP1_CI_AS AS Estado, r.Motivo
FROM Resumen s LEFT JOIN Pagina a ON 1=1
LEFT JOIN dbo.tickets_report_times r ON r.Report_Time_ID=a.Report_Time_ID_Representante
ORDER BY a.Ultimo_Inicio DESC,a.Ticket_ID ASC;';
    SET @t=SYSDATETIME();
    EXEC sys.sp_executesql @sql5, N'@desde date,@hasta_exclusiva date,@grupo nvarchar(200),@grupo_n1 nvarchar(200),@ventana int,@offset int,@tamano int,@estado1 nvarchar(50),@estado2 nvarchar(50),@buscar_resolutor nvarchar(301),@tipo_ticket nvarchar(50)', @desde=@desde,@hasta_exclusiva=@hasta_exclusiva,@grupo=@grupo,@grupo_n1=@grupo_n1,@ventana=@ventana,@offset=@offset,@tamano=@tamano,@estado1=@estado1,@estado2=@estado2,@buscar_resolutor=@buscar_resolutor,@tipo_ticket=@tipo_ticket;
    INSERT INTO #p16_s14_medicion VALUES(@rango,@i,N'Explorador actual sin filtros nuevos',DATEDIFF_BIG(microsecond,@t,SYSDATETIME()));
    PRINT CONCAT(@rango,N' / ',@i,N' / Explorador actual con filtros combinados');
    DECLARE @sql6 nvarchar(max) = CAST(N'WITH Personal(Alias, Resolutor) AS (
    SELECT N''Walter Requejo Chaname'', N''Walter Requejo Chaname''
    UNION ALL SELECT N''Gerardo Cesar Cueva Andagua'', N''Gerardo Cesar Cueva Andagua''
    UNION ALL SELECT N''Gerardo Cueva Andagua'', N''Gerardo Cesar Cueva Andagua''
    UNION ALL SELECT N''Joselito Vasquez Huamani'', N''Joselito Vasquez Huamani''
    UNION ALL SELECT N''Henry Mendoza Requejo'', N''Henry Mendoza Requejo''
    UNION ALL SELECT N''Luis Valderrama Santos'', N''Luis Valderrama Santos''
    UNION ALL SELECT N''Luis Benito Valderrama Santos'', N''Luis Valderrama Santos''
    UNION ALL SELECT N''Nicky Samuel Salvador Caceres'', N''Nicky Samuel Salvador Caceres''
    UNION ALL SELECT N''Nicky Salvador Caceres'', N''Nicky Samuel Salvador Caceres''
    UNION ALL SELECT N''Hitalo Castillo Berru'', N''Hitalo Castillo Berru''
    UNION ALL SELECT N''Julio Baltazar Davila'', N''Julio Baltazar Davila''
    UNION ALL SELECT N''Julio Cesar Baltazar Davila'', N''Julio Baltazar Davila''
    UNION ALL SELECT N''Juan Alberto Moreno Albinagorta'', N''Juan Alberto Moreno Albinagorta''
    UNION ALL SELECT N''Juan Moreno Albinagorta'', N''Juan Alberto Moreno Albinagorta''
    UNION ALL SELECT N''Moises Delgado Valenzuela'', N''Moises Delgado Valenzuela''
    UNION ALL SELECT N''Renzo Mendez Moreno'', N''Renzo Mendez Moreno''
    UNION ALL SELECT N''Ursula Jimenez Zegarra'', N''Ursula Jimenez Zegarra''
    UNION ALL SELECT N''Roller Meza Geri'', N''Roller Meza Geri''
    UNION ALL SELECT N''Roller Elias Meza Geri'', N''Roller Meza Geri''
    UNION ALL SELECT N''Royer De La Cruz Quispe'', N''Royer De La Cruz Quispe''
    UNION ALL SELECT N''Josue Arrunategui Aguilar'', N''Josue Arrunategui Aguilar''
    UNION ALL SELECT N''Renzo Omar Perez Huilca'', N''Renzo Omar Perez Huilca''
    UNION ALL SELECT N''Renzo Perez Huilca'', N''Renzo Omar Perez Huilca''
    UNION ' AS nvarchar(max))
 + N'ALL SELECT N''Elvis Lopez Marcatinco'', N''Elvis Lopez Marcatinco''
    UNION ALL SELECT N''Gladys Cabello Pasco'', N''Gladys Cabello Pasco''
    UNION ALL SELECT N''Gladys Roxana Cabello Pasco'', N''Gladys Cabello Pasco''
    UNION ALL SELECT N''Christian Casas Tasayco'', N''Christian Casas Tasayco''
    UNION ALL SELECT N''Lisandro Reyes Cruz'', N''Lisandro Reyes Cruz''
    UNION ALL SELECT N''Juan Diego Carrion Garcia'', N''Juan Diego Carrion Garcia''
    UNION ALL SELECT N''Juan Carrion Garcia'', N''Juan Diego Carrion Garcia''
    UNION ALL SELECT N''Neil Angelo Osorio Alvarez'', N''Neil Angelo Osorio Alvarez''
    UNION ALL SELECT N''Neil Osorio Alvarez'', N''Neil Angelo Osorio Alvarez''
    UNION ALL SELECT N''Ledy Fonseca Bustamante'', N''Ledy Fonseca Bustamante''
    UNION ALL SELECT N''Estefany Santiago Rabines'', N''Estefany Santiago Rabines''
    UNION ALL SELECT N''Pedro David Rey Valdiviezo'', N''Pedro David Rey Valdiviezo''
    UNION ALL SELECT N''Pedro Rey Valdiviezo'', N''Pedro David Rey Valdiviezo''
    UNION ALL SELECT N''Nemberk Jesús Jara Figueroa'', N''Nemberk Jesús Jara Figueroa''
    UNION ALL SELECT N''Nemberk Jara Figueroa'', N''Nemberk Jesús Jara Figueroa''
    UNION ALL SELECT N''Bruno Nuñez Rupay'', N''Bruno Nuñez Rupay''
    UNION ALL SELECT N''Pedro Tello Rosales'', N''Pedro Tello Rosales''
), BD AS (
    SELECT n.Resolutor, MIN(r.Action_Start_Date) AS PrimeraBD
    FROM dbo.tickets_report_times r
    CROSS APPLY (VALUES (CAST(NULLIF(LTRIM(RTRIM(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE((COALESCE(r.Nombre_Resolutor, N'''') COLLATE Latin1_General_100_BIN2), NCHAR(8203), N''''), NCHAR(8204), N''''), NCHAR(8205), N''''), NCHAR(65279), N''''), NCHAR(160), N'' ''), NCHAR(9), N'' ''), NCHAR(10), N'' ''), NCHAR(13), N'' ''), N''  '', N'' ''), N''  '', N'' ''))), N'''') AS nvarchar(301)) COLLATE Latin1_Ge'
 + N'neral_100_CI_AI)) n(Resolutor)
    WHERE r.Grupo_Resolutor = @grupo AND n.Resolutor IS NOT NULL
    GROUP BY n.Resolutor
), Base AS (
    SELECT r.Report_Time_ID, r.Ticket_ID COLLATE DATABASE_DEFAULT AS Ticket_ID,
           r.Action_Start_Date,
           CAST(p.Resolutor AS nvarchar(301)) COLLATE Latin1_General_100_CI_AI AS ResolutorCanonico,
           CAST(COALESCE(r.Segundos,r.Horas*3600) AS decimal(28,8)) AS SegundosCalculo,
           COALESCE(NULLIF(LTRIM(RTRIM(r.Prioridad)),N''''),N''Sin especificar'') COLLATE DATABASE_DEFAULT AS PrioridadFiltro,
           COALESCE(NULLIF(LTRIM(RTRIM(r.Estado)),N''''),N''Sin especificar'') COLLATE SQL_Latin1_General_CP1_CI_AS AS EstadoFiltro, COALESCE(NULLIF(LTRIM(RTRIM(r.Ticket_type)),N''''),N''Sin especificar'') COLLATE SQL_Latin1_General_CP1_CI_AS AS TipoFiltro
    FROM dbo.tickets_report_times r
    CROSS APPLY (VALUES (CAST(NULLIF(LTRIM(RTRIM(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE((COALESCE(r.Nombre_Resolutor, N'''') COLLATE Latin1_General_100_BIN2), NCHAR(8203), N''''), NCHAR(8204), N''''), NCHAR(8205), N''''), NCHAR(65279), N''''), NCHAR(160), N'' ''), NCHAR(9), N'' ''), NCHAR(10), N'' ''), NCHAR(13), N'' ''), N''  '', N'' ''), N''  '', N'' ''))), N'''') AS nvarchar(301)) COLLATE Latin1_General_100_CI_AI)) n(Resolutor)
    LEFT JOIN BD b ON b.Resolutor=n.Resolutor
    INNER JOIN Personal p ON n.Resolutor=p.Alias COLLATE Latin1_General_100_CI_AI
    WHERE r.Action_Start_Date >= @desde
      AND r.Action_Start_Date < @hasta_exclusiva
      AND (r.Ticket_ID LIKE ''100-%'' OR r.Ticket_ID LIKE ''300-%'' OR r.Ticket_ID LIKE ''500-%'')
      AND (r.Grupo_Resolutor = @grupo OR (r.Grupo_Resolutor = @grupo_n1 AND b.PrimeraBD < r.Action_Start_Date))
      AND (COALESCE(NULLIF(LTRIM(RTRIM(r.Estado)),N''''),N''Sin especificar'') COLLATE SQL_'
 + N'Latin1_General_CP1_CI_AS) IN (@estado1,@estado2)
      AND (COALESCE(NULLIF(LTRIM(RTRIM(r.Ticket_type)),N''''),N''Sin especificar'') COLLATE SQL_Latin1_General_CP1_CI_AS) = @tipo_ticket
      AND EXISTS (SELECT 1 FROM Personal pa
            WHERE pa.Resolutor COLLATE Latin1_General_100_CI_AI = p.Resolutor COLLATE Latin1_General_100_CI_AI
              AND CHARINDEX(CAST(NULLIF(LTRIM(RTRIM(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE((COALESCE(@buscar_resolutor, N'''') COLLATE Latin1_General_100_BIN2), NCHAR(8203), N''''), NCHAR(8204), N''''), NCHAR(8205), N''''), NCHAR(65279), N''''), NCHAR(160), N'' ''), NCHAR(9), N'' ''), NCHAR(10), N'' ''), NCHAR(13), N'' ''), N''  '', N'' ''), N''  '', N'' ''))), N'''') AS nvarchar(301)) COLLATE Latin1_General_100_CI_AI, pa.Alias COLLATE Latin1_General_100_CI_AI) > 0)
),
Ordenadas AS (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY Ticket_ID ORDER BY Action_Start_Date DESC, Report_Time_ID DESC) AS rn
    FROM Base
), Agrupadas AS (
    SELECT Ticket_ID,COUNT_BIG(*) AS Total_Intervenciones,
           COUNT(DISTINCT ResolutorCanonico) AS Total_Resolutores,
           CASE WHEN COUNT(DISTINCT ResolutorCanonico) = 1
                THEN MIN(ResolutorCanonico) ELSE NULL END AS Nombre_Resolutor,
           SUM(SegundosCalculo) AS Segundos_Totales,
           MIN(Action_Start_Date) AS Primera_Accion,MAX(Action_Start_Date) AS Ultimo_Inicio,
           MAX(CASE WHEN rn=1 THEN Report_Time_ID END) AS Report_Time_ID_Representante
    FROM Ordenadas GROUP BY Ticket_ID
), Resumen AS (
    SELECT COUNT(DISTINCT Ticket_ID) AS resumen_tickets,COUNT_BIG(*) AS resumen_intervenciones,
           COUNT(DISTINCT ResolutorCanonico) AS resumen_resolutores,
           COALESCE(SUM(SegundosCalculo),0) AS resumen_segundos FROM Base
), Pagina AS (
    SELE'
 + N'CT * FROM Agrupadas ORDER BY Ultimo_Inicio DESC,Ticket_ID ASC
    OFFSET @offset ROWS FETCH NEXT @tamano ROWS ONLY
)
SELECT s.*,a.*, COALESCE(NULLIF(LTRIM(RTRIM(r.Ticket_type)),N''''),N''Sin especificar'') COLLATE SQL_Latin1_General_CP1_CI_AS AS Ticket_type, r.Fecha_Creacion, r.Proyecto, r.Categorizacion_Nivel_1, r.Categorizacion_Nivel_2, r.Categorizacion_Nivel_3, r.Autor_created, r.Grupo_Resolutor, COALESCE(NULLIF(LTRIM(RTRIM(r.Prioridad)),N''''),N''Sin especificar'') COLLATE DATABASE_DEFAULT AS Prioridad, r.Descripcion, COALESCE(NULLIF(LTRIM(RTRIM(r.Estado)),N''''),N''Sin especificar'') COLLATE SQL_Latin1_General_CP1_CI_AS AS Estado, r.Motivo
FROM Resumen s LEFT JOIN Pagina a ON 1=1
LEFT JOIN dbo.tickets_report_times r ON r.Report_Time_ID=a.Report_Time_ID_Representante
ORDER BY a.Ultimo_Inicio DESC,a.Ticket_ID ASC;';
    SET @t=SYSDATETIME();
    EXEC sys.sp_executesql @sql6, N'@desde date,@hasta_exclusiva date,@grupo nvarchar(200),@grupo_n1 nvarchar(200),@ventana int,@offset int,@tamano int,@estado1 nvarchar(50),@estado2 nvarchar(50),@buscar_resolutor nvarchar(301),@tipo_ticket nvarchar(50)', @desde=@desde,@hasta_exclusiva=@hasta_exclusiva,@grupo=@grupo,@grupo_n1=@grupo_n1,@ventana=@ventana,@offset=@offset,@tamano=@tamano,@estado1=@estado1,@estado2=@estado2,@buscar_resolutor=@buscar_resolutor,@tipo_ticket=@tipo_ticket;
    INSERT INTO #p16_s14_medicion VALUES(@rango,@i,N'Explorador actual con filtros combinados',DATEDIFF_BIG(microsecond,@t,SYSDATETIME()));

    SET @i+=1;
  END;
  SET @r+=1;
END;
END TRY
BEGIN CATCH
 SET STATISTICS IO OFF;
 SET STATISTICS TIME OFF;
 THROW;
END CATCH;
SET STATISTICS IO OFF;
SET STATISTICS TIME OFF;
SELECT * FROM #p16_s14_medicion ORDER BY Rango,Escenario,Iteracion;
SELECT Rango,Escenario,COUNT(*) Ejecuciones,MIN(Microsegundos)/1000.0 Min_ms,
 AVG(CAST(Microsegundos AS decimal(18,3)))/1000.0 Promedio_ms,MAX(Microsegundos)/1000.0 Max_ms
FROM #p16_s14_medicion GROUP BY Rango,Escenario ORDER BY Rango,Escenario;
GO
