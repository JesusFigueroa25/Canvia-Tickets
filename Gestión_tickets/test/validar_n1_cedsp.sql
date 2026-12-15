/* N1 CEDSP — contraste independiente de los seis endpoints.
   Ejecutar en SSMS conectado a la BD CANVIA, todo el script en una sesión.
   Solo SELECT sobre tablas oficiales. Tablas temporales en tempdb.
   Cambiar los parámetros iniciales para probar filtros. No hay DML permanente.
   Línea base de la fase 1: importación 2026-12-14, 8,390 tickets,
   9,811 intervenciones, 37,935,321 segundos, 11 resolutores, 60 proyectos.
   Si hay nuevas importaciones, comparar API y SQL del mismo instante,
   no exigir que coincida con la línea base histórica.
*/
SET NOCOUNT ON;

DECLARE @Desde date = NULL; -- NULL: primer día del primer mes del equipo
DECLARE @Hasta date = NULL; -- NULL: última intervención del equipo
DECLARE @SAP bit = 1;
DECLARE @BD bit = 1;
DECLARE @ResolutorID int = NULL; -- solo explorador, ejemplo 11
DECLARE @PeriodoExplorador char(7) = NULL; -- ejemplo '2026-10'
DECLARE @BuscarTicket varchar(20) = '';
DECLARE @Pagina int = 1;
DECLARE @Tamano int = 25;

IF @SAP = 0 AND @BD = 0 THROW 50001, 'Seleccione al menos una torre.', 1;
IF @Pagina NOT BETWEEN 1 AND 100000 OR @Tamano NOT BETWEEN 1 AND 100
    THROW 50002, 'Paginación inválida.', 1;

DROP TABLE IF EXISTS #N1Catalogo;
DROP TABLE IF EXISTS #N1ProyectosFiltro;
DROP TABLE IF EXISTS #N1;
DROP TABLE IF EXISTS #N1Meses;
DROP TABLE IF EXISTS #N1Mensual;
DROP TABLE IF EXISTS #N1Resolver;
DROP TABLE IF EXISTS #N1Proyecto;
DROP TABLE IF EXISTS #N1Explorador;

CREATE TABLE #N1Catalogo (
    ID int PRIMARY KEY,
    Nombre nvarchar(300) COLLATE Latin1_General_100_CI_AI NOT NULL UNIQUE,
    Torre nvarchar(150) COLLATE DATABASE_DEFAULT NOT NULL
);
INSERT INTO #N1Catalogo VALUES
(1,N'Carlos Esteban Vega Moreno',N'APLICACIONES SAP'),
(2,N'John Cristopher Rojas Rivera',N'APLICACIONES SAP'),
(3,N'Leighton Hassler Campos Ricaldi',N'APLICACIONES SAP'),
(4,N'Cesar Antonio Quispe Reyes',N'APLICACIONES SAP'),
(5,N'David Mallqui Zavaleta',N'APLICACIONES SAP'),
(6,N'Alvaro Yañez Ponce',N'APLICACIONES SAP'),
(7,N'Pedro Tello Rosales',N'BASE DE DATOS Y EBS'),
(8,N'Lisandro Reyes Cruz',N'BASE DE DATOS Y EBS'),
(9,N'Henry Mendoza Requejo',N'BASE DE DATOS Y EBS'),
(10,N'Estefany Santiago Rabines',N'BASE DE DATOS Y EBS'),
(11,N'Nemberk Jesús Jara Figueroa',N'BASE DE DATOS Y EBS');

CREATE TABLE #N1ProyectosFiltro (
    Proyecto nvarchar(200) COLLATE DATABASE_DEFAULT NOT NULL PRIMARY KEY
);
-- Sin filas = todos los proyectos. Usar nombre completo, no prefijo numérico.
-- INSERT INTO #N1ProyectosFiltro VALUES (N'103855 LA POSITIVA PROY CLOUD GEST TI');

DECLARE @Min date, @Max date, @DesdeDefault date, @HastaDefault date;
SELECT @Min=CONVERT(date,MIN(t.Action_Start_Date)),
       @Max=CONVERT(date,MAX(t.Action_Start_Date))
