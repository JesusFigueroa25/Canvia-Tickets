"""Explorador original: una sola fuente, mismo padrón y alcance BD/N1.
No ejecuta la conciliación ni consulta Manual Updates.
"""
from sqlalchemy import bindparam, text
from app.repositories.tickets_ocupabilidad_sql import (
    GRUPO_N1, limites, _nombre, _tipo, _personal_cte, _prioridad, _estado,
)

METADATOS = (
    'Ticket_type', 'Fecha_Creacion', 'Proyecto', 'Categorizacion_Nivel_1',
    'Categorizacion_Nivel_2', 'Categorizacion_Nivel_3', 'Autor_created',
    'Grupo_Resolutor', 'Prioridad', 'Descripcion', 'Estado', 'Motivo',
)
DETALLE = (*METADATOS, 'Resolutor_Apellido', 'Resolutor_Nombre', 'Nombre_Resolutor',
           'Action_Start_Date', 'Action_End_Date', 'Segundos', 'Minutos', 'Horas')


def construir_consulta_explorador(tipo, *, con_proyectos=False, con_prioridad=False, con_busqueda=False,
                                  con_estados=False, con_resolutor=False, con_tipo_ticket=False, con_motivos=False):
    if tipo not in ('tickets', 'intervenciones', 'prioridades', 'catalogo'):
        raise ValueError('Consulta de explorador inválida')
    nombre = _nombre('r.Nombre_Resolutor')
    prioridad = _prioridad('r.Prioridad')
    estado = _estado('r.Estado')
    tipo_ticket = _estado('r.Ticket_type')
    # Misma normalización en catálogo, filtro y representación de la acción.
    motivo = _estado('r.Motivo')
    condiciones = ["r.Action_Start_Date >= :desde", "r.Action_Start_Date < :hasta_exclusiva",
                   _tipo('r'), "(r.Grupo_Resolutor = :grupo OR (r.Grupo_Resolutor = :grupo_n1 AND b.PrimeraBD < r.Action_Start_Date))"]
    if con_proyectos:
        condiciones.append("COALESCE(NULLIF(LTRIM(RTRIM(r.Proyecto)),N''),N'Sin especificar') COLLATE DATABASE_DEFAULT IN :proyectos")
    if con_prioridad:
        condiciones.append(f'({prioridad}) = :prioridad')
    if con_estados:
        condiciones.append(f'({estado}) IN :estados')
    if con_tipo_ticket:
        condiciones.append(f'({tipo_ticket}) = :tipo_ticket')
    if con_motivos and tipo in ('tickets', 'intervenciones'):
        condiciones.append(f'({motivo}) IN :motivos')
    if con_resolutor:
        # Alias y nombre canónico de la misma identidad, sin multiplicar filas.
        termino = _nombre(':buscar_resolutor')
        condiciones.append(f"""EXISTS (SELECT 1 FROM Personal pa
            WHERE pa.Resolutor COLLATE Latin1_General_100_CI_AI = p.Resolutor COLLATE Latin1_General_100_CI_AI
              AND CHARINDEX({termino}, pa.Alias COLLATE Latin1_General_100_CI_AI) > 0)""")
    if con_busqueda:
        condiciones.append('CHARINDEX(:buscar_ticket, r.Ticket_ID) > 0')
    if tipo == 'intervenciones':
        condiciones.append('r.Ticket_ID = :ticket_id')
    where = '\n      AND '.join(condiciones)
    # La población histórica BD no se limita por las fechas, prioridad o proyecto.
    base = f"""WITH {_personal_cte()}, BD AS (
    SELECT n.Resolutor, MIN(r.Action_Start_Date) AS PrimeraBD
    FROM dbo.tickets_report_times r
    CROSS APPLY (VALUES ({nombre})) n(Resolutor)
    WHERE r.Grupo_Resolutor = :grupo AND n.Resolutor IS NOT NULL
    GROUP BY n.Resolutor
), Base AS (
    SELECT r.Report_Time_ID, r.Ticket_ID COLLATE DATABASE_DEFAULT AS Ticket_ID,
           r.Action_Start_Date,
           CAST(p.Resolutor AS nvarchar(301)) COLLATE Latin1_General_100_CI_AI AS ResolutorCanonico,
           CAST(COALESCE(r.Segundos,r.Horas*3600) AS decimal(28,8)) AS SegundosCalculo,
           {prioridad} AS PrioridadFiltro,
           {estado} AS EstadoFiltro, {tipo_ticket} AS TipoFiltro,
           {motivo} AS MotivoFiltro
    FROM dbo.tickets_report_times r
    CROSS APPLY (VALUES ({nombre})) n(Resolutor)
    LEFT JOIN BD b ON b.Resolutor=n.Resolutor
    INNER JOIN Personal p ON n.Resolutor=p.Alias COLLATE Latin1_General_100_CI_AI
    WHERE {where}
)"""
    if tipo == 'catalogo':
        return base + '\nSELECT PrioridadFiltro AS prioridad, EstadoFiltro AS estado, TipoFiltro AS tipo_ticket, MotivoFiltro AS motivo FROM Base GROUP BY GROUPING SETS ((PrioridadFiltro),(EstadoFiltro),(TipoFiltro),(MotivoFiltro)) ORDER BY prioridad, estado, tipo_ticket, motivo;'
    if tipo == 'prioridades':
        return base + '\nSELECT DISTINCT PrioridadFiltro AS prioridad FROM Base ORDER BY prioridad;'
    if tipo == 'intervenciones':
        cols = ', '.join({'Estado': 'b.EstadoFiltro AS Estado', 'Ticket_type': 'b.TipoFiltro AS Ticket_type', 'Motivo': 'b.MotivoFiltro AS Motivo'}.get(c, 'r.' + c) for c in DETALLE)
        return base + f"""
SELECT b.Report_Time_ID,b.Ticket_ID,{cols},b.SegundosCalculo AS Segundos_Calculo,b.ResolutorCanonico
FROM Base b JOIN dbo.tickets_report_times r ON r.Report_Time_ID=b.Report_Time_ID
ORDER BY r.Action_Start_Date,r.Report_Time_ID;"""
    # El total se calcula antes de paginar. LEFT JOIN devuelve resumen incluso
    # si no hay tickets o la página solicitada está fuera del rango.
    cols = ', '.join({'Prioridad': f'{prioridad} AS Prioridad', 'Estado': f'{estado} AS Estado',
                      'Ticket_type': f'{tipo_ticket} AS Ticket_type', 'Motivo': f'{motivo} AS Motivo'}.get(c, 'r.' + c) for c in METADATOS)
    return base + f""",
Ordenadas AS (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY Ticket_ID ORDER BY Action_Start_Date DESC, Report_Time_ID DESC) AS rn
    FROM Base
), Agrupadas AS (
    SELECT Ticket_ID,COUNT_BIG(*) AS Total_Intervenciones,
           COUNT(DISTINCT ResolutorCanonico) AS Total_Resolutores,
           CASE WHEN COUNT(DISTINCT ResolutorCanonico) = 1
                THEN MIN(ResolutorCanonico) ELSE NULL END AS Nombre_Resolutor,
           SUM(SegundosCalculo) AS Segundos_Totales,
           MIN(Action_Start_Date) AS Primera_Accion,MAX(Action_Start_Date) AS Ultimo_Inicio,
           MAX(CASE WHEN rn=1 THEN Report_Time_ID END) AS Report_Time_ID_Representante
    FROM Ordenadas GROUP BY Ticket_ID
), Resumen AS (
    SELECT COUNT(DISTINCT Ticket_ID) AS resumen_tickets,COUNT_BIG(*) AS resumen_intervenciones,
           COUNT(DISTINCT ResolutorCanonico) AS resumen_resolutores,
           COALESCE(SUM(SegundosCalculo),0) AS resumen_segundos FROM Base
), Pagina AS (
    SELECT * FROM Agrupadas ORDER BY Ultimo_Inicio DESC,Ticket_ID ASC
    OFFSET :offset ROWS FETCH NEXT :tamano ROWS ONLY
)
SELECT s.*,a.*, {cols}
FROM Resumen s LEFT JOIN Pagina a ON 1=1
LEFT JOIN dbo.tickets_report_times r ON r.Report_Time_ID=a.Report_Time_ID_Representante
ORDER BY a.Ultimo_Inicio DESC,a.Ticket_ID ASC;"""


