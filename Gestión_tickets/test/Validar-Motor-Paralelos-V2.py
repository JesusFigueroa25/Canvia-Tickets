r"""Regresión de solo lectura: noviembre 2026, resultados aprobados Fase 1.

Ejecutar desde Gestión_tickets con el entorno Python habitual de CANVIA:
    py .\test\Validar-Motor-Paralelos-V2.py --sql

No modifica tablas ni archivos, no importa Excel, no llama endpoints y no
requiere reiniciar el backend. Una diferencia puede indicar datos nuevos o
corregidos desde la validación original: no ajustar la referencia sin revisar.
"""
from dataclasses import asdict
from datetime import date
from pathlib import Path
import argparse
import sys
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.services.tickets_parallel_catalog import cargar_catalogo_vigentes
from app.services.tickets_parallel_temporal import (
    construir_snapshot_temporal, INCIDENT, REQUEST, TASK,
)
from app.services.tickets_parallel_periods import (
    periodos_diarios, periodos_semanales, periodos_mensuales, rango_fechas,
)
from app.repositories.tickets_parallel_report_times_sql import leer_acciones_paralelas

DESDE, HASTA = date(2026, 11, 1), date(2026, 11, 30)
GRUPO = "BASE DE DATOS Y EBS"
POSITIVA = "103855 LA POSITIVA PROY CLOUD GEST TI"

# ID: acciones, evaluados, paralelos, periodos, min, max, segundos, pico.
BASE_RESOLUTORES = {
    15: (161,144,84,44,13,59087,201014,4),
    6: (300,217,149,104,4,2486,44969,3),
    46: (128,106,38,28,5,19455,29811,2),
    14: (118,93,14,9,22,11801,21622,2),
    8: (159,97,45,31,13,4494,20961,4),
    9: (158,117,25,14,8,7853,14627,2),
    60: (67,48,2,1,12205,12205,12205,2),
    47: (70,53,17,9,10,1992,6019,2),
    4: (28,25,4,2,424,2031,2455,2),
    34: (284,212,49,27,6,1212,2122,2),
    62: (73,49,17,13,3,724,1770,3),
    61: (32,28,6,3,103,1072,1292,2),
    52: (89,81,22,12,14,85,537,2),
    59: (126,89,14,7,5,245,384,2),
    19: (202,175,39,21,10,35,330,2),
    39: (230,182,7,4,10,246,305,2),
    58: (58,41,8,4,19,125,219,2),
    42: (77,67,4,3,31,49,111,2),
    2: (127,94,4,2,22,42,64,2),
    38: (92,83,2,1,51,51,51,2),
    3: (146,120,6,3,9,16,39,2),
    11: (170,110,2,1,29,29,29,2),
    49: (63,63,0,0,0,0,0,0),
    12: (27,24,0,0,0,0,0,0),
    57: (21,19,0,0,0,0,0,0),
    31: (240,165,0,0,0,0,0,0),
}

# Escenario, filtros, evaluados, paralelos I/R/T, resolutores evaluados,
# resolutores con cruces, segundos, max simultáneos.
ESCENARIOS = [
    ("Todos", {}, (2502,558,227,229,102,26,22,360936,4)),
    ("Incidentes", {"tipos":[INCIDENT]}, (935,113,113,0,0,23,10,44647,3)),
    ("Requerimientos", {"tipos":[REQUEST]}, (1156,135,0,135,0,26,14,148090,4)),
    ("Tareas", {"tipos":[TASK]}, (411,23,0,0,23,23,4,3408,3)),
    ("Sin tareas", {"tipos":[INCIDENT,REQUEST]}, (2091,385,186,199,0,26,19,263010,4)),
    ("La Positiva", {"proyectos":[POSITIVA]}, (1164,257,117,109,31,22,17,238907,4)),
    ("Prioridad 3", {"prioridad":"3-Medium"}, (1590,347,128,157,62,25,20,327067,4)),
    ("La Positiva y prioridad 3", {"proyectos":[POSITIVA],"prioridad":"3-Medium"},
     (753,167,69,82,16,19,15,188677,4)),
]
SEMANAS = [(8,3745),(156,101300),(180,168880),(130,39858),(80,41955),(13,5198)]


