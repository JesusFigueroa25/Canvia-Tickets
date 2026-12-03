<#
VALIDACION READ-ONLY DE ENDPOINTS CANVIA + PERTINENCIA JVM. NO MODIFICA ARCHIVOS NI SQL.
Ubicacion EXACTA:
  C:\PROYECTO - GESTION TICKETS\Gestión_tickets\Validar-Backend-IA-Contexto.ps1

Ejecutar en PowerShell 5.1 desde C:\PROYECTO - GESTION TICKETS\Gestión_tickets:
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\Validar-Backend-IA-Contexto.ps1" -Periodo "2026-10"
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\Validar-Backend-IA-Contexto.ps1" -Periodo "2026-10" -Buscar "JVM"
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\Validar-Backend-IA-Contexto.ps1" -Periodo "2026-10" -ExigirIA
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\Validar-Backend-IA-Contexto.ps1" -Periodo "2026-10" -SoloMitigacion -Buscar "JVM"
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\Validar-Backend-IA-Contexto.ps1" -Periodo "2026-10" -SoloTendencias
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\Validar-Backend-IA-Contexto.ps1" -Periodo "2026-10" -AuditarCalidad
#>
param(
    [ValidatePattern('^(19|20)\d{2}-(0[1-9]|1[0-2])$')]
    [string]$Periodo = '2026-10',
    [string]$Base = 'http://127.0.0.1:8080/incident-consolidated',
    [string]$Grupo = 'BASE DE DATOS Y EBS',
    [string]$Buscar = '',
    [ValidateRange(1, 10)]
    [int]$LimiteAlertas = 3,
    [switch]$ExigirIA,
    [switch]$AuditarCalidad,
    [switch]$SoloMitigacion,
    [switch]$SoloTendencias
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$OutputEncoding = [Console]::OutputEncoding
$ObservacionesCalidad = New-Object 'System.Collections.Generic.List[string]'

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
    try {
        $respuesta = Invoke-WebRequest -Uri ($Base.TrimEnd('/') + $Ruta) -Method Post `
            -Body $cuerpo -ContentType 'application/json; charset=utf-8' `
            -Headers @{ Accept = 'application/json' } -UseBasicParsing `
            -TimeoutSec 300 -ErrorAction Stop
        return InterpretarJsonUTF8 $respuesta
    }
    catch {
        $errorHttp = $_
        $http = $errorHttp.Exception.Response
        if ($null -eq $http) { throw }
        $codigo = [int]$http.StatusCode
        $motivo = 'SIN_DETALLE_DISPONIBLE'
        try {
            $flujo = $http.GetResponseStream()
            $lector = New-Object System.IO.StreamReader($flujo, ([Text.UTF8Encoding]::new($false, $true)))
            try {
                $textoError = $lector.ReadToEnd()
                # WinPS 5.1 a veces consume previamente el cuerpo HTTP del 503.
                if ([string]::IsNullOrWhiteSpace($textoError)) {
                    $textoError = [string]$errorHttp.ErrorDetails.Message
                }
                if (-not [string]::IsNullOrWhiteSpace($textoError)) {
                    $errorSeguro = ConvertFrom-Json -InputObject $textoError
                    $valor = [string]$errorSeguro.detail.motivo
                    if ($valor -match '^[A-Z0-9_]{3,70}$') { $motivo = $valor }
                }
            }
            finally { $lector.Dispose() }
        }
        catch {
            # Intento alternativo: ErrorDetails está disponible aunque el stream falle.
            try {
                $errorSeguro = ConvertFrom-Json -InputObject ([string]$errorHttp.ErrorDetails.Message)
                $valor = [string]$errorSeguro.detail.motivo
                if ($valor -match '^[A-Z0-9_]{3,70}$') { $motivo = $valor }
            }
            catch { }
        }
        throw ("HTTP {0} en {1}. Motivo API: {2}" -f $codigo, $Ruta, $motivo)
    }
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

function ValidarDocumento([object]$Documento, [string]$Contexto) {
    Exigir ($null -ne $Documento) ("Falta evidencia documental: " + $Contexto)
    Exigir ($Documento.PSObject.Properties.Name -contains 'detalle_con_texto_actual') (
        "No se desplego el schema contextual de Detalle: " + $Contexto)
    Exigir ($Documento.PSObject.Properties.Name -contains 'coincidencias_causa_solucion') (
        "Faltan coincidencias documentales: " + $Contexto)
    $nAntes = [int]$Documento.examinados_anterior
    $nActual = [int]$Documento.examinados_actual
    Exigir ($nAntes -ge 0 -and $nActual -ge 0) ("Muestra negativa: " + $Contexto)
    foreach ($campo in @('detalle','causa','solucion')) {
        $campoAntes = $campo + '_con_texto_anterior'
        $campoActual = $campo + '_con_texto_actual'
        Exigir ([int]$Documento.$campoActual -ge 0 -and [int]$Documento.$campoActual -le $nActual) (
            "Conteo documental actual fuera de muestra: " + $Contexto + '/' + $campo)
        Exigir ([int]$Documento.$campoAntes -ge 0 -and [int]$Documento.$campoAntes -le $nAntes) (
            "Conteo documental anterior fuera de muestra: " + $Contexto + '/' + $campo)
        $nombreCatalogo = 'categorias_' + $campo
        foreach ($patron in @($Documento.$nombreCatalogo | Where-Object { $null -ne $_ })) {
            Exigir ([int]$patron.actual -le $nActual -and [int]$patron.anterior -le $nAntes) (
                "Menciones superiores a tickets examinados: " + $Contexto + '/' + $campo)
        }
    }
    $causas = @{}
    foreach ($fila in @($Documento.categorias_causa | Where-Object { $null -ne $_ })) {
        $causas[[string]$fila.patron] = $fila
    }
    $soluciones = @{}
    foreach ($fila in @($Documento.categorias_solucion | Where-Object { $null -ne $_ })) {
        $soluciones[[string]$fila.patron] = $fila
    }
    foreach ($fila in @($Documento.coincidencias_causa_solucion | Where-Object { $null -ne $_ })) {
        $clave = [string]$fila.patron
        Exigir ([int]$fila.actual -le [int]$Documento.causa_con_texto_actual -and
                [int]$fila.actual -le [int]$Documento.solucion_con_texto_actual) (
            "Coincidencia superior al total documentado: " + $Contexto + '/' + $clave)
        # Las listas por categoria se recortan a Top 6. Si la categoria figura
        # en ambas, reforzamos la comprobacion; si no, evitamos falsos errores.
        if ($causas.ContainsKey($clave) -and $soluciones.ContainsKey($clave)) {
            Exigir ([int]$fila.actual -le [int]$causas[$clave].actual -and
                    [int]$fila.actual -le [int]$soluciones[$clave].actual) (
                "Coincidencia superior a su fuente: " + $Contexto + '/' + $clave)
        }
    }
}

function CodigoUTF16([string]$Valor) {
    $codigos = @()
    foreach ($caracter in $Valor.ToCharArray()) {
        $codigos += ('{0:X4}' -f [int][char]$caracter)
    }
    return ($codigos -join ' ')
}

try {
    Exigir (-not ($SoloMitigacion -and $SoloTendencias)) 'No combines -SoloMitigacion con -SoloTendencias'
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

    if (-not $SoloMitigacion) {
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
        ValidarDocumento $p.evidencia_documental ('Proyecto ' + $p.proyecto)

        if ($AuditarCalidad -and $tipos.Count -gt 0) {
            $sumaTexto = ('{0:+0;-0;0}' -f [int]$sumaTipos)
            $restoTexto = ('{0:+0;-0;0}' -f [int]$p.otros_tipos_delta)
            Exigir ([string]$p.interpretacion -like ('*' + ' ' + $sumaTexto + '; los demás tipos no mostrados*')) (
                'La explicación del proyecto no identifica el subtotal de tipos destacados')
            Exigir ([string]$p.interpretacion -like ('*saldo neto de ' + $restoTexto + '*')) (
                'La explicación del proyecto no concilia los tipos no mostrados')
            $ordenTipo = @($tipos | Sort-Object -Property delta -Descending)
            $principalTipo = [string]$ordenTipo[0].nombre
            $deltaPrincipal = [int]$ordenTipo[0].delta
            $deltaSegundo = 0
            if ($ordenTipo.Count -gt 1) { $deltaSegundo = [int]$ordenTipo[1].delta }
            if ($deltaPrincipal -gt 0 -and $deltaPrincipal -ge 2 * $deltaSegundo) {
                $accion = [string]$p.accion_recomendada
                if ($principalTipo -match '(?i)disco|tablespace|espacio|storage|capacidad|filesystem' -and
                    $accion -notmatch '(?i)disco|tablespace|espacio|storage|capacidad|filesystem|crecimiento|umbral') {
                    $null = $ObservacionesCalidad.Add('Proyecto: acción no prioriza capacidad/espacio pese al tipo dominante')
                }
                if ($principalTipo -match '(?i)indisponib|caída|unavailable|sin servicio' -and
                    $accion -notmatch '(?i)disponib|instancia|servicio|monitor|caída|continuidad|infraestructura') {
                    $null = $ObservacionesCalidad.Add('Proyecto: acción no cubre disponibilidad pese al tipo dominante')
                }
            }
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
    if ($AuditarCalidad) {
        $pPrincipal = $explicaciones | Select-Object -First 1
        if ($null -ne $pPrincipal) {
            $tiposPrincipal = @($pPrincipal.factores | Where-Object { $_.dimension -eq 'tipo_incidente' })
            if ($tiposPrincipal.Count -gt 0) {
                $subtotal = 0
                foreach ($tipoItem in $tiposPrincipal) { $subtotal += [int]$tipoItem.delta }
                $subtotalTexto = ('{0:+0;-0;0}' -f $subtotal)
                $saldoTexto = ('{0:+0;-0;0}' -f [int]$pPrincipal.otros_tipos_delta)
                Exigir ([string]$diagnostico.resumen_ejecutivo -like ('*en conjunto ' + $subtotalTexto + '*')) (
                    'El resumen ejecutivo no identifica correctamente el aporte de los tipos destacados')
                Exigir ([string]$diagnostico.resumen_ejecutivo -like ('*saldo neto de ' + $saldoTexto + '*')) (
                    'El resumen ejecutivo no identifica correctamente los demás tipos')
                Exigir ([string]$diagnostico.resumen_ejecutivo -notmatch 'el resto de tipos presenta una variación neta') (
                    'El resumen vuelve a confundir el primer tipo con los tres tipos destacados')
            }
        }
        if ([string]$diagnostico.advertencia -match 'factores secundarios') {
            $null = $ObservacionesCalidad.Add('El backend detectó recomendaciones centradas en factores secundarios')
        }
        foreach ($hallazgo in @($diagnostico.hallazgos | Where-Object { $null -ne $_ })) {
            Exigir (-not [string]::IsNullOrWhiteSpace([string]$hallazgo.interpretacion)) (
                'Hallazgo sin interpretación IA: ' + [string]$hallazgo.evidencia_id)
        }
        foreach ($accionIA in @($diagnostico.acciones | Where-Object { $null -ne $_ })) {
            Exigir (-not [string]::IsNullOrWhiteSpace([string]$accionIA.entregable_verificable)) (
                'Acción sin entregable verificable: ' + [string]$accionIA.evidencia_id)
        }
    }
    if ($ExigirIA) { Exigir ($diagnostico.origen -ceq 'ia') ('Diagnostico no provino de IA: ' + $diagnostico.advertencia) }
    Write-Host ('Diagnostico: {0} | {1} -> {2} | Delta: {3} | Proyectos: {4}' -f `
        $diagnostico.origen, $c.tickets_anterior, $c.tickets_actual, $c.delta, $proyectos.Count) -ForegroundColor Green
    Write-Host ('Resumen: ' + $diagnostico.resumen_ejecutivo)
    if ($SoloTendencias) {
        Exigir ($diagnostico.origen -ceq 'ia') 'Diagnostico no provino de OpenAI'
        Write-Host "`nVALIDACION FUNCIONAL APROBADA - TENDENCIAS IA" -ForegroundColor Green
        if ($AuditarCalidad) {
            if ($ObservacionesCalidad.Count -gt 0) {
                foreach ($observacion in $ObservacionesCalidad) { Write-Warning $observacion }
                Write-Host 'CALIDAD NARRATIVA CON OBSERVACIONES: revisar con especialista.' -ForegroundColor Yellow
                exit 2
            }
            Write-Host 'AUDITORIA AUTOMATICA DE CALIDAD SIN OBSERVACIONES; la causa raiz requiere validación humana.' -ForegroundColor Green
        }
        exit 0
    }
    }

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
        Exigir ($a.origen_recomendacion -ceq 'ia') ('Top ' + ($i+1) + ': recomendacion no generada por OpenAI')
        ValidarDocumento $a.evidencia_documental ('Alerta ' + ($i+1))
        foreach ($texto in @([string]$a.hipotesis, [string]$a.accion_sugerida)) {
            Exigir ($texto -notmatch 'aunque no se ha validado una causa t[eé]cnica concreta') (
                'Texto narrativo redundante en alerta ' + ($i+1))
        }
        if ($a.perfil_tecnico.categoria -in @('deadlock_jvm','bloqueo_jvm')) {
            # Validación externa complementaria: no basta con que el texto diga JVM.
            $gcAjeno = '(?i)\b(gc|garbage collection|garbage collector|heap|recolecci[oó]n de basura|gesti[oó]n de memoria|memoria (de |en )?(la )?jvm)\b'
            foreach ($campo in @('hipotesis','accion_sugerida','como_verificar',
                                 'accion_preventiva','indicador_seguimiento')) {
                Exigir ([string]$a.$campo -notmatch $gcAjeno) (
                    'Alerta JVM ' + ($i+1) + ': ' + $campo + ' desvía el deadlock hacia Garbage Collection o memoria')
            }
            $accion = [string]$a.accion_sugerida
            $sqlAjeno = '(?i)\b(sql|oracle|mssql|bases? de datos|sesiones? bloqueadoras?|planes? de ejecuci[oó]n|logs? de transacciones? concurrentes)\b'
            Exigir ($accion -notmatch $sqlAjeno) (
                'Alerta JVM ' + ($i+1) + ': acción SQL no sustentada por el síntoma')
            Exigir ($accion -match '(?i)\b(thread|hilos?|monitores?|deadlocks?|locks?|bloqueos?|sincronizaci[oó]n|stack trace)\b') (
                'Alerta JVM ' + ($i+1) + ': no inspecciona hilos, locks ni thread dumps')
            Exigir ([string]$a.accion_preventiva -match '(?i)\b(hilos?|threads?|locks?|deadlocks?|bloqueos?|sincronizaci[oó]n|contenci[oó]n|concurrencia)\b') (
                'Alerta JVM ' + ($i+1) + ': prevención no relacionada con bloqueos de hilos')
            Exigir ([string]$a.indicador_seguimiento -match '(?i)\b(hilos?|threads?|locks?|deadlocks?|bloqueos?|sincronizaci[oó]n|contenci[oó]n|esperas?)\b') (
                'Alerta JVM ' + ($i+1) + ': indicador no mide bloqueos de hilos')
        }
        Write-Host ("ALERTA {0} | Tickets: {1} | Perfil: {2} | Recomendacion: {3}" -f `
            ($i+1), $a.total_tickets, $a.perfil_tecnico.categoria, $a.origen_recomendacion)
        Write-Host ('  Diagnostico: ' + $a.hipotesis)
        Write-Host ('  Accion: ' + $a.accion_sugerida)
        Write-Host ('  Prevencion: ' + $a.accion_preventiva)
        Write-Host ('  Indicador: ' + $a.indicador_seguimiento)

        if ($AuditarCalidad) {
            foreach ($campo in @('hipotesis','accion_sugerida','como_verificar','accion_preventiva','indicador_seguimiento')) {
                $texto = [string]$a.$campo
                if ($texto -match '(?i)realizar un análisis detallado|hacer una revisión general|sin una causa técnica concreta') {
                    $null = $ObservacionesCalidad.Add(('Alerta ' + ($i+1) + ': texto genérico en ' + $campo))
                }
            }
            # Control auxiliar de auditoria: una optimizacion operativa requiere
            # confirmacion previa. No sustituye al validador contextual Python.
            if (@('sesiones_largas', 'bloqueos_bd') -contains [string]$a.perfil_tecnico.categoria) {
                $prevencion = [string]$a.accion_preventiva
                if ($prevencion -match '(?i)\b(optimizar|modificar|reprogramar|cambiar|ajustar|reconfigurar)\b' -and
                    $prevencion -notmatch '(?i)(si se confirma|si se verifica|tras confirmar|tras verificar|previa validaci[oó]n|si el an[aá]lisis confirma|si se comprueba|una vez confirmad)') {
                    $null = $ObservacionesCalidad.Add(('Alerta ' + ($i+1) + ': cambio preventivo sin confirmacion tecnica explicita'))
                }
            }
        }
    }
    # IA obligatoria: no aceptar fallback por reglas aunque no se use -ExigirIA.
    if ($null -ne $diagnostico -and $diagnostico.origen -ne 'sin_datos') {
        Exigir ($diagnostico.origen -ceq 'ia') 'Diagnostico no provino de OpenAI'
    }
    if ($alertas.Count -gt 0) {
        Exigir ($mitigacion.origen -ceq 'ia') 'Mitigacion no provino de OpenAI'
        Exigir (@($alertas | Where-Object { $_.origen_recomendacion -ne 'ia' }).Count -eq 0) 'Alguna alerta no provino de OpenAI'
    }
    Write-Host ('Mitigacion: ' + $mitigacion.origen + ' | Top comprobado: ' + $alertas.Count) -ForegroundColor Green
    if ($null -ne $diagnostico -and $diagnostico.advertencia) { Write-Warning ('Diagnostico: ' + $diagnostico.advertencia) }
    if ($mitigacion.advertencia) { Write-Warning ('Mitigacion: ' + $mitigacion.advertencia) }
    Write-Host "`nVALIDACION FUNCIONAL APROBADA" -ForegroundColor Green
    Write-Host 'Validación SQL, ranking, origen IA y pertinencia técnica automatizada correctos.'
    if ($AuditarCalidad) {
        if ($ObservacionesCalidad.Count -gt 0) {
            foreach ($observacion in $ObservacionesCalidad) { Write-Warning $observacion }
            Write-Host 'CALIDAD NARRATIVA CON OBSERVACIONES: revisar con especialista.' -ForegroundColor Yellow
            exit 2
        }
        Write-Host 'AUDITORIA AUTOMATICA DE CALIDAD SIN OBSERVACIONES; el juicio técnico final requiere especialista.' -ForegroundColor Green
    }
    exit 0
}
catch {
    Write-Host ("`n" + $_.Exception.Message) -ForegroundColor Red
    exit 1
}
