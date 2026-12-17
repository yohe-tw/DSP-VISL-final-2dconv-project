# Forward optional arguments, e.g. --case random --wave.
$ErrorActionPreference = 'Stop'
& python (Join-Path $PSScriptRoot 'run.py') sim @args
exit $LASTEXITCODE
