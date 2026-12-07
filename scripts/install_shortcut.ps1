param(
    [Parameter(Mandatory = $true)]
    [string]$TargetDir
)

$ErrorActionPreference = "Stop"
$resolved = (Resolve-Path $TargetDir).Path
$vbs = Join-Path $resolved "kanban_tray.vbs"
$icon = Join-Path $resolved "assets\favicon.ico"
if (-not (Test-Path $vbs -PathType Leaf)) { throw "Не найден $vbs" }
if (-not (Test-Path $icon -PathType Leaf)) { throw "Не найден $icon" }

$startMenu = [Environment]::GetFolderPath("Programs")
$shortcutPath = Join-Path $startMenu "Kimi Code Kanban.lnk"
$wscript = Join-Path $env:windir "System32\wscript.exe"
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = $wscript
$shortcut.Arguments = "//nologo `"$vbs`""
$shortcut.WorkingDirectory = $resolved
$shortcut.IconLocation = $icon
$shortcut.Description = "Локальная канбан-доска Kimi Code"
$shortcut.Save()
Write-Output $shortcutPath
