import { test } from 'node:test';
import assert from 'node:assert/strict';
import { estadoConexion, estadoSql, comandoActivo, diasRango, esActivo, etiquetaEstado, fechaApi, fechaHoraLima, fechaLima, leerResultado, rangoInicial, requiereAtencion } from '../src/app/components/pages/automatizaciones/automatizaciones.utils.ts';

test('fechas de Lima independientes de la zona horaria del equipo', () => {
  assert.equal(fechaLima(new Date('2026-12-22T02:00:00Z')), '2026-12-21');
  assert.equal(fechaLima(new Date('2026-12-22T05:00:00Z')), '2026-12-22');
  assert.deepEqual(rangoInicial(new Date('2026-12-22T05:00:00Z')), { desde:'2026-12-01', hasta:'2026-12-22' });
  assert.deepEqual(rangoInicial(new Date('2027-01-01T05:00:00Z')), { desde:'2026-12-31', hasta:'2027-01-01' });
});
test('rango válido y aviso >30 días, sin impedir la captura', () => {
  assert.equal(diasRango('2026-12-15','2026-12-21'),6);
  assert.equal(diasRango('2026-11-01','2026-12-01'),30);
  assert.equal(diasRango('2026-11-01','2026-12-02'),31);
});
test('igualdad, inversión y fechas inexistentes se rechazan', () => {
  for (const [a,b] of [['2026-12-21','2026-12-21'],['2026-12-22','2026-12-21'],['2026-02-30','2026-03-01'],['','2026-01-01']]) assert.equal(diasRango(a,b),null);
  assert.equal(diasRango('2028-02-29','2028-03-01'),1);
  assert.throws(() => fechaApi('2026-02-30'));
});
test('formato del contrato FastAPI DD-MM-YYYY', () => assert.equal(fechaApi('2026-12-21'),'21-12-2026'));
test('bloqueos de ejecución según índice uno-activo del store', () => {
  for (const e of ['PENDIENTE','DESCARGANDO','VALIDANDO','IMPORTANDO','AUTENTICACION_REQUERIDA']) assert.equal(esActivo(e),true);
  for (const e of ['COMPLETADO','ERROR','IMPORTACION_BLOQUEADA','REVISION_REQUERIDA','PARCIAL']) assert.equal(esActivo(e),false);
});
test('autenticación pendiente también requiere atención', () => {
  assert.equal(requiereAtencion('AUTENTICACION_REQUERIDA'),true);
  assert.equal(requiereAtencion('DESCARGANDO'),false);
  assert.equal(requiereAtencion('COMPLETADO'),false);
  assert.equal(requiereAtencion('ERROR'),true);
  assert.equal(requiereAtencion('PARCIAL'),true);
});
test('resultado de validación real, JSON almacenado como texto', () => {
  const r=leerResultado('{"proceso":474,"manual":158}');
  assert.deepEqual(r.validacion,{proceso:474,manual:158});
  assert.equal(r.noReconocido,false);
  assert.equal(r.importacion.length,0);
});
test('resultado de importación, conteos cero preservados', () => {
  const r=leerResultado(JSON.stringify({validacion:{proceso:474,manual:158},importacion:[{tipo:'proceso',estado:'IMPORTADO',filas_excel:474,nuevos:0,modificados:1,sin_cambios:473,filas_rechazadas:0},{tipo:'manual',estado:'IMPORTADO',filas_excel:158,nuevos:0,modificados:0,sin_cambios:158}]}));
  assert.equal(r.importacion.length,2);
  assert.equal(r.importacion[0].nuevos,0);
  assert.equal(r.importacion[1].modificados,0);
  assert.equal(r.validacion.manual,158);
});
test('resultado de descarga fallida y autenticación', () => {
  const r=leerResultado('{"descarga":"ERROR","reportes":[{"tipo":"proceso","estado":"AUTENTICACION_REQUERIDA","codigo":8}]}');
  assert.equal(r.descarga,'ERROR'); assert.equal(r.reportes[0].codigo,8);
});
test('historial sin resultado, inválido o con esquema desconocido', () => {
  assert.equal(leerResultado(null).noReconocido,false);
  for (const v of ['{','null','[]','{"foo":1}']) assert.equal(leerResultado(v).noReconocido,true);
  assert.equal(leerResultado('{"validacion":{"proceso":0}}').validacion.proceso,0);
});
test('etiquetas de estados conocidos y futuros; hora válida y inválida', () => {
  assert.equal(etiquetaEstado('AUTENTICACION_REQUERIDA'),'Autenticación requerida');
  assert.equal(etiquetaEstado('ESTADO_NUEVO'),'estado nuevo');
  assert.equal(fechaHoraLima('no fecha'),'—');
  assert.ok(fechaHoraLima('2026-12-22T05:00:00Z').includes('00:00:00'));
});


