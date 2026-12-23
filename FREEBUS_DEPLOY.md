# Separate FreeBus engine and Google Routes demo (GoThere)

Do not deploy FreeBus into the existing 512 MB free Render instance.
FreeBus documents around 600 MB for its API alone, a ~1 GB GTFS import
spike and recommends a host with 2 vCPU / 4 GB RAM / 40 GB persistent disk
for the complete stack. The GoThere Python gateway remains a separate process.

## Deploy on a separately approved Linux VM

Use a host with Docker Engine and Compose v2 installed, persistent volumes,
a hostname with DNS pointing at the host and inbound HTTPS enabled.
Keep the GTFS operational interface on loopback. Use the original MIT
licensed upstream source and preserve its LICENSE and attribution.

```sh
git clone https://github.com/freebus-co-il/freebus.git
cd freebus
git checkout c4c9e2213ffb355cbd748e16093333c62e094347
umask 077
read -r -p 'FreeBus HTTPS hostname (no scheme): ' host
printf 'API_DOMAIN=%s\nTRANSIT_ADMIN_TOKEN=%s\nGEOCODER=photon\nFREEBUS_ACCESS_TOKEN=%s\n' \
  "$host" "$(openssl rand -hex 32)" "$(openssl rand -hex 32)" > .env
```

On the dedicated host, replace the Caddyfile with the following minimal
private ingress. It serves only the endpoints needed by GoThere and does not
cache routes or expose admin. Pass the secret from .env to Caddy:
add `FREEBUS_ACCESS_TOKEN: ${FREEBUS_ACCESS_TOKEN:?set FREEBUS_ACCESS_TOKEN}`
to caddy's environment using a separate Compose override (below). Keep
the upstream GTFS and API loopback bindings.

```caddyfile
{$API_DOMAIN} {
    @gothere {
        path /meta /ready /plan
        header Authorization "Bearer {$FREEBUS_ACCESS_TOKEN}"
    }
    handle @gothere {
        header Cache-Control "no-store"
        reverse_proxy api:3100
    }
    handle {
        respond 404
    }
}
```

```yaml
# compose.override.yaml (supply alongside -f docker-compose.yml)
services:
  caddy:
    environment:
      FREEBUS_ACCESS_TOKEN: ${FREEBUS_ACCESS_TOKEN:?set FREEBUS_ACCESS_TOKEN}
```

```sh
docker compose -f docker-compose.yml -f compose.override.yaml up -d --build
curl -fsS http://127.0.0.1:3000/status
curl -fsS http://127.0.0.1:3100/ready
curl -fsS http://127.0.0.1:3100/meta
```

Wait for GTFS import and RAPTOR index readiness; Valhalla can take longer
to build, during which walking is only estimated. Check the metadata and
real route legs. On Render set **FREEBUS_BASE_URL** to the private HTTPS
ingress origin and **FREEBUS_ACCESS_TOKEN** as a secret environment variable.
Do not use the upstream public API as a production dependency unless its
operator grants permission. Test `route_provider_status` and `plan_journey`
against the actual deployed gateway (bus-only, rail, mixed, departure-time,
arrival-time, outage, walking cap). A configured engine is not proof of
readiness or routing correctness. A FreeBus journey delay annotation is
provider-reported, not an independently validated arrival prediction.

## Google Routes trial

Create the free testing-only Demo Key at
https://developers.google.com/maps/demo-key using a personal Google account.
No production use, no automatic Google fallback, no storing Google route
content in the GoThere database. The demo quota is 100 calls/day, shared by
the key; use only a few manual smoke requests. No billing-enabled key needed.
In a private terminal, inject the key without echo or command history:

```sh
read -rs -p 'Google Maps demo key: ' GOOGLE_MAPS_DEMO_KEY; echo
export GOOGLE_MAPS_DEMO_KEY
python google_routes_trial.py 32.0836,34.7981 31.7883,35.2028
unset GOOGLE_MAPS_DEMO_KEY
```

The script sends a single Routes API TRANSIT POST, requests alternatives and
reports response count/latency. It never saves Google route content or echoes
the key. This manual demo script is not registered as an MCP provider. The separate quota-guarded adapter is described below.
Before commercial deployment, verify applicable licensing, billing,
attribution and data usage restrictions, obtain explicit approval, and
separately design a compliant adapter and usage-budget guard.

Sources: upstream FreeBus repository at the pinned version; Israel MOT
GTFS feed; Google Maps Platform Demo Key / Routes API documentation.

## Existing billing-enabled Google adapter and unified pilot

The manual demo described above remains private and is not used by MCP.
A separate server-side Google Routes adapter uses the existing configured
API key and persistent monthly quota. See [GOOGLE_ROUTING.md](GOOGLE_ROUTING.md)
for the explicit provider interface, automatic Google selection (enabled
by default following founder approval), and deployment verification.
There is no authorization to increase the quota. The manual demo remains separate.