def consultar_explorador(db, filtros, tipo, *, pagina=1, tamano=25, buscar_ticket='', ticket_id=None,
                         buscar_resolutor='', tipo_ticket=None, motivos=None):
    desde, hasta = limites(filtros)
    if desde >= hasta:
        return []
    proyectos = [] if filtros.todos_proyectos else list(dict.fromkeys(filtros.proyectos))
    prioridad = filtros.prioridad
    buscar_ticket = buscar_ticket.strip() if tipo == 'tickets' else ''
    estados = getattr(filtros, 'estados', [])
    # Igual que _nombre() en SQL para omitir consultas vacías/invisibles.
    buscar_resolutor_original = buscar_resolutor or ''
    buscar_resolutor = buscar_resolutor_original.translate(dict.fromkeys(map(ord, '\u200b\u200c\u200d\ufeff')))
    buscar_resolutor = buscar_resolutor.translate(str.maketrans({c: ' ' for c in '\xa0\t\n\r'}))
    buscar_resolutor = buscar_resolutor.replace('  ', ' ').replace('  ', ' ').strip(' ')
    tipo_ticket = (tipo_ticket or '').strip()
    if tipo_ticket.casefold() == 'todos':
        tipo_ticket = ''
    # LTRIM/RTRIM de SQL Server recorta espacios normales; conservar tildes,
    # signos y demás caracteres de los motivos. No convertirlos en comodines.
    motivos = sorted({m.strip(' ') for m in (motivos or []) if m.strip(' ')})
    if tipo not in ('tickets', 'intervenciones'):
        buscar_resolutor, tipo_ticket, motivos = '', '', []
    stmt = text(construir_consulta_explorador(tipo, con_proyectos=bool(proyectos),
                                            con_prioridad=bool(prioridad), con_busqueda=bool(buscar_ticket),
                                            con_estados=bool(estados), con_resolutor=bool(buscar_resolutor),
                                            con_tipo_ticket=bool(tipo_ticket), con_motivos=bool(motivos)))
    params = dict(grupo=filtros.grupo_resolutor, grupo_n1=GRUPO_N1, desde=desde, hasta_exclusiva=hasta)
    if proyectos:
        stmt = stmt.bindparams(bindparam('proyectos', expanding=True))
        params['proyectos'] = proyectos
    if prioridad:
        params['prioridad'] = prioridad
    if estados:
        stmt = stmt.bindparams(bindparam('estados', expanding=True))
        params['estados'] = estados
    if buscar_resolutor:
        params['buscar_resolutor'] = buscar_resolutor_original
    if tipo_ticket:
        params['tipo_ticket'] = tipo_ticket
    if motivos:
        stmt = stmt.bindparams(bindparam('motivos', expanding=True))
        params['motivos'] = motivos
    if buscar_ticket:
        params['buscar_ticket'] = buscar_ticket
    if tipo == 'tickets':
        params.update(offset=(pagina-1)*tamano, tamano=tamano)
    elif tipo == 'intervenciones':
        params['ticket_id'] = ticket_id
    return [dict(r) for r in db.execute(stmt, params).mappings().all()]

