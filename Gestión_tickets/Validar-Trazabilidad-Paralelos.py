"""Pruebas locales sin SQL Server. Ejecutar desde la raíz del backend."""
from datetime import date, datetime, timedelta
import unittest
from app.services.tickets_parallel_engine import ParallelSnapshot, ownership_name_key
from app.schemas.tickets_manual_updates_schema import (
    TicketsParallelFilters, TicketsParallelTicketsOut, TicketsParallelDetailOut,
)

INC, REQ, TASK = 'Incident', 'Service Request', 'Task Ticket'
DAY = date(2026, 11, 20)
BASE = datetime(2026, 11, 20, 9)


def parent(ticket, tipo, responsable):
    return dict(Ticket_Padre=ticket, Tipo_Padre=tipo, Resolutor_Padre=responsable,
                Fuente_Metadatos='Consolidado', Proyecto='Proyecto prueba')


def ref(id_, padre, tipo, actor, inicio, fin, origen=None, tipo_origen=None):
    a, b = BASE + timedelta(minutes=inicio), BASE + timedelta(minutes=fin)
    return dict(Report_Time_ID=id_, Ticket_Padre=padre, Tipo_Padre=tipo,
                Resolutor=actor, Inicio=a, Fin=b, Ticket_Origen=origen or padre,
                Tipo_Origen=tipo_origen or tipo, Resolutor_Original=actor,
                Inicio_Original=a, Fin_Original=b)


def scenario():
    parents = [parent('100-001', REQ, 'Nicky'), parent('300-002', INC, 'Luis'),
               parent('300-003', INC, 'Elvis'), parent('100-004', REQ, None),
               parent('100-005', REQ, 'Luis'), parent('300-006', INC, 'Luis')]
    originals = [
        ref(1, '100-001', REQ, 'Luis', 30, 90, '500-001', TASK),
        ref(2, '100-001', REQ, 'Luis', 70, 80, '500-001', TASK),
        ref(3, '100-001', REQ, 'Luis', 0, 15),  # directa sin cruce
        ref(4, '100-001', REQ, 'Luis', 90, 100, '500-099', TASK),  # límite sin cruce
        ref(5, '300-002', INC, 'Luis', 60, 90),
        ref(6, '100-001', REQ, 'Nicky', 30, 90),
        ref(7, '300-003', INC, 'Elvis', 30, 90),
        ref(8, '100-004', REQ, 'Luis', 65, 75),
        ref(9, '100-005', REQ, 'Luis', 120, 150),
        ref(10, '100-005', REQ, 'Luis', 130, 145, '500-005', TASK),
        ref(11, '300-006', INC, 'Luis', 135, 140),
    ]
    # Reproducir la consolidación SQL: 1,2,4 forman una sola ventana; 9,10 otra.
    consolidated = [dict(originals[0], Fin=originals[3]['Fin']), originals[2],
                    *originals[4:9], originals[10]]
    return parents, consolidated, originals


