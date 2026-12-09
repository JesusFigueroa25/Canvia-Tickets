/* CANVIA: prueba de integración T-SQL con datos ficticios. No usa tablas permanentes. */
SET NOCOUNT ON;
DROP TABLE IF EXISTS #cv_oct_base;
DROP TABLE IF EXISTS #cv_oct_decision;
DROP TABLE IF EXISTS #cv_oct_pairs;
DROP TABLE IF EXISTS #cv_oct_manual;
DROP TABLE IF EXISTS #cv_oct_auto;
DROP TABLE IF EXISTS #cv_oct_tickets;
DROP TABLE IF EXISTS #cv_oct_bd;
DROP TABLE IF EXISTS #fx_report;
DROP TABLE IF EXISTS #fx_manual;
DECLARE @grupo nvarchar(150)=N'BASE DE DATOS Y EBS',
        @grupo_n1 nvarchar(150)=N'N1 Cross Enterprise Data & SAP Platforms',
        @desde date='2026-10-01', @hasta_exclusiva date='2026-12-05', @ventana int=120;
CREATE TABLE #fx_report(Report_Time_ID bigint PRIMARY KEY, Ticket_ID varchar(20), Nombre_Resolutor nvarchar(300), Grupo_Resolutor nvarchar(150), Proyecto nvarchar(200), Action_Start_Date datetime2(0), Action_End_Date datetime2(0), Horas decimal(18,4), Segundos decimal(18,2));
CREATE TABLE #fx_manual(Actualizacion_ID bigint PRIMARY KEY, Ticket_ID varchar(20), work_by_first_name nvarchar(150), work_by_last_name nvarchar(150), Grupo_Resolutor nvarchar(150), Proyecto nvarchar(200), Date_Work_Created datetime2(0), work_time_spent_mins decimal(18,2), created_by_contact_id bigint);
INSERT #fx_report VALUES
(1,'100-1',N'Ana Uno',@grupo,N'P','2026-10-30T10:00:00','2026-11-02T14:00:00',76,273600),
(2,'100-2',N'Ana Uno',@grupo,N'P','2026-11-30T12:00:00','2026-11-30T22:00:00',10,36000),
(3,'500-3',N'Ana Uno',@grupo,N'P','2026-11-30T22:09:09','2026-11-30T22:09:37',0.01,28),
(4,'500-4',N'Ana Uno',@grupo,N'P','2026-12-01T08:00:00','2026-12-02T08:00:00',24,86400),
(5,'500-5',N'Ana Uno',@grupo,N'P','2026-11-20T08:00:00','2026-11-21T08:00:00',24,86400),
(6,'100-6',N'Ana Uno',@grupo,N'P','2026-11-23T08:00:00','2026-11-23T12:00:00',4,14400),
(7,'100-6',N'Ana Uno',@grupo,N'P','2026-11-24T08:00:00','2026-11-24T12:00:00',4,14400),
(8,'100-7',N'Ana Uno',@grupo_n1,N'P','2026-12-01T14:00:00','2026-12-01T15:00:00',1,3600),
(9,'100-8',N'Ajeno Otro',@grupo_n1,N'P','2026-12-01T14:00:00','2026-12-01T15:00:00',1,3600),
(10,'100-9',N'Ana Uno',@grupo,N'P','2026-11-28T00:00:00','2026-12-01T15:34:05',87.5,315000),
(11,'100-10',N'Ana Uno',@grupo,N'P','2026-11-30T14:00:00','2026-11-30T15:00:00',1,3600),
(12,'100-10',N'Ana Uno',@grupo,N'P','2026-11-30T14:50:00','2026-11-30T15:00:00',0.1667,600),
(13,'100-11',N'Ana Uno',@grupo,N'P','2026-12-01T16:00:00','2026-12-01T17:00:00',1,3600),
(14,'100-2',N'Beto Dos',@grupo,N'P','2026-11-30T14:00:00','2026-11-30T15:00:00',1,3600),
(15,'100-12',N'Tarde Tres',@grupo_n1,N'P','2026-11-01T08:00:00','2026-11-01T09:00:00',1,3600),
(16,'100-13',N'Tarde Tres',@grupo,N'P','2026-12-01T08:00:00','2026-12-01T09:00:00',1,3600);
INSERT #fx_manual VALUES
(101,'100-1',N'Ana',N'Uno',@grupo,N'P','2026-11-02T14:00:00',480,1),
(102,'100-2',N'Ana',N'Uno',@grupo,N'P','2026-11-30T21:59:52',180,1),
(103,'500-3',N'Ana',N'Uno',@grupo,N'P','2026-11-30T22:08:58',180,1),
(104,'500-4',N'Ana',N'Uno',@grupo,N'P','2026-12-02T08:00:01',540,1),
(105,'500-5',N'Ana',N'Uno',@grupo,N'P','2026-11-21T07:59:55',600,1),
(106,'500-5',N'Ana',N'Uno',@grupo,N'P','2026-11-21T08:00:00',600,1),
(107,'100-6',N'Ana',N'Uno',@grupo,N'P','2026-11-23T11:59:58',120,1),
(108,'100-6',N'Ana',N'Uno',@grupo,N'P','2026-11-24T11:59:58',60,1),
(109,'100-99',N'Ana',N'Uno',@grupo,N'P','2026-11-30T09:00:00',30,1),
(110,'100-9',N'Ana',N'Uno',@grupo,N'P','2026-12-01T15:35:31',240,1),
(111,'100-10',N'Ana',N'Uno',@grupo,N'P','2026-11-30T14:59:59',60,1),
(112,'100-11',N'Ana',N'Uno',@grupo,N'P','2026-12-01T16:59:59',0,1),
(113,'100-100',N'Ajeno',N'Otro',@grupo_n1,N'P','2026-12-01T12:00:00',60,2);
INSERT #fx_report VALUES
(17,'100-14',N'Ana Uno',@grupo,N'P','2026-10-20T08:00:00','2026-10-20T10:00:00',2,7200),
(18,'100-14',N'Ana Uno',@grupo,N'P','2026-10-21T08:00:00','2026-10-21T12:00:00',4,14400),
(19,'100-15',N'Ana Uno',@grupo,N'P','2026-12-03T08:00:00','2026-12-03T10:00:00',2,7200);
INSERT #fx_manual VALUES
(114,'100-14',N'Ana',N'Uno',@grupo,N'P','2026-11-25T13:00:00',60,1),
(115,'100-15',N'Ana',N'Uno',@grupo,N'P','2026-12-01T13:00:00',60,1);

