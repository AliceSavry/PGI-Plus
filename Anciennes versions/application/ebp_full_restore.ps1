# Restauration d'une sauvegarde complete EBP (archive ZIP -> .bak SQL Server).
#
# Le fichier .bak n'est jamais ouvert par l'application : il est copie dans le
# repertoire de sauvegarde du moteur SQL Server, restaure dans une base
# temporaire, exporte en JSON, puis la base temporaire et les fichiers sont
# supprimes. Le dossier EBP d'origine n'est ni modifie ni arrete.
#
# Le service SQL Server ne peut pas lire le dossier de travail de l'utilisateur
# (ACL). Le script demande donc au service de telecharger le .bak depuis un
# petit serveur HTTP local demarre par l'application, via xp_cmdshell. Cette
# option est remise dans son etat d'origine a la fin.
param(
    [string]$BakUrl = "",
    [Parameter(Mandatory = $true)][string]$OutputDir,
    [string]$DatabaseName = "",
    [string]$Server = "localhost\ebp",
    [string]$User = "sa",
    [string]$Password = "",
    [string]$ExistingDatabase = "",
    [switch]$KeepDatabase
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch {}

function Say([string]$message) {
    [Console]::Out.WriteLine("@@ " + $message)
    [Console]::Out.Flush()
}

function Write-ErrorJson([string]$message) {
    try {
        $payload = [ordered]@{
            ok = $false
            error = $message
            generated_at = (Get-Date).ToString("yyyy-MM-ddTHH:mm:ss")
        }
        $json = $payload | ConvertTo-Json -Depth 4
        [IO.File]::WriteAllText((Join-Path $OutputDir "_error.json"), $json,
            (New-Object System.Text.UTF8Encoding($false)))
    } catch {}
}

function New-SqlConnection([string]$serverName, [string]$database, [string]$userName, [string]$pass) {
    Add-Type -AssemblyName System.Data -ErrorAction SilentlyContinue
    # La chaine brute est plus fiable que SqlConnectionStringBuilder sous
    # Windows PowerShell 5.1, ou certains setters sont exposes par indexeur.
    $connectionString = "Server=" + $serverName + ";Initial Catalog=" + $database +
        ";User ID=" + $userName + ";Password=" + $pass +
        ";TrustServerCertificate=True;Encrypt=False;Connect Timeout=12;Pooling=False"
    $connection = New-Object System.Data.SqlClient.SqlConnection($connectionString)
    $connection.Open()
    return $connection
}

function Invoke-Scalar($connection, [string]$sql, [int]$timeout = 120) {
    $command = $connection.CreateCommand()
    $command.CommandText = $sql
    $command.CommandTimeout = $timeout
    return $command.ExecuteScalar()
}

function Invoke-NonQuery($connection, [string]$sql, [int]$timeout = 900) {
    $command = $connection.CreateCommand()
    $command.CommandText = $sql
    $command.CommandTimeout = $timeout
    $command.ExecuteNonQuery() | Out-Null
}

function Invoke-Xp([string]$sql) {
    $escaped = $sql.Replace("'", "''")
    return Invoke-Scalar $script:connection ("EXEC master.dbo.xp_cmdshell '" + $escaped + "'") 300
}

function Get-ConfiguredValue([string]$name) {
    $command = $script:connection.CreateCommand()
    $command.CommandText = "SELECT CAST(value_in_use AS int) FROM sys.configurations WHERE name = @name"
    [void]$command.Parameters.AddWithValue("@name", $name)
    $value = $command.ExecuteScalar()
    if ($null -eq $value) { return 0 }
    return [int]$value
}

function Enable-XpCmdShell {
    $script:originalShowAdvanced = Get-ConfiguredValue "show advanced options"
    $script:originalXpCmdShell = Get-ConfiguredValue "xp_cmdshell"
    if ($script:originalXpCmdShell -ne 1) {
        Invoke-NonQuery $script:connection "EXEC master.dbo.sp_configure 'show advanced options', 1; RECONFIGURE;" 120
        Invoke-NonQuery $script:connection "EXEC master.dbo.sp_configure 'xp_cmdshell', 1; RECONFIGURE;" 120
        $script:weEnabledXpCmdShell = $true
    }
}

function Restore-XpCmdShell {
    if ($script:weEnabledXpCmdShell) {
        try {
            Invoke-NonQuery $script:connection "EXEC master.dbo.sp_configure 'xp_cmdshell', 0; RECONFIGURE;" 120
            if ($script:originalShowAdvanced -eq 0) {
                Invoke-NonQuery $script:connection "EXEC master.dbo.sp_configure 'show advanced options', 0; RECONFIGURE;" 120
            }
            Say "Option xp_cmdshell remise a son etat d'origine."
        } catch {
            Say "Attention : xp_cmdshell n'a pas pu etre remis a l'etat d'origine."
        }
        $script:weEnabledXpCmdShell = $false
    }
}

function Remove-ServiceFile([string]$path) {
    if (-not $path) { return }
    try {
        $escaped = $path.Replace("'", "''")
        Invoke-Xp ("del /f /q `"" + $escaped + "`" >nul 2>&1") | Out-Null
    } catch {}
}

function Get-TableColumns([string]$table) {
    $command = $script:connection.CreateCommand()
    $database = $script:dataDatabase.Replace("]", "]]")
    $command.CommandText = "SELECT COLUMN_NAME FROM [" + $database + "].INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME = @name ORDER BY ORDINAL_POSITION"
    [void]$command.Parameters.AddWithValue("@name", $table)
    $reader = $command.ExecuteReader()
    $columns = New-Object System.Collections.Generic.List[string]
    while ($reader.Read()) { $columns.Add($reader.GetString(0)) }
    $reader.Close()
    return $columns
}

function Export-Table([string]$table, [string[]]$wanted) {
    $available = @(Get-TableColumns $table)
    if ($available.Count -eq 0) {
        Say "Table $table absente de ce dossier, ignoree."
        return $false
    }
    $selected = New-Object System.Collections.Generic.List[string]
    foreach ($column in $wanted) {
        if ($available -contains $column) { $selected.Add("[" + $column + "]") }
    }
    if ($selected.Count -eq 0) {
        Say "Table $table sans colonne utile, ignoree."
        return $false
    }
    $columnList = [string]::Join(", ", $selected)
    $database = $script:dataDatabase.Replace("]", "]]")
    $command = $script:connection.CreateCommand()
    # Sans CAST, le pilote SQL Server annonce une colonne de 2033 caracteres et
    # tronque la reponse. Le CAST force nvarchar(max) et conserve tout le JSON.
    $command.CommandText = "SELECT CAST((SELECT $columnList FROM [" + $database + "].[dbo].[$table] WITH (NOLOCK) FOR JSON PATH, INCLUDE_NULL_VALUES) AS nvarchar(max))"
    $command.CommandTimeout = 300
    $json = $command.ExecuteScalar()
    if ($null -eq $json -or [string]::IsNullOrWhiteSpace([string]$json)) { $json = "[]" }
    [IO.File]::WriteAllText((Join-Path $OutputDir ($table + ".json")), [string]$json,
        (New-Object System.Text.UTF8Encoding($false)))
    Say ("Table " + $table + " exportee (" + ([string]$json).Length + " caracteres).")
    return $true
}

$connection = $null
$createdDatabase = $false
$copiedBackup = $false
$serverBak = ""
$mdfPath = ""
$ldfPath = ""
$weEnabledXpCmdShell = $false
$originalShowAdvanced = 0
$originalXpCmdShell = 0

try {
    if (-not (Test-Path -LiteralPath $OutputDir)) {
        New-Item -ItemType Directory -Path $OutputDir | Out-Null
    }
    if (-not $Password) {
        $Password = $env:GP_SQL_PASSWORD
    }
    if (-not $Password) {
        $Password = "@ebp78EBP"
    }

    $servers = New-Object System.Collections.Generic.List[string]
    foreach ($candidate in @($Server, "localhost\ebp", ".\ebp", "(local)\ebp", "localhost")) {
        if ($candidate -and -not $servers.Contains($candidate)) { $servers.Add($candidate) }
    }
    $passwords = New-Object System.Collections.Generic.List[string]
    foreach ($candidate in @($Password, "@ebp78EBP", "@ebp78")) {
        if ($candidate -and -not $passwords.Contains($candidate)) { $passwords.Add($candidate) }
    }

    foreach ($serverName in $servers) {
        foreach ($pass in $passwords) {
            try {
                $connection = New-SqlConnection $serverName "master" $User $pass
                $Server = $serverName
                $Password = $pass
                break
            } catch {
                if ($connection) { try { $connection.Close() } catch {} }
                $connection = $null
            }
        }
        if ($connection) { break }
    }
    if (-not $connection) {
        throw "Le moteur SQL Server d'EBP n'est pas accessible. Lancez EBP une fois, verifiez le service SQL Server (instance EBP), ou utilisez une sauvegarde texte."
    }
    Say ("Connexion SQL Server : " + $Server)

    $companyDatabase = $DatabaseName
    if (-not $companyDatabase) {
        $companyDatabase = "Sauvegarde EBP"
    }

    if ($ExistingDatabase) {
        $restoreDatabase = $ExistingDatabase
        Say ("Export depuis la base existante " + $restoreDatabase + " (aucune restauration).")
    } else {
        if (-not $BakUrl) {
            throw "Aucune source .bak fournie."
        }
        $backupDir = [string](Invoke-Scalar $connection "SELECT CAST(SERVERPROPERTY('InstanceDefaultBackupPath') AS nvarchar(4000))" 30)
        if (-not $backupDir -or $backupDir.Trim() -eq "") {
            $backupDir = "C:\Program Files\Microsoft SQL Server\MSSQL16.EBP\MSSQL\Backup"
        }
        $token = [Guid]::NewGuid().ToString("N")
        $serverBak = Join-Path $backupDir ("gp_restore_" + $token + ".bak")
        Enable-XpCmdShell
        $copyCommand = "powershell -NoProfile -ExecutionPolicy Bypass -Command `"Invoke-WebRequest -UseBasicParsing -Uri '" + $BakUrl + "' -OutFile '" + $serverBak + "'`""
        Say "Copie de l'archive vers le moteur SQL Server..."
        $copyOutput = Invoke-Xp $copyCommand
        $exists = Invoke-Scalar $connection ("EXEC master.dbo.xp_cmdshell 'if exist `"" + $serverBak.Replace("'", "''") + "`" (echo YES) else (echo NO)'") 60
        $existsText = ""
        if ($null -ne $exists) { $existsText = [string]$exists }
        if ($existsText -notmatch "YES") {
            $detail = ""
            if ($null -ne $copyOutput) { $detail = [string]$copyOutput }
            throw ("Le moteur SQL Server n'a pas pu copier la sauvegarde. " + $detail).Trim()
        }
        $copiedBackup = $true

        $fileCommand = $connection.CreateCommand()
        $fileCommand.CommandText = "RESTORE FILELISTONLY FROM DISK = N'" + $serverBak.Replace("'", "''") + "'"
        $fileCommand.CommandTimeout = 300
        $adapter = New-Object System.Data.SqlClient.SqlDataAdapter($fileCommand)
        $fileTable = New-Object System.Data.DataTable
        [void]$adapter.Fill($fileTable)
        if ($fileTable.Rows.Count -eq 0) {
            throw "Le fichier .bak ne contient aucun fichier de base lisible."
        }
        $dataLogical = ""
        $logLogical = ""
        foreach ($row in $fileTable.Rows) {
            $rowType = [string]$row["Type"]
            if ($rowType -eq "D" -and -not $dataLogical) { $dataLogical = [string]$row["LogicalName"] }
            if ($rowType -eq "L" -and -not $logLogical) { $logLogical = [string]$row["LogicalName"] }
        }
        if (-not $dataLogical) { throw "Le fichier .bak ne contient pas de fichier de donnees principal." }
        $mdfPath = Join-Path $backupDir ("gp_restore_" + $token + ".mdf")
        $ldfPath = Join-Path $backupDir ("gp_restore_" + $token + "_log.ldf")
        $restoreDatabase = ("GP_EBP_" + $token.Substring(0, 10))
        $moveClauses = "MOVE N'" + $dataLogical.Replace("'", "''") + "' TO N'" + $mdfPath.Replace("'", "''") + "'"
        if ($logLogical) {
            $moveClauses += ", MOVE N'" + $logLogical.Replace("'", "''") + "' TO N'" + $ldfPath.Replace("'", "''") + "'"
        }
        Say ("Restauration de la base temporaire " + $restoreDatabase + "...")
        $restoreSql = "RESTORE DATABASE [" + $restoreDatabase + "] FROM DISK = N'" + $serverBak.Replace("'", "''") + "' WITH FILE=1, " + $moveClauses + ", RECOVERY, REPLACE, STATS=25"
        Invoke-NonQuery $connection $restoreSql 900
        $createdDatabase = $true
        Say "Base temporaire restauree."
    }

    $script:dataDatabase = $restoreDatabase
    $tables = [ordered]@{
        Customer = @("Id","Name","ActiveState","Siren","Nic","IntracommunityVATNumber","MainInvoicingAddress_Address1","MainInvoicingAddress_Address2","MainInvoicingAddress_ZipCode","MainInvoicingAddress_City","MainInvoicingAddress_CountryIsoCode","MainInvoicingContact_Name","MainInvoicingContact_FirstName","MainInvoicingContact_Email","MainInvoicingContact_Phone","MainInvoicingContact_CellPhone","PriceListCategoryId","SettlementModeId","DiscountRate","FinancialDiscountRate","AllowedAmount","ColleagueId","InvoicingThirdId","DayNumberToFirstReminder","DayNumberToSecondReminder","DayNumberToThirdReminder","Accounts_Account","Accounts_AuxiliaryAccount","NotesClear","sysCreatedDate")
        Supplier = @("Id","Name","ActiveState","Siren","Nic","IntracommunityVATNumber","MainInvoicingAddress_Address1","MainInvoicingAddress_Address2","MainInvoicingAddress_ZipCode","MainInvoicingAddress_City","MainInvoicingAddress_CountryIsoCode","MainInvoicingContact_Name","MainInvoicingContact_FirstName","MainInvoicingContact_Email","MainInvoicingContact_Phone","MainInvoicingContact_CellPhone","PriceListCategoryId","SettlementModeId","DiscountRate","FinancialDiscountRate","AllowedAmount","ColleagueId","Accounts_Account","Accounts_AuxiliaryAccount","NotesClear","sysCreatedDate")
        Item = @("Id","Caption","ItemType","FamilyId","SubFamilyId","DesCom","DesComClear","UnitId","PurchasePrice","ChargeRate","CostPrice","SalePriceVatExcluded","VatId","SalePriceVatIncluded","ManageStock","RealStock","VirtualStock","Pump","EcotaxId","StockDestination","BarCode","Weight","Volume","NumberOfItemByPackage","AllowNegativeStock","ExcludedFromFooterDiscount","ExcludedFromFinancialDiscount","SupplierId","ActiveState","sysCreatedDate")
        StockItem = @("StorehouseId","ItemId","RealStock","VirtualStock","MinStock","MaxStock","StockToOrderThreshold","Pump")
        StockMovement = @("Id","ItemId","DocumentDate","Quantity","MovementType","DocumentNumber","StorehouseId","UnitCost")
        SaleDocument = @("Id","DocumentNumber","NumberPrefix","NumberSuffix","DocumentDate","DocumentType","DocumentState","ValidationState","CustomerId","PaymentThirdId","ColleagueId","PaymentTypeId","PriceListCategory","DiscountRate","FinancialDiscountRate","AmountVatExcluded","VatAmount","AmountVatIncluded","PreviousDepositAmount","EcotaxAmountVatExcluded","RemainingAmountToDeliver","DoNotCreateMovement","OriginDocumentType","OriginDocumentNumber","ShippingAmountVatExcluded","ShippingVatId","SettlementModeId","NotesClear","Reference","ValidationDate","sysModifiedDate")
        SaleDocumentLine = @("Id","DocumentId","LineType","ItemId","Description","DescriptionClear","Quantity","UnitId","PurchasePrice","CostPrice","NetPriceVatExcluded","UnitDiscountRate","TotalDiscountRate","NetAmountVatExcludedWithDiscount","VatId","ExcludedFromFootDiscount","ExcludedFromFinancialDiscount","LineOrder","ParentLineId")
        PurchaseDocument = @("Id","DocumentNumber","NumberPrefix","NumberSuffix","DocumentDate","DocumentType","DocumentState","ValidationState","SupplierId","PaymentThirdId","ColleagueId","PaymentTypeId","PriceListCategory","DiscountRate","FinancialDiscountRate","AmountVatExcluded","VatAmount","AmountVatIncluded","PreviousDepositAmount","EcotaxAmountVatExcluded","RemainingAmountToDeliver","DoNotCreateMovement","OriginDocumentType","OriginDocumentNumber","ShippingAmountVatExcluded","ShippingVatId","SettlementModeId","NotesClear","Reference","ValidationDate","sysModifiedDate")
        PurchaseDocumentLine = @("Id","DocumentId","LineType","ItemId","Description","DescriptionClear","Quantity","UnitId","PurchasePrice","CostPrice","NetPriceVatExcluded","UnitDiscountRate","TotalDiscountRate","NetAmountVatExcludedWithDiscount","VatId","ExcludedFromFootDiscount","ExcludedFromFinancialDiscount","LineOrder","ParentLineId")
        SaleCommitment = @("Id","DocumentId","DueDate","Amount","BalanceDue","ThirdId","PaymentTypeId")
        PurchaseCommitment = @("Id","DocumentId","DueDate","Amount","BalanceDue","ThirdId","PaymentTypeId")
        SaleSettlement = @("Id","SettlementDate","Amount","ThirdId","PaymentTypeId","Reference")
        EbpSysOptions = @("OptionName","OptionValue")
        Vat = @("Id","Rate","Description","TerritorialityId")
        SettlementMode = @("Id","Caption")
        PaymentType = @("Id","Caption")
        PriceListCategory = @("Id","Caption")
        ItemFamily = @("Id","Caption")
        Unit = @("Id","Caption","UneceCode")
        Ecotax = @("Id","Caption","AmountVatExcluded")
        Storehouse = @("Id","Caption")
        Bank = @("Id","Caption")
        Colleague = @("Id","Caption","Name","FirstName")
        DocumentLineAssociation = @("Id","OriginDocumentId","TransferedDocumentId","OriginLineId","TransferedLineId","TransferredQuantity")
        ItemComponent = @("Id","ParentItemId","ItemId","Quantity")
    }

    $exported = New-Object System.Collections.Generic.List[string]
    foreach ($table in $tables.Keys) {
        if (Export-Table $table $tables[$table]) { $exported.Add($table) }
    }

    $metadata = [ordered]@{
        ok = $true
        database = $companyDatabase
        restored_database = $restoreDatabase
        server = $Server
        tables = @($exported)
        generated_at = (Get-Date).ToString("yyyy-MM-ddTHH:mm:ss")
    }
    $metadataJson = $metadata | ConvertTo-Json -Depth 5
    [IO.File]::WriteAllText((Join-Path $OutputDir "_metadata.json"), $metadataJson,
        (New-Object System.Text.UTF8Encoding($false)))
    Say "Export termine."
}
catch {
    $message = $_.Exception.Message
    if ($_.Exception.InnerException) { $message = $_.Exception.InnerException.Message }
    Say ("Erreur : " + $message)
    Write-ErrorJson $message
    exit 1
}
finally {
    try {
        if ($createdDatabase -and $connection) {
            if (-not $KeepDatabase) {
                Say "Suppression de la base temporaire..."
                Invoke-NonQuery $connection ("IF DB_ID(N'" + $restoreDatabase.Replace("'", "''") + "') IS NOT NULL BEGIN ALTER DATABASE [" + $restoreDatabase + "] SET SINGLE_USER WITH ROLLBACK IMMEDIATE; DROP DATABASE [" + $restoreDatabase + "]; END") 300
                if ($mdfPath) { Remove-ServiceFile $mdfPath }
                if ($ldfPath) { Remove-ServiceFile $ldfPath }
            }
        }
        if ($copiedBackup -and $serverBak) {
            Remove-ServiceFile $serverBak
        }
        if ($weEnabledXpCmdShell) {
            Restore-XpCmdShell
        }
    } catch {
        Say ("Nettoyage partiel : " + $_.Exception.Message)
    } finally {
        if ($connection) { try { $connection.Close() } catch {} }
    }
}
exit 0
