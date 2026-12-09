param(
    [Parameter(Mandatory)][string]$Request,
    [Parameter(Mandatory)][string]$Result
)

$ErrorActionPreference = 'Stop'
trap {
    [IO.File]::WriteAllText($Result + '.error', $_.Exception.Message)
    exit 1
}
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
$automation = [System.Windows.Automation.AutomationElement]
$scope = [System.Windows.Automation.TreeScope]
$valuePattern = [System.Windows.Automation.ValuePattern]::Pattern
$selectionPattern = [System.Windows.Automation.SelectionItemPattern]::Pattern
$lines = [IO.File]::ReadAllLines($Request)
$target = [uri]$lines[0]
$mode = $lines[1]
$clock = [Diagnostics.Stopwatch]::StartNew()

function Find-Id($element, [string]$id) {
    $condition = [System.Windows.Automation.PropertyCondition]::new($automation::AutomationIdProperty, $id)
    $element.FindFirst($scope::Descendants, $condition)
}

function Test-Address($field, [double]$width) {
    try {
        $address = [string]$field.GetCurrentPattern($valuePattern).Current.Value
        if (-not $address) { return $false }
        if ($address -notmatch '^[a-z][a-z0-9+.-]*://') { $address = $target.Scheme + '://' + $address }
        $current = [uri]$null
        if (-not [uri]::TryCreate($address, [UriKind]::Absolute, [ref]$current)) { return $false }
        if ($current.Host -ne $target.Host -or $current.Port -ne $target.Port) { return $false }
        if ($mode -eq 'origin') { return $true }
        if ($mode -eq 'mobile' -and $width -gt 0 -and $width -lt 660) { return $true }
        if ($current.AbsolutePath.TrimEnd('/') -cne $target.AbsolutePath.TrimEnd('/')) { return $false }
        $mode -eq 'mobile' -or $current.Query -ceq $target.Query
    } catch { $false }
}

$windows = [Collections.Generic.List[object]]::new()
$candidates = [Collections.Generic.List[object]]::new()
$roots = $automation::RootElement.FindAll($scope::Children, [System.Windows.Automation.PropertyCondition]::new(
    $automation::ClassNameProperty, 'Chrome_WidgetWin_1'))
$chromeIds = @(Get-Process -Name chrome -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Id)
$titles = switch -Regex ($target.Host) {
    'github\.com$' { 'GitHub'; break }
    'localhost|^127\.0\.0\.1$' { 'localhost|TeamWorks|TWORK'; break }
    'tworks' { 'TeamWorks|TWORK'; break }
    default { 'Jenkins' }
}
$titlePattern = [regex]::Escape($target.Host) + '|' + $titles

foreach ($root in $roots) {
    if ($clock.ElapsedMilliseconds -gt 4300) { break }
    try {
        if ($root.Current.ProcessId -notin $chromeIds) { continue }
        $handle = $root.Current.NativeWindowHandle
        $width = $root.Current.BoundingRectangle.Width
        $toolbar = Find-Id $root 'view_1000'
        if (-not $toolbar) { continue }
        $field = Find-Id $toolbar 'view_1012'
        if (-not $field) { continue }
        if (Test-Address $field $width) {
            [IO.File]::WriteAllText($Result, [string]$handle)
            exit 0
        }
        $tabs = $root.FindAll($scope::Descendants, [System.Windows.Automation.PropertyCondition]::new(
            $automation::AutomationIdProperty, 'view_20'))
        $window = @{ Handle = $handle; Width = $width; Field = $field; Original = $null; Changed = $false }
        $windows.Add($window)
        foreach ($tab in $tabs) {
            try {
                if ($tab.Current.ControlType -ne [System.Windows.Automation.ControlType]::TabItem) { continue }
                $selection = $tab.GetCurrentPattern($selectionPattern)
                if ($selection.Current.IsSelected) {
                    $window.Original = $selection
                } else {
                    $candidates.Add(@{ Window = $window; Selection = $selection; Rank = [int]($tab.Current.Name -match $titlePattern) })
                }
            } catch { continue }
        }
    } catch { continue }
}

$found = $null
try {
    foreach ($item in ($candidates | Sort-Object -Property { $_.Rank } -Descending)) {
        if ($clock.ElapsedMilliseconds -gt 4300) { break }
        $window = $item.Window
        if (-not $window.Original) { continue }
        try {
            $item.Selection.Select()
            $window.Changed = $true
            for ($attempt = 0; $attempt -lt 3; $attempt++) {
                if ($item.Selection.Current.IsSelected -and (Test-Address $window.Field $window.Width)) {
                    $found = $window
                    break
                }
                Start-Sleep -Milliseconds 35
            }
            if ($found) { break }
        } catch { continue }
    }
} finally {
    foreach ($window in $windows) {
        if ($window.Changed -and $window -ne $found) {
            try { $window.Original.Select() } catch { }
        }
    }
}
if ($found) { [IO.File]::WriteAllText($Result, [string]$found.Handle) }
