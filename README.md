# Domain Analyzer

A small Flask web app that inspects a domain name and reports a quick set of
health signals — DNS records, HTTP/HTTPS reachability, redirect behavior, and
TLS certificate details — all from a single form on a single page.

---

## Stack

- **Python 3.14** — managed by [uv](https://docs.astral.sh/uv/)
- **Flask 3** — minimal web framework
- **Jinja2** — server-side templating
- **dnspython** — DNS lookups
- **gunicorn** — production WSGI server (in the container)
- **cloudflared** — Cloudflare Tunnel (in the container)

## Project structure

```
DomainAnalyzer/
├── pyproject.toml             # uv project + dependencies
├── src/
│   └── domain_analyzer/
│       ├── __init__.py        # Flask app factory + analysis logic
│       └── templates/
│           ├── base.html      # Layout
│           └── index.html     # Form + results
├── Containerfile              # Builds the production image
├── entrypoint.sh              # Starts gunicorn + cloudflared
├── manage.sh                  # Lifecycle helper script
└── .env.example               # Template for CLOUDFLARED_TOKEN
```

## Getting started

```bash
# Install dependencies into a local .venv
uv sync

# Run the dev server
uv run domain-analyzer
```

Then open <http://127.0.0.1:5000>, type a domain (e.g. `example.com`), and
submit.

---

## Deployment (Podman + Cloudflare Tunnel)

The app is designed to run on a Fedora server inside a single **Podman**
container that also runs **cloudflared**, exposing the site over a
[Cloudflare Tunnel](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/) — no open inbound ports required.

### Files

| File             | Purpose                                                        |
| ---------------- | -------------------------------------------------------------- |
| `Containerfile`  | Builds a Python 3.14 image with gunicorn + cloudflared         |
| `entrypoint.sh`  | Starts gunicorn and cloudflared together, with graceful shutdown |
| `manage.sh`      | Lifecycle helper: build / start / stop / restart / logs / cleanup |
| `.env.example`   | Template for the required `CLOUDFLARED_TOKEN`                  |

### One-time setup on the Fedora server

1. Install Podman: `sudo dnf install -y podman`
2. Create a Cloudflare Tunnel in **Cloudflare Zero Trust → Networks → Tunnels**,
   point its public hostname at `http://localhost:8000` (the cloudflared client
   runs *inside* the container alongside the Flask app, so this resolves to the
   in-container gunicorn). Copy the connector token.
3. Copy the project to the server (e.g. `git clone …`), then:
   ```bash
   cp .env.example .env
   # edit .env and set CLOUDFLARED_TOKEN=<your token>
   ```

### Lifecycle commands

```bash
./manage.sh build      # build the image
./manage.sh start      # build (if needed) + run detached (one-off)
./manage.sh logs       # follow logs from the container
./manage.sh status     # show container status
./manage.sh stop       # stop and remove the container
./manage.sh restart    # stop + start
./manage.sh install    # install as a systemd service — auto-start on boot (recommended)
./manage.sh uninstall  # remove the systemd service
./manage.sh cleanup    # remove container, image, and dangling layers
```

### Running it permanently (auto-start on boot)

For production use, install the container as a **rootless systemd service** via
[Podman Quadlet](https://docs.podman.io/en/latest/markdown/podman-systemd.unit.5.html) —
the modern Fedora-recommended way:

```bash
./manage.sh install
```

This will:

1. Build the image if it doesn't exist.
2. Write a Quadlet unit to `~/.config/containers/systemd/domain-analyzer.container`.
3. Enable **lingering** (`loginctl enable-linger $USER`) so the service runs
   even when you're logged out.
4. Reload user systemd and start `domain-analyzer.service`.

Once installed, the container will:

- **Start automatically on boot.**
- **Restart on crash** (`Restart=always`, 5-second backoff).
- **Survive logout** thanks to user-linger.

Manage it with the standard systemd tools:

```bash
systemctl --user status  domain-analyzer.service
systemctl --user restart domain-analyzer.service
journalctl --user -u     domain-analyzer.service -f
```

To remove the service: `./manage.sh uninstall`.

### How the container works

- **gunicorn** serves the Flask app on `0.0.0.0:8000` *inside the container only*
  with 2 workers (override via `GUNICORN_WORKERS`). The app is loaded via the
  package's app factory: `domain_analyzer:create_app()`.
- **cloudflared** runs alongside it inside the same container, connecting
  outbound to Cloudflare with the supplied token. It reaches gunicorn over the
  container's loopback — **no host port is published**, so nothing is exposed
  on the server's network.
- `entrypoint.sh` traps `SIGTERM`/`SIGINT` so `podman stop` cleanly terminates
  both processes.
- `tini` is used as PID 1 to reap zombie processes from the two background
  workers.
- The container runs as a non-root user (`appuser`, uid 1001).

---

## License

Personal project — all content © Panayiotis Papallis.
