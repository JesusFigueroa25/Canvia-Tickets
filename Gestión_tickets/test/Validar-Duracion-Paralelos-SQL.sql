/*
CANVIA - Validacion ilustrativa de union de coincidencias temporales.
Solo lectura. Ejemplo conocido con Neil Angelo Osorio Alvarez, 15/05/2026.
Conjunto deliberadamente limitado a tres Report_Time_ID, NO representa el
resultado anual de /paralelos-resolutores-duracion para el resolutor.
Esperado si los tres registros siguen iguales: 3 cruces no dirigidos,
1 periodo unico (16:01:42 - 17:38:45), 5823 segundos.
*/
SET NOCOUNT ON;
DECLARE @Desde datetime2(0) = '2026-05-15T00:00:00';
DECLARE @Hasta datetime2(0) = '2026-05-16T00:00:00';

WITH Base AS (
    SELECT Report_Time_ID, Ticket_ID, Nombre_Resolutor,
           CASE WHEN Action_Start_Date < @Desde THEN @Desde ELSE Action_Start_Date END AS Inicio,
           CASE WHEN Action_End_Date > @Hasta THEN @Hasta ELSE Action_End_Date END AS Fin
    FROM dbo.tickets_report_times
    WHERE Report_Time_ID IN (26699, 11782, 11934)
      AND Nombre_Resolutor = N'Neil Angelo Osorio Alvarez'
      AND Grupo_Resolutor = N'BASE DE DATOS Y EBS'
      AND Action_Start_Date < @Hasta AND Action_End_Date > @Desde
      AND Action_End_Date > Action_Start_Date
),
Cruces AS (
    SELECT a.Ticket_ID AS Ticket_A, b.Ticket_ID AS Ticket_B,
           CASE WHEN a.Inicio > b.Inicio THEN a.Inicio ELSE b.Inicio END AS Inicio,
           CASE WHEN a.Fin < b.Fin THEN a.Fin ELSE b.Fin END AS Fin
    FROM Base a
    JOIN Base b ON a.Report_Time_ID < b.Report_Time_ID
               AND a.Nombre_Resolutor = b.Nombre_Resolutor
               AND a.Ticket_ID <> b.Ticket_ID
               AND a.Inicio < b.Fin AND b.Inicio < a.Fin
),
Ordenados AS (
    SELECT *,
           MAX(Fin) OVER (ORDER BY Inicio, Fin ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) AS Fin_Anterior
    FROM Cruces
),
Marcados AS (
    SELECT *, CASE WHEN Fin_Anterior IS NULL OR Inicio > Fin_Anterior THEN 1 ELSE 0 END AS Nueva_Isla
    FROM Ordenados
),
Agrupados AS (
    SELECT *, SUM(Nueva_Isla) OVER (ORDER BY Inicio, Fin ROWS UNBOUNDED PRECEDING) AS Isla
    FROM Marcados
),
Periodos AS (
    SELECT Isla, MIN(Inicio) AS Inicio, MAX(Fin) AS Fin
    FROM Agrupados GROUP BY Isla
)
SELECT (SELECT COUNT(*) FROM Cruces) AS Coincidencias_Sin_Direccion,
       COUNT(*) AS Periodos_Unicos,
       MIN(Inicio) AS Primera_Coincidencia,
       MAX(Fin) AS Ultima_Coincidencia,
       COALESCE(SUM(DATEDIFF_BIG(SECOND, Inicio, Fin)), 0) AS Segundos_Sin_Duplicar
FROM Periodos;
