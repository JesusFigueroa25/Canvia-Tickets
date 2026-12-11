-- VALIDACIÓN DE SOLO LECTURA: misma categorización y Action_Start_Date.
-- Ejecutar en SSMS contra la base CANVIA. No modifica datos.
DECLARE @Periodo CHAR(7) = '2026-09';
DECLARE @Resolutor NVARCHAR(300) = N'Henry Mendoza Requejo';
DECLARE @Grupo NVARCHAR(150) = N'BASE DE DATOS Y EBS';
DECLARE @TodosProyectos BIT = 1; -- 1 todos; 0 cuatro predeterminados
DECLARE @Inicio DATE = CONVERT(DATE, @Periodo + '-01');
DECLARE @Fin DATE = DATEADD(MONTH, 1, @Inicio);

-- Consulta 1: registros que deberá mostrar el modal.
SELECT Report_Time_ID, Ticket_ID, Ticket_type, Fecha_Creacion,
       Proyecto, Nombre_Resolutor, Prioridad, Descripcion,
       Estado, Motivo, Action_Start_Date, Action_End_Date,
       COALESCE(Segundos, Horas * 3600, 0) AS Segundos,
       Minutos, Horas
FROM dbo.tickets_report_times
WHERE Categorizacion_Nivel_3 = N'Elaboracion Informe Mensual'
  AND Grupo_Resolutor = @Grupo
  AND LTRIM(RTRIM(Nombre_Resolutor)) = @Resolutor
  AND Action_Start_Date >= @Inicio
  AND Action_Start_Date < @Fin
  AND (
    @TodosProyectos = 1 OR
    LTRIM(RTRIM(Proyecto)) IN (
      N'104842 KOMATSU PROY CLOUD DTA CENT',
      N'105811 ASOCIACION DE AFP PROY CLOUD HOST',
      N'103532 SAN MIGUEL FRUIT PROY CLOUD IAAS',
      N'103948 EUROMOTORS PROY CLOUD OUTSOUR'
    )
  )
ORDER BY Action_Start_Date DESC, Report_Time_ID DESC;

-- Consulta 2: indicadores completos del modal (sin paginación).
SELECT COUNT(DISTINCT Ticket_ID) AS tickets_distintos,
       COUNT(*) AS acciones,
       CAST(COALESCE(SUM(Horas), 0) AS DECIMAL(18,2)) AS horas_totales,
       CAST(COALESCE(SUM(COALESCE(Segundos, Horas * 3600, 0)),0) AS DECIMAL(18,2)) AS segundos_totales,
       COUNT(DISTINCT NULLIF(LTRIM(RTRIM(Proyecto)), '')) AS proyectos_distintos,
       COUNT(DISTINCT NULLIF(LTRIM(RTRIM(Nombre_Resolutor)), '')) AS resolutores_distintos
FROM dbo.tickets_report_times
WHERE Categorizacion_Nivel_3 = N'Elaboracion Informe Mensual'
  AND Grupo_Resolutor = @Grupo
  AND LTRIM(RTRIM(Nombre_Resolutor)) = @Resolutor
  AND Action_Start_Date >= @Inicio
  AND Action_Start_Date < @Fin
  AND (
    @TodosProyectos = 1 OR
    LTRIM(RTRIM(Proyecto)) IN (
      N'104842 KOMATSU PROY CLOUD DTA CENT',
      N'105811 ASOCIACION DE AFP PROY CLOUD HOST',
      N'103532 SAN MIGUEL FRUIT PROY CLOUD IAAS',
      N'103948 EUROMOTORS PROY CLOUD OUTSOUR'
    )
  );

-- Resultado esperado de la conciliación manual ya mostrada:
-- Henry / 2026-09 / todos proyectos: 4 acciones, 4.67 h, 16824 s.
-- Para repetir Neil / 2026-09 / cuatro proyectos:
-- @Resolutor = 'Neil Angelo Osorio Alvarez'; @TodosProyectos = 0
-- Esperado: 2 tickets, 4 acciones, 3.81 h, 13723 s.
-- Para Joselito / 2026-12 / todos proyectos:
-- @Resolutor = 'Joselito Vasquez Huamani'; @Periodo = '2026-12'
-- Esperado, según proyecto LA POSITIVA: 5 tickets, 10 acciones, 14.92 h, 53673 s.
-- Para ese caso aplicar además filtro exacto Proyecto =
-- '103855 LA POSITIVA PROY CLOUD GEST TI' en ambas consultas.
