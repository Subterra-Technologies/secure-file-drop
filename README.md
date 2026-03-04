# Subterra Upload

Secure, token-based file transfer system for receiving files from clients. No client-side software required — just send a link.

Built on the [TUS](https://tus.io) resumable upload protocol with a polished dark-themed UI, single-use token authentication, and a lightweight admin dashboard.

## Features

- **Resumable uploads** — files resume automatically on connection drop (TUS protocol)
- **Single-use tokens** — each upload link works once, with configurable expiry and size limits
- **Admin dashboard** — create tokens, monitor uploads, manage disk usage from a web UI
- **Hardened containers** — all capabilities dropped, read-only filesystems, resource limits
- **Cloudflare Tunnel** — no open ports, traffic is encrypted end-to-end
- **Live progress** — real-time speed, ETA, and transfer stats in the browser

## Architecture

```
Client browser (Uppy widget)
  → https://your-domain.com
  → Cloudflare Tunnel
  → cloudflared container
  → Caddy container (:8080)
      ├── /           → serves static upload page
      └── /files/     → reverse proxies to tusd
  → tusd container (:1080)
      ├── pre-create hook → validates token
      └── post-finish hook → marks token used, renames file
  → ./uploads/ (local disk)
```

## Quick Start

### 1. Clone and configure

```bash
git clone https://github.com/Subterra-Technologies/secure-file-drop.git
cd secure-file-drop
cp .env.example .env
```

Edit `.env` and set:
- `CLOUDFLARE_TUNNEL_TOKEN` — your tunnel token from [Cloudflare Zero Trust](https://one.dash.cloudflare.com/) → Networks → Tunnels
- `UPLOAD_DOMAIN` — the domain pointed at your tunnel (e.g. `upload.example.com`)
- `TOKEN_DIR` / `UPLOAD_DIR` — **absolute paths** (required for Docker bind mounts)

Create the data directories:

```bash
mkdir -p tokens uploads
```

### 2. Start services

```bash
docker compose up -d
```

This starts three containers:

| Container | Image | Purpose | Resources |
|-----------|-------|---------|-----------|
| `tusd` | `tusproject/tusd` | TUS upload server | 512 MB / 1.0 CPU |
| `upload-caddy` | `caddy:2-alpine` | Static page + reverse proxy | 64 MB / 0.25 CPU |
| `cloudflared` | `cloudflare/cloudflared` | Tunnel to Cloudflare | 128 MB / 0.5 CPU |

### 3. Start the admin dashboard

```bash
ADMIN_PASSWORD=changeme python3 admin/admin.py
# → http://127.0.0.1:9090
```

The dashboard binds to `127.0.0.1` by default (localhost only). Set `ADMIN_PASSWORD` to require Bearer token authentication on all requests. The browser UI will prompt for the password on first load.

Or with all options:

```bash
ADMIN_PASSWORD=changeme UPLOAD_DOMAIN=upload.example.com TOKEN_DIR=./tokens UPLOAD_DIR=./uploads ADMIN_PORT=9090 python3 admin/admin.py
```

### 4. Generate an upload link

**Via admin dashboard:** Open `http://localhost:9090`, fill in the label/expiry/size, click Create.

**Via CLI:**

```bash
./upload/generate-token.sh "Client Name"
# → https://upload.example.com/?token=<token>

# Custom expiry and size:
./upload/generate-token.sh "Client Name" 72 5368709120  # 72h, 5GB
```

### 5. Send the link to your client

They open it in a browser, drag files in, and upload. The link expires after use.

## How It Works

### Token System

Tokens are stored as JSON files in `./tokens/`:

```json
{
  "created": "2026-01-15T10:00:00Z",
  "valid_until": "2026-01-16T10:00:00Z",
  "max_size": 16106127360,
  "label": "Client Name"
}
```

- **Single-use** — deleted automatically after upload completes
- **Expiry** — checked before upload starts (default 24 hours)
- **Max size** — enforced by both tusd and the pre-create hook

### File Storage

Uploads land in `./uploads/`:

| File | Purpose |
|------|---------|
| `filename.zip` | The uploaded file (renamed from upload ID on completion) |
| `filename.zip.info` | JSON sidecar with original metadata |

### Upload Limits

- **Max file size:** 15 GB (configurable)
- **Chunk size:** 92 MiB (under Cloudflare's 100 MB per-request limit)
- **Concurrent uploads:** 3 files in parallel per session
- **Expected throughput:** 6–12 MB/s through Cloudflare Tunnel

## Configuration

All configuration is via environment variables (see `.env.example`):

| Variable | Default | Description |
|----------|---------|-------------|
| `CLOUDFLARE_TUNNEL_TOKEN` | *(required)* | Cloudflare Tunnel token |
| `UPLOAD_DOMAIN` | `upload.example.com` | Public domain for the upload portal |
| `TOKEN_DIR` | `./tokens` | Directory for token JSON files |
| `UPLOAD_DIR` | `./uploads` | Directory for uploaded files (absolute path for Docker) |
| `ADMIN_PASSWORD` | *(empty)* | Bearer token password for admin dashboard |
| `ADMIN_HOST` | `127.0.0.1` | Bind address for admin dashboard |
| `ADMIN_PORT` | `9090` | Admin dashboard port |
| `MAX_UPLOAD_SIZE` | `16106127360` | Max upload size in bytes (~15 GB). Also update `maxFileSize` in `upload/index.html` if changed. |

## Project Structure

```
subterra-upload/
├── docker-compose.yml          # Container definitions (tusd, Caddy, cloudflared)
├── .env.example                # Configuration template
├── upload/
│   ├── index.html              # Upload page (Uppy widget, dark theme)
│   ├── Caddyfile               # Caddy: static serving + reverse proxy
│   ├── generate-token.sh       # CLI: create token + print URL
│   ├── list-uploads.sh         # CLI: list uploads with sizes
│   └── hooks/
│       ├── pre-create          # Validates token before upload starts
│       └── post-finish         # Deletes token + renames file
├── admin/
│   ├── admin.py                # Admin server (Python, no dependencies)
│   └── index.html              # Admin dashboard UI
├── tokens/                     # Token storage (git-ignored)
└── uploads/                    # Upload storage (git-ignored)
```

## Cloudflare Tunnel Setup

1. Go to [Cloudflare Zero Trust](https://one.dash.cloudflare.com/) → Networks → Tunnels
2. Create a tunnel and copy the token
3. Add a public hostname:
   - **Hostname:** `upload.example.com`
   - **Service:** `HTTP://upload-caddy:8080`
4. Set the token in your `.env` file

## Troubleshooting

**"Token expired" error** — The token was already used or past expiry. Generate a new one.

**"Network error" in browser** — Check `docker logs cloudflared`. May need `docker compose restart cloudflared`.

**Slow uploads** — 6–12 MB/s is normal through Cloudflare Tunnel. The bottleneck is the tunnel, not the server.

**Disk space** — Check with `df -h ./uploads/` or view in the admin dashboard.

## License

[MIT](LICENSE) — Subterra Technologies
