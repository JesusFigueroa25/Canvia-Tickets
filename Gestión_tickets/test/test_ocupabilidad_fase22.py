"""Regresión de la decisión de fecha; SQLite ejecuta el CASE y ventanas traducidas.
No sustituye la prueba de integración T-SQL probar_regularizaciones_fase22.sql.
"""
import re
import sqlite3

import pytest
from app.repositories import tickets_ocupabilidad_sql as sql


def _traducir_fecha(expr):
    return re.sub(r'CAST\((\w+\.\w+) AS date\)', r'date(\1)', expr)


def _dia_efectivo(candidatos, fecha_manual):
    # Extraer las expresiones reales del repositorio. SQLite soporta ventanas,
    # pero requiere date() en vez de CAST(... AS date) y COUNT en vez de COUNT_BIG.
    consulta = sql._preparar()
    ventanas = consulta.split('AS Orden,', 1)[1].split('INTO #cv_oc_pairs', 1)[0]
    ventanas = _traducir_fecha(ventanas.replace('COUNT_BIG(', 'COUNT('))
    decision = consulta.split('SELECT m.*, p.Report_Time_ID AS IdCandidato,', 1)[1].split('AS Dia,', 1)[0]
    decision = _traducir_fecha(decision)
    with sqlite3.connect(':memory:') as db:
        db.execute('CREATE TABLE candidatos(Actualizacion_ID INT, Report_Time_ID INT, Inicio TEXT, Prioridad INT, Distancia INT)')
        db.execute('CREATE TABLE manual(Actualizacion_ID INT, FechaManual TEXT)')
        db.execute('INSERT INTO manual VALUES (1,?)', (fecha_manual,))
        db.executemany('INSERT INTO candidatos VALUES (1,?,?,?,?)', candidatos)
        db.execute('''CREATE TEMP VIEW a AS SELECT * FROM candidatos''')
        # Las prioridades/distancias se suministran como fixtures; no se cambia
        # su cálculo en Fase 2.2. Las expresiones de fecha sí provienen del SQL real.
        return db.execute(f'''WITH pairs AS (
            SELECT a.Report_Time_ID,a.Inicio,v.Prioridad,
                   ROW_NUMBER() OVER (PARTITION BY m.Actualizacion_ID ORDER BY v.Prioridad,v.Distancia,a.Inicio DESC,a.Report_Time_ID DESC) AS Orden,
                   {ventanas}, m.Actualizacion_ID
            FROM manual m JOIN a ON a.Actualizacion_ID=m.Actualizacion_ID
            JOIN candidatos v ON v.Report_Time_ID=a.Report_Time_ID
        ) SELECT p.Report_Time_ID, {decision} FROM manual m
          LEFT JOIN pairs p ON p.Actualizacion_ID=m.Actualizacion_ID AND p.Orden=1''').fetchone()


@pytest.mark.parametrize('candidatos,manual,esperado', [
    ([(20,'2026-11-20 12:02:40',3,231843)],'2026-11-23 15:40:35',(20,'2026-11-20')),
    ([(21,'2026-10-27 10:28:43',3,2498138)],'2026-11-25 13:06:23',(21,'2026-10-27')),
    ([(22,'2026-10-26 08:57:16',3,2600000),(23,'2026-10-26 13:04:50',3,2575332)],'2026-11-25 13:12:49',(23,'2026-10-26')),
    ([(17,'2026-10-20 08:00:00',3,3000000),(18,'2026-10-21 08:00:00',3,2900000)],'2026-11-25 13:00:00',(18,'2026-11-25')),
    ([(1,'2026-11-28 00:02:55',1,86)],'2026-12-01 15:35:31',(1,'2026-11-28')),
    ([(1,'2026-11-30 23:07:58',3,29590),(2,'2026-12-01 07:20:38',1,12)],'2026-12-01 07:21:13',(2,'2026-12-01')),
    ([(1,'2026-11-30 23:00:00',0,1),(2,'2026-12-01 00:00:00',0,0)],'2026-12-01 00:01:00',(2,'2026-12-01')),
    ([], '2026-11-25 13:00:00',(None,'2026-11-25')),
])
def test_fecha_efectiva(candidatos,manual,esperado):
    assert _dia_efectivo(candidatos,manual)==esperado