FROM dbo.tickets_report_times t
JOIN #N1Catalogo c ON LTRIM(RTRIM(t.Nombre_Resolutor)) COLLATE Latin1_General_100_CI_AI=c.Nombre;
SET @DesdeDefault=DATEFROMPARTS(YEAR(@Min),MONTH(@Min),1);
SET @HastaDefault=@Max;
IF @Desde IS NOT NULL AND @Hasta IS NOT NULL AND @Desde > @Hasta
    THROW 50003, 'Rango invertido.', 1;
DECLARE @DesdeExplicito bit=CASE WHEN @Desde IS NOT NULL THEN 1 ELSE 0 END;
SET @Desde=COALESCE(@Desde,@DesdeDefault,@Hasta);
SET @Hasta=COALESCE(@Hasta,@HastaDefault,@Desde);
IF @Desde > @Hasta
BEGIN
    IF @DesdeExplicito=1 SET @Hasta=@Desde;
    ELSE SET @Desde=@Hasta;
END;
IF @Hasta='9999-12-31' THROW 50004, 'Hasta debe permitir calcular el día siguiente.', 1;
IF DATEDIFF(month,@Desde,@Hasta)+1>120 THROW 50005, 'Máximo 120 meses.', 1;
DECLARE @HastaExclusivo date=DATEADD(day,1,@Hasta);

-- 01. Filtros: opciones de proyectos según fechas y torres, sin filtro de proyecto.
SELECT @Min AS Fecha_Min,@Max AS Fecha_Max,@DesdeDefault AS Desde_Predeterminado,
       @HastaDefault AS Hasta_Predeterminado,@Desde AS Desde,@Hasta AS Hasta;
SELECT * FROM #N1Catalogo WHERE (ID<=6 AND @SAP=1) OR (ID>=7 AND @BD=1) ORDER BY ID;
;WITH Opciones AS (
    SELECT COALESCE(NULLIF(LTRIM(RTRIM(t.Proyecto)),N''),N'Sin especificar') AS Proyecto
    FROM dbo.tickets_report_times t
    JOIN #N1Catalogo c ON LTRIM(RTRIM(t.Nombre_Resolutor)) COLLATE Latin1_General_100_CI_AI=c.Nombre
    WHERE ((c.ID<=6 AND @SAP=1) OR (c.ID>=7 AND @BD=1))
      AND (@Desde IS NULL OR t.Action_Start_Date>=@Desde)
      AND (@Hasta IS NULL OR t.Action_Start_Date<@HastaExclusivo)
), Canon AS (
    SELECT MIN(Proyecto COLLATE Latin1_General_100_BIN2) OVER(PARTITION BY Proyecto) AS Proyecto
    FROM Opciones
)
SELECT DISTINCT Proyecto FROM Canon ORDER BY Proyecto;

-- Base común. Mantiene grupo original y tiempos originales para auditoría.
SELECT t.Report_Time_ID,t.Ticket_ID,t.Ticket_type,t.Fecha_Creacion,
       t.Proyecto AS Proyecto_Original,p.Proyecto,t.Grupo_Resolutor,t.Nombre_Resolutor,
       t.Autor_created,t.Categorizacion_Nivel_1,t.Categorizacion_Nivel_2,t.Categorizacion_Nivel_3,
       t.Prioridad,t.Descripcion,t.Estado,t.Motivo,t.Action_Start_Date,t.Action_End_Date,
       t.Segundos AS Segundos_Originales,t.Minutos AS Minutos_Originales,t.Horas AS Horas_Originales,
       t.Evento_Clave,c.ID AS Resolutor_ID,c.Nombre AS Resolutor_Catalogo,c.Torre AS Torre_Operativa,
       CONVERT(char(7),t.Action_Start_Date,120) AS Periodo,
       CAST(COALESCE(t.Segundos,t.Horas*3600,0) AS decimal(28,4)) AS Segundos_Efectivos
