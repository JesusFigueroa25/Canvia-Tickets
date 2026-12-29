"""Detalle diario de la matriz: reutiliza la conciliación semanal sin alterarla."""
from datetime import date, timedelta
from sqlalchemy import bindparam, text
from sqlalchemy.orm import Session
from app.repositories import tickets_ocupabilidad_sql as motor

_TEMP = "DROP TABLE IF EXISTS #cv_dd_eventos;\n"


def validar_contexto(filtros, resolutor, dia, semana_desde):
    if not resolutor.strip() or len(resolutor.strip()) > 301:
        raise ValueError("Resolutor inválido")
    if not motor.FECHA_MIN <= semana_desde < motor.FECHA_MAX_EXCLUSIVA or semana_desde.weekday() != 0:
        raise ValueError("semana_desde debe ser un lunes entre 1900 y 2099")
    if not semana_desde <= dia < semana_desde + timedelta(days=7):
        raise ValueError("El día debe pertenecer a la semana seleccionada")
    desde, hasta = motor.limites(filtros, semana_desde=semana_desde)
    if not desde <= dia < hasta:
        raise ValueError("El día está fuera del rango efectivo de la matriz")
    return desde, hasta


def construir_consulta(*, con_proyectos=False, con_prioridad=False, con_estados=False):
    # El día y el nombre se aplican DESPUÉS del motor, nunca a las semillas.
    base = motor._base_personal(con_proyectos, con_prioridad=con_prioridad, incluir_prioridad=True, con_estados=con_estados, incluir_estado=True)
    return motor._preparar() + "\n" + _TEMP + ";" + base + r"""
SELECT b.Fuente, b.Evento_ID, b.Ticket_ID, b.Resolutor, b.Proyecto, b.Dia,
       b.Segundos, b.Prioridad,
       COALESCE(r.Ticket_type,m.Ticket_type) COLLATE DATABASE_DEFAULT AS Ticket_type,
       b.Estado AS Estado,
       COALESCE(r.Grupo_Resolutor,m.Grupo_Resolutor) COLLATE DATABASE_DEFAULT AS Grupo_Resolutor,
       r.Descripcion AS Descripcion,
       m.work_description AS Descripcion_Manual,
       CASE WHEN b.Fuente='REPORT_TIMES' THEN r.Report_Time_ID ELSE d.IdCandidato END AS Report_Time_ID_Referencia,
       m.Actualizacion_ID,
       r.Action_Start_Date AS Inicio_Automatico_Referencia,
       r.Action_End_Date AS Fin_Automatico_Referencia,
       m.Date_Work_Created AS Fecha_Registro_Manual,
       m.work_time_spent_mins AS Minutos_Manual_Original,
       r.Segundos AS Segundos_Automaticos_Originales,
       CASE WHEN b.Fuente='REPORT_TIMES' THEN r.Action_Start_Date ELSE m.Date_Work_Created END AS Fecha_Registro,
       CASE WHEN b.Fuente='REPORT_TIMES' THEN r.Action_End_Date ELSE NULL END AS Fin_Accion_Registrado,
       CASE WHEN b.Fuente='REPORT_TIMES' THEN 'AUTOMATICA'
            WHEN d.IdCandidato IS NULL THEN 'MANUAL_AUTONOMA' ELSE 'MANUAL_REGULARIZADA' END AS Tipo_Evento
INTO #cv_dd_eventos
FROM Base b
LEFT JOIN #cv_oc_decision d ON b.Fuente='MANUAL_UPDATES' AND b.Evento_ID=d.Actualizacion_ID
LEFT JOIN dbo.tickets_manual_updates m ON b.Fuente='MANUAL_UPDATES' AND b.Evento_ID=m.Actualizacion_ID
LEFT JOIN dbo.tickets_report_times r ON r.Report_Time_ID=CASE WHEN b.Fuente='REPORT_TIMES' THEN b.Evento_ID ELSE d.IdCandidato END
WHERE b.Resolutor=CAST(:resolutor AS nvarchar(301)) COLLATE Latin1_General_100_CI_AI AND b.Dia=:dia;
CREATE UNIQUE CLUSTERED INDEX ix_cv_dd_evento ON #cv_dd_eventos(Fuente,Evento_ID);
;WITH Filtrada AS (
    SELECT * FROM #cv_dd_eventos
    WHERE CHARINDEX(:buscar_ticket,Ticket_ID)>0 OR :buscar_ticket=''
), Resumen AS (
    SELECT COUNT(DISTINCT Ticket_ID) AS resumen_tickets,COUNT_BIG(*) AS resumen_acciones,
           COALESCE(SUM(Segundos),0) AS resumen_segundos FROM Filtrada
), Celda AS (
    SELECT COALESCE(SUM(Segundos),0) AS segundos_celda FROM #cv_dd_eventos
), Agrupados AS (
    SELECT Ticket_ID,COUNT_BIG(*) AS acciones_total,SUM(Segundos) AS segundos_totales,
           MIN(Fecha_Registro) AS primera_intervencion,MAX(Fecha_Registro) AS ultima_intervencion,
           COUNT(DISTINCT Proyecto) AS proyectos_total
    FROM Filtrada GROUP BY Ticket_ID
), Pagina AS (
    SELECT * FROM Agrupados ORDER BY ultima_intervencion DESC,Ticket_ID ASC
    OFFSET :offset ROWS FETCH NEXT :tamano ROWS ONLY
)
SELECT s.*,c.segundos_celda,p.Ticket_ID AS ticket_pagina,p.acciones_total,p.segundos_totales,
       p.primera_intervencion,p.ultima_intervencion,p.proyectos_total,e.*
FROM Resumen s CROSS JOIN Celda c
LEFT JOIN Pagina p ON 1=1
LEFT JOIN Filtrada e ON e.Ticket_ID=p.Ticket_ID
ORDER BY p.ultima_intervencion DESC,p.Ticket_ID ASC,e.Fecha_Registro DESC,e.Fuente,e.Evento_ID DESC;
"""


