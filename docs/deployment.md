# Restricted VPS test deployment

Use the hardened revision for a restricted test at `crm.texol.work` with synthetic data.
The public production review still has open findings.

## Host and access

- Start from a trusted Ubuntu 26.04 LTS image.
  Generate new SSH host keys, use key-only SSH with a non-root account, and restrict SSH at the provider firewall.
  Rotate credentials the previous compromised host could access.
- Restrict the site and its API to a VPN or tester IP allowlist at nginx.
  Allow Certbot’s ACME HTTP challenge through separately.
- Use nginx, Certbot, PostgreSQL and a systemd-managed Gunicorn service.
  Bind Django to a Unix socket or to loopback and keep PostgreSQL private.
  Leave FastAPI out of the deployment.

## Build and first startup

1. On a trusted builder with Node 24 LTS, run `npm ci` and `npm run build` in `frontend/`.
   Production uses the current HTTPS origin for its API by default.
   For a separate frontend origin, set `VITE_API_URL` at build time and explicitly allow the frontend origin in Django.
   Publish only `frontend/dist/`.
2. In a Python 3.14 virtual environment, install `backend/requirements.txt` and record the resolved versions for the release.
   Create a fresh PostgreSQL database and an application-specific database role.
   Inject settings using a root-controlled environment file outside the checkout.
   Set `SECRET_KEY` to a fresh cryptographic random value, `DEBUG` off, `ALLOWED_HOSTS` to the CRM host, and `DATABASE_URL` or the equivalent `DB_*` settings.
   Enable `TRUST_HTTPS_PROXY` only when the upstream is private and nginx overwrites the forwarded scheme.
3. In `backend/`, run `python manage.py check --deploy`, `python manage.py migrate --plan`, `python manage.py migrate --noinput` and `python manage.py collectstatic --noinput`.
   Use `python manage.py createsuperuser` once and create individual tester accounts with unique credentials.
   The pipeline stages are created by migration.
   Demo seed data, account passwords and destructive maintenance commands are for disposable development environments.
4. Start Gunicorn as a dedicated unprivileged account with one worker and two threads.
   Use systemd restart-on-failure, a graceful timeout, a restrictive umask, and a writable private media directory only if audio is enabled.
   This example runs from `backend/`.

   ```sh
   gunicorn config.wsgi:application --bind 127.0.0.1:8000 --workers 1 --worker-class gthread --threads 2 --timeout 45 --graceful-timeout 30
   ```

5. Confirm the site over HTTPS and test login, lead ownership from two executive accounts, manager-only conversion, and password recovery if mail is configured.
   Check peak memory, verify restart behavior, and take a test backup before admitting testers.

## Reverse proxy and files

Serve the SPA with a fallback to `index.html` and Django’s collected assets at `/static/`.
Set a small body limit and enable an explicit size allowance for approved upload routes.
Both `/api/` and `/admin/` need the same trusted scheme and host configuration.
Chat uses HTTP polling.

Place these HTTPS locations inside the restricted vhost.
Configure edge rate limiting zones in the `http` block:
```nginx
limit_req_zone $binary_remote_addr zone=api_general:10m rate=30r/s;
limit_req_zone $binary_remote_addr zone=auth_limit:10m rate=10r/m;
limit_req_zone $binary_remote_addr zone=public_intake_limit:10m rate=5r/m;
```

```nginx
root /srv/texol-crm/current/frontend/dist;
client_max_body_size 2m;
add_header X-Content-Type-Options nosniff always;
add_header Content-Security-Policy "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; img-src 'self' data: blob:; media-src 'self' blob:; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'" always;

location / {
    try_files $uri $uri/ /index.html;
}

location /api/auth/login/ {
    limit_req zone=auth_limit burst=5 nodelay;
    proxy_pass http://127.0.0.1:8000;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $remote_addr;
    proxy_set_header X-Forwarded-Proto $scheme;
}

location /api/auth/forgot-password/ {
    limit_req zone=auth_limit burst=3 nodelay;
    proxy_pass http://127.0.0.1:8000;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $remote_addr;
    proxy_set_header X-Forwarded-Proto $scheme;
}

location /api/public/ {
    limit_req zone=public_intake_limit burst=2 nodelay;
    proxy_pass http://127.0.0.1:8000;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $remote_addr;
    proxy_set_header X-Forwarded-Proto $scheme;
}

location ~ ^/(api|admin)/ {
    limit_req zone=api_general burst=50 nodelay;
    proxy_pass http://127.0.0.1:8000;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $remote_addr;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_connect_timeout 5s;
    proxy_read_timeout 30s;
}

location /static/ {
    alias /srv/texol-crm/current/backend/staticfiles/;
}

location /media/ {
    return 404;
}
```

Keep `MEDIA_ROOT` outside the nginx document root and backed up with the database if it contains recordings.
The call audio endpoint checks the same lead permissions as the call and returns a private attachment.
Block direct access to `/media/` and the repo directory.
For enabled CSV or audio uploads, allow about 11 MiB on the applicable location to accommodate the 10 MiB file cap and multipart overhead.
Use the proxy headers above for those locations too.

## Optional capabilities and operations

- Leave `ENABLE_AI`, `ENABLE_CALL_AUDIO`, `ENABLE_TELEGRAM` and `ENABLE_PUBLIC_LEAD_INTAKE` off for the initial test.
  Turn them on individually after testing provider behavior, capacity and access policy.
  Public lead intake returns a generic acknowledgement and stores repeat submissions in Django admin under Website inquiries.
- Configure a verified Resend sender or an explicit SMTP backend if testers need password recovery.
  Without a configured backend, a production instance accepts recovery requests without sending mail.
- Telegram requires a bot token and an independent webhook secret when enabled.
  Use a fresh test bot and restrict the testing window.
  Do not register a webhook on an IP-allowlisted site unless the webhook path is deliberately reachable.
- On a 1 GB host, build off-host, use a small PostgreSQL memory and connection budget, and provision 1-2 GiB of swap for short peaks.
  Keep audio off until concurrent workload testing shows sufficient memory headroom.
  Monitor disk use and keep encrypted database and media backups off-host.
- Schedule `flushexpiredtokens` and `clearsessions` in a systemd timer.
  Verify restore from a backup before using the test instance for anything you need to retain.
