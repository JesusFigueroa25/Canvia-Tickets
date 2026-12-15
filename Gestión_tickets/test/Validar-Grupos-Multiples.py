"""Contraste GET de los tres consolidados. No modifica datos ni llama a IA."""
import argparse
import json
from time import perf_counter
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

A = 'BASE DE DATOS Y EBS'
B = 'N1 Cross Enterprise Data & SAP Platforms'
CASOS = {'incident-consolidated': (0, 0), 'requirement-consolidated': (17, 13), 'task-consolidated': (31, 41)}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--base', default='http://127.0.0.1:8080')
    p.add_argument('--desde', default='2026-11-01')
    p.add_argument('--hasta', default='2026-11-30')
    p.add_argument('--nombre', default='Jara Figueroa,Nemberk Jesús')
    p.add_argument('--estricto', action='store_true', help='Exigir también línea base histórica para la selección predeterminada')
    args = p.parse_args()
    resultados = []
    def comprobar(etiqueta, ok):
        resultados.append(bool(ok))
        print(f'[{"PASS" if ok else "FAIL"}] {etiqueta}')
    def get(modulo, endpoint, grupos):
        params = [('desde',args.desde),('hasta',args.hasta)]
        if args.nombre:
            params.append(('nombre_resolutor',args.nombre))
        params.extend(('grupo_resolutor', g) for g in grupos)
        url = f'{args.base.rstrip("/")}/{modulo}/{endpoint}?{urlencode(params)}'
        t = perf_counter()
        with urlopen(Request(url,headers={'Accept':'application/json'}), timeout=180) as response:
            datos = json.load(response)
        print(f'  GET {endpoint}: {(perf_counter()-t)*1000:.1f} ms')
        return datos
    for modulo, historico in CASOS.items():
        print(f'\n=== {modulo} ===')
        try:
            uno = get(modulo,'kpis',[A]); dos = get(modulo,'kpis',[B]); ambos = get(modulo,'kpis',[A,B]); invertido = get(modulo,'kpis',[B,A,B]); todos = get(modulo,'kpis',[])
            x,y,z = (d['total_tickets'] for d in (uno,dos,ambos))
            print(f'  BD/EBS={x} | N1={y} | Ambos={z} | Todos={todos["total_tickets"]}')
            comprobar('Unión de grupos: conteo de tickets', z == x+y)
            comprobar('Unión de grupos: alta criticidad', ambos['alta_criticidad'] == uno['alta_criticidad']+dos['alta_criticidad'])
            comprobar('Orden y duplicados no alteran KPIs', ambos == invertido)
            comprobar('Todos incluye la selección', todos['total_tickets'] >= z)
            comprobar('Volumen mensual coincide', sum(r['tickets'] for r in get(modulo,'volumen-mensual',[A,B])) == z)
            comprobar('Distribución de proyectos coincide', sum(r['cantidad'] for r in get(modulo,'proyectos',[A,B])) == z)
            comprobar('Rendimiento por resolutor coincide', get(modulo,'rendimiento-resolutores',[A,B])['total_general'] == z)
            if (args.desde,args.hasta,args.nombre)==('2026-11-01','2026-11-30','Jara Figueroa,Nemberk Jesús'):
                if args.estricto:
                    comprobar(f'Línea base histórica {historico}', (x,y)==historico)
                elif (x,y)!=historico:
                    print(f'  [WARN] Línea base histórica {historico}; comprobar importaciones y filtros.')
                else:
                    print(f'  [OK] Coincide línea base histórica {historico}')
        except (HTTPError, URLError, TimeoutError, ValueError, KeyError, TypeError) as exc:
            comprobar(f'Error de validación: {type(exc).__name__}: {exc}', False)
    print(f'\nRESUMEN: PASS={sum(resultados)} FAIL={len(resultados)-sum(resultados)}')
    return 0 if resultados and all(resultados) else 1


if __name__ == '__main__':
    raise SystemExit(main())
