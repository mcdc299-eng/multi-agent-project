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

### 3) Tailscale/private VPN (Recommended first)
- Secure private connectivity between devices.
- Works across different networks.
- Avoids exposing services publicly during early MVP.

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
