# Phone Access Plan

## Access Options Comparison

### 1) localhost
- Fastest local iteration.
- Not directly reachable from phone.
- Useful only for desktop-only testing.

### 2) LAN
- Reachable from phone on same Wi-Fi network.
- Simple for local testing.
- Depends on router/network policy and local IP stability.
- **Risk:** any device on the LAN may reach open ports; still **no substitute for auth**. Use only for personal testing.

### 3) Tailscale/private VPN (Recommended first)
- Secure private connectivity between devices.
- Works across different networks.
- Avoids exposing services publicly during early MVP.
- **Slice 7:** align with this model: run backend with `uvicorn app.main:app --host 0.0.0.0 --port 8000` and Vite with `npm run dev -- --host 0.0.0.0` **only on trusted private paths**; set `EXECUTION_CONSOLE_CORS_ORIGINS` to include the phone’s origin (e.g. `http://100.x.y.z:5173`) and `VITE_EXECUTION_CONSOLE_API_BASE_URL` to the desktop API (e.g. `http://100.x.y.z:8000`).

### 4) VPS + Coolify
- Good staging option with remote availability.
- Introduces infrastructure and operations overhead.
- Requires stronger deployment and security posture.

### 5) Public domain + HTTPS
- Best for broad accessibility.
- Requires authentication, hardened security, and SSL lifecycle.
- Not for early MVP before security review.

## Recommendation

Start with **Tailscale/private VPN** first to enable phone quick-capture access while keeping the system private.

## Slice 7 operational checklist (private only)

1. Install/join Tailscale on desktop and phone (or use same LAN you fully trust).
2. **Backend:** from `execution-console/backend`, activate venv and run  
   `uvicorn app.main:app --host 0.0.0.0 --port 8000`  
   (or `execution-console/scripts/run_backend_lan.ps1`).
3. **CORS:** in `backend/.env`, set `EXECUTION_CONSOLE_CORS_ORIGINS` to include every browser origin you use, e.g.  
   `http://127.0.0.1:5173,http://localhost:5173,http://<desktop-tailscale-ip>:5173`  
   (phone may open `http://<desktop-tailscale-ip>:5173` for the Vite UI).
4. **Frontend:** create `frontend/.env` with  
   `VITE_EXECUTION_CONSOLE_API_BASE_URL=http://<desktop-tailscale-ip>:8000`  
   then `npm run dev -- --host 0.0.0.0` (or `run_frontend_lan.ps1`).
5. **Do not** router port-forward these ports. **Do not** share URLs outside your trusted private network. **No auth** is implemented yet—the UI shows a private-use warning.