test('estado de conexión diferencia worker caído y verificación de acceso vencida', () => {
  assert.equal(estadoConexion(null), 'Sin información');
  assert.equal(estadoConexion({worker:'NO_DISPONIBLE',sesion:'ACCESO_VERIFICADO'}), 'Worker no disponible');
  assert.equal(estadoConexion({worker:'ACTIVO',sesion:'VERIFICACION_VENCIDA'}), 'Verificación vencida');
  assert.equal(estadoConexion({worker:'ACTIVO',sesion:'ACCESO_VERIFICADO'}), 'Acceso verificado');
  assert.equal(comandoActivo({comando:{estado:'EN_CURSO'}}), true);
  assert.equal(comandoActivo({comando:{estado:'COMPLETADO'}}), false);
});
const runSql = (items, mode='importar', state='COMPLETADO') => ({mode,state,result:JSON.stringify({importacion:items})});
const itemSql = (tipo,id,estado='CONFIRMADO_SQL') => ({tipo,estado:'IMPORTADO',auditoria:{id,estado}});
test('solo dos auditorías SQL válidas de ambas fuentes confirman una ejecución', () => {
  assert.equal(estadoSql(runSql([itemSql('proceso',51),itemSql('manual',52)])), 'Confirmado en SQL');
  assert.equal(estadoSql(runSql([itemSql('proceso',51),itemSql('proceso',52)])), 'Importación parcial');
  assert.equal(estadoSql(runSql([itemSql('proceso',51),itemSql('manual',52)],'validar')), 'Sin importación');
  assert.equal(estadoSql(runSql([itemSql('proceso',51)],'importar','PARCIAL')), 'Importación parcial');
});
test('historial antiguo y fallos de auditoría no se presentan como importación verificada', () => {
  assert.equal(estadoSql(runSql([{tipo:'proceso',estado:'IMPORTADO'},{tipo:'manual',estado:'IMPORTADO'}])), 'Reportado por ETL');
  assert.equal(estadoSql(runSql([itemSql('proceso',51),itemSql('manual',52,'NO_VERIFICADO')])), 'Auditoría no verificada');
  assert.equal(estadoSql(runSql([itemSql('proceso',51),itemSql('manual',52,'NO_COINCIDE')])), 'Revisar auditoría');
  assert.equal(estadoSql(runSql([itemSql('proceso',51),itemSql('manual',0)])), 'Auditoría no verificada');
  assert.equal(estadoSql(runSql([itemSql('proceso',51),itemSql('manual',52)],'importar','PARCIAL')), 'Importación parcial');
});
test('dos reportes no pueden confirmar con un ID de auditoría duplicado', () => {
  assert.equal(estadoSql(runSql([itemSql('proceso',51),itemSql('manual',51)])), 'Auditoría no verificada');
});

test('calendario conserva fechas civiles en distintas zonas horarias', async () => {
  const { fechaCalendario, isoCalendario } = await import('../src/app/components/pages/automatizaciones/automatizaciones.utils.ts');
  for (const tz of ['America/Lima','UTC','Asia/Tokyo','America/New_York']) {
    const previous = process.env.TZ;
    try {
      process.env.TZ = tz;
      for (const iso of ['2026-12-23','2028-02-29','2026-03-08','2026-11-01','2027-01-01']) {
        const fecha = fechaCalendario(iso);
        assert.equal(isoCalendario(fecha), iso);
        assert.equal(fechaApi(isoCalendario(fecha)), iso.split('-').reverse().join('-'));
      }
      assert.equal(fechaCalendario('2026-02-30'), null);
      assert.equal(isoCalendario(new Date(NaN)), '');
      assert.equal(isoCalendario(null), '');
    } finally {
      if (previous === undefined) delete process.env.TZ; else process.env.TZ = previous;
    }
  }
});