class TrazabilidadTests(unittest.TestCase):
    def setUp(self):
        self.parents, self.consolidated, self.originals = scenario()
        self.s = ParallelSnapshot(DAY, DAY, self.parents, self.consolidated, self.originals)
        self.e = self.s.eligible(TicketsParallelFilters(todos_proyectos=True))

    def test_solo_cartera_propia_en_ambos_extremos(self):
        expected = {('100-005', REQ, 'Luis'), ('300-006', INC, 'Luis')}
        self.assertEqual(set(self.s.relations), expected)
        self.assertEqual(set(self.s.explorer), expected)
        self.assertEqual(self.s.kpis(self.e), dict(total_tickets_paralelos=2, total_resolutores=1, total_proyectos=1))
        self.assertNotIn(('100-001', REQ, 'Luis'), self.s.relations)
        self.assertNotIn(('300-002', INC, 'Luis'), self.s.relations)  # pierde cruces ajenos
        self.assertNotIn(('100-004', REQ), self.s.parents)

    def test_evaluados_y_ranking_consistentes(self):
        self.assertEqual(self.s.monthly(self.e), [dict(periodo='2026-11', incidentes_evaluados=3,
                         incidentes_paralelos=1, requerimientos_evaluados=2, requerimientos_paralelos=1)])
        self.assertEqual(self.s.grouped(self.e), [dict(periodo='2026-11', incidentes_paralelos=1,
                         requerimientos_paralelos=1, total_paralelos=2, resolutor='Luis')])
        self.assertEqual(self.s.grouped(self.e, by_project=True)[0]['total_paralelos'], 2)
        self.assertEqual(self.s.tickets(self.e, 1, 25, resolutor_busqueda='Luis')['total'], 2)
        self.assertEqual(self.s.tickets(self.e, 1, 25, resolutor_busqueda='Nicky')['total'], 0)
        self.assertEqual(self.s.tickets(self.e, 1, 1)['total'], 2)
        self.assertEqual(len(self.s.tickets(self.e, 2, 1)['items']), 1)

    def test_detalle_y_contrato(self):
        self.assertIsNone(self.s.detail(self.e, '100-001', REQ, 'Luis'))
        preliminar = self.s.detail(self.e, '100-005', REQ, 'Luis', originals={})
        self.assertTrue(all(not c['evidencia'] for c in preliminar['coincidencias']))
        d = self.s.detail(self.e, '100-005', REQ, 'Luis')
        TicketsParallelDetailOut(**d)
        TicketsParallelTicketsOut(**self.s.tickets(self.e, 1, 25))
        self.assertEqual(len(d['coincidencias']), 1)
        c = d['coincidencias'][0]
        self.assertEqual(c['ticket_relacionado'], '300-006')
        self.assertEqual(c['resolutor_padre_relacionado'], 'Luis')
        self.assertEqual(c['segundos_paralelo'], 300)
        self.assertEqual({r['resolutor_original'] for r in c['evidencia']}, {'Luis'})
        self.assertEqual({r['rol'] for r in c['evidencia']}, {'Seleccionado', 'Relacionado'})
        self.assertEqual({r['ticket_origen'] for r in c['evidencia'] if r['rol']=='Seleccionado'}, {'100-005','500-005'})

    def test_directa_mixta_y_tarea_propia(self):
        t = self.s.explorer[('100-005', REQ, 'Luis')]
        self.assertEqual((t['origen_atencion'], t['cantidad_tareas_paralelas']), ('Mixta', 1))
        t = self.s.explorer[('300-006', INC, 'Luis')]
        self.assertEqual((t['origen_atencion'], t['cantidad_tareas_paralelas']), ('Directa', 0))
        parents = [parent('A', REQ, 'Luis'), parent('B', INC, 'Luis')]
        rows = [ref(1, 'A', REQ, 'Luis', 0, 60, 'T1', TASK),
                ref(2, 'A', REQ, 'Luis', 60, 90, 'T2', TASK),
                ref(3, 'B', INC, 'Luis', 20, 60)]
        s = ParallelSnapshot(DAY, DAY, parents, [dict(rows[0], Fin=rows[1]['Fin']), rows[2]], rows)
        self.assertEqual((s.explorer[('A', REQ, 'Luis')]['origen_atencion'], s.explorer[('A', REQ, 'Luis')]['cantidad_tareas_paralelas']), ('Mediante tareas', 1))

    def test_normalizacion_nombres(self):
        k = ownership_name_key
        self.assertEqual(k(' Valderrama Santos, Luis '), k('Luis Valderrama Santos'))
        self.assertEqual(k(' Salvador Caceres, Nicky Samuel '), k('Nicky Samuel Salvador Caceres'))
        self.assertEqual(k('JARA FIGUEROA, NÉMBERK\u00a0JESÚS'), k('Nemberk Jesus Jara Figueroa'))
        self.assertEqual(k('Luis\u200b Valderrama  Santos'), k('Luis Valderrama Santos'))
        self.assertNotEqual(k('Luis Valderrama'), k('Luis Valderrama Santos'))
        self.assertNotEqual(k('Luis Santos Valderrama'), k('Luis Valderrama Santos'))
        self.assertNotEqual(k('Ana Peña'), k('Ana Pena'))
        for val in (None, '', '  ', ',Luis', 'Luis,', 'A,B,C'):
            self.assertEqual(k(val), '')
        parents = [parent('A', REQ, 'Valderrama Santos,Luis'), parent('B', INC, 'LUIS VALDERRAMA SANTOS')]
        rows = [ref(1,'A',REQ,'Luis Valderrama Santos',0,60),ref(2,'B',INC,'Luis Valderrama Santos',30,90)]
        s = ParallelSnapshot(DAY, DAY, parents, rows, rows)
        self.assertEqual(len(s.relations), 2)

    def test_excluir_respaldo_y_sin_responsable(self):
        parents = [parent('A', REQ, 'Luis'), parent('B', INC, None),
                   dict(parent('C', INC, 'Luis'), Fuente_Metadatos='Report Times (respaldo)'),
                   parent('D', INC, ' ')]
        rows = [ref(i, p['Ticket_Padre'], p['Tipo_Padre'], 'Luis', 0, 60) for i,p in enumerate(parents,1)]
        s = ParallelSnapshot(DAY, DAY, parents, rows, rows)
        self.assertEqual(set(s.parents), {('A', REQ)})
        self.assertFalse(s.relations)
        self.assertEqual(s.monthly(s.eligible(TicketsParallelFilters()))[0]['requerimientos_evaluados'], 1)

    def test_sin_metadatos_origen_no_inferir(self):
        refs = [{k:v for k,v in r.items() if k not in ('Tipo_Origen','Ticket_Origen')} for r in self.originals]
        s = ParallelSnapshot(DAY, DAY, self.parents, self.consolidated, refs)
        t = s.explorer[('100-005', REQ, 'Luis')]
        self.assertIsNone(t['origen_atencion'])
        self.assertIsNone(t['cantidad_tareas_paralelas'])
        self.assertEqual(s.kpis(self.e), self.s.kpis(self.e))

    def test_limites_y_mismo_padre(self):
        parents = [parent('A', REQ, 'Luis'), parent('B', INC, 'Luis'), parent('C', INC, 'Nicky')]
        rows = [ref(1,'A',REQ,'Luis',0,30),ref(2,'A',REQ,'Luis',10,20,'T1',TASK),
                ref(3,'B',INC,'Luis',30,60),ref(4,'C',INC,'Nicky',0,60)]
        s = ParallelSnapshot(DAY, DAY, parents, rows, rows)
        self.assertFalse(s.relations)

    def test_filtros_despues_de_cruces(self):
        e = self.s.eligible(TicketsParallelFilters(ticket_type=REQ, todos_proyectos=True))
        self.assertEqual(self.s.kpis(e)['total_tickets_paralelos'], 1)
        self.assertEqual(self.s.detail(e,'100-005',REQ,'Luis')['coincidencias'][0]['ticket_relacionado'], '300-006')

    def test_sql_prefiltro_y_perfil(self):
        from app.repositories.tickets_parallel_sql import SQL_BASE, profiled_sql_base
        self.assertIn("WHERE p.Fuente_Metadatos = N'Consolidado'", SQL_BASE)
        self.assertIn('AND p.Resolutor_Padre IS NOT NULL', SQL_BASE)
        self.assertEqual(profiled_sql_base().count('INSERT INTO @CanviaProfile VALUES'), 7)

if __name__ == '__main__':
    unittest.main(verbosity=2)
