# Listen on all interfaces for phone / Tailscale on a trusted private network only.
# Do not expose this port on the public internet or via router port-forwarding.
Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot\..\backend
if (Test-Path .venv\Scripts\Activate.ps1) {
    .\.venv\Scripts\Activate.ps1
}
uvicorn app.main:app --host 0.0.0.0 --port 8000
