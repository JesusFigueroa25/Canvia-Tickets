import importlib.util
import tempfile
import unittest
from pathlib import Path

archivo = Path(__file__).resolve().parents[1] / 'app/services/ocupabilidad_importacion_service.py'
spec = importlib.util.spec_from_file_location('importacion', archivo)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class Sesion:
    def __init__(self): self.cerrada = False
    def close(self): self.cerrada = True

class Pruebas(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.rutas = [Path(self.temp.name) / x for x in ('proceso.xlsx', 'manual.xlsx')]
        for p in self.rutas: p.write_bytes(b'excel de prueba')
        self.descarga = {'estado': 'COMPLETADO', 'reportes': [
            {'tipo': t, 'estado': 'DESCARGADO', 'archivo': str(p)}
            for t, p in zip(('proceso', 'manual'), self.rutas)]}
        self.llamadas = []
        self.sesiones = []
    def sesion(self):
        s = Sesion(); self.sesiones.append(s); return s
    def servicio(self, db, archivo, nombre_archivo):
        self.llamadas.append(nombre_archivo)
        self.assertTrue(archivo.read())
        return {'lote_id': 'simulado'}
    def probar(self, descarga=None, segundo=None):
        return m._importar_descarga(descarga or self.descarga, self.sesion, self.servicio, segundo or self.servicio)
    def test_exito_y_cierre(self):
        r = self.probar()
        self.assertEqual(r['estado'], 'COMPLETADO')
        self.assertEqual(self.llamadas, ['proceso.xlsx', 'manual.xlsx'])
        self.assertTrue(all(s.cerrada for s in self.sesiones))
    def test_falta_archivo_no_importa_ninguno(self):
        self.rutas[1].unlink()
        self.assertEqual(self.probar()['estado'], 'ERROR')
        self.assertEqual(self.llamadas, [])
    def test_descarga_parcial_no_importa(self):
        self.descarga['estado'] = 'PARCIAL'
        self.assertEqual(self.probar()['estado'], 'ERROR')
        self.assertEqual(self.llamadas, [])
    def test_fallo_segundo_es_parcial(self):
        def falla(**kwargs): raise RuntimeError('simulado')
        with self.assertLogs('importacion', level='ERROR'):
            r = self.probar(segundo=falla)
        self.assertEqual(r['estado'], 'PARCIAL')
        self.assertEqual([x['estado'] for x in r['reportes']], ['IMPORTADO', 'ERROR_ESTADO_INCIERTO'])
        self.assertTrue(all(s.cerrada for s in self.sesiones))
    def test_fallo_primero_no_ejecuta_segundo(self):
        def falla(**kwargs): raise RuntimeError('simulado')
        with self.assertLogs('importacion', level='ERROR'):
            r = m._importar_descarga(self.descarga, self.sesion, falla, self.servicio)
        self.assertEqual(r['reportes'][1]['estado'], 'PENDIENTE')
        self.assertEqual(self.llamadas, [])

if __name__ == '__main__': unittest.main()
