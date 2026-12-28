"""Lectura exclusiva de Report Times para el nuevo motor (PRD 14).

No consulta ni presupone propietarios, tareas padre o consolidados. Se
conserva el intervalo original; el recorte y la identidad son responsabilidad
del motor Python. No traer Descripcion masivamente: el detalle podrá leerla
por Report_Time_ID mediante obtener_evidencias_por_ids en la integración.
"""
from datetime import date
from app.services.tickets_parallel_periods import rango_fechas

SQL_ACCIONES_PARALELAS = """
SELECT
    Report_Time_ID,
    Ticket_ID,
    Ticket_type,
    Nombre_Resolutor,
    Grupo_Resolutor,
    Action_Start_Date,
    Action_End_Date,
    Proyecto,
    Prioridad,
    Estado,
    Motivo
FROM dbo.tickets_report_times
WHERE Ticket_type IN (N'Incident', N'Service Request', N'Task Ticket')
  AND Action_End_Date > Action_Start_Date
  AND Action_Start_Date < :hasta_exclusiva
  AND Action_End_Date > :desde
  AND NULLIF(LTRIM(RTRIM(Nombre_Resolutor)), N'') IS NOT NULL
  AND NULLIF(LTRIM(RTRIM(Ticket_ID)), '') IS NOT NULL
  AND (:grupo IS NULL OR Grupo_Resolutor = :grupo)
"""


def leer_acciones_paralelas(db, desde: date, hasta: date, grupo: str | None):
    """Entrega mappings por lotes iterables, sin realizar commit ni escrituras.

    db puede ser una Session o Connection SQLAlchemy del SQL Server existente.
    La consulta debe consumirse por completo antes de cerrar esa conexión.
    """
    from sqlalchemy import text

    inicio, fin = rango_fechas(desde, hasta)
    result = db.execute(text(SQL_ACCIONES_PARALELAS), {
        "desde": inicio, "hasta_exclusiva": fin, "grupo": grupo,
    })
    try:
        for fila in result.mappings():
            yield dict(fila)
    finally:
        result.close()
