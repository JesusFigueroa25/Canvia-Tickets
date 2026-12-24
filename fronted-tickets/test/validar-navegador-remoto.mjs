import {test} from 'node:test';
import assert from 'node:assert/strict';
import {urlWebSocketNavegador, visorOcupado, puedeAbrirVisor} from '../src/app/components/pages/automatizaciones/remote-browser.utils.ts';

const estado = (c = {}) => ({habilitado:true,disponible:true,estado:'DISPONIBLE',visor_conectado:false,puede_abrir:true,...c});
test('mantiene prefijo público de CANVIA y WSS del mismo origen', () => {
  assert.equal(urlWebSocketNavegador('https://canvia.example.test/canvia/','https://canvia.example.test'),'wss://canvia.example.test/canvia/api/automatizaciones/navegador/ws');
});
test('soporta aplicación instalada en raíz HTTPS', () => {
  assert.equal(urlWebSocketNavegador('https://canvia.example.test/','https://canvia.example.test'),'wss://canvia.example.test/api/automatizaciones/navegador/ws');
});
test('no abre WebSocket inseguro en Windows HTTP', () => {
  assert.throws(()=>urlWebSocketNavegador('http://localhost:4200/','http://localhost:4200'));
});
test('rechaza otro origen y URLs con credenciales', () => {
  assert.throws(()=>urlWebSocketNavegador('https://otra.example.test/','https://canvia.example.test'));
  assert.throws(()=>urlWebSocketNavegador('https://user:secret@canvia.example.test/','https://canvia.example.test'));
});
test('visor deshabilitado no afecta controles existentes', () => {
  assert.equal(visorOcupado(null),false);
  assert.equal(visorOcupado(estado({habilitado:false,estado:'OCUPADO'})),false);
  assert.equal(puedeAbrirVisor(estado({habilitado:false})),false);
});
test('solo puede abrir el visor con disponibilidad y permiso del backend', () => {
  assert.equal(puedeAbrirVisor(estado()),true);
  assert.equal(puedeAbrirVisor(estado({disponible:false})),false);
  assert.equal(puedeAbrirVisor(estado({puede_abrir:false})),false);
});
test('reservado o conectado bloquea nuevas acciones aunque haya disponibilidad', () => {
  for (const c of [{estado:'OCUPADO'},{estado:'CONECTADO'},{visor_conectado:true}]) {
    assert.equal(visorOcupado(estado(c)),true);
    assert.equal(puedeAbrirVisor(estado(c)),false);
  }
});
test('no disponible no se confunde con una reserva activa', () => {
  const e=estado({estado:'NO_DISPONIBLE',disponible:false,puede_abrir:false});
  assert.equal(visorOcupado(e),false);
  assert.equal(puedeAbrirVisor(e),false);
});
