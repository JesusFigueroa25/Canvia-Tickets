import argparse
import json
from pathlib import Path
from app.integrations.serviceaide.ocupabilidad_downloader import parsear_rango, sesion_interactiva, descargar_ambos

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--desde", required=True)
    parser.add_argument("--hasta", required=True)
    args = parser.parse_args()
    try:
        parsear_rango(args.desde, args.hasta)
    except ValueError as exc:
        parser.error(str(exc))
    from datetime import datetime
    if (datetime.strptime(args.hasta, "%d-%m-%Y") - datetime.strptime(args.desde, "%d-%m-%Y")).days > 30:
        print("ADVERTENCIA: rango superior a 30 dias; Jaspersoft puede fallar.")
    with sesion_interactiva() as (context, csrf, error_type, summary):
        resultado = descargar_ambos(context, csrf, error_type, args.desde, args.hasta, Path(__file__).resolve().parent)
        print(json.dumps(resultado, indent=2, ensure_ascii=False))
    raise SystemExit(0 if resultado["estado"] == "COMPLETADO" else 1)