def comprobar(snapshot):
    correctos = errores = 0

    def check(nombre, actual, esperado):
        nonlocal correctos, errores
        if actual == esperado:
            correctos += 1
            print(f"OK {nombre}: {actual}")
        else:
            errores += 1
            print(f"DIFERENCIA {nombre}: real={actual} | referencia={esperado}")

    v = snapshot.vista()
    m = v.metricas()
    check("General (acciones, evaluados, paralelos, periodos, min, max, segundos, pico, resolutores, con cruces)",
          (m.acciones_originales,m.tickets_evaluados,m.tickets_paralelos,m.periodos_unicos,
           m.segundos_minimo,m.segundos_maximo,m.segundos_totales,m.max_simultaneos,
           m.resolutores_evaluados,m.resolutores_con_paralelismo),
          (3246,2502,558,343,3,59087,360936,4,26,22))
    check("Evaluados por tipo", v.conteos_tipo(paralelos=False), {INCIDENT:935,REQUEST:1156,TASK:411})
    check("IDs resolutores evaluados", sorted({k[0] for k in v.evaluados}), sorted(BASE_RESOLUTORES))

    for actor, esperado in sorted(BASE_RESOLUTORES.items()):
        a = v.periodo(v.ventana, usuario_id=actor).metricas()
        check(f"Resolutor {actor}",
              (a.acciones_originales,a.tickets_evaluados,a.tickets_paralelos,a.periodos_unicos,
               a.segundos_minimo,a.segundos_maximo,a.segundos_totales,a.max_simultaneos), esperado)
    for nombre, filtros, esperado in ESCENARIOS:
        vista = snapshot.vista(**filtros)
        a = vista.metricas()
        tipos = vista.conteos_tipo()
        check(nombre, (a.tickets_evaluados,a.tickets_paralelos,tipos[INCIDENT],tipos[REQUEST],tipos[TASK],
                       a.resolutores_evaluados,a.resolutores_con_paralelismo,a.segundos_totales,a.max_simultaneos), esperado)
    dias = [v.periodo(w).metricas() for _,w in periodos_diarios(v.ventana)]
    semanas = [v.periodo(w).metricas() for _,w in periodos_semanales(v.ventana)]
    meses = [v.periodo(w).metricas() for _,w in periodos_mensuales(v.ventana)]
    for nombre, valores, suma_tickets in [("Diario",dias,599),("Semanal",semanas,567),("Mensual",meses,558)]:
        check(f"{nombre} (suma tickets celdas, suma segundos)",
              (sum(x.tickets_paralelos for x in valores),sum(x.segundos_totales for x in valores)),
              (suma_tickets,360936))
    check("Semanas", [(x.tickets_paralelos,x.segundos_totales) for x in semanas], SEMANAS)
    hitalo = v.periodo(rango_fechas(date(2026,11,16),date(2026,11,22)), usuario_id=9)
    check("Hitalo semana 16-22", (hitalo.metricas().tickets_paralelos,hitalo.metricas().segundos_totales), (12,1928))
    dia = hitalo.periodo(rango_fechas(date(2026,11,19),date(2026,11,19)))
    check("Hitalo día 19", (dia.metricas().tickets_paralelos,dia.metricas().segundos_totales), (4,1533))
    for actor, a, b, esperado in [
        (9,"100-370856","500-100937",39),
        (11,"100-374386","300-355072",29),
        (60,"100-365009","500-99083",12205),
    ]:
        cruces = [c for c in v.cruces if c.usuario_id == actor and {c.ticket_a,c.ticket_b} == {a,b}]
        check(f"Par {actor}: {a} / {b}",
              sum(int((c.fin-c.inicio).total_seconds()) for c in cruces), esperado)
    print(f"\nValidaciones: {correctos} OK, {errores} diferencias.")
    print("Métricas nuevas:", asdict(m))
    return errores == 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sql", action="store_true", help="Autoriza ejecutar el SELECT de control en SQL Server configurado.")
    args = parser.parse_args()
    if not args.sql:
        parser.print_help()
        return 0
    # Importar la conexión solo tras autorización explícita en la CLI.
    from app.database.sqlserver import sqlserver_engine
    inicio = perf_counter()
    catalogo = cargar_catalogo_vigentes()
    with sqlserver_engine.connect() as db:
        snapshot = construir_snapshot_temporal(
            leer_acciones_paralelas(db, DESDE, HASTA, GRUPO),
            DESDE, HASTA, catalogo,
        )
    print(f"Rango: {DESDE} a {HASTA} | Grupo: {GRUPO} | Motor: {perf_counter()-inicio:.3f}s")
    return 0 if comprobar(snapshot) else 1


if __name__ == "__main__":
    raise SystemExit(main())
