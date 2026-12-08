<#
.SYNOPSIS
    Opens the Portfolio Intelligence PBIP in Power BI Desktop, refreshes it, runs every validation
    query against Desktop's own Analysis Services engine, and captures each report page.

.DESCRIPTION
    Phase 9.8. Run from the repository root in Windows PowerShell 5.1:

        powershell -ExecutionPolicy Bypass -File docs\powerbi\portfolio\tools\Invoke-PortfolioDesktopValidation.ps1

    Steps (all against the installed Power BI Desktop; nothing is simulated):
      1. Start a NEW Power BI Desktop instance on pbip\BRI_Portfolio_Intelligence.pbip.
      2. Find that instance's local Analysis Services workspace and wait for the model to load.
      3. Run a full refresh (TMSL) so every Power Query integrity check executes on the real exports.
      4. Run each query in validation\desktop_validation_queries.json with the ADOMD.NET client that
         ships with Power BI Desktop, and write validation\desktop_run\desktop_results.json.
      5. Optionally (-Screenshots) switch to each report page through UI Automation and capture the
         Power BI window (PrintWindow: only that window, never the rest of the screen) to
         validation\desktop_run\screenshots\.
      6. Close the instance it started (unless -KeepOpen). Other Power BI windows are never touched.

    Then run:  python src/verify_powerbi_portfolio_desktop_run.py
    which compares the recorded results with validation\expected_measure_values.json.

    Power BI Desktop needs roughly 1 GB of free memory. On a machine with little RAM, close other
    Power BI windows first: two engines at once ran this machine out of memory during development.
#>
[CmdletBinding()]
param(
    [string]$RepoRoot = '',
    [string]$PbiDesktop = '',
    [int]$LoadTimeoutSeconds = 300,
    [int]$RefreshTimeoutSeconds = 900,
    # Longest wait for a page's visuals to finish drawing. Under memory pressure (paging) Desktop can
    # need several minutes per page.
    [int]$PageRenderTimeoutSeconds = 420,
    [switch]$Screenshots,
    [switch]$KeepOpen
)

$ErrorActionPreference = 'Stop'
$toolsDir = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not $RepoRoot) { $RepoRoot = (Resolve-Path (Join-Path $toolsDir '..\..\..\..')).Path }
$portfolio =Join-Path $RepoRoot 'docs\powerbi\portfolio'
$project = Join-Path $portfolio 'pbip\BRI_Portfolio_Intelligence.pbip'
$queriesPath = Join-Path $portfolio 'validation\desktop_validation_queries.json'
$runDir = Join-Path $portfolio 'validation\desktop_run'
$resultsPath = Join-Path $runDir 'desktop_results.json'
$shotDir = Join-Path $runDir 'screenshots'
$workspaces = Join-Path $env:LOCALAPPDATA 'Microsoft\Power BI Desktop\AnalysisServicesWorkspaces'

function Write-Step([string]$text) { Write-Host ("[{0:HH:mm:ss}] {1}" -f (Get-Date), $text) }

# ------------------------------------------------------------------ locate Power BI Desktop
if (-not $PbiDesktop) {
    $installer = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Microsoft Power BI Desktop\Installer' -ErrorAction SilentlyContinue
    $candidates = @()
    if ($installer -and $installer.InstallPath) { $candidates += (Join-Path $installer.InstallPath 'bin\PBIDesktop.exe') }
    $candidates += "$env:ProgramFiles\Microsoft Power BI Desktop\bin\PBIDesktop.exe"
    $PbiDesktop = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
}
if (-not $PbiDesktop -or -not (Test-Path $PbiDesktop)) { throw 'Power BI Desktop (MSI install) was not found. Pass -PbiDesktop <path to PBIDesktop.exe>.' }
$binDir = Split-Path $PbiDesktop
$adomd = Join-Path $binDir 'Microsoft.PowerBI.AdomdClient.dll'
if (-not (Test-Path $adomd)) { throw "ADOMD client not found next to PBIDesktop.exe: $adomd" }
try { Add-Type -Path $adomd -ErrorAction Stop } catch [System.Reflection.ReflectionTypeLoadException] { }
$desktopVersion = (Get-Item $PbiDesktop).VersionInfo.ProductVersion
foreach ($p in @($project, $queriesPath)) { if (-not (Test-Path $p)) { throw "Missing $p. Run: python src/build_powerbi_portfolio_pbip.py" } }

