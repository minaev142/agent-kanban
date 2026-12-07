param()

Add-Type -AssemblyName System.Drawing
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Net.Http

$script:root = Split-Path -Parent $MyInvocation.MyCommand.Path
$script:boardUrl = "http://127.0.0.1:8766"
$script:kimiUrl = "http://127.0.0.1:58627"
$script:boardProcess = $null
$script:kimiProcess = $null
$script:isExiting = $false
$script:boardOnline = $false
$script:kimiOnline = $false
$script:boardCheck = $null
$script:kimiCheck = $null
$script:httpClient = [System.Net.Http.HttpClient]::new()
$script:httpClient.Timeout = [TimeSpan]::FromSeconds(2)

$createdNew = $false
$mutex = [System.Threading.Mutex]::new($true, "Local\KimiCodeKanbanTray", [ref]$createdNew)
if (-not $createdNew) {
    exit 0
}

function Test-Service {
    param([string]$Url)

    try {
        $response = Invoke-WebRequest -UseBasicParsing -Uri $Url -TimeoutSec 2
        return $response.StatusCode -eq 200
    }
    catch {
        return $false
    }
}

function Test-KimiService {
    try {
        $response = Invoke-RestMethod -Uri "$script:boardUrl/api/kimi/health" -TimeoutSec 2
        return [bool]$response.available
    }
    catch {
        return Test-Service "$script:kimiUrl/api/v1/healthz"
    }
}

function Receive-BoardCheck {
    if ($null -ne $script:boardCheck -and $script:boardCheck.IsCompleted) {
        try {
            $response = $script:boardCheck.GetAwaiter().GetResult()
            $script:boardOnline = $response.IsSuccessStatusCode
        }
        catch {
            $script:boardOnline = $false
        }
        $script:boardCheck.Dispose()
        $script:boardCheck = $null
    }
    if ($null -eq $script:boardCheck) {
        try {
            $script:boardCheck = $script:httpClient.GetAsync("$script:boardUrl/api/notifications")
        }
        catch {
            $script:boardOnline = $false
        }
    }
}

function Receive-KimiCheck {
    if ($null -ne $script:kimiCheck -and $script:kimiCheck.IsCompleted) {
        try {
            $response = $script:kimiCheck.GetAwaiter().GetResult()
            $content = $response.Content.ReadAsStringAsync().GetAwaiter().GetResult()
            $script:kimiOnline = $response.IsSuccessStatusCode -and [bool]($content | ConvertFrom-Json).available
        }
        catch {
            $script:kimiOnline = $false
        }
        $script:kimiCheck.Dispose()
        $script:kimiCheck = $null
    }
    if ($null -eq $script:kimiCheck) {
        try {
            $script:kimiCheck = $script:httpClient.GetAsync("$script:boardUrl/api/kimi/health")
        }
        catch {
            $script:kimiOnline = $false
        }
    }
}

function Start-HiddenProcess {
    param(
        [string]$FileName,
        [string]$Arguments
    )

    $startInfo = [System.Diagnostics.ProcessStartInfo]::new()
    $startInfo.FileName = $FileName
    $startInfo.Arguments = $Arguments
    $startInfo.WorkingDirectory = $script:root
    $startInfo.UseShellExecute = $false
    $startInfo.CreateNoWindow = $true
    $startInfo.WindowStyle = [System.Diagnostics.ProcessWindowStyle]::Hidden

    $process = [System.Diagnostics.Process]::new()
    $process.StartInfo = $startInfo
    if (-not $process.Start()) {
        throw "Не удалось запустить $FileName"
    }
    return ,$process
}

function Show-StartupError {
    param([string]$Message)

    $script:notifyIcon.ShowBalloonTip(
        7000,
        "Kimi Code Kanban",
        $Message,
        [System.Windows.Forms.ToolTipIcon]::Error
    )
}

function Start-Services {
    param([switch]$UseCachedStatus)

    if (-not $UseCachedStatus) {
        $script:boardOnline = Test-Service "$script:boardUrl/api/notifications"
        $script:kimiOnline = Test-KimiService
    }
    if (-not $script:boardOnline) {
        try {
            $python = (Get-Command python.exe -ErrorAction Stop).Source
            $server = Join-Path $script:root "kanban_server.py"
            $script:boardProcess = Start-HiddenProcess $python "`"$server`" --port 8766"
        }
        catch {
            Show-StartupError "Не удалось запустить доску: $($_.Exception.Message)"
        }
    }

    if (-not $script:kimiOnline) {
        try {
            $kimi = (Get-Command kimi.cmd -ErrorAction Stop).Source
            $script:kimiProcess = Start-HiddenProcess $env:ComSpec "/d /s /c `"`"$kimi`" web --no-open --port 58627`""
        }
        catch {
            Show-StartupError "Не удалось запустить Kimi Code API: $($_.Exception.Message)"
        }
    }
}

