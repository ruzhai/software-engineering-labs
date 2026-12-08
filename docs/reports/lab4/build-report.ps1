$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    $buildDirectory = Join-Path $PSScriptRoot '.build'
    New-Item -ItemType Directory -Path $buildDirectory -Force | Out-Null
    if (-not (Test-Path (Join-Path $PSScriptRoot 'report.tex'))) {
        throw 'report.tex not found.'
    }
    foreach ($pass in 1..3) {
        & xelatex -interaction=nonstopmode -halt-on-error `
            "-output-directory=$buildDirectory" report.tex *> (Join-Path $buildDirectory "pass-$pass.txt")
        if ($LASTEXITCODE -ne 0) {
            Get-Content (Join-Path $buildDirectory "pass-$pass.txt") -Tail 35
            throw "XeLaTeX failed on pass $pass."
        }
    }
    Copy-Item -LiteralPath (Join-Path $buildDirectory 'report.pdf') -Destination report.pdf -Force
    Write-Output 'Compiled report.tex -> report.pdf (XeLaTeX, three passes).'
} finally {
    Pop-Location
}