def consultar_drilldown(db: Session, filtros, resolutor: str, dia: date, semana_desde: date,
                        pagina: int = 1, tamano: int = 25, buscar_ticket: str = ''):
    desde, hasta = validar_contexto(filtros, resolutor, dia, semana_desde)
    if pagina < 1 or not 1 <= tamano <= 100 or len(buscar_ticket.strip()) > 20:
        raise ValueError("Paginación o búsqueda inválida")
    proyectos = [] if filtros.todos_proyectos else list(dict.fromkeys(filtros.proyectos))
    prioridad = filtros.prioridad
    estados = getattr(filtros, 'estados', [])
    sql = text(construir_consulta(con_proyectos=bool(proyectos), con_prioridad=bool(prioridad), con_estados=bool(estados)))
    params = dict(grupo=filtros.grupo_resolutor, grupo_n1=motor.GRUPO_N1,
                  desde=desde, hasta_exclusiva=hasta, ventana=motor.VENTANA_SEGUNDOS,
                  resolutor=resolutor.strip(), dia=dia, buscar_ticket=buscar_ticket.strip(),
                  offset=(pagina-1)*tamano, tamano=tamano)
    if prioridad:
        params['prioridad'] = prioridad
    if proyectos:
        sql = sql.bindparams(bindparam('proyectos', expanding=True))
        params['proyectos'] = proyectos
    if estados:
        sql = sql.bindparams(bindparam('estados', expanding=True))
        params['estados'] = estados
    limpieza = text(_TEMP + motor._LIMPIEZA + "\nSET NOCOUNT OFF;")
    try:
        filas = [dict(fila) for fila in db.execute(sql, params).mappings().all()]
    except Exception:
        try:
            db.execute(limpieza)
        except Exception:
            pass
        raise
    db.execute(limpieza)
    return filas