-- Casos Fase 2.2: antiguo único, antiguo con dos acciones del mismo día,
-- y único previo en N1 con historial válido (Ana Uno).
INSERT #fx_report VALUES
(20,'100-20',N'Ana Uno',@grupo_n1,N'P','2026-11-20T12:02:40','2026-11-20T23:16:32',11.23,40432),
(21,'500-21',N'Ana Uno',@grupo,N'P','2026-10-27T10:28:43','2026-10-27T15:10:45',4.70,16922),
(22,'100-22',N'Ana Uno',@grupo,N'P','2026-10-26T08:57:16','2026-10-26T08:59:02',0.03,106),
(23,'100-22',N'Ana Uno',@grupo,N'P','2026-10-26T13:04:50','2026-10-26T17:50:37',4.76,17147);
INSERT #fx_manual VALUES
(120,'100-20',N'Ana',N'Uno',@grupo_n1,N'P','2026-11-23T15:40:35',480,1),
(121,'500-21',N'Ana',N'Uno',@grupo,N'P','2026-11-25T13:06:23',120,1),
(122,'100-22',N'Ana',N'Uno',@grupo,N'P','2026-11-25T13:12:49',60,1);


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
FROM #fx_report r
CROSS APPLY (VALUES (CAST(NULLIF(LTRIM(RTRIM(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE((COALESCE(r.Nombre_Resolutor, N'') COLLATE Latin1_General_100_BIN2), NCHAR(8203), N''), NCHAR(8204), N''), NCHAR(8205), N''), NCHAR(65279), N''), NCHAR(160), N' '), NCHAR(9), N' '), NCHAR(10), N' '), NCHAR(13), N' '), N'  ', N' '), N'  ', N' '))), N'') AS nvarchar(301)) COLLATE Latin1_General_100_CI_AI)) n(Resolutor)
WHERE r.Grupo_Resolutor = @grupo AND n.Resolutor IS NOT NULL
GROUP BY n.Resolutor;
CREATE UNIQUE CLUSTERED INDEX ix_cv_bd ON #cv_oc_bd(Resolutor);

