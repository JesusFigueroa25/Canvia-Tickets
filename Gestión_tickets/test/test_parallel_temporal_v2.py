"""Pruebas puras de Fase 2.1: no necesita BD, FastAPI ni SQLAlchemy."""
from datetime import date, datetime, timedelta
from pathlib import Path
import json
import random
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.services.tickets_parallel_catalog import cargar_catalogo_vigentes
from app.services.tickets_parallel_temporal import (
    construir_snapshot_temporal, INCIDENT, REQUEST, TASK,
)
from app.services.tickets_parallel_periods import (
    periodos_diarios, periodos_mensuales, periodos_semanales, rango_fechas,
)
from app.repositories.tickets_parallel_report_times_sql import SQL_ACCIONES_PARALELAS

NOV = date(2026, 11, 1)
DEC = date(2026, 12, 1)
HITALO = "Hitalo Castillo Berrú"
JULIO = "Julio Baltazar Davila"
NEM = "Nemberk Jesús Jara Figueroa"


def fila(ident, ticket, inicio, fin, nombre=HITALO, tipo=REQUEST,
         proyecto="P1", prioridad="3-Medium", motivo="Realizada"):
    return dict(
        Report_Time_ID=ident, Ticket_ID=ticket, Ticket_type=tipo,
        Nombre_Resolutor=nombre, Grupo_Resolutor="BASE DE DATOS Y EBS",
        Action_Start_Date=datetime.fromisoformat(inicio) if isinstance(inicio, str) else inicio,
        Action_End_Date=datetime.fromisoformat(fin) if isinstance(fin, str) else fin,
        Proyecto=proyecto, Prioridad=prioridad, Estado="Closed", Motivo=motivo,
        Descripcion=f"Accion {ident}",
    )


