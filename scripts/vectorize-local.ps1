#requires -Version 5.1

[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$InputImage,

    [Parameter(Mandatory = $true)]
    [string]$OutputSvg,

    [string]$PreviewPath,
    [string]$ReportPath,
    [string]$ValidationReportPath,

    [ValidateRange(2, 64)]
    [int]$Colors = 16,

    [ValidateRange(0, 1000000)]
    [double]$MinArea = 8,

    [ValidateRange(0, 1000)]
    [double]$Simplify = 0.8
)

$ErrorActionPreference = 'Stop'
$inputPath = (Resolve-Path -LiteralPath $InputImage).Path
$outputPath = [IO.Path]::GetFullPath($OutputSvg)
$outputDirectory = Split-Path -Parent $outputPath
if ($outputDirectory) { New-Item -ItemType Directory -Force -Path $outputDirectory | Out-Null }
if ([string]::IsNullOrWhiteSpace($PreviewPath)) { $PreviewPath = "$outputPath.preview.png" }
if ([string]::IsNullOrWhiteSpace($ReportPath)) { $ReportPath = "$outputPath.report.json" }
if ([string]::IsNullOrWhiteSpace($ValidationReportPath)) { $ValidationReportPath = "$outputPath.validation.json" }
$PreviewPath = [IO.Path]::GetFullPath($PreviewPath)
$ReportPath = [IO.Path]::GetFullPath($ReportPath)
$ValidationReportPath = [IO.Path]::GetFullPath($ValidationReportPath)

$vectorizer = Join-Path $PSScriptRoot 'vectorize_local.py'
$validator = Join-Path $PSScriptRoot 'validate_vector_svg.py'
foreach ($required in @($vectorizer, $validator)) {
    if (-not (Test-Path -LiteralPath $required -PathType Leaf)) { throw "Missing local runtime file: $required" }
}

$python = if (Get-Command py -ErrorAction SilentlyContinue) { @('py', '-3') }
elseif (Get-Command python -ErrorAction SilentlyContinue) { @('python') }
else { throw 'Python 3.11-3.14 is required.' }

$temporarySvg = "$outputPath.local.$PID.tmp.svg"
try {
    if ($python.Count -eq 2) {
        & $python[0] $python[1] -X utf8 $vectorizer $inputPath --output-svg $temporarySvg --preview $PreviewPath --report $ReportPath --colors $Colors --min-area $MinArea --simplify $Simplify | Out-Null
    } else {
        & $python[0] -X utf8 $vectorizer $inputPath --output-svg $temporarySvg --preview $PreviewPath --report $ReportPath --colors $Colors --min-area $MinArea --simplify $Simplify | Out-Null
    }
    if ($LASTEXITCODE -ne 0) { throw 'Local vectorization failed.' }

    if ($python.Count -eq 2) {
        & $python[0] $python[1] -X utf8 $validator --svg $temporarySvg --report $ValidationReportPath | Out-Null
    } else {
        & $python[0] -X utf8 $validator --svg $temporarySvg --report $ValidationReportPath | Out-Null
    }
    if ($LASTEXITCODE -ne 0) { throw 'Local vector output failed true-vector validation.' }
    Move-Item -LiteralPath $temporarySvg -Destination $outputPath -Force
}
finally {
    if (Test-Path -LiteralPath $temporarySvg -PathType Leaf) { Remove-Item -LiteralPath $temporarySvg -Force }
}

[ordered]@{
    ok = $true
    provider = 'local'
    network_used = $false
    output_svg = $outputPath
    preview = $PreviewPath
    report = $ReportPath
    validation = $ValidationReportPath
} | ConvertTo-Json -Compress
