-- CANVIA | Fase 1 | Diagnostico, sin cambios en tablas persistentes.
-- Ejecutar todo en una ventana SSMS de la BD correcta. No usar GO entre bloques.
SET NOCOUNT ON;
DECLARE @Desde date = '20261201';
DECLARE @Hasta date = '20261213'; -- inclusiva
DECLARE @HastaExclusiva date = DATEADD(day,1,@Hasta);
DECLARE @Grupo nvarchar(150) = N'BASE DE DATOS Y EBS';
DECLARE @GrupoN1 nvarchar(150) = N'N1 Cross Enterprise Data & SAP Platforms';
DECLARE @Prioridad nvarchar(30) = NULL; -- NULL = Todas; o valor real del catalogo
DECLARE @Proyecto nvarchar(200) = NULL; -- NULL = Todos; un proyecto para diagnostico
IF @Desde > @Hasta THROW 50001, 'Desde debe ser menor o igual a Hasta.', 1;
SET @Prioridad = NULLIF(LTRIM(RTRIM(@Prioridad)),N'');
SET @Proyecto = NULLIF(LTRIM(RTRIM(@Proyecto)),N'');
DECLARE @TicketEjemplo varchar(20) = '300-357607';
DECLARE @Pagina int = 1, @Tamano int = 25;
IF @Pagina < 1 OR @Tamano NOT BETWEEN 1 AND 100 THROW 50002, 'Paginacion invalida.', 1;
DROP TABLE IF EXISTS #ex_bd;
DROP TABLE IF EXISTS #ex_original;
DROP TABLE IF EXISTS #ex_filtrado;
DROP TABLE IF EXISTS #ex_tickets;
DROP TABLE IF EXISTS #diag_personal;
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
SELECT Alias COLLATE Latin1_General_100_CI_AI AS Alias, Resolutor COLLATE Latin1_General_100_CI_AI AS Resolutor INTO #diag_personal FROM Personal;
CREATE UNIQUE CLUSTERED INDEX ix_diag_personal ON #diag_personal(Alias);

-- Solo Report Times: se reproduce el historial BD para medir el alcance N1.
SELECT n.Resolutor, MIN(r.Action_Start_Date) AS PrimeraBD
INTO #ex_bd FROM dbo.tickets_report_times r
CROSS APPLY (VALUES (CAST(NULLIF(LTRIM(RTRIM(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE((COALESCE(r.Nombre_Resolutor, N'') COLLATE Latin1_General_100_BIN2), NCHAR(8203), N''), NCHAR(8204), N''), NCHAR(8205), N''), NCHAR(65279), N''), NCHAR(160), N' '), NCHAR(9), N' '), NCHAR(10), N' '), NCHAR(13), N' '), N'  ', N' '), N'  ', N' '))), N'') AS nvarchar(301)) COLLATE Latin1_General_100_CI_AI)) n(Resolutor)
WHERE r.Grupo_Resolutor=@Grupo AND n.Resolutor IS NOT NULL
GROUP BY n.Resolutor;
CREATE UNIQUE CLUSTERED INDEX ix_ex_bd ON #ex_bd(Resolutor);

SELECT r.Report_Time_ID, r.Ticket_ID COLLATE DATABASE_DEFAULT AS Ticket_ID,
       r.Ticket_type,r.Fecha_Creacion,r.Proyecto,r.Categorizacion_Nivel_1,
       r.Categorizacion_Nivel_2,r.Categorizacion_Nivel_3,r.Autor_created,
       r.Grupo_Resolutor,r.Resolutor_Apellido,r.Resolutor_Nombre,r.Nombre_Resolutor,
       r.Prioridad,r.Descripcion,r.Estado,r.Motivo,r.Action_Start_Date,r.Action_End_Date,
       r.Segundos,r.Minutos,r.Horas,
       CAST(COALESCE(r.Segundos,r.Horas*3600) AS decimal(28,8)) AS SegundosCalculo,
       COALESCE(NULLIF(LTRIM(RTRIM(r.Prioridad)),N''),N'Sin especificar') COLLATE DATABASE_DEFAULT AS PrioridadFiltro,
       COALESCE(NULLIF(LTRIM(RTRIM(r.Proyecto)),N''),N'Sin especificar') COLLATE DATABASE_DEFAULT AS ProyectoFiltro,
       n.Resolutor AS ResolutorNormalizado, p.Resolutor AS ResolutorCanonico,
       CASE WHEN r.Grupo_Resolutor=@Grupo OR b.PrimeraBD<r.Action_Start_Date THEN 1 ELSE 0 END AS GrupoElegible,
       CASE WHEN p.Alias IS NOT NULL THEN 1 ELSE 0 END AS Activo
