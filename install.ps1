param([switch]$SkipLaunch)

$ErrorActionPreference = 'Stop'
$python = (Get-Command python.exe).Source
$pythonw = Join-Path (Split-Path $python) 'pythonw.exe'
$app = Join-Path $PSScriptRoot 'app.pyw'
$desktop = [Environment]::GetFolderPath('DesktopDirectory')
$startup = [Environment]::GetFolderPath('Startup')
$name = -join [char[]]@(0xB2E8, 0xCD95, 0xD0A4, 0x0020, 0xAD00, 0xB9AC, 0xC790)
$desktopLink = Join-Path $desktop "$name.lnk"
$startupLink = Join-Path $startup "$name.lnk"
$sid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$task = "ShortcutDesk Watchdog $sid"
$shell = New-Object -ComObject WScript.Shell

if (-not (Test-Path -LiteralPath $pythonw)) { throw "Missing $pythonw" }
& $python -B $app --check
if ($LASTEXITCODE -ne 0) { throw 'Shortcut engine validation failed.' }

function Set-ManagerLink([string]$path, [string]$option) {
    $link = $shell.CreateShortcut($path)
    try {
        if ((Test-Path -LiteralPath $path) -and (-not $link.Arguments.StartsWith('"' + $app + '"'))) {
            throw "Shortcut belongs to another installation: $path"
        }
        $link.TargetPath = $pythonw
        $link.Arguments = ('"{0}" {1}' -f $app, $option).TrimEnd()
        $link.WorkingDirectory = $PSScriptRoot
        $link.Save()
    } finally {
        [void][Runtime.InteropServices.Marshal]::ReleaseComObject($link)
    }
}

Set-ManagerLink $desktopLink ''
Set-ManagerLink $startupLink '--startup'
$when = (Get-Date).AddSeconds(30).ToString('yyyy-MM-ddTHH:mm:ss')
$exe = [Security.SecurityElement]::Escape($pythonw)
$arguments = [Security.SecurityElement]::Escape(('"{0}" --startup' -f $app))
$directory = [Security.SecurityElement]::Escape($PSScriptRoot)
$xml = @"
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <Triggers>
    <LogonTrigger><UserId>$sid</UserId><Delay>PT8S</Delay></LogonTrigger>
    <TimeTrigger><Repetition><Interval>PT1M</Interval></Repetition><StartBoundary>$when</StartBoundary></TimeTrigger>
  </Triggers>
  <Principals><Principal id="User"><UserId>$sid</UserId><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate><StartWhenAvailable>true</StartWhenAvailable>
    <AllowStartOnDemand>true</AllowStartOnDemand><Enabled>true</Enabled><ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
  </Settings>
  <Actions Context="User"><Exec><Command>$exe</Command><Arguments>$arguments</Arguments><WorkingDirectory>$directory</WorkingDirectory></Exec></Actions>
</Task>
"@
Register-ScheduledTask -TaskName $task -Xml $xml -Force | Out-Null
if (-not $SkipLaunch) { Start-Process -FilePath $pythonw -ArgumentList ('"{0}"' -f $app) -WorkingDirectory $PSScriptRoot }
[pscustomobject]@{ Desktop = $desktopLink; Startup = $startupLink; Watchdog = $task }
