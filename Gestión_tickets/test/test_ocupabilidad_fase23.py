"""Pruebas de padrón activo. SQLite adapta solo el CTE de filtrado; no ejecuta T-SQL."""
import re
import sqlite3
import unicodedata
from collections import Counter

import pytest
from sqlalchemy import text
from sqlalchemy.dialects import mssql
from app.repositories import tickets_ocupabilidad_sql as sql


def _clave(s):
    return ''.join(c for c in unicodedata.normalize('NFKD', s.casefold()) if not unicodedata.combining(c))


def test_28_activos_y_aliases_sin_colisiones():
    assert len(sql.PERSONAL_ACTIVO) == 28
    claves = Counter(_clave(a) for nombre, aliases in sql.PERSONAL_ACTIVO for a in (nombre, *aliases))
    assert all(n == 1 for n in claves.values())
    assert 'Ledy Fonseca Bustamante' in dict(sql.PERSONAL_ACTIVO)
    assert 'Walter Requejo Chaname' in dict(sql.PERSONAL_ACTIVO)


def _consultar_base(filas, con_proyectos=False):
    # Ejecutar el CTE de producción adaptando únicamente sintaxis Unicode,
    # nombre de tabla temporal y tipo SQL Server. Simular colación CI_AI.
    cte = sql._base_personal(con_proyectos).replace('#cv_oc_base', 'efectiva')
    cte = re.sub(r"N(?=')", '', cte)
    cte = cte.replace('nvarchar(301)', 'TEXT')
    cte = cte.replace('IN :proyectos', "IN ('P1')")
    with sqlite3.connect(':memory:') as db:
        db.create_collation('Latin1_General_100_CI_AI', lambda a,b: (_clave(a)>_clave(b))-(_clave(a)<_clave(b)))
        db.execute('CREATE TABLE efectiva(Fuente TEXT, Evento_ID INT, Ticket_ID TEXT, Resolutor TEXT, Proyecto TEXT, Dia TEXT, Segundos INT)')
        db.executemany('INSERT INTO efectiva VALUES (?,?,?,?,?,?,?)', filas)
        return db.execute(cte+' SELECT Resolutor, SUM(Segundos), COUNT(*) FROM Base GROUP BY Resolutor ORDER BY Resolutor').fetchall()


def test_filtra_ambas_fuentes_y_no_duplica_horas():
    filas = [
        ('REPORT_TIMES',1,'100-1','Nemberk Jara Figueroa','P1','2026-11-23',3600),
        ('MANUAL_UPDATES',1,'100-1','Nemberk Jesús Jara Figueroa','P1','2026-11-23',1800),
        ('REPORT_TIMES',2,'100-2','Bruno Nunez Rupay','P2','2026-11-23',7200),
        ('MANUAL_UPDATES',2,'100-2','Edson Fidel Chauca Llacsa','P1','2026-11-23',600),
        ('REPORT_TIMES',3,'100-3','Nicole Kraenau Rodriguez','P1','2026-11-23',3600),
        ('MANUAL_UPDATES',3,'100-3','Ledy Fonseca Bustamante','P1','2026-11-23',120),
        ('REPORT_TIMES',4,'100-4','Sin especificar','P1','2026-11-23',100),
    ]
    esperado = [('Bruno Nuñez Rupay',7200,1),('Ledy Fonseca Bustamante',120,1),('Nemberk Jesús Jara Figueroa',5400,2)]
    assert _consultar_base(filas) == esperado
    assert _consultar_base(filas,True) == esperado[1:]


@pytest.mark.parametrize('tipo,dimension', [('opciones',None),('resumen',None),('volumen',None),('dimension','resolutor'),('dimension','proyecto')])
@pytest.mark.parametrize('con_proyectos',[False,True])
def test_todas_las_agregaciones_aplican_padron(tipo,dimension,con_proyectos):
    query = sql.construir_consulta(tipo,dimension=dimension,con_proyectos=con_proyectos)
    assert 'INNER JOIN Personal p' in query and 'FROM Base' in query
    assert 'FROM #cv_oc_base e' in query
    assert 'p.PrimerDia=p.UltimoDia' in query
    params = {'grupo','grupo_n1','desde','hasta_exclusiva','ventana'}
    if con_proyectos: params.add('proyectos')
    assert set(text(query).compile(dialect=mssql.dialect()).params) == params