-- Semillas por fecha; recuperar historia completa de esos tickets.
SELECT s.Ticket_ID INTO #cv_oc_tickets FROM (
    SELECT r.Ticket_ID COLLATE DATABASE_DEFAULT AS Ticket_ID
    FROM #fx_report r
    WHERE r.Grupo_Resolutor IN (@grupo, @grupo_n1)
      AND r.Action_Start_Date >= @desde AND r.Action_Start_Date < @hasta_exclusiva
      AND (r.Ticket_ID LIKE '100-%' OR r.Ticket_ID LIKE '300-%' OR r.Ticket_ID LIKE '500-%')
    UNION
    SELECT m.Ticket_ID COLLATE DATABASE_DEFAULT
    FROM #fx_manual m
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
FROM #fx_report r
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
FROM #fx_manual m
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


IF NOT EXISTS (SELECT 1 FROM #cv_oc_base WHERE Fuente='MANUAL_UPDATES' AND Evento_ID=101 AND Dia='2026-10-30' AND Segundos=28800) THROW 51000,'Fallo cambio de mes',1;
IF NOT EXISTS (SELECT 1 FROM #cv_oc_base WHERE Fuente='MANUAL_UPDATES' AND Evento_ID=102 AND Segundos=10800) THROW 51000,'Fallo intervalo',1;
IF NOT EXISTS (SELECT 1 FROM #cv_oc_base WHERE Fuente='MANUAL_UPDATES' AND Evento_ID=103 AND Segundos=10800) THROW 51000,'Fallo inicio cercano',1;
IF NOT EXISTS (SELECT 1 FROM #cv_oc_base WHERE Fuente='MANUAL_UPDATES' AND Evento_ID=104 AND Dia='2026-12-01' AND Segundos=32400) THROW 51000,'Fallo cierre cercano',1;
IF EXISTS (SELECT 1 FROM #cv_oc_base WHERE Fuente='REPORT_TIMES' AND Evento_ID=5) OR (SELECT COUNT(*) FROM #cv_oc_base WHERE Fuente='MANUAL_UPDATES' AND Evento_ID IN (105,106))<>2 OR COALESCE((SELECT SUM(Segundos) FROM #cv_oc_base WHERE Fuente='MANUAL_UPDATES' AND Evento_ID IN (105,106)),0)<>72000 THROW 51000,'Fallo manuales acumulativos',1;
IF NOT EXISTS (SELECT 1 FROM #cv_oc_base WHERE Fuente='MANUAL_UPDATES' AND Evento_ID=107 AND Segundos=7200) OR NOT EXISTS (SELECT 1 FROM #cv_oc_base WHERE Fuente='MANUAL_UPDATES' AND Evento_ID=108 AND Segundos=3600) THROW 51000,'Fallo varias actividades',1;
IF NOT EXISTS (SELECT 1 FROM #cv_oc_base WHERE Evento_ID=8 AND Fuente='REPORT_TIMES') OR EXISTS (SELECT 1 FROM #cv_oc_base WHERE Fuente='REPORT_TIMES' AND Evento_ID IN (9,15)) THROW 51000,'Fallo filtro N1',1;
IF NOT EXISTS (SELECT 1 FROM #cv_oc_base WHERE Fuente='MANUAL_UPDATES' AND Evento_ID=109 AND Segundos=1800) THROW 51000,'Fallo independiente',1;
IF NOT EXISTS (SELECT 1 FROM #cv_oc_base WHERE Fuente='MANUAL_UPDATES' AND Evento_ID=110 AND Dia='2026-11-28' AND Segundos=14400) THROW 51000,'Fallo ventana 120s',1;
IF NOT EXISTS (SELECT 1 FROM #cv_oc_base WHERE Fuente='MANUAL_UPDATES' AND Evento_ID=111 AND Dia='2026-11-30' AND Segundos=3600) OR (SELECT COUNT(*) FROM #cv_oc_base WHERE Fuente='REPORT_TIMES' AND Evento_ID IN (11,12))<>1 THROW 51000,'Fallo coincidencia multiple',1;
IF NOT EXISTS (SELECT 1 FROM #cv_oc_base WHERE Fuente='REPORT_TIMES' AND Evento_ID=13 AND Segundos=3600) OR NOT EXISTS (SELECT 1 FROM #cv_oc_base WHERE Fuente='REPORT_TIMES' AND Evento_ID=14 AND Segundos=3600) THROW 51000,'Fallo cero u otro especialista',1;
IF EXISTS (SELECT 1 FROM #cv_oc_base WHERE Fuente='REPORT_TIMES' AND Evento_ID=18) OR NOT EXISTS (SELECT 1 FROM #cv_oc_base WHERE Fuente='REPORT_TIMES' AND Evento_ID=17) OR NOT EXISTS (SELECT 1 FROM #cv_oc_base WHERE Fuente='MANUAL_UPDATES' AND Evento_ID=114 AND Dia='2026-11-25' AND Segundos=3600) THROW 51000,'Fallo fallback fecha manual',1;
IF NOT EXISTS (SELECT 1 FROM #cv_oc_base WHERE Fuente='REPORT_TIMES' AND Evento_ID=19) OR NOT EXISTS (SELECT 1 FROM #cv_oc_base WHERE Fuente='MANUAL_UPDATES' AND Evento_ID=115) THROW 51000,'Fallo futuro lejano',1;
IF EXISTS (SELECT 1 FROM #cv_oc_base WHERE Fuente='MANUAL_UPDATES' AND Evento_ID IN (112,113)) THROW 51000,'Fallo filtro manual',1;
IF EXISTS (SELECT 1 FROM #cv_oc_base WHERE Fuente='REPORT_TIMES' AND Evento_ID IN (1,2,3,4,5,6,7,10)) THROW 51000,'Fallo sustitucion unica',1;
IF NOT EXISTS (SELECT 1 FROM #cv_oc_base WHERE Fuente='MANUAL_UPDATES' AND Evento_ID=120 AND Dia='2026-11-20' AND Segundos=28800) THROW 51000,'Fallo regularizacion tardia N1',1;
IF NOT EXISTS (SELECT 1 FROM #cv_oc_base WHERE Fuente='MANUAL_UPDATES' AND Evento_ID=121 AND Dia='2026-10-27' AND Segundos=7200) THROW 51000,'Fallo regularizacion tardia entre meses',1;
IF NOT EXISTS (SELECT 1 FROM #cv_oc_base WHERE Fuente='MANUAL_UPDATES' AND Evento_ID=122 AND Dia='2026-10-26' AND Segundos=3600) THROW 51000,'Fallo candidatos del mismo dia',1;
IF EXISTS (SELECT 1 FROM #cv_oc_base WHERE Fuente='REPORT_TIMES' AND Evento_ID IN (20,21,23)) OR NOT EXISTS (SELECT 1 FROM #cv_oc_base WHERE Fuente='REPORT_TIMES' AND Evento_ID=22 AND Segundos=106) THROW 51000,'Fallo sustitucion individual tardia',1;
IF (SELECT COUNT(*) FROM #cv_oc_base)<>24 OR (SELECT SUM(Segundos) FROM #cv_oc_base)<>264706 THROW 51000,'Fallo total de eventos',1;
SELECT 'OK: reglas operativas y fechas tardias' AS Resultado, COUNT(*) AS Filas_Base, SUM(Segundos) AS Segundos FROM #cv_oc_base;
DROP TABLE IF EXISTS #cv_oc_base;
DROP TABLE IF EXISTS #cv_oc_decision;
DROP TABLE IF EXISTS #cv_oc_pairs;
DROP TABLE IF EXISTS #cv_oc_manual;
DROP TABLE IF EXISTS #cv_oc_auto;
DROP TABLE IF EXISTS #cv_oc_tickets;
DROP TABLE IF EXISTS #cv_oc_bd;
-- Segundo escenario: nombres temporales distintos dentro del mismo batch.
SET @desde='2026-10-01'; SET @hasta_exclusiva='2026-11-01';


SET NOCOUNT ON;
DROP TABLE IF EXISTS #cv_oct_base;
DROP TABLE IF EXISTS #cv_oct_decision;
DROP TABLE IF EXISTS #cv_oct_pairs;
DROP TABLE IF EXISTS #cv_oct_manual;
DROP TABLE IF EXISTS #cv_oct_auto;
DROP TABLE IF EXISTS #cv_oct_tickets;
DROP TABLE IF EXISTS #cv_oct_bd;
-- Historial independiente de fechas y proyectos seleccionados.
SELECT n.Resolutor, MIN(r.Action_Start_Date) AS PrimeraBD
INTO #cv_oct_bd
FROM #fx_report r
CROSS APPLY (VALUES (CAST(NULLIF(LTRIM(RTRIM(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE((COALESCE(r.Nombre_Resolutor, N'') COLLATE Latin1_General_100_BIN2), NCHAR(8203), N''), NCHAR(8204), N''), NCHAR(8205), N''), NCHAR(65279), N''), NCHAR(160), N' '), NCHAR(9), N' '), NCHAR(10), N' '), NCHAR(13), N' '), N'  ', N' '), N'  ', N' '))), N'') AS nvarchar(301)) COLLATE Latin1_General_100_CI_AI)) n(Resolutor)
WHERE r.Grupo_Resolutor = @grupo AND n.Resolutor IS NOT NULL
GROUP BY n.Resolutor;
CREATE UNIQUE CLUSTERED INDEX ix_cv_bd ON #cv_oct_bd(Resolutor);

-- Semillas por fecha; recuperar historia completa de esos tickets.
SELECT s.Ticket_ID INTO #cv_oct_tickets FROM (
    SELECT r.Ticket_ID COLLATE DATABASE_DEFAULT AS Ticket_ID
    FROM #fx_report r
    WHERE r.Grupo_Resolutor IN (@grupo, @grupo_n1)
      AND r.Action_Start_Date >= @desde AND r.Action_Start_Date < @hasta_exclusiva
      AND (r.Ticket_ID LIKE '100-%' OR r.Ticket_ID LIKE '300-%' OR r.Ticket_ID LIKE '500-%')
    UNION
    SELECT m.Ticket_ID COLLATE DATABASE_DEFAULT
    FROM #fx_manual m
    WHERE m.Grupo_Resolutor IN (@grupo, @grupo_n1)
      AND m.Date_Work_Created >= @desde AND m.Date_Work_Created < @hasta_exclusiva
      AND (m.Ticket_ID LIKE '100-%' OR m.Ticket_ID LIKE '300-%' OR m.Ticket_ID LIKE '500-%')
) s;
CREATE UNIQUE CLUSTERED INDEX ix_cv_tickets ON #cv_oct_tickets(Ticket_ID);

-- Materializar identidad solo una vez por fila de las fuentes.
SELECT r.Report_Time_ID, r.Ticket_ID COLLATE DATABASE_DEFAULT AS Ticket_ID,
       n.Resolutor, NULLIF(LTRIM(RTRIM(r.Proyecto)), N'') COLLATE DATABASE_DEFAULT AS Proyecto,
       r.Action_Start_Date AS Inicio, r.Action_End_Date AS Fin,
       CAST(COALESCE(r.Segundos, r.Horas * 3600) AS decimal(28,8)) AS Segundos
INTO #cv_oct_auto
FROM #fx_report r
JOIN #cv_oct_tickets t ON t.Ticket_ID = r.Ticket_ID COLLATE DATABASE_DEFAULT
CROSS APPLY (VALUES (CAST(NULLIF(LTRIM(RTRIM(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE((COALESCE(r.Nombre_Resolutor, N'') COLLATE Latin1_General_100_BIN2), NCHAR(8203), N''), NCHAR(8204), N''), NCHAR(8205), N''), NCHAR(65279), N''), NCHAR(160), N' '), NCHAR(9), N' '), NCHAR(10), N' '), NCHAR(13), N' '), N'  ', N' '), N'  ', N' '))), N'') AS nvarchar(301)) COLLATE Latin1_General_100_CI_AI)) n(Resolutor)
LEFT JOIN #cv_oct_bd b ON b.Resolutor = n.Resolutor
WHERE r.Grupo_Resolutor = @grupo OR
      (r.Grupo_Resolutor = @grupo_n1 AND b.PrimeraBD < r.Action_Start_Date);
CREATE UNIQUE CLUSTERED INDEX ix_cv_auto_id ON #cv_oct_auto(Report_Time_ID);
CREATE INDEX ix_cv_auto_par ON #cv_oct_auto(Ticket_ID, Resolutor, Inicio);

SELECT m.Actualizacion_ID, m.Ticket_ID COLLATE DATABASE_DEFAULT AS Ticket_ID,
       n.Resolutor, NULLIF(LTRIM(RTRIM(m.Proyecto)), N'') COLLATE DATABASE_DEFAULT AS Proyecto,
       m.Date_Work_Created AS FechaManual,
       CAST(m.work_time_spent_mins * 60 AS decimal(28,8)) AS Segundos
INTO #cv_oct_manual
FROM #fx_manual m
JOIN #cv_oct_tickets t ON t.Ticket_ID = m.Ticket_ID COLLATE DATABASE_DEFAULT
CROSS APPLY (VALUES (CAST(NULLIF(LTRIM(RTRIM(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE((COALESCE(CASE WHEN NULLIF(LTRIM(RTRIM(m.work_by_first_name)), N'') IS NOT NULL AND NULLIF(LTRIM(RTRIM(m.work_by_last_name)), N'') IS NOT NULL THEN CONCAT(LTRIM(RTRIM(m.work_by_first_name)), N' ', LTRIM(RTRIM(m.work_by_last_name))) END, N'') COLLATE Latin1_General_100_BIN2), NCHAR(8203), N''), NCHAR(8204), N''), NCHAR(8205), N''), NCHAR(65279), N''), NCHAR(160), N' '), NCHAR(9), N' '), NCHAR(10), N' '), NCHAR(13), N' '), N'  ', N' '), N'  ', N' '))), N'') AS nvarchar(301)) COLLATE Latin1_General_100_CI_AI)) n(Resolutor)
LEFT JOIN #cv_oct_bd b ON b.Resolutor = n.Resolutor
WHERE m.Date_Work_Created IS NOT NULL AND m.work_time_spent_mins > 0 AND
      (m.Grupo_Resolutor = @grupo OR
       (m.Grupo_Resolutor = @grupo_n1 AND b.PrimeraBD < m.Date_Work_Created));
