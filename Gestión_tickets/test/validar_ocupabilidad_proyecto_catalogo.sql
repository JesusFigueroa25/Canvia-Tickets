-- Solo lectura: validar la clasificación y el JOIN que usa la ocupabilidad.
-- No modifica el catálogo ni intenta reproducir los conteos de ocupabilidad.
SELECT Cliente, Tipo_Cliente, TipoPAM
FROM dbo.project_catalog
WHERE Cliente LIKE N'103855%' OR Cliente LIKE N'106010%'
ORDER BY Cliente;

-- Correspondencia exacta con la normalización del repositorio.
-- Estos conteos son de tickets históricos de la tabla consolidada, no el
-- resultado de las reglas textuales ni las acciones del período.
SELECT
    COALESCE(NULLIF(TRIM(r.Proyecto), N''), N'Sin especificar') AS Proyecto_Normalizado,
    p.Cliente AS Cliente_Catalogo,
    p.Tipo_Cliente,
    p.TipoPAM,
    COUNT(DISTINCT r.Ticket_ID) AS Tickets_Consolidados
FROM dbo.requirement_consolidated r
LEFT JOIN dbo.project_catalog p
    ON p.Cliente = COALESCE(NULLIF(TRIM(r.Proyecto), N''), N'Sin especificar')
WHERE (TRIM(r.Proyecto) LIKE N'103855%' OR TRIM(r.Proyecto) LIKE N'106010%')
  AND TRIM(r.Grupo_Resolutor) = N'BASE DE DATOS Y EBS'
GROUP BY COALESCE(NULLIF(TRIM(r.Proyecto), N''), N'Sin especificar'),
         p.Cliente, p.Tipo_Cliente, p.TipoPAM
ORDER BY Proyecto_Normalizado;