# ------------------------------------------------------------------ launch
$before = @(Get-ChildItem $workspaces -Directory -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Name)
Write-Step "Starting Power BI Desktop $desktopVersion on $project"
$proc = Start-Process -FilePath $PbiDesktop -ArgumentList "`"$project`"" -PassThru
$started = Get-Date
# On any terminating error, still close the instance this script started (never other Power BI windows).
trap {
    if (-not $KeepOpen -and $proc -and -not $proc.HasExited) {
        Write-Step "Error: $($_.Exception.Message). Closing the Power BI Desktop instance this script started (PID $($proc.Id))"
        Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
    }
    break
}

function Get-NewPort {
    $new = Get-ChildItem $workspaces -Directory -ErrorAction SilentlyContinue | Where-Object { $before -notcontains $_.Name }
    foreach ($ws in $new) {
        $pf = Join-Path $ws.FullName 'Data\msmdsrv.port.txt'
        if (Test-Path $pf) { return [int]([IO.File]::ReadAllText($pf, [Text.Encoding]::Unicode).Trim()) }
    }
    return $null
}

function Invoke-Rows($conn, [string]$text, [int]$timeout = 600) {
    $cmd = $conn.CreateCommand(); $cmd.CommandText = $text; $cmd.CommandTimeout = $timeout
    $reader = $cmd.ExecuteReader()
    $cols = @(); for ($i = 0; $i -lt $reader.FieldCount; $i++) { $cols += $reader.GetName($i) }
    $rows = New-Object System.Collections.ArrayList
    while ($reader.Read()) {
        $row = @()
        for ($i = 0; $i -lt $reader.FieldCount; $i++) {
            $v = $reader.GetValue($i)
            if ($v -is [System.DBNull]) { $v = $null }
            elseif ($v -is [datetime]) { $v = $v.ToString('o') }
            $row += , $v
        }
        [void]$rows.Add($row)
    }
    $reader.Close()
    return @{ columns = $cols; rows = $rows }
}

$port = $null; $conn = $null
while (-not $port) {
    if ($proc.HasExited) { throw "Power BI Desktop exited during start-up (exit code $($proc.ExitCode))." }
    if (((Get-Date) - $started).TotalSeconds -gt $LoadTimeoutSeconds) { throw 'Timed out waiting for the Analysis Services workspace.' }
    Start-Sleep -Seconds 3; $port = Get-NewPort
}
Write-Step "Engine listening on localhost:$port; waiting for the model to load"
$loaded = $false
while (-not $loaded) {
    if ($proc.HasExited) { throw 'Power BI Desktop exited while loading the model (see its msmdsrv.log for memory errors).' }
    if (((Get-Date) - $started).TotalSeconds -gt $LoadTimeoutSeconds) { throw 'Timed out waiting for the model to load.' }
    Start-Sleep -Seconds 3
    try {
        if (-not $conn) { $conn = New-Object Microsoft.AnalysisServices.AdomdClient.AdomdConnection "Data Source=localhost:$port"; $conn.Open() }
        $t = Invoke-Rows $conn 'SELECT [Name] FROM $SYSTEM.TMSCHEMA_TABLES'
        $loaded = @($t.rows | ForEach-Object { $_[0] }) -contains 'Portfolio Measures'
    } catch { if ($conn) { try { $conn.Close() } catch { } }; $conn = $null }
}
$database = $conn.Database
$tableCount = (Invoke-Rows $conn 'SELECT [Name] FROM $SYSTEM.TMSCHEMA_TABLES').rows.Count
$measureCount = (Invoke-Rows $conn 'SELECT [Name] FROM $SYSTEM.TMSCHEMA_MEASURES').rows.Count
$relCount = (Invoke-Rows $conn 'SELECT [ID] FROM $SYSTEM.TMSCHEMA_RELATIONSHIPS').rows.Count
Write-Step "Model loaded: $tableCount tables, $measureCount measures, $relCount relationships"

# ------------------------------------------------------------------ refresh
Write-Step 'Full refresh (runs every Power Query integrity check against the exports)'
$refresh = @{ status = 'not run' }
$sw = [Diagnostics.Stopwatch]::StartNew()
try {
    $cmd = $conn.CreateCommand(); $cmd.CommandTimeout = $RefreshTimeoutSeconds
    $cmd.CommandText = "{ `"refresh`": { `"type`": `"full`", `"objects`": [ { `"database`": `"$database`" } ] } }"
    [void]$cmd.ExecuteNonQuery()
    $refresh = @{ status = 'succeeded'; seconds = [math]::Round($sw.Elapsed.TotalSeconds, 1) }
} catch {
    $refresh = @{ status = 'failed'; seconds = [math]::Round($sw.Elapsed.TotalSeconds, 1); error = $_.Exception.Message }
}
Write-Step "Refresh $($refresh.status) in $($refresh.seconds) s"
$rowCounts = @{}
if ($refresh.status -eq 'succeeded') {
    foreach ($tbl in @('Credit Loans', 'Fraud Transactions', 'Risk Domain', 'Comparison Metric')) {
        $rowCounts[$tbl] = (Invoke-Rows $conn ("EVALUATE ROW(""n"", COUNTROWS('{0}'))" -f $tbl)).rows[0][0]
    }
}

# ------------------------------------------------------------------ validation queries
$spec = Get-Content $queriesPath -Raw -Encoding UTF8 | ConvertFrom-Json
$results = New-Object System.Collections.ArrayList
$failed = 0
foreach ($qy in $spec.queries) {
    $entry = [ordered]@{ id = $qy.id; domain = $qy.domain; label = $qy.label; source = $qy.source }
    $qsw = [Diagnostics.Stopwatch]::StartNew()
    try {
        $r = Invoke-Rows $conn $qy.dax
        $entry.status = 'ok'; $entry.columns = $r.columns; $entry.rows = $r.rows
    } catch {
        $entry.status = 'error'; $entry.error = $_.Exception.Message; $failed++
    }
    $entry.milliseconds = $qsw.ElapsedMilliseconds
    [void]$results.Add($entry)
}
Write-Step "Ran $($results.Count) validation queries; $failed returned an engine error"

# ------------------------------------------------------------------ screenshots (optional)
$shots = @()
if ($Screenshots) {
    . (Join-Path $toolsDir 'PbiWindow.ps1')
    New-Item -ItemType Directory -Force $shotDir | Out-Null
    $pages = @(Get-ChildItem (Join-Path $portfolio 'pbip\BRI_Portfolio_Intelligence.Report\definition\pages') -Directory |
        ForEach-Object { Get-Content (Join-Path $_.FullName 'page.json') -Raw -Encoding UTF8 | ConvertFrom-Json })
    $order = (Get-Content (Join-Path $portfolio 'pbip\BRI_Portfolio_Intelligence.Report\definition\pages\pages.json') -Raw | ConvertFrom-Json).pageOrder
    $hwnd = Wait-PbiMainWindow -ProcessId $proc.Id -TimeoutSeconds 120
    $tips = Close-PbiTips -WindowHandle $hwnd
    if ($tips) { Write-Step "Dismissed $tips Desktop tip balloon(s) that would cover the page" }
    # Capture pages 2..n first and page 1 last: page 1 was first drawn before the refresh, so it is
    # captured only after navigating to it again. No extra page is rendered (memory is the constraint).
    $captureOrder = @($order | Select-Object -Skip 1) + @($order[0])
    $previousHash = $null
    foreach ($name in $captureOrder) {
        $page = $pages | Where-Object { $_.name -eq $name }
        $file = Join-Path $shotDir ("{0}.png" -f $name)
        for ($attempt = 1; $attempt -le 3; $attempt++) {
            $hwnd = Wait-PbiMainWindow -ProcessId $proc.Id -TimeoutSeconds 120   # re-resolve: handles can change
            $selected = Select-PbiPageWithRetry -WindowHandle $hwnd -DisplayName $page.displayName
            Show-PbiWindow -WindowHandle $hwnd        # an occluded canvas does not repaint
            Move-PbiPointerAway -WindowHandle $hwnd   # no page-tab tooltip over the footer
            $capture = Wait-PbiStablePage -WindowHandle $hwnd -MaxSeconds $PageRenderTimeoutSeconds
            if ($capture.image) {
                $capture.image.Save($file, [System.Drawing.Imaging.ImageFormat]::Png)
                $size = "$($capture.image.Width)x$($capture.image.Height)"; $capture.image.Dispose()
            } else {
                Save-PbiWindow -WindowHandle $hwnd -Path $file; $size = 'full window (page not detected)'
            }
            # A WebView2 renderer crash can leave the previous page's frame on screen while the new tab
            # reports itself selected; such a capture is identical to the previous one.
            $hash = (Get-FileHash -Algorithm SHA256 -Path $file).Hash
            $stillSelected = Test-PbiPageSelected $hwnd $page.displayName
            $sameAsPrevious = ($hash -eq $previousHash)
            if ($capture.stable -and $stillSelected -and -not $sameAsPrevious) { break }
            Write-Step "Capture of $($page.displayName) not accepted (stable $($capture.stable), selected $stillSelected, identical to previous page $sameAsPrevious); attempt $attempt of 3"
        }
        $previousHash = $hash
        $shots += [ordered]@{ page = $name; display_name = $page.displayName; navigated = $selected;
                              rendering_stable = $capture.stable; selected_at_capture = $stillSelected
                              identical_to_previous_capture = $sameAsPrevious; attempts = [Math]::Min($attempt, 3)
                              seconds_waited = $capture.seconds; size = $size; file = "screenshots/$name.png" }
        Write-Step "Captured $($page.displayName): navigation $selected, stable $($capture.stable) after $($capture.seconds) s, $size"
    }
    $shots = @($order | ForEach-Object { $n = $_; $shots | Where-Object { $_.page -eq $n } })
}

# ------------------------------------------------------------------ write results
$doc = [ordered]@{
    _about = 'Recorded by docs/powerbi/portfolio/tools/Invoke-PortfolioDesktopValidation.ps1 from a real Power BI Desktop session. Compare with expected values using src/verify_powerbi_portfolio_desktop_run.py.'
    recorded_at_utc = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')
    power_bi_desktop_version = $desktopVersion
    analysis_services_version = $conn.ServerVersion
    project = 'docs/powerbi/portfolio/pbip/BRI_Portfolio_Intelligence.pbip'
    model = [ordered]@{ tables = $tableCount; measures = $measureCount; relationships = $relCount }
    refresh = $refresh
    row_counts = $rowCounts
    queries = $results
    screenshots = $shots
}
New-Item -ItemType Directory -Force $runDir | Out-Null
$json = $doc | ConvertTo-Json -Depth 12
[IO.File]::WriteAllText($resultsPath, $json, (New-Object System.Text.UTF8Encoding($false)))
Write-Step "Results written to $resultsPath"
$conn.Close()

if (-not $KeepOpen) {
    Write-Step "Closing the Power BI Desktop instance this script started (PID $($proc.Id))"
    Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
}
if ($refresh.status -ne 'succeeded' -or $failed -gt 0) { exit 1 }
exit 0