INTO #ex_original
FROM dbo.tickets_report_times r
CROSS APPLY (VALUES (CAST(NULLIF(LTRIM(RTRIM(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE((COALESCE(r.Nombre_Resolutor, N'') COLLATE Latin1_General_100_BIN2), NCHAR(8203), N''), NCHAR(8204), N''), NCHAR(8205), N''), NCHAR(65279), N''), NCHAR(160), N' '), NCHAR(9), N' '), NCHAR(10), N' '), NCHAR(13), N' '), N'  ', N' '), N'  ', N' '))), N'') AS nvarchar(301)) COLLATE Latin1_General_100_CI_AI)) n(Resolutor)
LEFT JOIN #ex_bd b ON b.Resolutor=n.Resolutor
LEFT JOIN #diag_personal p ON p.Alias=n.Resolutor
WHERE r.Grupo_Resolutor IN (@Grupo,@GrupoN1)
  AND r.Action_Start_Date>=@Desde AND r.Action_Start_Date<@HastaExclusiva
  AND (r.Ticket_ID LIKE '100-%' OR r.Ticket_ID LIKE '300-%' OR r.Ticket_ID LIKE '500-%');
CREATE UNIQUE CLUSTERED INDEX ix_ex_original ON #ex_original(Report_Time_ID);

-- E01: catalogo original (antes de seleccionar prioridad/proyecto).
SELECT 'E01' AS Bloque, Grupo_Resolutor, PrioridadFiltro, COUNT_BIG(*) AS Acciones,
       COUNT(DISTINCT Ticket_ID) AS Tickets,
       SUM(CASE WHEN Prioridad IS NULL THEN 1 ELSE 0 END) AS PrioridadNula,
       SUM(CASE WHEN Prioridad IS NOT NULL AND LTRIM(RTRIM(Prioridad))=N'' THEN 1 ELSE 0 END) AS PrioridadVacia,
       CAST(SUM(SegundosCalculo)/3600.0 AS decimal(20,4)) AS Horas
FROM #ex_original GROUP BY Grupo_Resolutor,PrioridadFiltro ORDER BY Grupo_Resolutor,PrioridadFiltro;

-- E02: comparar poblaciones sin alterar el origen. Un ticket puede pertenecer a varios alcances.
SELECT 'E02' AS Bloque, a.Alcance, COUNT_BIG(*) AS Acciones, COUNT(DISTINCT r.Ticket_ID) AS Tickets,
       COUNT(DISTINCT r.ResolutorNormalizado) AS Resolutores,
       CAST(SUM(r.SegundosCalculo)/3600.0 AS decimal(20,4)) AS Horas
FROM #ex_original r
CROSS APPLY (VALUES
 (N'1 BD sin padron', CASE WHEN r.Grupo_Resolutor=@Grupo THEN 1 ELSE 0 END),
 (N'2 BD y N1 sin restriccion historica',1),
 (N'3 BD y N1 elegible sin padron',r.GrupoElegible),
 (N'4 BD y N1 elegible con padron',CASE WHEN r.GrupoElegible=1 AND r.Activo=1 THEN 1 ELSE 0 END)
) a(Alcance,Incluido)
WHERE a.Incluido=1 AND (@Prioridad IS NULL OR r.PrioridadFiltro=@Prioridad)
AND (@Proyecto IS NULL OR r.ProyectoFiltro=@Proyecto)
GROUP BY a.Alcance ORDER BY a.Alcance;

