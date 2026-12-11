-- CANVIA: Validación SOLO LECTURA de matrices mensuales SIN PAGINACIÓN.
-- Ejecutar en SSMS. NO inserta, actualiza ni elimina registros.
-- Los totales por mes usan Action_Start_Date, igual que el backend.
DECLARE @Desde DATETIME2 = '2026-01-01';
DECLARE @HastaExclusivo DATETIME2 = '2027-01-01';
DECLARE @Grupo NVARCHAR(150) = N'BASE DE DATOS Y EBS';

;WITH BASE AS (
    SELECT
        Ticket_ID,
        NULLIF(LTRIM(RTRIM(Nombre_Resolutor)), N'') AS Resolutor,
        NULLIF(LTRIM(RTRIM(Proyecto)), N'') AS Proyecto,
        DATEFROMPARTS(YEAR(Action_Start_Date), MONTH(Action_Start_Date), 1) AS Mes,
        COALESCE(Segundos, Horas * 3600, 0) AS Segundos,
        Horas
    FROM dbo.tickets_report_times
    WHERE Categorizacion_Nivel_3 = N'Elaboracion Informe Mensual'
      AND Grupo_Resolutor = @Grupo
      AND Action_Start_Date >= @Desde
      AND Action_Start_Date < @HastaExclusivo
), MAT_RESOLUTOR AS (
    SELECT COALESCE(Resolutor, N'Sin especificar') AS Entidad, Mes,
           COUNT(DISTINCT Ticket_ID) AS Tickets,
           COUNT(*) AS Acciones,
           SUM(Segundos) AS Segundos,
           SUM(Horas) AS Horas
    FROM BASE
    GROUP BY COALESCE(Resolutor, N'Sin especificar'), Mes
), MAT_PROYECTO AS (
    SELECT COALESCE(Proyecto, N'Sin especificar') AS Entidad, Mes,
           COUNT(DISTINCT Ticket_ID) AS Tickets,
           COUNT(*) AS Acciones,
           SUM(Segundos) AS Segundos,
           SUM(Horas) AS Horas
    FROM BASE
    GROUP BY COALESCE(Proyecto, N'Sin especificar'), Mes
)
SELECT 'RESOLUTORES' AS Dimension, COUNT(*) AS RegistrosMensuales,
       COUNT(DISTINCT Entidad) AS Entidades,
       MIN(Mes) AS PrimerMes, MAX(Mes) AS UltimoMes,
       SUM(Acciones) AS Acciones, SUM(Segundos) AS Segundos,
       CAST(SUM(Horas) AS DECIMAL(18,2)) AS Horas
FROM MAT_RESOLUTOR
UNION ALL
SELECT 'PROYECTOS', COUNT(*), COUNT(DISTINCT Entidad),
       MIN(Mes), MAX(Mes), SUM(Acciones), SUM(Segundos),
       CAST(SUM(Horas) AS DECIMAL(18,2))
FROM MAT_PROYECTO;

-- Validación por mes, útil para comparar con TOTAL VISIBLE sin búsqueda local.
SELECT
    CONVERT(CHAR(7), Action_Start_Date, 120) AS Periodo,
    COUNT(*) AS Acciones,
    CAST(SUM(COALESCE(Segundos, Horas * 3600, 0)) AS DECIMAL(18,2)) AS Segundos,
    CAST(SUM(Horas) AS DECIMAL(18,2)) AS Horas
FROM dbo.tickets_report_times
WHERE Categorizacion_Nivel_3 = N'Elaboracion Informe Mensual'
  AND Grupo_Resolutor = @Grupo
  AND Action_Start_Date >= @Desde
  AND Action_Start_Date < @HastaExclusivo
GROUP BY CONVERT(CHAR(7), Action_Start_Date, 120)
ORDER BY Periodo;
