# Solo lectura. Situar en Gestión_tickets\test. Ejecutar desde Gestión_tickets.
param(
  [string]$BaseUrl = 'http://127.0.0.1:8080',
  [string]$Desde = '2026-01-01',
  [string]$Hasta = '2026-12-31',
  [string]$Grupo = 'BASE DE DATOS Y EBS'
)
$ErrorActionPreference = 'Stop'
$grupoCodificado = [uri]::EscapeDataString($Grupo)
$parametros = "desde=$Desde&hasta=$Hasta&grupo_resolutor=$grupoCodificado&todos_proyectos=true"
$raiz = $BaseUrl.TrimEnd('/') + '/tickets-report-times'

function Solicitar([string]$Ruta) {
  $direccion = "$raiz/$Ruta`?$parametros"
  $cronometro = [System.Diagnostics.Stopwatch]::StartNew()
  $datos = Invoke-RestMethod -Method GET -Uri $direccion -TimeoutSec 120
  $cronometro.Stop()
  Write-Host ("{0} respondio en {1:N2} segundos" -f $Ruta, $cronometro.Elapsed.TotalSeconds)
  return $datos
}
try {
  $resolutores = Solicitar 'tiempos-resolutores-matriz'
  $proyectos = Solicitar 'tiempos-proyectos-matriz'
  $volumen = Solicitar 'volumen-mensual'
  $segundosVolumen = [double](($volumen | Measure-Object -Property segundos_totales -Sum).Sum)
  Write-Host ''
  Write-Host "Resolutores: $($resolutores.items.Count) filas de $($resolutores.total)" 
  Write-Host "Proyectos: $($proyectos.items.Count) filas de $($proyectos.total)"
  $sumR = [double](($resolutores.items | Measure-Object -Property segundos_totales -Sum).Sum)
  $sumP = [double](($proyectos.items | Measure-Object -Property segundos_totales -Sum).Sum)
  Write-Host ("Segundos: resolutores={0} proyectos={1} volumen={2}" -f $sumR, $sumP, $segundosVolumen)
  $mesesR = @($resolutores.items | Select-Object -ExpandProperty periodo -Unique | Sort-Object)
  $mesesP = @($proyectos.items | Select-Object -ExpandProperty periodo -Unique | Sort-Object)
  Write-Host "Meses resolutores: $($mesesR -join ', ')"
  Write-Host "Meses proyectos: $($mesesP -join ', ')"
  if ($resolutores.total -ne $resolutores.items.Count -or $proyectos.total -ne $proyectos.items.Count) {
    throw 'Una matriz devolvio un total distinto a sus items.'
  }
  if ([math]::Abs($sumR - $sumP) -gt 0.01 -or [math]::Abs($sumR - $segundosVolumen) -gt 0.01) {
    throw 'Las matrices no concilian con el volumen mensual.'
  }
  Write-Host 'VALIDACION CORRECTA: datos completos y segundos conciliados.' -ForegroundColor Green
} catch {
  Write-Error ("VALIDACION FALLIDA: " + $_.Exception.Message)
  exit 1
}
