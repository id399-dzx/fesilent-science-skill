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
    [ValidateSet('color-regions', 'vtracer')]
    [string]$Engine = 'color-regions',
    [ValidateSet('detail', 'balanced', 'line-art')]
    [string]$TracePreset = 'detail',
    [switch]$GraphicsOnly,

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
if ($Engine -eq 'vtracer') {
    if (-not $GraphicsOnly) { throw 'VTracer requires reviewed, text-free canonical graphics; pass -GraphicsOnly after preparation.' }
    $vectorizer = Join-Path $PSScriptRoot 'vectorize_vtracer.py'
}
$validator = Join-Path $PSScriptRoot 'validate_vector_svg.py'
$pythonResolver = Join-Path $PSScriptRoot 'resolve-python.ps1'
foreach ($required in @($vectorizer, $validator, $pythonResolver)) {
    if (-not (Test-Path -LiteralPath $required -PathType Leaf)) { throw "Missing local runtime file: $required" }
}

. $pythonResolver
$pythonRuntime = Resolve-FesilentPython

$temporarySvg = "$outputPath.local.$PID.tmp.svg"
try {
    $traceArguments = @('-X', 'utf8', $vectorizer, $inputPath, '--output-svg', $temporarySvg, '--preview', $PreviewPath, '--report', $ReportPath)
    if ($Engine -eq 'vtracer') { $traceArguments += @('--preset', $TracePreset, '--graphics-only') }
    else { $traceArguments += @('--colors', $Colors, '--min-area', $MinArea, '--simplify', $Simplify) }
    Invoke-FesilentPython -Runtime $pythonRuntime -Arguments $traceArguments | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Local vectorization failed.' }

    Invoke-FesilentPython -Runtime $pythonRuntime -Arguments @('-X', 'utf8', $validator, '--svg', $temporarySvg, '--report', $ValidationReportPath) | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Local vector output failed true-vector validation.' }
    Move-Item -LiteralPath $temporarySvg -Destination $outputPath -Force
    # Reports refer to the durable artifact, not the removed staging filename.
    $traceReport = Get-Content -LiteralPath $ReportPath -Raw -Encoding UTF8 | ConvertFrom-Json
    $traceReport.output_svg = $outputPath
    [IO.File]::WriteAllText($ReportPath, ($traceReport | ConvertTo-Json -Depth 12), [Text.UTF8Encoding]::new($false))
    $validationReport = Get-Content -LiteralPath $ValidationReportPath -Raw -Encoding UTF8 | ConvertFrom-Json
    $validationReport.file = $outputPath
    [IO.File]::WriteAllText($ValidationReportPath, ($validationReport | ConvertTo-Json -Depth 12), [Text.UTF8Encoding]::new($false))
}
finally {
    if (Test-Path -LiteralPath $temporarySvg -PathType Leaf) { Remove-Item -LiteralPath $temporarySvg -Force }
}

[ordered]@{
    ok = $true
    provider = 'local'
    engine = $Engine
    network_used = $false
    output_svg = $outputPath
    preview = $PreviewPath
    report = $ReportPath
    validation = $ValidationReportPath
} | ConvertTo-Json -Compress
