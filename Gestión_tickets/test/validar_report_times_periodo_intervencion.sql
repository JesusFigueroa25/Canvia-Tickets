-- LECTURA: no modifica datos. Ejecutar opcionalmente en SQL Server Management Studio.
-- Validación 1: Henry, acciones de tickets creados en octubre, agrupadas por fecha de acción.
SELECT
    CONVERT(char(7), rt.Action_Start_Date, 126) AS Mes_Intervencion,
    COUNT(*) AS Acciones,
    COUNT(DISTINCT rt.Ticket_ID) AS Tickets_Distintos,
    CAST(SUM(rt.Horas) AS decimal(18,2)) AS Horas
FROM dbo.tickets_report_times rt
WHERE rt.Categorizacion_Nivel_3 = 'Elaboracion Informe Mensual'
  AND rt.Grupo_Resolutor = 'BASE DE DATOS Y EBS'
  AND rt.Nombre_Resolutor = 'Henry Mendoza Requejo'
  AND rt.Fecha_Creacion >= '2026-10-01'
  AND rt.Fecha_Creacion < '2026-11-01'
GROUP BY CONVERT(char(7), rt.Action_Start_Date, 126)
ORDER BY Mes_Intervencion;
-- Subconjunto previamente validado: octubre 5.31 h, noviembre 8.09 h.
-- Nota: Fecha_Creacion aquí SOLO identifica la cohorte de tickets de octubre
-- que investigamos. El mes del resultado se toma de Action_Start_Date.

-- Validación 2: Joselito, informe mensual en diciembre, todos los proyectos.
SELECT
    rt.Ticket_type,
    COUNT(*) AS Acciones,
    COUNT(DISTINCT rt.Ticket_ID) AS Tickets_Distintos,
    CAST(SUM(rt.Horas) AS decimal(18,2)) AS Horas
FROM dbo.tickets_report_times rt
WHERE rt.Categorizacion_Nivel_3 = 'Elaboracion Informe Mensual'
  AND rt.Grupo_Resolutor = 'BASE DE DATOS Y EBS'
  AND rt.Nombre_Resolutor = 'Joselito Vasquez Huamani'
  AND rt.Action_Start_Date >= '2026-12-01'
  AND rt.Action_Start_Date < '2027-01-01'
GROUP BY rt.Ticket_type
ORDER BY rt.Ticket_type;
-- Subconjunto previamente validado: Task Ticket 13.65 h,
-- Service Request 1.27 h, sumando 14.92 h (todos los proyectos).
