# Vite dev server reachable from LAN / Tailscale. Trusted private network only.
# Set VITE_EXECUTION_CONSOLE_API_BASE_URL to your desktop API URL (see frontend/.env.example).
Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot\..\frontend
npm run dev -- --host 0.0.0.0