function Stop-OwnedProcess {
    param([System.Diagnostics.Process]$Process)

    if ($null -eq $Process) {
        return
    }
    try {
        if (-not $Process.HasExited) {
            $taskkill = Start-HiddenProcess "$env:windir\System32\taskkill.exe" "/PID $($Process.Id) /T /F"
            [void]$taskkill.WaitForExit(5000)
            $taskkill.Dispose()
        }
    }
    catch {
    }
    $Process.Dispose()
}

function Stop-OwnedServices {
    if ($script:isExiting) {
        return
    }
    $script:isExiting = $true
    $script:statusTimer.Stop()
    Stop-OwnedProcess $script:boardProcess
    Stop-OwnedProcess $script:kimiProcess
}

function Restart-StoppedServices {
    $boardStopped = $null -eq $script:boardProcess -or $script:boardProcess.HasExited
    $kimiStopped = $null -eq $script:kimiProcess -or $script:kimiProcess.HasExited
    $boardNeedsRestart = $boardStopped -and -not $script:boardOnline
    $kimiNeedsRestart = $kimiStopped -and -not $script:kimiOnline
    if ($boardNeedsRestart -or $kimiNeedsRestart) {
        Start-Services -UseCachedStatus
    }
}

function Update-Status {
    Receive-BoardCheck
    Receive-KimiCheck
    if ($script:boardOnline) {
        $script:boardStatus.Text = "Доска: работает"
    }
    elseif ($null -ne $script:boardProcess -and -not $script:boardProcess.HasExited) {
        $script:boardStatus.Text = "Доска: запускается"
    }
    else {
        $script:boardStatus.Text = "Доска: недоступна"
    }

    if ($script:kimiOnline) {
        $script:kimiStatus.Text = "Kimi Code API: работает"
    }
    elseif ($null -ne $script:kimiProcess -and -not $script:kimiProcess.HasExited) {
        $script:kimiStatus.Text = "Kimi Code API: запускается"
    }
    else {
        $script:kimiStatus.Text = "Kimi Code API: недоступен"
    }
}

$contextMenu = [System.Windows.Forms.ContextMenuStrip]::new()
$openItem = $contextMenu.Items.Add("Открыть доску")
$openItem.add_Click({ Start-Process $script:boardUrl })
[void]$contextMenu.Items.Add("-")
$script:boardStatus = $contextMenu.Items.Add("Доска: запускается")
$script:boardStatus.Enabled = $false
$script:kimiStatus = $contextMenu.Items.Add("Kimi Code API: запускается")
$script:kimiStatus.Enabled = $false
[void]$contextMenu.Items.Add("-")
$exitItem = $contextMenu.Items.Add("Выход")
$exitItem.add_Click({
    $script:notifyIcon.Visible = $false
    Stop-OwnedServices
    [System.Windows.Forms.Application]::Exit()
})

$script:notifyIcon = [System.Windows.Forms.NotifyIcon]::new()
$script:notifyIcon.Text = "Kimi Code Kanban"
$script:notifyIcon.ContextMenuStrip = $contextMenu
$script:notifyIcon.add_DoubleClick({ Start-Process $script:boardUrl })

$iconPath = Join-Path $script:root "assets\favicon.png"
if (Test-Path $iconPath) {
    $script:iconBitmap = [System.Drawing.Bitmap]::new($iconPath)
    $script:notifyIcon.Icon = [System.Drawing.Icon]::FromHandle($script:iconBitmap.GetHicon())
}
else {
    $script:notifyIcon.Icon = [System.Drawing.SystemIcons]::Application
}
$script:notifyIcon.Visible = $true

$script:statusTimer = [System.Windows.Forms.Timer]::new()
$script:statusTimer.Interval = 5000
$script:statusTimer.add_Tick({
    Restart-StoppedServices
    Update-Status
})
$script:statusTimer.Start()

[System.Windows.Forms.Application]::add_ApplicationExit({ Stop-OwnedServices })

try {
    Start-Services
    Update-Status
    [System.Windows.Forms.Application]::Run()
}
finally {
    Stop-OwnedServices
    $script:notifyIcon.Visible = $false
    $script:notifyIcon.Dispose()
    $contextMenu.Dispose()
    $script:statusTimer.Dispose()
    $script:httpClient.Dispose()
    if ($null -ne $script:iconBitmap) {
        $script:iconBitmap.Dispose()
    }
    $mutex.ReleaseMutex()
    $mutex.Dispose()
}
