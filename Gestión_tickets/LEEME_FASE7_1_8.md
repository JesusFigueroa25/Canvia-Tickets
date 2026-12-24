# CANVIA — Fase 7.1.8: integridad programada

Aplicar sobre la versión que ya contiene la fase 7.1.7 y la 7.1.6.1.
Copiar manualmente los archivos del ZIP a Gestión_tickets. No reemplazar los ETL ni el archivo de entorno.

- Solo para ejecuciones con schedule_key: ambos reportes, rango calendario de Lima, metadatos exactos, archivos distintos, tamaño informado, CRC ZIP y estructura XLSX, cabeceras originales, parsers originales y fechas operativas (Action_End_Date / Date_Work_Created).
- Límites: 50 MiB de archivo (existente en downloader) y 512 MiB de miembros ZIP expandidos.
- Los ETL preservan ocurrencias repetidas; no se aplica deduplicación adicional.
- Un reporte vacío se bloquea según el contrato actual del ETL; no se inventan acciones.
- Se guardan conteos y huellas SHA-256, sin datos individuales ni rutas. La huella se vuelve a comprobar antes de entrar al importador. No es una garantía contra un tercero con escritura concurrente sobre el directorio de trabajo.
- VALIDACION_LOCAL_OK no prueba la totalidad de filas de ServiceAide: cobertura_origen=NO_VERIFICADA. No existe un conteo independiente de origen disponible en el contrato del downloader. Validar antes de habilitar importaciones; revisar conteos contra un reporte real.
- Importación programada: si el importador indica COMPLETADO, se exige filas_excel y filas_staging iguales al conteo local, cero rechazadas y auditoría CONFIRMADO_SQL con ID positivo para ambos reportes. En discrepancias se conserva la evidencia y se registra REVISION_REQUERIDA. No implica rollback ni repetir commits. PARCIAL y ERROR conservan sus estados.
- No modifica el flujo manual, tablas SQL, caché, SSO/MFA, SMTP, configuración del worker ni frontend.

## Probar en Windows

```powershell
cd "C:\PROYECTO - GESTION TICKETS\Gestión_tickets"
py -3.13 -m unittest discover -s test -p "test_automatizaciones_integridad.py" -v
py -3.13 -m unittest discover -s test -p "test_automatizaciones*.py" -v
py -3.13 -m unittest discover -s test -p "test_email_sender.py" -v
```

Validaciones realizadas en Python 3.12.16 con los ETL compartidos: 20 pruebas nuevas aprobadas; 146 pruebas de automatización incluyendo las nuevas. No hubo conexión a ServiceAide, SMTP real ni SQL Server.
Mantener los flags programados y SMTP como están (0) hasta completar la siguiente validación.
