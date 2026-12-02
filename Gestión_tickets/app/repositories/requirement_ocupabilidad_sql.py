"""Batch de ocupabilidad DBA. Las tablas temporales viven dentro de una ejecución ODBC."""

TEMP_TABLES = ("#canvia_ocup_eval", "#canvia_ocup_base", "#canvia_ocup_reglas", "#canvia_ocup_horas")
DROP_TEMP = ";\n".join("DROP TABLE IF EXISTS " + t for t in TEMP_TABLES) + ";"

SQL_BASE = r"""
SET NOCOUNT ON;
DECLARE @Desde datetime2(0) = CAST(? AS datetime2(0));
DECLARE @Fin datetime2(0) = CAST(? AS datetime2(0));
DECLARE @Grupo nvarchar(150) = ?;
DECLARE @SR nvarchar(50) = ?;
DECLARE @Separadores nvarchar(200) = ?;

            SELECT Ticket_ID COLLATE DATABASE_DEFAULT AS ticket_id, YEAR(Action_Start_Date) AS anio,
                   MONTH(Action_Start_Date) AS mes, SUM(Horas) AS horas
            INTO #canvia_ocup_horas
            FROM dbo.tickets_report_times
            WHERE TRIM(Grupo_Resolutor) = @Grupo AND TRIM(Ticket_type) = @SR
              AND Action_Start_Date >= @Desde AND Action_Start_Date < @Fin
            GROUP BY Ticket_ID, YEAR(Action_Start_Date), MONTH(Action_Start_Date)
        ;
CREATE UNIQUE CLUSTERED INDEX IX_ocup_horas ON #canvia_ocup_horas(ticket_id, anio, mes);
SELECT q.ticket_id COLLATE DATABASE_DEFAULT AS ticket_id, q.apertura,
       q.tipo COLLATE DATABASE_DEFAULT AS tipo, q.proyecto COLLATE DATABASE_DEFAULT AS proyecto,
       q.texto COLLATE Latin1_General_100_CI_AI AS texto
INTO #canvia_ocup_base FROM (/*BASE_SELECT*/) AS q OPTION (RECOMPILE);
CREATE UNIQUE CLUSTERED INDEX IX_ocup_base ON #canvia_ocup_base(ticket_id);
UPDATE #canvia_ocup_base SET texto = CONCAT(N' ', TRANSLATE(texto, @Separadores, REPLICATE(N' ', LEN(@Separadores))), N' ');

            WHILE EXISTS (SELECT 1 FROM #canvia_ocup_base WHERE CHARINDEX(N'  ', texto COLLATE Latin1_General_100_BIN2)>0)
                UPDATE #canvia_ocup_base SET texto=REPLACE(texto COLLATE Latin1_General_100_BIN2,N'  ',N' ')
                WHERE CHARINDEX(N'  ',texto COLLATE Latin1_General_100_BIN2)>0;
        ;

            CREATE TABLE #canvia_ocup_reglas (
                tipo nvarchar(200) COLLATE Latin1_General_100_CI_AI NOT NULL,
                clase nchar(1) NOT NULL,
                patron1 nvarchar(100) COLLATE Latin1_General_100_CI_AI NOT NULL,
                patron2 nvarchar(100) COLLATE Latin1_General_100_CI_AI NULL,
                patron3 nvarchar(100) COLLATE Latin1_General_100_CI_AI NULL
            )
        ;
INSERT INTO #canvia_ocup_reglas VALUES /*REGLAS_VALUES*/;

            ;WITH Marcas AS (
                SELECT b.ticket_id,
                    MAX(CASE WHEN r.clase=N'I' THEN 1 ELSE 0 END) AS inclusion,
                    MAX(CASE WHEN r.clase=N'E' THEN 1 ELSE 0 END) AS exclusion
                FROM #canvia_ocup_base b
                JOIN #canvia_ocup_reglas r ON b.tipo COLLATE Latin1_General_100_CI_AI=r.tipo
                WHERE b.texto LIKE r.patron1
                  AND (r.patron2 IS NULL OR b.texto LIKE r.patron2)
                  AND (r.patron3 IS NULL OR b.texto LIKE r.patron3)
                GROUP BY b.ticket_id
            ), Tipos AS (
                SELECT tipo, MAX(CASE WHEN clase=N'I' THEN 1 ELSE 0 END) AS requiere
                FROM #canvia_ocup_reglas GROUP BY tipo
            )
            SELECT b.ticket_id,b.apertura,b.tipo,b.proyecto,
                CASE WHEN COALESCE(m.exclusion,0)=1 THEN N'revision'
                     WHEN COALESCE(m.inclusion,0)=1 THEN N'candidatos'
                     WHEN t.requiere=1 THEN N'sin_evidencia'
                     WHEN t.requiere=0 THEN N'candidatos'
                     ELSE N'sin_regla' END AS estado_textual
            INTO #canvia_ocup_eval
            FROM #canvia_ocup_base b
            LEFT JOIN Marcas m ON m.ticket_id=b.ticket_id
            LEFT JOIN Tipos t ON b.tipo COLLATE Latin1_General_100_CI_AI=t.tipo
        ;
CREATE UNIQUE CLUSTERED INDEX IX_ocup_eval ON #canvia_ocup_eval(ticket_id);

            ;WITH Hechos AS (
                SELECT b.tipo,b.proyecto,YEAR(b.apertura) AS anio,MONTH(b.apertura) AS mes,
                    CASE WHEN b.estado_textual IN (N'candidatos',N'sin_regla') THEN 1 ELSE 0 END AS tickets,
                    CAST(0 AS decimal(38,4)) AS horas,1 AS tickets_originales,b.estado_textual
                FROM #canvia_ocup_eval b
                WHERE b.apertura>=@Desde AND b.apertura<@Fin
                UNION ALL
                SELECT b.tipo,b.proyecto,h.anio,h.mes,0,h.horas,0,b.estado_textual
                FROM #canvia_ocup_horas h JOIN #canvia_ocup_eval b ON h.ticket_id=b.ticket_id
                WHERE b.estado_textual IN (N'candidatos',N'sin_regla')
            )
            SELECT LOWER(h.tipo) AS tipo_clave,MIN(h.tipo) AS tipo,
                   COALESCE(p.Cliente,h.proyecto) AS proyecto,
                   p.Tipo_Cliente AS tipo_cliente,p.TipoPAM AS tipo_pam,
                   p.TipoVPN AS tipo_vpn,p.TipoMotor AS tipo_motor,
                   h.anio,h.mes,h.estado_textual,SUM(h.tickets) AS tickets,
                   SUM(h.horas) AS horas,SUM(h.tickets_originales) AS tickets_originales
            FROM Hechos h LEFT JOIN dbo.project_catalog p ON h.proyecto=p.Cliente
            GROUP BY LOWER(h.tipo),COALESCE(p.Cliente,h.proyecto),p.Tipo_Cliente,p.TipoPAM,
                     p.TipoVPN,p.TipoMotor,h.anio,h.mes,h.estado_textual
        ;

"""