class MotorTemporal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalogo = cargar_catalogo_vigentes()

    def snapshot(self, acciones, desde=NOV, hasta=DEC):
        return construir_snapshot_temporal(acciones, desde, hasta, self.catalogo)

    def test_catalogo_real_e_identidad_canonica(self):
        self.assertEqual(self.catalogo.total_usuarios, 48)
        self.assertEqual(self.catalogo.total_activos, 28)
        self.assertEqual(self.catalogo.identificar("Hitalo Castillo Berru").usuario_id, 9)
        self.assertEqual(self.catalogo.identificar("Castillo Berrú, Hitalo").usuario_id, 9)
        self.assertEqual(self.catalogo.identificar(NEM).usuario_id, 60)
        self.assertIsNone(self.catalogo.identificar("Nicole Kraenau Rodriguez"))
        self.assertIsNone(self.catalogo.identificar("Hitalo"))
        self.assertTrue(self.catalogo.esta_vigente(NEM))  # contrato anterior

    def test_catalogo_alias_ambiguo_rechazado(self):
        data = {"version": 1, "usuarios": [
            {"usuario_id": 1, "nombre_catalogo": "Ana Perez", "estado": "A",
             "aliases_report_times": ["Maria Ruiz"]},
            {"usuario_id": 2, "nombre_catalogo": "Maria Ruiz", "estado": "I",
             "aliases_report_times": []},
        ]}
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "catalogo.json"
            p.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(RuntimeError):
                cargar_catalogo_vigentes(p)

    def test_catalogo_cambio_visible_sin_cache(self):
        data = {"version": 1, "usuarios": [
            {"usuario_id": 1, "nombre_catalogo": "Ana Perez", "estado": "A",
             "aliases_report_times": ["Ana Maria Perez"]},
            {"usuario_id": 2, "nombre_catalogo": "Juan Ruiz", "estado": "A",
             "aliases_report_times": []},
        ]}
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "catalogo.json"
            p.write_text(json.dumps(data), encoding="utf-8")
            antes = cargar_catalogo_vigentes(p)
            data["usuarios"][0]["estado"] = "I"
            p.write_text(json.dumps(data), encoding="utf-8")
            despues = cargar_catalogo_vigentes(p)
            self.assertNotEqual(antes.huella, despues.huella)
            self.assertIsNone(despues.identificar("Ana Maria Perez"))
            self.assertEqual(antes.identificar("Ana Maria Perez").usuario_id, 1)

    def test_acciones_repetidas_legitimas_sin_autocruce(self):
        a = "2026-11-02 08:00:00"
        b = "2026-11-02 09:00:00"
        s = self.snapshot([fila(1, "A", a, b), fila(2, "A", a, b, nombre="Hitalo Castillo Berru")])
        at = s.atenciones[(9, "A")]
        self.assertEqual(len(at.acciones), 2)
        self.assertEqual(len(at.intervalos), 1)
        self.assertEqual(s.vista().metricas().tickets_evaluados, 1)
        self.assertEqual(s.vista().metricas().tickets_paralelos, 0)

    def test_huecos_se_conservan_y_limites_no_solapan(self):
        s = self.snapshot([
            fila(1, "A", "2026-11-02 08:00:00", "2026-11-02 09:00:00"),
            fila(2, "A", "2026-11-02 10:00:00", "2026-11-02 11:00:00"),
            fila(3, "B", "2026-11-02 09:00:00", "2026-11-02 10:00:00"),
        ])
        self.assertEqual(len(s.atenciones[(9, "A")].intervalos), 2)
        self.assertEqual(s.vista().metricas().segundos_totales, 0)

    def test_fuera_catalogo_y_registros_invalidos(self):
        s = self.snapshot([
            fila(1, "A", "2026-11-04 08:00:00", "2026-11-04 10:00:00"),
            fila(2, "B", "2026-11-04 08:00:00", "2026-11-04 10:00:00", nombre="Nicole Kraenau Rodriguez"),
            fila(3, "C", "2026-11-04 08:00:00", "2026-11-04 10:00:00", tipo="Change Request"),
            fila(4, "D", "2026-11-04 08:00:00", None),
            fila(5, "E", "2026-11-04 08:00:00", "2026-11-04 08:00:00"),
            fila(6, "F", "2026-11-04 08:00:00", "2026-11-04 07:00:00"),
        ])
        self.assertEqual(s.vista().metricas().acciones_originales, 1)
        self.assertEqual(s.vista().metricas().tickets_paralelos, 0)

    def test_id_original_duplicado_se_rechaza(self):
        a = fila(1, "A", "2026-11-04 08:00:00", "2026-11-04 10:00:00")
        with self.assertRaises(ValueError):
            self.snapshot([a, a.copy()])

    def test_cruce_real_hitalo_39_segundos_y_filtro_tipo(self):
        s = self.snapshot([
            fila(368740, "100-370856", "2026-11-18 12:43:54", "2026-11-18 13:38:52"),
            fila(362851, "500-100937", "2026-11-18 13:38:09", "2026-11-18 13:38:48", tipo=TASK,
                 nombre="Hitalo Castillo Berru", proyecto="P2", prioridad="4-Low"),
        ])
        v = s.vista()
        m = v.metricas()
        self.assertEqual((m.tickets_paralelos, m.segundos_totales, m.coincidencias), (2, 39, 1))
        self.assertEqual(v.segundos_ticket((9, "100-370856")), 39)
        self.assertEqual({a.report_time_id for a in v.evidencia_cruce(v.cruces[0])}, {368740, 362851})
        self.assertEqual(s.vista(tipos=[INCIDENT, REQUEST]).metricas().segundos_totales, 0)
        self.assertEqual(s.vista(tipos=[TASK]).metricas().segundos_totales, 0)
        filtrada = s.vista(proyectos=["P1"], prioridad="3-Medium")
        self.assertEqual((filtrada.metricas().tickets_paralelos, filtrada.metricas().segundos_totales), (1, 39))
        self.assertEqual(s.vista(motivo="Otro").metricas().tickets_paralelos, 0)

    def test_cruce_julio_29_segundos(self):
        s = self.snapshot([
            fila(377460, "100-374386", "2026-11-25 09:23:11", "2026-11-25 09:23:40", nombre=JULIO),
            fila(373749, "300-355072", "2026-11-25 09:01:32", "2026-11-25 09:45:25",
                 nombre=JULIO, tipo=INCIDENT),
        ])
        self.assertEqual((s.vista().metricas().tickets_paralelos, s.vista().metricas().segundos_totales), (2, 29))

    def test_nemberk_tarea_independiente(self):
        s = self.snapshot([
            fila(361606, "500-99083", "2026-11-04 15:10:11", "2026-11-04 18:40:48",
                 nombre=NEM, tipo=TASK),
            fila(359918, "100-365009", "2026-11-04 15:16:46", "2026-11-04 18:40:11", nombre=NEM),
        ])
        self.assertEqual(s.vista().metricas().segundos_totales, 12205)
        self.assertEqual(s.vista().paralelos, {(60, "500-99083"), (60, "100-365009")})

    def test_cruces_independientes_por_resolutor(self):
        rows = [fila(i, t, "2026-11-02 08:00:00", "2026-11-02 08:01:00", nombre=n)
                for i, (t, n) in enumerate([("A", HITALO), ("B", HITALO), ("A", JULIO), ("B", JULIO)], 1)]
        m = self.snapshot(rows).vista().metricas()
        self.assertEqual((m.tickets_paralelos, m.segundos_totales, m.max_simultaneos,
                          m.resolutores_con_paralelismo), (4, 120, 2, 2))

    def test_tres_tickets_y_cruce_medianoche_mes_y_semana(self):
        s = self.snapshot([
            fila(1, "TEST-A", "2026-11-30 23:40:00", "2026-12-01 00:20:00"),
            fila(2, "TEST-A", "2026-11-30 23:50:00", "2026-12-01 00:10:00"),
            fila(3, "TEST-B", "2026-11-30 23:50:00", "2026-12-01 00:10:00"),
            fila(4, "TEST-C", "2026-11-30 23:55:00", "2026-12-01 00:05:00", tipo=TASK),
            fila(5, "TEST-D", "2026-12-01 00:20:00", "2026-12-01 00:30:00"),
        ], date(2026, 11, 30), DEC)
        v = s.vista()
        m = v.metricas()
        self.assertEqual((m.acciones_originales, m.tickets_evaluados, m.tickets_paralelos,
                          m.segundos_totales, m.max_simultaneos, m.periodos_unicos, m.coincidencias),
                         (5, 4, 3, 1200, 3, 1, 3))
        self.assertEqual(sum(len(a.intervalos) for a in s.atenciones.values()), 4)
        self.assertEqual(len(v.acciones_ticket((9, "TEST-A"))), 2)
        self.assertEqual([v.segundos_ticket((9, t)) for t in ("TEST-A", "TEST-B", "TEST-C")], [1200, 1200, 600])
        for particion in (periodos_diarios, periodos_mensuales):
            ms = [v.periodo(w).metricas() for _, w in particion(s.ventana)]
            self.assertEqual([m.segundos_totales for m in ms], [600, 600])
            self.assertEqual(sum(m.tickets_paralelos for m in ms), 6)
        ws = rango_fechas(date(2026, 11, 29), date(2026, 11, 30))
        self.assertEqual(len(list(periodos_semanales(ws))), 2)

    def test_corte_domingo_lunes(self):
        s = self.snapshot([
            fila(1, "A", "2026-11-29 23:59:00", "2026-11-30 00:01:00"),
            fila(2, "B", "2026-11-29 23:59:30", "2026-11-30 00:00:30"),
        ], date(2026, 11, 29), date(2026, 11, 30))
        self.assertEqual([s.vista().periodo(w).metricas().segundos_totales
                          for _, w in periodos_semanales(s.ventana)], [30, 30])

    def test_cruce_mayor_24_horas_sin_tope(self):
        s = self.snapshot([
            fila(1, "A", "2026-11-02 00:00:00", "2026-11-04 00:00:00"),
            fila(2, "B", "2026-11-02 01:00:00", "2026-11-04 00:00:00"),
        ])
        self.assertEqual(s.vista().metricas().segundos_totales, 47*3600)

    def test_metadata_ultima_accion_y_estable_en_celda(self):
        s = self.snapshot([
            fila(1, "A", "2026-11-02 08:00:00", "2026-11-02 11:00:00", proyecto="Anterior"),
            fila(2, "A", "2026-11-03 08:00:00", "2026-11-03 11:00:00",
                 proyecto="Nuevo", nombre="Hitalo Castillo Berru"),
            fila(3, "A", "2026-11-03 08:00:00", "2026-11-03 11:00:00", proyecto="Final"),
            fila(4, "B", "2026-11-02 09:00:00", "2026-11-02 10:00:00", proyecto="Otro"),
        ], NOV, date(2026, 11, 30))
        a = s.atenciones[(9,"A")]
        self.assertEqual(a.metadatos.report_time_id, 3)
        self.assertEqual(a.metadatos.proyecto, "Final")
        v = s.vista(proyectos=["Final"])
        self.assertEqual(v.periodo(rango_fechas(date(2026,11,2), date(2026,11,2))).metricas().segundos_totales, 3600)
        self.assertEqual(s.vista(proyectos=["Anterior"]).metricas().segundos_totales, 0)

    def test_un_ticket_con_tipos_distintos_no_cruza_consigo(self):
        s = self.snapshot([
            fila(1, "A", "2026-11-02 08:00:00", "2026-11-02 11:00:00", tipo=REQUEST),
            fila(2, "A", "2026-11-02 09:00:00", "2026-11-02 12:00:00", tipo=TASK),
        ])
        self.assertEqual(s.atenciones[(9,"A")].tipo, TASK)
        self.assertEqual(s.vista().metricas().tickets_evaluados, 1)
        self.assertEqual(s.vista().metricas().tickets_paralelos, 0)

    def test_recorte_a_rango_y_fin_medianoche(self):
        s = self.snapshot([
            fila(1, "A", "2026-10-31 23:00:00", "2026-11-01 00:01:00"),
            fila(2, "B", "2026-10-31 23:30:00", "2026-11-01 00:02:00"),
            fila(3, "C", "2026-12-01 00:00:00", "2026-12-01 00:02:00"),
        ], NOV, date(2026,11,30))
        self.assertEqual(s.vista().metricas().segundos_totales, 60)
        self.assertNotIn((9,"C"), s.atenciones)
        self.assertEqual(s.atenciones[(9,"A")].acciones[0].inicio_original, datetime(2026,10,31,23))

    def test_vista_vacia(self):
        m = self.snapshot([]).vista().metricas()
        self.assertEqual(m.tickets_evaluados, 0)
        self.assertEqual(m.segundos_totales, 0)
        self.assertEqual(m.max_simultaneos, 0)
        self.assertEqual(m.porcentaje_paralelismo, 0.0)

    def test_sql_lectura_unica(self):
        sql = SQL_ACCIONES_PARALELAS.casefold()
        self.assertEqual(sql.count("dbo.tickets_report_times"), 1)
        self.assertTrue(sql.strip().startswith("select"))
        for texto in ("task_consolidated", "incident_consolidated", "requirement_consolidated",
                      "insert ", "update ", "delete ", "into ", "merge "):
            self.assertNotIn(texto, sql)

    def test_barrido_contraste_con_oraculo_segundo_a_segundo(self):
        rng = random.Random(20261225)
        t0 = datetime(2026,11,5)
        for _ in range(30):
            filas = []
            por_actor = {}
            for ident in range(1, 33):
                actor = rng.choice([9,11])
                nombre = HITALO if actor == 9 else JULIO
                ticket = rng.choice(["A","B","C","D"])
                ini = rng.randrange(0,27)
                fin = rng.randrange(ini+1,31)
                filas.append(fila(ident,ticket,t0+timedelta(seconds=ini),t0+timedelta(seconds=fin),nombre=nombre))
                por_actor.setdefault(actor,[]).append((ticket,ini,fin))
            v = self.snapshot(filas).vista()
            esperado, tickets, maximo = 0,set(),0
            for actor, acciones in por_actor.items():
                for segundo in range(31):
                    activos = {t for t,i,f in acciones if i <= segundo < f}
                    if len(activos) >= 2:
                        esperado += 1
                        tickets.update((actor,t) for t in activos)
                        maximo = max(maximo,len(activos))
            self.assertEqual(v.metricas().segundos_totales, esperado)
            self.assertEqual(v.paralelos,tickets)
            self.assertEqual(v.metricas().max_simultaneos,maximo)


if __name__ == "__main__":
    unittest.main(verbosity=2)
