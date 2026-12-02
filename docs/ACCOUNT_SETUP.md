# Accounts, email verification, and Google sign-in

Asloob stores account records, Argon2id password hashes, sessions, verification/reset token hashes, and usage records in `data/workspace/accounts.sqlite3` by default. Qdrant remains the reference database for document matching. Keep the workspace directory persistent and private; it contains user data and is excluded from Git.

Email/password signup creates an unverified account. The account must verify its email before using document analysis. Reports belong to the signed-in user. A syntactically correct `gmail.com` address does not prove that the mailbox exists or that the person signing up owns it.

## React build and local development

The website is a React application in `frontend/`, compiled by Vite. For local Python startup, install Node.js 24 LTS and run these commands from the project root:

```powershell
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
powershell -ExecutionPolicy Bypass -File scripts/Start-Asloob.ps1 -LocalApi -DevEmail
```

The launcher builds the frontend before starting FastAPI, then the complete website is available at `http://127.0.0.1:8000`. Full Docker startup uses the Dockerfile's Node.js build stage, so it does not require a host Node.js installation. The React application uses the existing database-backed account API; this migration does not change stored accounts, credentials, reports, plan requests, or the reference corpus.

For frontend hot reload, keep the API running and start `npm.cmd --prefix frontend run dev` in another terminal. Open `http://127.0.0.1:5173`; the Vite development server proxies `/api` to FastAPI. Development CSRF checks allow that local origin. Default email links and Google OAuth callbacks still use `ASLOOB_PUBLIC_URL` on port 8000, so keep the compiled build available there. Use the same hostname for both ports. On Linux/macOS, use `npm` in place of `npm.cmd`.

Do not run Vite's development server as the public production website. `docker compose build app` compiles React and packages its output with the Python server. FastAPI serves the production HTML and hashed JavaScript/CSS assets from `frontend/dist`.

## Local email verification with Mailpit