INTO #N1
FROM dbo.tickets_report_times t
JOIN #N1Catalogo c ON LTRIM(RTRIM(t.Nombre_Resolutor)) COLLATE Latin1_General_100_CI_AI=c.Nombre
CROSS APPLY (VALUES(COALESCE(NULLIF(LTRIM(RTRIM(t.Proyecto)),N''),N'Sin especificar'))) p(Proyecto)
WHERE ((c.ID<=6 AND @SAP=1) OR (c.ID>=7 AND @BD=1))
  AND (@Desde IS NULL OR t.Action_Start_Date>=@Desde)
  AND (@Hasta IS NULL OR t.Action_Start_Date<@HastaExclusivo)
  AND (NOT EXISTS(SELECT 1 FROM #N1ProyectosFiltro)
       OR EXISTS(SELECT 1 FROM #N1ProyectosFiltro f WHERE f.Proyecto=p.Proyecto));

CREATE TABLE #N1Meses (Periodo char(7) COLLATE DATABASE_DEFAULT PRIMARY KEY);
IF @Desde IS NOT NULL AND @Hasta IS NOT NULL
BEGIN
    DECLARE @Mes date=DATEFROMPARTS(YEAR(@Desde),MONTH(@Desde),1);
    DECLARE @UltimoMes date=DATEFROMPARTS(YEAR(@Hasta),MONTH(@Hasta),1);
    WHILE @Mes<=@UltimoMes
    BEGIN
        INSERT INTO #N1Meses VALUES(CONVERT(char(7),@Mes,120));
        IF @Mes=@UltimoMes BREAK;
        SET @Mes=DATEADD(month,1,@Mes);
    END;
END;

SELECT Periodo,COUNT(DISTINCT Ticket_ID) AS Tickets,COUNT_BIG(*) AS Acciones,
       SUM(Segundos_Efectivos) AS Segundos,COUNT(DISTINCT Resolutor_ID) AS Resolutores,
       COUNT(DISTINCT Proyecto) AS Proyectos
INTO #N1Mensual FROM #N1 GROUP BY Periodo;

-- 02. KPIs oficiales; meses activos, no meses de calendario vacíos.
;WITH T AS (
    SELECT COUNT(DISTINCT Ticket_ID) AS Tickets,COUNT_BIG(*) AS Acciones,
           COALESCE(SUM(Segundos_Efectivos),0) AS Segundos,
           COUNT(DISTINCT Resolutor_ID) AS Resolutores,COUNT(DISTINCT Proyecto) AS Proyectos
    FROM #N1
), M AS (
    SELECT COUNT(*) AS Meses,COALESCE(SUM(Tickets),0) AS Acumulados FROM #N1Mensual
)
SELECT T.Tickets AS Total_Tickets,T.Segundos AS Segundos_Totales,
       CAST(T.Segundos/3600.0 AS decimal(24,4)) AS Horas_Totales,T.Resolutores AS Total_Resolutores,
       CAST(COALESCE(T.Segundos/3600.0/NULLIF(M.Meses,0),0) AS decimal(24,4)) AS Promedio_Horas,
       CAST(COALESCE(M.Acumulados*1.0/NULLIF(M.Meses,0),0) AS decimal(24,4)) AS Promedio_Tickets,
       T.Acciones AS Total_Intervenciones,T.Proyectos AS Total_Proyectos,
       M.Meses AS Meses_Con_Actividad,M.Acumulados AS Tickets_Acumulados_Mes
FROM T CROSS JOIN M;

-- 03. Volumen mensual: incluye meses en cero.
SELECT c.Periodo,COALESCE(m.Tickets,0) AS Tickets,COALESCE(m.Acciones,0) AS Acciones,
       COALESCE(m.Segundos,0) AS Segundos,
       CAST(COALESCE(m.Segundos,0)/3600.0 AS decimal(24,4)) AS Horas,
       COALESCE(m.Resolutores,0) AS Resolutores,COALESCE(m.Proyectos,0) AS Proyectos
FROM #N1Meses c LEFT JOIN #N1Mensual m ON c.Periodo=m.Periodo ORDER BY c.Periodo;

-- 04. Matriz por resolutor y totales independientes.
SELECT Resolutor_ID,Periodo,COUNT(DISTINCT Ticket_ID) AS Tickets,COUNT_BIG(*) AS Acciones,
       SUM(Segundos_Efectivos) AS Segundos
INTO #N1Resolver FROM #N1 GROUP BY Resolutor_ID,Periodo;
SELECT c.ID,c.Nombre,c.Torre,m.Periodo,COALESCE(r.Tickets,0) AS Tickets,
       COALESCE(r.Acciones,0) AS Acciones,COALESCE(r.Segundos,0) AS Segundos,
       CAST(COALESCE(r.Segundos,0)/3600.0 AS decimal(24,4)) AS Horas
FROM #N1Catalogo c CROSS JOIN #N1Meses m
LEFT JOIN #N1Resolver r ON r.Resolutor_ID=c.ID AND r.Periodo=m.Periodo
WHERE (c.ID<=6 AND @SAP=1) OR (c.ID>=7 AND @BD=1)
ORDER BY c.ID,m.Periodo;
SELECT c.ID,c.Nombre,COUNT(DISTINCT n.Ticket_ID) AS Tickets_Unicos_Periodo,
       COUNT_BIG(n.Report_Time_ID) AS Acciones,COALESCE(SUM(n.Segundos_Efectivos),0) AS Segundos
FROM #N1Catalogo c LEFT JOIN #N1 n ON n.Resolutor_ID=c.ID
WHERE (c.ID<=6 AND @SAP=1) OR (c.ID>=7 AND @BD=1)
GROUP BY c.ID,c.Nombre ORDER BY c.ID;

-- 05. Matriz por proyecto: agrupación por nombre completo según collation BD.
;WITH Canon AS (
    SELECT *,MIN(Proyecto COLLATE Latin1_General_100_BIN2) OVER(PARTITION BY Proyecto) AS Proyecto_Canonico
    FROM #N1
)
SELECT Proyecto_Canonico AS Proyecto,Periodo,COUNT(DISTINCT Ticket_ID) AS Tickets,
       COUNT_BIG(*) AS Acciones,SUM(Segundos_Efectivos) AS Segundos
INTO #N1Proyecto FROM Canon GROUP BY Proyecto_Canonico,Periodo;
SELECT p.Proyecto,m.Periodo,COALESCE(r.Tickets,0) AS Tickets,
       COALESCE(r.Acciones,0) AS Acciones,COALESCE(r.Segundos,0) AS Segundos,
       CAST(COALESCE(r.Segundos,0)/3600.0 AS decimal(24,4)) AS Horas
FROM (SELECT DISTINCT Proyecto FROM #N1Proyecto) p CROSS JOIN #N1Meses m
LEFT JOIN #N1Proyecto r ON r.Proyecto=p.Proyecto AND r.Periodo=m.Periodo
ORDER BY p.Proyecto,m.Periodo;
;WITH Canon AS (
    SELECT *,MIN(Proyecto COLLATE Latin1_General_100_BIN2) OVER(PARTITION BY Proyecto) AS Proyecto_Canonico
    FROM #N1
)
SELECT Proyecto_Canonico AS Proyecto,COUNT(DISTINCT Ticket_ID) AS Tickets_Unicos_Periodo,
       COUNT_BIG(*) AS Acciones,SUM(Segundos_Efectivos) AS Segundos
FROM Canon GROUP BY Proyecto_Canonico ORDER BY Segundos DESC,Proyecto;

-- 06. Explorador: filtros locales adicionales, resumen antes de paginar.
IF @ResolutorID IS NOT NULL AND NOT EXISTS(
    SELECT 1 FROM #N1Catalogo WHERE ID=@ResolutorID AND ((ID<=6 AND @SAP=1) OR (ID>=7 AND @BD=1)))
    THROW 50006, 'Resolutor fuera del catálogo o de las torres seleccionadas.', 1;
IF @PeriodoExplorador IS NOT NULL AND TRY_CONVERT(date,@PeriodoExplorador+'-01',23) IS NULL
    THROW 50007, 'Período inválido.', 1;
SELECT * INTO #N1Explorador FROM #N1
WHERE (@ResolutorID IS NULL OR Resolutor_ID=@ResolutorID)
  AND (@PeriodoExplorador IS NULL OR Periodo=@PeriodoExplorador)
  AND (LTRIM(RTRIM(@BuscarTicket))='' OR CHARINDEX(LTRIM(RTRIM(@BuscarTicket)),Ticket_ID)>0);
SELECT COUNT(DISTINCT Ticket_ID) AS Tickets,COUNT_BIG(*) AS Total_Intervenciones,
       COALESCE(SUM(Segundos_Efectivos),0) AS Segundos,
       CAST(COALESCE(SUM(Segundos_Efectivos),0)/3600.0 AS decimal(24,4)) AS Horas
FROM #N1Explorador;
SELECT Report_Time_ID,Ticket_ID,Ticket_type,Proyecto_Original,Proyecto,Resolutor_ID,Resolutor_Catalogo,
       Nombre_Resolutor,Torre_Operativa,Grupo_Resolutor,Autor_created,Fecha_Creacion,
       Action_Start_Date,Action_End_Date,Segundos_Originales,Minutos_Originales,Horas_Originales,
       Segundos_Efectivos,CAST(Segundos_Efectivos/60.0 AS decimal(24,6)) AS Minutos_Calculados,
       CAST(Segundos_Efectivos/3600.0 AS decimal(24,8)) AS Horas_Calculadas
FROM #N1Explorador ORDER BY Action_Start_Date DESC,Report_Time_ID DESC
OFFSET (@Pagina-1)*@Tamano ROWS FETCH NEXT @Tamano ROWS ONLY;

-- 07. Reconciliación independiente (diferencias esperadas = 0).
SELECT (SELECT COUNT_BIG(*) FROM #N1) AS Acciones_Base,
       (SELECT COALESCE(SUM(Acciones),0) FROM #N1Mensual) AS Acciones_Mes,
       (SELECT COALESCE(SUM(Acciones),0) FROM #N1Resolver) AS Acciones_Resolutor,
       (SELECT COALESCE(SUM(Acciones),0) FROM #N1Proyecto) AS Acciones_Proyecto,
       (SELECT COALESCE(SUM(Segundos_Efectivos),0) FROM #N1) AS Segundos_Base,
       (SELECT COALESCE(SUM(Segundos),0) FROM #N1Mensual) AS Segundos_Mes,
       (SELECT COALESCE(SUM(Segundos),0) FROM #N1Resolver) AS Segundos_Resolutor,
       (SELECT COALESCE(SUM(Segundos),0) FROM #N1Proyecto) AS Segundos_Proyecto,
       (SELECT COUNT(DISTINCT Ticket_ID) FROM #N1) AS Tickets_Unicos_Global,
       (SELECT COALESCE(SUM(Tickets),0) FROM #N1Mensual) AS Tickets_Acumulados_Mes,
       (SELECT COALESCE(SUM(Tickets),0) FROM #N1Resolver) AS Tickets_Acumulados_Resolutor_Mes,
       (SELECT COALESCE(SUM(Tickets),0) FROM #N1Proyecto) AS Tickets_Acumulados_Proyecto_Mes;

SELECT m.Periodo,m.Acciones AS Acciones_Mes,r.Acciones AS Acciones_Resolutor,p.Acciones AS Acciones_Proyecto,
       m.Segundos AS Segundos_Mes,r.Segundos AS Segundos_Resolutor,p.Segundos AS Segundos_Proyecto
FROM #N1Mensual m
JOIN (SELECT Periodo,SUM(Acciones) AS Acciones,SUM(Segundos) AS Segundos FROM #N1Resolver GROUP BY Periodo) r ON r.Periodo=m.Periodo
JOIN (SELECT Periodo,SUM(Acciones) AS Acciones,SUM(Segundos) AS Segundos FROM #N1Proyecto GROUP BY Periodo) p ON p.Periodo=m.Periodo
WHERE m.Acciones<>r.Acciones OR m.Acciones<>p.Acciones OR m.Segundos<>r.Segundos OR m.Segundos<>p.Segundos;

SELECT COUNT_BIG(*)-COUNT(DISTINCT Evento_Clave) AS Eventos_Duplicados,
       SUM(CASE WHEN Horas_Originales=0 AND Segundos_Efectivos>0 THEN 1 ELSE 0 END) AS Horas_Cero_Con_Segundos,
       SUM(CASE WHEN Segundos_Efectivos>86400 THEN 1 ELSE 0 END) AS Intervenciones_Mayores_24h
FROM #N1;

-- 08. Control histórico informativo. Solo para el rango y filtros originales.
IF @Desde='2026-01-01' AND @Hasta='2026-12-13' AND @SAP=1 AND @BD=1
   AND NOT EXISTS(SELECT 1 FROM #N1ProyectosFiltro)
BEGIN
    SELECT COUNT(DISTINCT Ticket_ID)-8390 AS Delta_Tickets,
           COUNT_BIG(*)-9811 AS Delta_Intervenciones,
           COALESCE(SUM(Segundos_Efectivos),0)-37935321 AS Delta_Segundos,
           COUNT(DISTINCT Resolutor_ID)-11 AS Delta_Resolutores,
           COUNT(DISTINCT Proyecto)-60 AS Delta_Proyectos
    FROM #N1;
END;
