#requires -Version 5.1

function Get-CellLctIllustratorCandidates {
    return @(
        [pscustomobject]@{
            ProgId = 'Illustrator.Application.30'
            Major = 30
            DisplayName = 'Illustrator 2026'
        },
        [pscustomobject]@{
            ProgId = 'Illustrator.Application.27'
            Major = 27
            DisplayName = 'Illustrator 2023'
        }
    )
}

function Get-CellLctRunningIllustratorProcess {
    return Get-Process -ErrorAction SilentlyContinue | Where-Object {
        $_.MainWindowHandle -ne 0 -and $_.ProcessName -match 'Illustrator'
    } | Select-Object -First 1
}

function Get-CellLctProcessMajorVersion([object]$Process) {
    if ($null -eq $Process) { return $null }
    $versionInfo = $Process.FileVersionInfo
    if ([string]::IsNullOrWhiteSpace([string]$versionInfo.ProductVersion) -and
        -not [string]::IsNullOrWhiteSpace([string]$Process.Path) -and
        (Test-Path -LiteralPath $Process.Path -PathType Leaf)) {
        $versionInfo = (Get-Item -LiteralPath $Process.Path).VersionInfo
    }
    $productVersion = [string]$versionInfo.ProductVersion
    if ($productVersion -match '^(\d+)') { return [int]$Matches[1] }
    $fileVersion = [string]$versionInfo.FileVersion
    if ($fileVersion -match '^(\d+)') { return [int]$Matches[1] }
    return $null
}

function Resolve-CellLctIllustratorRuntime {
    [CmdletBinding()]
    param([switch]$RequireRunning)

    $registered = @(Get-CellLctIllustratorCandidates | Where-Object {
        Test-Path -LiteralPath ("Registry::HKEY_CLASSES_ROOT\{0}" -f $_.ProgId)
    })
    if ($registered.Count -eq 0) { return $null }

    $process = Get-CellLctRunningIllustratorProcess
    if ($null -ne $process) {
        $major = Get-CellLctProcessMajorVersion $process
        $match = $registered | Where-Object { $_.Major -eq $major } | Select-Object -First 1
        if ($null -ne $match) {
            return [pscustomobject]@{
                ProgId = $match.ProgId
                Major = $match.Major
                DisplayName = $match.DisplayName
                Process = $process
            }
        }
    }

    if ($RequireRunning) { return $null }
    $fallback = $registered | Select-Object -First 1
    return [pscustomobject]@{
        ProgId = $fallback.ProgId
        Major = $fallback.Major
        DisplayName = $fallback.DisplayName
        Process = $null
    }
}
