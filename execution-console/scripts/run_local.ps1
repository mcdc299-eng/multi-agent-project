# Run from any directory. Pass --skip-install to reuse dependencies.
$ErrorActionPreference = "Stop"
& python (Join-Path $PSScriptRoot "launch_local.py") @args
exit $LASTEXITCODE
