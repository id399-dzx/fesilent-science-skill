#requires -Version 5.1

function Resolve-FesilentPython {
    $candidates = @()
    # Prefer the active PATH runtime. CI setup tools and virtual environments
    # intentionally place their dependency-complete Python there, while the
    # Windows `py` launcher can still point at an unrelated system install.
    $python = Get-Command python -ErrorAction SilentlyContinue
    if ($null -ne $python) {
        $candidates += [pscustomobject]@{ Executable = $python.Source; PrefixArguments = @() }
    }
    $launcher = Get-Command py -ErrorAction SilentlyContinue
    if ($null -ne $launcher) {
        $candidates += [pscustomobject]@{ Executable = $launcher.Source; PrefixArguments = @('-3') }
    }
    foreach ($candidate in $candidates) {
        $probeArguments = @($candidate.PrefixArguments) + @('-c', 'import sys; assert (3,11)<=sys.version_info[:2]<(3,15)')
        & $candidate.Executable @probeArguments 2>$null
        if ($LASTEXITCODE -eq 0) { return $candidate }
    }
    throw 'Python 3.11-3.14 is required; neither a compatible python executable nor py launcher was found.'
}

function Invoke-FesilentPython {
    param(
        [Parameter(Mandatory = $true)] [object]$Runtime,
        [Parameter(Mandatory = $true)] [object[]]$Arguments
    )
    $nativeArguments = @($Runtime.PrefixArguments) + @($Arguments)
    & $Runtime.Executable @nativeArguments
}