CREATE UNIQUE CLUSTERED INDEX ix_cv_manual_id ON #cv_oct_manual(Actualizacion_ID);
CREATE INDEX ix_cv_manual_par ON #cv_oct_manual(Ticket_ID, Resolutor);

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
INTO #cv_oct_pairs
FROM #cv_oct_manual m JOIN #cv_oct_auto a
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
CREATE UNIQUE CLUSTERED INDEX ix_cv_pairs ON #cv_oct_pairs(Actualizacion_ID, Orden);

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
INTO #cv_oct_decision
FROM #cv_oct_manual m LEFT JOIN #cv_oct_pairs p
  ON p.Actualizacion_ID=m.Actualizacion_ID AND p.Orden=1;
CREATE INDEX ix_cv_decision_candidato ON #cv_oct_decision(IdCandidato);

-- Cada automático se conserva o se sustituye una sola vez. Los manuales
-- positivos se suman por separado (incluidos los que comparten un candidato).
SELECT e.* INTO #cv_oct_base FROM (
    SELECT CAST('REPORT_TIMES' AS varchar(20)) AS Fuente, a.Report_Time_ID AS Evento_ID,
           a.Ticket_ID, COALESCE(a.Resolutor,N'Sin especificar') AS Resolutor,
           COALESCE(a.Proyecto,N'Sin especificar') AS Proyecto,
           CAST(a.Inicio AS date) AS Dia, a.Segundos
    FROM #cv_oct_auto a
    WHERE a.Segundos >= 0 AND a.Inicio >= @desde AND a.Inicio < @hasta_exclusiva
      AND NOT EXISTS (SELECT 1 FROM #cv_oct_decision m WHERE m.IdCandidato=a.Report_Time_ID)
    UNION ALL
    SELECT 'MANUAL_UPDATES', m.Actualizacion_ID,m.Ticket_ID,COALESCE(m.Resolutor,N'Sin especificar'),
           m.ProyectoEfectivo, m.Dia,m.Segundos
    FROM #cv_oct_decision m WHERE m.Dia >= @desde AND m.Dia < @hasta_exclusiva
) e;