Mailpit captures development messages in a local inbox. It does not deliver them to a real Gmail inbox. Its standard ports are SMTP `1025` and web inbox `8025`. [Mailpit Docker documentation](https://mailpit.axllent.org/docs/install/docker/)

Start the development mail service from the project directory:

```powershell
docker compose --profile mail up -d mailpit
```

For a local Python API, use these settings in your private `.env`:

```dotenv
ASLOOB_ENV=development
ASLOOB_PUBLIC_URL=http://127.0.0.1:8000
SMTP_HOST=127.0.0.1
SMTP_PORT=1025
SMTP_FROM=Asloob <noreply@asloob.local>
SMTP_STARTTLS=false
SMTP_SSL=false
```

When using the launcher, `powershell -ExecutionPolicy Bypass -File scripts/Start-Asloob.ps1 -LocalApi -DevEmail` starts the local API, full Qdrant service, and Mailpit. Omit `-LocalApi` to build and run the API in Docker instead.

For Docker Compose, set `ASLOOB_SMTP_HOST=mailpit` in `.env`. Compose maps this value to the API container's `SMTP_HOST`; local Python reads `SMTP_HOST=127.0.0.1` directly. Both modes use the same `SMTP_PORT`, `SMTP_FROM`, and TLS/authentication variables. Do not enable SMTP authentication for the local Mailpit setup unless you also configure it in Mailpit.

Use the following flow:

1. Open `http://127.0.0.1:8000` and create an account.
2. Open `http://127.0.0.1:8025` to read the verification email.
3. Open its verification link. Return to Asloob and sign in if requested.
4. Upload a document from the verified account.
5. Test **Forgot password** in the same way: open the reset message in Mailpit and choose a new password.

Use the same hostname throughout a session. `localhost` and `127.0.0.1` have different cookie origins. The Mailpit ports should remain bound to `127.0.0.1`; the development inbox contains account-verification and password-reset links.

Verification links open `/#verify-email?token=...` and expire after 24 hours. Reset links open `/#reset-password?token=...` and expire after 30 minutes. The website submits these single-use tokens to `POST /api/auth/verify-email` or `POST /api/auth/reset-password`; requesting a replacement invalidates the previous token of that kind. Resetting a password signs out existing sessions.

## Deliver verification messages to real mailboxes

Configure an SMTP service that you control. Verify the sending address/domain with that provider and set its documented SMTP hostname, port, username, and password in `.env`. For a service using STARTTLS on port 587:

```dotenv
SMTP_HOST=smtp.your-provider.example
SMTP_PORT=587
SMTP_USERNAME=your-smtp-username
SMTP_PASSWORD=your-smtp-password
SMTP_FROM=Asloob <accounts@your-domain.example>
SMTP_STARTTLS=true
SMTP_SSL=false
```

For a provider using implicit TLS on port 465, set `SMTP_SSL=true` and `SMTP_STARTTLS=false`. Use your provider's exact settings; do not turn on both modes. Never commit the populated `.env`, client-secret downloads, or SMTP passwords.

For the Compose application, also set `ASLOOB_SMTP_HOST=smtp.your-provider.example`; this is the hostname Compose forwards into the container. Restart/recreate the API after changing its configuration.

Set `ASLOOB_PUBLIC_URL` to the website's actual public HTTPS origin before sending production messages. Links generated with a loopback address can only be opened on the machine running the application. Configure the provider's SPF/DKIM requirements and test both verification and reset messages after deployment.

If you choose Gmail SMTP, use a supported Google authentication method. Accounts eligible for app passwords require 2-Step Verification; an app password is separate from the normal Google password. Availability depends on the account and its administrator. See [Google's app-password instructions](https://support.google.com/mail/answer/185833?hl=en). A dedicated transactional email service is also compatible with Asloob's SMTP settings.

## Configure Continue with Google

Google sign-in remains unavailable until both `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` are configured. Asloob uses a server-side authorization-code flow; the Google client secret belongs on the server.

1. Create or select a project in the [Google Cloud Console](https://console.cloud.google.com/).
2. Open **Google Auth Platform** and configure **Branding**, including the app name, support email, and production website information.
3. Set **Audience** to suit your users. A public website normally uses **External**; **Internal** is for an eligible Google Workspace organization.
4. In **Data Access**, use the identity scopes `openid`, `email`, and `profile`.
5. In **Clients**, create an OAuth client with application type **Web application**.
6. Add the exact callback URLs below under **Authorized redirect URIs**.
7. Save the client ID and secret in your private server configuration and restart the API.

Google documents the current console setup and branding fields in its [web setup guide](https://developers.google.com/identity/gsi/web/guides/get-google-api-clientid). The callback's scheme, hostname, port, and path must match the registered redirect URI. [Server-side OAuth documentation](https://developers.google.com/identity/protocols/oauth2/web-server)

Local callback for the default public URL:

```text
http://127.0.0.1:8000/api/auth/google/callback
```

If you choose `http://localhost:8000` as your public URL instead, register this separate callback:

```text
http://localhost:8000/api/auth/google/callback
```

Production callback, replacing the example domain with your own:

```text
https://your-domain.example/api/auth/google/callback
```

If you configure authorized JavaScript origins in the console, enter only the matching origin, such as `http://127.0.0.1:8000` or `https://your-domain.example`. An origin does not replace the full redirect URI required by this flow.

Server settings:

```dotenv
ASLOOB_PUBLIC_URL=http://127.0.0.1:8000
GOOGLE_CLIENT_ID=your-web-client-id.apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=your-client-secret
```

For an External app in Testing, review the console's audience and test-user settings. Google's current rules make an exception for identity-only scopes such as `openid`, email, and profile: the usual trusted-test-user requirement and seven-day authorization expiry do not apply to those requests. Organization restrictions can still prevent a particular account from signing in. Follow any branding/domain verification requirements shown before public release. [Google's audience rules](https://support.google.com/cloud/answer/15549945)

### What Google verifies

The backend verifies Google's signed ID token and its issuer, audience, expiry, nonce, and account identity. An email's domain alone is not used as proof. Google is authoritative for Gmail addresses and for verified Google Workspace addresses with a hosted-domain claim. Other email addresses attached to Google accounts need the email-link verification step, because a historical `email_verified` claim does not necessarily establish current mailbox ownership. [Google's backend-verification guidance](https://developers.google.com/identity/sign-in/web/backend-auth)

The website starts Google sign-in at `GET /api/auth/google/start`. After the callback, verified users land on `/#dashboard`. Accounts that still need mailbox verification land on `/#verify-email`, where they can request another email and follow its verification link. A failed Google sign-in returns to `/#login?error=google_signin_failed`.

Set `ASLOOB_GMAIL_ONLY=true` only if you deliberately want to limit registrations to Gmail/Googlemail addresses. Leave it false to support other addresses through email verification. This restriction is separate from proving ownership.

Live Google sign-in must be tested with your configured client and a real Google account. Local email or mocked automated tests do not establish that your Google project has been configured correctly.

## Subscription plans and checkout

The initial catalogue is Free, Pro, and Team. Free accounts receive five document analyses per calendar month; the catalogue lists the planned Pro and Team allowances. Failed analyses release their reserved quota. Usage periods are calculated in UTC.

The displayed paid prices are planned monthly prices. They can be changed through:

```dotenv
ASLOOB_PRO_PRICE_CENTS=1900
ASLOOB_TEAM_PRICE_CENTS=4900
ASLOOB_CURRENCY=USD
```

Payments are not connected in this version. Selecting a paid plan saves a pending plan request in the database; it does not charge the user or activate a paid subscription. A payment provider must be integrated with server-verified payment/subscription events before paid access is granted. Changing a price or submitting a request does not bypass the active account's quota.

Local Python reads these settings directly from `.env`. Docker Compose forwards the pricing, currency, and Gmail-only settings through `app.environment` in `compose.yaml`. Optional variables not listed there, such as `ASLOOB_DEV_MAILBOX_URL` for a custom development inbox link, need an explicit container environment entry. The container's workspace is `/app/data/workspace`, bind-mounted to the host's `data/workspace` directory; a local `ASLOOB_WORKSPACE` override does not change that mount.

## Production deployment

The following path uses one Ubuntu server, Docker Compose for Asloob/Qdrant, and Caddy installed on the host for public HTTPS. These are deployment instructions; no server, domain, or public deployment has been created for you.

Run a single Uvicorn worker and a single API instance against the workspace. Background analysis uses a process-local lock, and startup recovery marks unfinished jobs failed. Multiple API workers/replicas require a shared job queue and coordinated recovery before they can safely share this workspace.

### 1. Get a server and domain

Choose an Ubuntu 24.04 LTS x86_64 VPS or dedicated server with a public IP and persistent SSD storage. Measure the existing Qdrant volume, semantic files, model cache, and workspace before choosing the disk size. Allow additional space for the operating system, container images, swap, backups, and growth. The [README's measured resource requirements](../README.md#docker-compose) describe the current full-corpus setup, including its RAM/swap limits and startup time. Size the host for the Python model and full Qdrant collection together; a static-site plan or a small frontend-only instance cannot run this backend.

Register a domain with a registrar, or use a subdomain of a domain you already own. For example, point the DNS **A** record for `asloob.example.com` to the server's public IPv4 address. Add an **AAAA** record only if the server also has working public IPv6. Replace this example hostname in every command/configuration below with your actual hostname. Allow inbound TCP ports **80** and **443** in the provider's firewall and the host firewall; retain SSH access for administration. DNS must resolve to this server before Caddy can provision its public certificate. [Caddy's HTTPS prerequisites and DNS instructions](https://caddyserver.com/docs/quick-starts/https)

### 2. Install Docker and copy the application source

Connect to the Ubuntu server over SSH. Follow the **Install using the apt repository** section in [Docker's official Ubuntu installation guide](https://docs.docker.com/engine/install/ubuntu/), including the `docker-compose-plugin` package. Verify the installation with `sudo docker --version` and `sudo docker compose version`. Use `sudo` for the Docker commands below unless you have already configured Docker access for your deployment user.

From the directory where you want to keep the application:

```sh
git clone https://github.com/Mahid-Imran/asloob-ai.git
cd asloob-ai
cp .env.example .env
chmod 600 .env
```

Use the branch/revision containing the account website. The copy command above is for a fresh checkout; preserve an existing private `.env` when updating. Install `git` and `openssl` through Ubuntu's package manager if they are not already available.

### 3. Configure production identity and email

Generate the server secret on the server:

```sh
openssl rand -hex 32
```

Paste the generated value into `ASLOOB_AUTH_SECRET` in the private `.env`; do not paste it into chat or commit it. Keep the value stable across restarts. Edit `.env` with your actual domain, SMTP sender, and Google web-client credentials:

```dotenv
ASLOOB_ENV=production
ASLOOB_PUBLIC_URL=https://asloob.example.com
ASLOOB_AUTH_SECRET=replace-with-generated-value
ASLOOB_QDRANT_URL=http://qdrant:6333
ASLOOB_COLLECTION=asloob_exact_full

SMTP_HOST=smtp.your-provider.example
ASLOOB_SMTP_HOST=smtp.your-provider.example
SMTP_PORT=587
SMTP_USERNAME=your-smtp-username
SMTP_PASSWORD=your-smtp-password
SMTP_FROM=Asloob <accounts@your-domain.example>
SMTP_STARTTLS=true
SMTP_SSL=false

GOOGLE_CLIENT_ID=your-web-client-id.apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=your-client-secret
```

`ASLOOB_SMTP_HOST` supplies the Compose container's SMTP host; `SMTP_HOST` keeps the same sender configured for local Python tools. Replace both with the provider's real hostname. For implicit TLS on port 465, use the alternative settings described above. Production SMTP requires TLS. Verify the sender/domain with the provider before testing real messages.

Register `https://asloob.example.com/api/auth/google/callback` as an authorized redirect URI in the Google OAuth web client, following the Google setup section above. Keep the Google variables commented out until you have real credentials; Google sign-in remains unavailable in the meantime. The API rejects production startup without an HTTPS public URL and a secret of at least 32 characters.

### 4. Restore the full reference assets before starting the API

A Git clone contains application source, not the full reference database. On this new host, restore a consistent backup of the existing full Qdrant database into the external Docker volume named **`asloob_qdrant_storage`**, using the matching storage format/version. Keep Qdrant stopped during a filesystem-volume restore, and never attach the same live volume to two Qdrant processes. Creating an empty volume with that name does not restore the corpus. See the [README's full-database and rebuild guidance](../README.md#reference-coverage) if no matching backup is available; rebuilding is a separate long-running data operation.

Before the API starts, also restore:

- `data/semantic/semantic_sample_100k.jsonl` and its matching `semantic_vectors_100k.npy`; keep the metadata/vector pair together. The source includes `semantic_threshold.json`.
- The multilingual E5 model cache. You can restore it into the Compose model-cache volume, or set `ASLOOB_MODEL_CACHE` to an absolute Linux directory containing the restored Hugging Face cache. If you do not restore a cache, download it in the next step before starting the API.
- The complete `data/workspace` directory if migrating existing users/reports. For a new website, use a writable persistent workspace directory. Back up its SQLite databases consistently together; keep it private and outside Git.

Keep the full Qdrant volume, model cache, and workspace on persistent storage. A replacement sample collection or an empty external volume will not provide the required 45-million-plus exact reference corpus.

### 5. Start Qdrant, build the API, and prepare its model

After the restored volume and semantic files are in place:

```sh
sudo docker compose up -d qdrant
sudo docker compose logs --tail 100 qdrant
sudo docker compose build app
```

Allow the full collection to finish loading; the [README](../README.md#docker-compose) records a cold start taking several minutes. Building the application image compiles the React frontend in its Node.js stage and copies the resulting `frontend/dist` into the Python image. It does not import or replace reference data. No host-side npm build is needed for this Docker deployment.

If you have not restored a usable model cache, download the model into the mounted cache with:

```sh
sudo docker compose run --rm --no-deps app python scripts/cache_model.py
```

Then start the API:

```sh
sudo docker compose up -d app
sudo docker compose ps
curl --fail -H 'Host: asloob.example.com' http://127.0.0.1:8000/api/live
```

The explicit `Host` header is needed for this loopback check because production accepts the configured public hostname. Do not enable the `mail` profile on this production server; use the live SMTP service. Keep the API port `8000` and Qdrant port `6333` bound to `127.0.0.1` as provided in `compose.yaml`. If Mailpit is ever used for a separate development session, keep its ports `1025`/`8025` on loopback too.

### 6. Put Caddy in front of the API

Install the official Ubuntu package using [Caddy's installation instructions](https://caddyserver.com/docs/install#debian-ubuntu-raspbian). Use the host system service, so Caddy can reach the API's loopback binding. Add this site block to `/etc/caddy/Caddyfile`, replacing the example hostname:

```caddyfile
asloob.example.com {
    reverse_proxy 127.0.0.1:8000
}
```

Validate and reload the service:

```sh
sudo caddy validate --config /etc/caddy/Caddyfile
sudo systemctl reload caddy
```

Caddy obtains and renews the site's HTTPS certificate when its public DNS and ports are reachable. The public hostname in this block must match `ASLOOB_PUBLIC_URL` and the Google callback hostname. See [Caddy's HTTPS quick start](https://caddyserver.com/docs/quick-starts/https) and [system-service instructions](https://caddyserver.com/docs/running#using-the-service).

Keep HTTP access logging disabled for this site; the example deliberately has no `log` directive. Google callbacks include authorization codes in their query strings. Preserve Uvicorn's `--no-access-log` setting in the application launch command, and ensure any additional proxy/CDN logging omits query strings, cookies, and authentication headers. If adding request logs later, configure redaction before enabling them. [Caddy's access-log configuration](https://caddyserver.com/docs/caddyfile/directives/log)

### 7. Verify the public website and backups

```sh
curl --fail https://asloob.example.com/api/live
curl --fail https://asloob.example.com/api/health
```

The liveness response confirms the API is running. Inspect the health JSON separately: it should report the full `asloob_exact_full` collection with the live 45-million-plus record count, available semantic files, and a cached model. An accessible home page alone does not prove analysis is ready.

Open `https://asloob.example.com` in a browser. Register a test account, receive the message in its real inbox, verify it, log in, and upload a text-based Urdu PDF. Test password reset, logout, Google sign-in with the configured client, and report isolation with a second account. A paid-plan request must remain pending without a charge or change to the active allowance.

Back up the full Qdrant volume, the workspace databases, private server configuration, and reference/model assets using a consistent backup procedure. Confirm the application recovers after a planned restart and keep the same production secret. These instructions do not establish a public deployment or verify live Google login, SMTP delivery, or payments until you complete those checks on your own server.