-- Alcance acordado: BD y N1 elegible CON padron activo.
SELECT * INTO #ex_filtrado FROM #ex_original
WHERE GrupoElegible=1 AND Activo=1 AND (@Prioridad IS NULL OR PrioridadFiltro=@Prioridad)
AND (@Proyecto IS NULL OR ProyectoFiltro=@Proyecto);
CREATE UNIQUE CLUSTERED INDEX ix_ex_filtrado ON #ex_filtrado(Ticket_ID,Report_Time_ID);

-- E03: agrupacion y fila representativa determinista. No hacer MAX independiente de metadatos.
;WITH Agregado AS (
 SELECT Ticket_ID, COUNT_BIG(*) AS Total_Intervenciones,
 COUNT(DISTINCT ResolutorCanonico) AS Total_Resolutores,
 SUM(SegundosCalculo) AS Segundos_Totales,
 MIN(Action_Start_Date) AS Primera_Accion, MAX(Action_Start_Date) AS Ultimo_Inicio
 FROM #ex_filtrado GROUP BY Ticket_ID
), Representante AS (
 SELECT f.*,ROW_NUMBER() OVER(PARTITION BY Ticket_ID ORDER BY Action_Start_Date DESC,Report_Time_ID DESC) AS rn
 FROM #ex_filtrado f
)
SELECT a.*,r.Report_Time_ID AS Report_Time_ID_Representante,r.Ticket_type,r.Fecha_Creacion,r.Proyecto,
 r.Categorizacion_Nivel_1,r.Categorizacion_Nivel_2,r.Categorizacion_Nivel_3,r.Autor_created,
 r.Grupo_Resolutor,r.PrioridadFiltro AS Prioridad,r.Descripcion,r.Estado,r.Motivo
