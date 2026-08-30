#requires -Version 5.1

function Resolve-FesilentPython {
    $candidates = @()
    $launcher = Get-Command py -ErrorAction SilentlyContinue
    if ($null -ne $launcher) {
        $candidates += [pscustomobject]@{ Executable = $launcher.Source; PrefixArguments = @('-3') }
    }
    $python = Get-Command python -ErrorAction SilentlyContinue
    if ($null -ne $python) {
        $candidates += [pscustomobject]@{ Executable = $python.Source; PrefixArguments = @() }
    }
    foreach ($candidate in $candidates) {
        $probeArguments = @($candidate.PrefixArguments) + @('-c', 'import sys; assert (3,11)<=sys.version_info[:2]<(3,15)')
        & $candidate.Executable @probeArguments 2>$null
        if ($LASTEXITCODE -eq 0) { return $candidate }
    }
    throw 'Python 3.11-3.14 is required; neither a compatible py launcher nor python executable was found.'
}

function Invoke-FesilentPython {
    param(
        [Parameter(Mandatory = $true)] [object]$Runtime,
        [Parameter(Mandatory = $true)] [object[]]$Arguments
    )
    $nativeArguments = @($Runtime.PrefixArguments) + @($Arguments)
    & $Runtime.Executable @nativeArguments
}
