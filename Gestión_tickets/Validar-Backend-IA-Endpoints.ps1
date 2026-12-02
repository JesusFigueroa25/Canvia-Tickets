<#
VALIDACION FUNCIONAL READ-ONLY (ENDPOINTS) PARA CANVIA - NO MODIFICA ARCHIVOS NI SQL.
Ubicacion EXACTA:
  C:\PROYECTO - GESTION TICKETS\Gestión_tickets\Validar-Backend-IA-Endpoints.ps1

Ejecutar en PowerShell 5.1 desde C:\PROYECTO - GESTION TICKETS\Gestión_tickets:
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\Validar-Backend-IA-Endpoints.ps1" -Periodo "2026-10"
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\Validar-Backend-IA-Endpoints.ps1" -Periodo "2026-10" -Buscar "JVM"
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\Validar-Backend-IA-Endpoints.ps1" -Periodo "2026-10" -ExigirIA
#>
param(
    [ValidatePattern('^(19|20)\d{2}-(0[1-9]|1[0-2])$')]
    [string]$Periodo = '2026-10',
    [string]$Base = 'http://127.0.0.1:8080/incident-consolidated',
    [string]$Grupo = 'BASE DE DATOS Y EBS',
    [string]$Buscar = '',
    [ValidateRange(1, 10)]
    [int]$LimiteAlertas = 3,
    [switch]$ExigirIA
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$OutputEncoding = [Console]::OutputEncoding

function Exigir([bool]$Condicion, [string]$Mensaje) {
    if (-not $Condicion) { throw ("VALIDACION FALLIDA: " + $Mensaje) }
}

function InterpretarJsonUTF8([object]$Respuesta) {
    # WinPS 5.1 puede suponer Latin-1 para application/json sin charset;
    # no usar .Content ni Invoke-RestMethod para comparar textos de ambos endpoints.
    $stream = $Respuesta.RawContentStream
    if ($null -eq $stream) { throw 'La respuesta HTTP no contiene RawContentStream' }
    if ($stream.CanSeek) { $stream.Position = 0 }
    $memoria = New-Object System.IO.MemoryStream
    try {
        $stream.CopyTo($memoria)
        $validadorUtf8 = [System.Text.UTF8Encoding]::new($false, $true)
        $textoJson = $validadorUtf8.GetString($memoria.ToArray())
        return ConvertFrom-Json -InputObject $textoJson
    }
    finally { $memoria.Dispose() }
}

function PublicarJson([string]$Ruta, [object]$Datos) {
    $json = ConvertTo-Json -InputObject $Datos -Depth 20 -Compress
    $cuerpo = [Text.Encoding]::UTF8.GetBytes($json)
    $respuesta = Invoke-WebRequest -Uri ($Base.TrimEnd('/') + $Ruta) -Method Post `
        -Body $cuerpo -ContentType 'application/json; charset=utf-8' `
        -Headers @{ Accept = 'application/json' } -UseBasicParsing `
        -TimeoutSec 300 -ErrorAction Stop
    return InterpretarJsonUTF8 $respuesta
}

function ObtenerJson([string]$Uri) {
    $respuesta = Invoke-WebRequest -Method Get -Uri $Uri `
        -Headers @{ Accept = 'application/json' } -UseBasicParsing `
        -TimeoutSec 180 -ErrorAction Stop
    return InterpretarJsonUTF8 $respuesta
}

function NombreMes([string]$Clave) {
    $nombres = @('Enero','Febrero','Marzo','Abril','Mayo','Junio',
                 'Julio','Agosto','Septiembre','Octubre','Noviembre','Diciembre')
    $fecha = [datetime]::ParseExact(($Clave + '-01'), 'yyyy-MM-dd',
        [Globalization.CultureInfo]::InvariantCulture)
    return ($nombres[$fecha.Month - 1] + ' de ' + $fecha.Year)
}

function CodigoUTF16([string]$Valor) {
    $codigos = @()
    foreach ($caracter in $Valor.ToCharArray()) {
        $codigos += ('{0:X4}' -f [int][char]$caracter)
    }
    return ($codigos -join ' ')
}

try {
    $mes = [datetime]::ParseExact(($Periodo + '-01'), 'yyyy-MM-dd',
        [Globalization.CultureInfo]::InvariantCulture)
    $mesAnterior = $mes.AddMonths(-1)
    $filtros = @{
        desde = $mesAnterior.ToString('yyyy-MM-dd')
        hasta = $mes.AddMonths(1).AddDays(-1).ToString('yyyy-MM-dd')
        grupo_resolutor = $Grupo
        proyectos_excluidos = @()
        tipo_incidente = @()
    }

    Write-Host "`n=== 1. DIAGNOSTICO DE TENDENCIAS Y TOP 4 ===" -ForegroundColor Cyan
    $diagnostico = PublicarJson '/ia/diagnostico-tendencias' @{
        filtros = $filtros
        periodo_objetivo = $Periodo
        alcance = 'global'
        limite_proyectos = 8  # Compatibilidad con Angular anterior: el backend limita a 4.
        limite_descripciones = 8
    }
    $c = $diagnostico.comparacion
    Exigir ($null -ne $c) 'Falta comparacion mensual'
    Exigir ($c.comparacion_valida -eq $true) 'Mes objetivo sin comparacion valida'
    Exigir ($null -ne $c.delta) 'Delta mensual indefinido'
    Exigir ([int]$c.delta -eq ([int]$c.tickets_actual - [int]$c.tickets_anterior)) 'Delta global distinto a actual - anterior'
    Exigir ($diagnostico.conciliacion_proyectos -eq $true) 'La conciliacion global de proyectos no es verdadera'
    Exigir ($c.periodo_anterior_nombre -ceq (NombreMes $mesAnterior.ToString('yyyy-MM'))) 'Nombre del mes anterior incorrecto'
    Exigir ($c.periodo_actual_nombre -ceq (NombreMes $Periodo)) 'Nombre del mes actual incorrecto'
    Exigir (-not [string]::IsNullOrWhiteSpace([string]$diagnostico.resumen_ejecutivo)) 'Falta resumen ejecutivo'
    Exigir ($diagnostico.resumen_ejecutivo -notmatch '\b(?:19|20)\d{2}-(?:0[1-9]|1[0-2])\b') 'El resumen contiene codigos YYYY-MM en lugar de nombres de meses'

    $proyectos = @($diagnostico.proyectos | Where-Object { $null -ne $_ })
    $explicaciones = @($diagnostico.explicaciones_por_proyecto | Where-Object { $null -ne $_ })
    Exigir ($proyectos.Count -le 4) 'El diagnostico devuelve mas de cuatro proyectos'
    Exigir ($explicaciones.Count -le 4) 'Devuelve mas de cuatro explicaciones por proyecto'
    $sumaProyectos = 0
    foreach ($p in $proyectos) {
        Exigir ([int]$p.delta -eq ([int]$p.actual - [int]$p.anterior)) ("Delta de proyecto " + $p.nombre)
        $sumaProyectos += [int]$p.delta
        Write-Host ("PROYECTO: {0} | Delta: {1:+0;-0;0}" -f $p.nombre, [int]$p.delta)
    }
    Exigir (($sumaProyectos + [int]$diagnostico.otros_proyectos_delta) -eq [int]$c.delta) 'Top proyectos + saldo no coincide con la variacion mensual'

    foreach ($p in $explicaciones) {
        Exigir ([int]$p.delta -eq ([int]$p.actual - [int]$p.anterior)) ("Delta detalle " + $p.proyecto)
        $tipos = @($p.factores | Where-Object { $_.dimension -eq 'tipo_incidente' })
        $sumaTipos = 0
        foreach ($f in @($p.factores | Where-Object { $null -ne $_ })) {
            Exigir ([int]$f.delta -eq ([int]$f.actual - [int]$f.anterior)) ("Delta factor en " + $p.proyecto)
        }
        foreach ($tipo in $tipos) { $sumaTipos += [int]$tipo.delta }
        Exigir ([int]$p.otros_tipos_delta -eq ([int]$p.delta - $sumaTipos)) ("Saldo de tipos en " + $p.proyecto)
        foreach ($campo in @('interpretacion','como_verificar','diagnostico_tecnico',
                             'accion_recomendada','accion_preventiva','indicador_seguimiento')) {
            Exigir (-not [string]::IsNullOrWhiteSpace([string]$p.$campo)) ("Falta campo " + $campo + ' en ' + $p.proyecto)
        }
    }

    $evolucion = @($diagnostico.evolucion_mensual | Where-Object { $null -ne $_ })
    Exigir ($evolucion.Count -eq 6) 'No se recibieron los seis meses de evolucion'
    for ($i = 0; $i -lt $evolucion.Count; $i++) {
        $fila = $evolucion[$i]
        Exigir ($fila.periodo_nombre -ceq (NombreMes $fila.periodo)) ('Nombre mensual incorrecto: ' + $fila.periodo)
        if ($i -gt 0) {
            Exigir ([int]$fila.delta -eq ([int]$fila.tickets - [int]$evolucion[$i-1].tickets)) ('Delta mensual en ' + $fila.periodo)
        }
    }
    if ($ExigirIA) { Exigir ($diagnostico.origen -ceq 'ia') ('Diagnostico no provino de IA: ' + $diagnostico.advertencia) }
    Write-Host ('Diagnostico: {0} | {1} -> {2} | Delta: {3} | Proyectos: {4}' -f `
        $diagnostico.origen, $c.tickets_anterior, $c.tickets_actual, $c.delta, $proyectos.Count) -ForegroundColor Green
    Write-Host ('Resumen: ' + $diagnostico.resumen_ejecutivo)

    Write-Host "`n=== 2. RANKING EXACTO /explorador-descripciones ===" -ForegroundColor Cyan
    $buscarEfectiva = $Buscar.Trim()
    $mitigacion = PublicarJson '/ia/mitigacion-alertas' @{
        filtros = $filtros
        buscar = $buscarEfectiva
        limite = $LimiteAlertas
    }
    $qs = '?desde=' + $filtros.desde + '&hasta=' + $filtros.hasta +
        '&grupo_resolutor=' + [uri]::EscapeDataString($Grupo) +
        '&pagina=1&tamano=' + $LimiteAlertas
    if ($buscarEfectiva.Length -gt 0) {
        $qs += '&buscar=' + [uri]::EscapeDataString($buscarEfectiva)
    }
    $explorador = ObtenerJson ($Base.TrimEnd('/') + '/explorador-descripciones' + $qs)
    $alertas = @($mitigacion.alertas | Where-Object { $null -ne $_ })
    $ranking = @($explorador.descripciones | Where-Object { $null -ne $_ })
    Exigir ($alertas.Count -eq $ranking.Count) ('Top distinto: IA=' + $alertas.Count + ', Explorador=' + $ranking.Count)
    for ($i=0; $i -lt $alertas.Count; $i++) {
        $a = $alertas[$i]
        $e = $ranking[$i]
        $igual = [string]::Equals([string]$a.descripcion, [string]$e.descripcion,
                                   [StringComparison]::Ordinal)
        if (-not $igual) {
            Write-Host ("DIFERENCIA EN TOP {0}:" -f ($i+1)) -ForegroundColor Red
            Write-Host ('  Mitigacion: [' + $a.descripcion + ']')
            Write-Host ('  Explorador: [' + $e.descripcion + ']')
            Write-Host ('  UTF16 IA: ' + (CodigoUTF16 ([string]$a.descripcion)))
            Write-Host ('  UTF16 EX: ' + (CodigoUTF16 ([string]$e.descripcion)))
        }
        Exigir ($igual) ('Top ' + ($i+1) + ': descripciones no son identicas byte a byte')
        Exigir ([int]$a.total_tickets -eq [int]$e.total_tickets) ('Top ' + ($i+1) + ': los conteos no coinciden')
        foreach ($campo in @('hipotesis','accion_sugerida','como_verificar',
                             'accion_preventiva','indicador_seguimiento')) {
            Exigir (-not [string]::IsNullOrWhiteSpace([string]$a.$campo)) ("Top " + ($i+1) + ': falta ' + $campo)
        }
        Exigir ($a.origen_recomendacion -in @('ia', 'reglas')) ('Top ' + ($i+1) + ': origen incorrecto')
        if ($a.perfil_tecnico.categoria -in @('deadlock_jvm','bloqueo_jvm')) {
            Exigir ([string]$a.accion_sugerida -match '(?i)thread|hilo|jvm|java|monitor|sincronizaci') ('Top ' + ($i+1) + ': la ACCION no investiga JVM')
            Exigir ([string]$a.accion_sugerida -notmatch '(?i)planes? de ejecuci[oó]n|sql_id|sesiones? bloqueadoras?') ('Top ' + ($i+1) + ': recomendacion JVM confundida con SQL')
        }
        Write-Host ("ALERTA {0} | Tickets: {1} | Perfil: {2} | Recomendacion: {3}" -f `
            ($i+1), $a.total_tickets, $a.perfil_tecnico.categoria, $a.origen_recomendacion)
        Write-Host ('  Diagnostico: ' + $a.hipotesis)
        Write-Host ('  Accion: ' + $a.accion_sugerida)
        Write-Host ('  Prevencion: ' + $a.accion_preventiva)
        Write-Host ('  Indicador: ' + $a.indicador_seguimiento)
    }
    if ($ExigirIA) {
        Exigir ($mitigacion.origen -ceq 'ia') ('Mitigacion no provino de IA: ' + $mitigacion.advertencia)
        Exigir (@($alertas | Where-Object { $_.origen_recomendacion -ne 'ia' }).Count -eq 0) 'Algunas alertas no tienen recomendaciones del modelo'
    }
    Write-Host ('Mitigacion: ' + $mitigacion.origen + ' | Top comprobado: ' + $alertas.Count) -ForegroundColor Green
    if ($diagnostico.advertencia) { Write-Warning ('Diagnostico: ' + $diagnostico.advertencia) }
    if ($mitigacion.advertencia) { Write-Warning ('Mitigacion: ' + $mitigacion.advertencia) }
    Write-Host "`nVALIDACION FUNCIONAL APROBADA" -ForegroundColor Green
    Write-Host 'Top 4, periodos, deltas, planes tecnicos y ranking exacto del explorador coinciden.'
    exit 0
}
catch {
    Write-Host ("`n" + $_.Exception.Message) -ForegroundColor Red
    exit 1
}