INTO #ex_tickets FROM Agregado a JOIN Representante r ON a.Ticket_ID=r.Ticket_ID AND r.rn=1;
CREATE UNIQUE CLUSTERED INDEX ix_ex_tickets ON #ex_tickets(Ticket_ID);
SELECT 'E03' AS Bloque,
 (SELECT COUNT_BIG(*) FROM #ex_filtrado) AS AccionesOrigen,
 (SELECT COUNT_BIG(*) FROM #ex_tickets) AS TicketsAgrupados,
 (SELECT COUNT(DISTINCT Ticket_ID) FROM #ex_filtrado) AS TicketsOrigen,
 COALESCE((SELECT SUM(Total_Intervenciones) FROM #ex_tickets),0) AS AccionesAgrupadas,
 COALESCE((SELECT SUM(SegundosCalculo) FROM #ex_filtrado),0) AS SegundosOrigen,
 COALESCE((SELECT SUM(Segundos_Totales) FROM #ex_tickets),0) AS SegundosAgrupados,
 COALESCE((SELECT SUM(Segundos_Totales) FROM #ex_tickets),0)-COALESCE((SELECT SUM(SegundosCalculo) FROM #ex_filtrado),0) AS DiferenciaSegundos,
 (SELECT COUNT_BIG(*) FROM #ex_filtrado WHERE Segundos IS NULL) AS AccionesConFallback,
 (SELECT COUNT_BIG(*) FROM #ex_filtrado WHERE Minutos IS NULL) AS MinutosNulos,
 (SELECT COUNT_BIG(*) FROM #ex_filtrado WHERE Action_End_Date IS NULL) AS FinNulo,
 CAST(COALESCE((SELECT SUM(SegundosCalculo) FROM #ex_filtrado),0)/3600.0 AS decimal(20,4)) AS HorasCalculadas,
 CAST(COALESCE((SELECT SUM(Horas) FROM #ex_filtrado),0) AS decimal(20,4)) AS SumaHorasOriginales;

-- E04: variaciones de metadatos dentro del conjunto filtrado, incluyendo null/vacio como categoria.
;WITH V AS (
 SELECT Ticket_ID, COUNT_BIG(*) AS Acciones, COUNT(DISTINCT PrioridadFiltro) AS Prioridades,
 COUNT(DISTINCT COALESCE(NULLIF(LTRIM(RTRIM(Estado)),N''),N'<SIN DATO>')) AS Estados,
 COUNT(DISTINCT COALESCE(NULLIF(LTRIM(RTRIM(Descripcion)),N''),N'<SIN DATO>')) AS Descripciones,
 COUNT(DISTINCT COALESCE(NULLIF(LTRIM(RTRIM(Motivo)),N''),N'<SIN DATO>')) AS Motivos,
 COUNT(DISTINCT ProyectoFiltro) AS Proyectos,
 COUNT(DISTINCT ResolutorCanonico) AS Resolutores
 FROM #ex_filtrado GROUP BY Ticket_ID
)
SELECT 'E04' AS Bloque, COUNT_BIG(*) AS Tickets,
 COUNT_BIG(CASE WHEN Acciones>1 THEN 1 END) AS ConVariasAcciones,
 COUNT_BIG(CASE WHEN Prioridades>1 THEN 1 END) AS ConVariasPrioridades,
 COUNT_BIG(CASE WHEN Estados>1 THEN 1 END) AS ConVariosEstados,
 COUNT_BIG(CASE WHEN Descripciones>1 THEN 1 END) AS ConVariasDescripciones,
 COUNT_BIG(CASE WHEN Motivos>1 THEN 1 END) AS ConVariosMotivos,
 COUNT_BIG(CASE WHEN Proyectos>1 THEN 1 END) AS ConVariosProyectos,
 COUNT_BIG(CASE WHEN Resolutores>1 THEN 1 END) AS ConVariosResolutores
FROM V;

-- E05: pagina de tickets (vista reducida de diagnostico; el contrato final incluye todos los metadatos).
SELECT 'E05' AS Bloque,Ticket_ID,Ticket_type,Prioridad,Estado,Total_Intervenciones,Total_Resolutores,
 Segundos_Totales,CAST(Segundos_Totales/60.0 AS decimal(20,2)) AS Minutos_Totales,
 CAST(Segundos_Totales/3600.0 AS decimal(20,2)) AS Horas_Totales, Report_Time_ID_Representante
FROM #ex_tickets ORDER BY Ultimo_Inicio DESC,Ticket_ID ASC
OFFSET (CONVERT(bigint,@Pagina)-1)*@Tamano ROWS FETCH NEXT @Tamano ROWS ONLY;

-- E06: conciliar ejemplo y explicar efecto del padron (si no aparece, revisar fecha/filtros).
SELECT 'E06' AS Bloque,Ticket_ID,COUNT_BIG(*) AS Acciones,COUNT(DISTINCT ResolutorCanonico) AS Resolutores,
 SUM(SegundosCalculo) AS Segundos,CAST(SUM(SegundosCalculo)/60.0 AS decimal(20,2)) AS Minutos,
 CAST(SUM(SegundosCalculo)/3600.0 AS decimal(20,2)) AS Horas,
 SUM(CASE WHEN Activo=1 THEN 1 ELSE 0 END) AS AccionesPadron
FROM #ex_filtrado WHERE Ticket_ID=@TicketEjemplo GROUP BY Ticket_ID;
-- E07: detalle original completo, con campos de diagnostico adicionales. Misma base que E06.
SELECT 'E07' AS Bloque,Report_Time_ID,Ticket_ID,Ticket_type,Fecha_Creacion,Proyecto,
 Categorizacion_Nivel_1,Categorizacion_Nivel_2,Categorizacion_Nivel_3,Autor_created,
 Grupo_Resolutor,Resolutor_Apellido,Resolutor_Nombre,Nombre_Resolutor,Prioridad,Descripcion,Estado,Motivo,
 Action_Start_Date,Action_End_Date,Segundos,Minutos,Horas,SegundosCalculo,Activo
FROM #ex_filtrado WHERE Ticket_ID=@TicketEjemplo ORDER BY Action_Start_Date,Report_Time_ID;

DROP TABLE IF EXISTS #ex_tickets;
DROP TABLE IF EXISTS #ex_filtrado;
DROP TABLE IF EXISTS #ex_original;
DROP TABLE IF EXISTS #ex_bd;
DROP TABLE IF EXISTS #diag_personal;
SET NOCOUNT OFF;