IF (SELECT COUNT(*) FROM #cv_oct_base)<>5 OR NOT EXISTS (SELECT 1 FROM #cv_oct_base WHERE Fuente='MANUAL_UPDATES' AND Evento_ID=101 AND Dia='2026-10-30' AND Segundos=28800) OR NOT EXISTS (SELECT 1 FROM #cv_oct_base WHERE Fuente='REPORT_TIMES' AND Evento_ID=17) THROW 51000,'Fallo independencia del filtro',1;
IF NOT EXISTS (SELECT 1 FROM #cv_oct_base WHERE Fuente='MANUAL_UPDATES' AND Evento_ID=121 AND Dia='2026-10-27' AND Segundos=7200) OR NOT EXISTS (SELECT 1 FROM #cv_oct_base WHERE Fuente='MANUAL_UPDATES' AND Evento_ID=122 AND Dia='2026-10-26' AND Segundos=3600) OR (SELECT SUM(Segundos) FROM #cv_oct_base)<>46906 THROW 51000,'Fallo octubre con manuales de noviembre',1;
SELECT 'OK: octubre aislado'  AS Resultado, SUM(Segundos) AS Segundos FROM #cv_oct_base;
DROP TABLE IF EXISTS #cv_oct_base;
DROP TABLE IF EXISTS #cv_oct_decision;
DROP TABLE IF EXISTS #cv_oct_pairs;
DROP TABLE IF EXISTS #cv_oct_manual;
DROP TABLE IF EXISTS #cv_oct_auto;
DROP TABLE IF EXISTS #cv_oct_tickets;
DROP TABLE IF EXISTS #cv_oct_bd;
DROP TABLE #fx_report; DROP TABLE #fx_manual; SET NOCOUNT OFF;
