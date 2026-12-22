import unittest,tempfile,os,sqlite3
from unittest.mock import Mock
from app.automations import store,engine
class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.old=os.environ.get('CANVIA_AUTOMATIONS_DB'); os.environ['CANVIA_AUTOMATIONS_DB']=self.tmp.name+'/db.sqlite'; store.init()
    def tearDown(self):
        if self.old is None: os.environ.pop('CANVIA_AUTOMATIONS_DB',None)
        else: os.environ['CANVIA_AUTOMATIONS_DB']=self.old
        self.tmp.cleanup()
    def job(self,mode='validar'):
        store.enqueue('01-12-2026','02-12-2026',mode); return store.claim()
    def test_lock(self):
        self.job(); self.assertRaises(sqlite3.IntegrityError,store.enqueue,'01-12-2026','02-12-2026','validar')
    def test_validation(self):
        importer=Mock(); engine.execute(self.job(),lambda *_:{'estado':'COMPLETADO'},lambda _: {'proceso':1},importer); importer.assert_not_called(); self.assertEqual(store.history()[0]['state'],'COMPLETADO')
    def test_block(self):
        importer=Mock(); engine.execute(self.job('importar'),lambda *_:{'estado':'COMPLETADO'},lambda _: {},importer); importer.assert_not_called(); self.assertEqual(store.history()[0]['state'],'IMPORTACION_BLOQUEADA')
    def test_partial(self):
        validator=Mock(); engine.execute(self.job(),lambda *_:{'estado':'PARCIAL'},validator,Mock()); validator.assert_not_called()
    def test_recover(self):
        self.job(); store.recover(); self.assertEqual(store.history()[0]['state'],'REVISION_REQUERIDA')
    def test_auth(self):
        engine.execute(self.job(),lambda *_:{'estado':'ERROR','reportes':[{'estado':'SESION_EXPIRADA'}]},Mock(),Mock()); store.resume(); self.assertEqual(store.history()[0]['state'],'PENDIENTE')
if __name__=='__main__': unittest.main()
