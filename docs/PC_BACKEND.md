# PC backend for the Amplify website

This is a temporary demonstration topology. The React site is hosted by
Amplify. A small Node server handles same-origin `/api/` requests and forwards
them through an HTTPS Cloudflare Quick Tunnel to the existing PC backend.
Qdrant, the local Qwen3 model and the private workspace stay on the PC.

There are no router port-forwarding changes. The Python API binds only to
127.0.0.1 and, in public mode, requires a generated relay token before its usual
account/session/CSRF checks. The tunnel cannot access model/database ports,
static files, `/docs` or private workspace files. The proxy does not cache API
responses or follow redirects with the relay credential. Browser cookies stay
under the Amplify hostname; no third-party session-cookie exception is needed.

Cloudflare terminates HTTPS for the tunnel, so API traffic, uploaded documents
and the relay header pass through that provider. Review/approve this transport
before configuring the secret in Amplify. The relay token is not a user password
and does not replace user login. It belongs only in the PC key file and Amplify's
server runtime settings—not in a `VITE_` variable, source control, chat or a URL.

## Prepare and start

From `D:\Asloob`, with the existing Python environment and model assets:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/Setup-PCTunnel.ps1
powershell -ExecutionPolicy Bypass -File scripts/Start-PCDemo.ps1
```

Docker Desktop must be running. The launcher reuses the established Qdrant
volume, starts the local writing model and starts one protected API worker.
An existing different API on port 8000 must finish its work and be stopped
first. Never start a second Qdrant owner or a second API worker against the
same live workspace. The full database can take many minutes to recover after
Docker/PC startup.

The official cloudflared Windows binary is pinned to 2026.12.2, 56,006,800 bytes,
SHA-256 `6957105acaf646bd45a85f651057bde93738a7124dc41d6324f8abfe530a7264`.
Setup verifies the hash before activation. Runtime/key/log files live in the
ignored `.runtime/` folder. Public authenticated verification is opt-in with
`-VerifyPublic`; it sends the generated token to Cloudflare over HTTPS.

The temporary address stops working if the tunnel process exits and changes
after a new tunnel is created. Keep the PC, Docker, API, model and tunnel
running. This is not a guaranteed-uptime production deployment. For stable
hostnames use an appropriate permanent tunnel/server deployment later.

## Amplify settings

Build from `frontend` using:

- Install: `npm ci`
- Build: `npm run build:amplify`
- Output: `.amplify`

The pinned official `@aws-amplifygen3/adapter-nodejs` packages the React `dist`
folder as static assets and the small `/api/` proxy as Node.js 24 compute.
`frontend/amplify.jsonc` records these build settings. Do not add Amplify's
managed database/auth backend for this connection.

After approving the provider connection, open the local file
`.runtime/amplify-pc.env` yourself and copy its two settings into the Amplify
production environment:

| Name | Value |
| --- | --- |
| `ASLOOB_BACKEND_URL` | The generated `https://….trycloudflare.com` origin |
| `ASLOOB_RELAY_TOKEN` | The private generated token; mark it secret if offered |

Do not send this file to chat. Redeploy after changing runtime variables. Update
the backend URL after a tunnel restart. Never copy the project's complete `.env`
into Amplify; SMTP, Google OAuth and local model credentials remain on the PC.

Amplify limits a hosting-compute request to 6 MB. This demo advertises and enforces
a 4 MB PDF limit, leaving room for multipart/platform overhead. Local-only mode
retains 25 MB. The proxy uses a 45-second timeout; analysis and writing run as
PC background jobs and the website polls their status. Basic-plan compute and
delivery allowances still apply; no paid AWS resource is provisioned by these
scripts. Quick Tunnel service has no uptime guarantee.

## Email verification with Gmail SMTP

Existing verified accounts can sign in while SMTP is unset. In public mode,
the local Mailpit inbox is not advertised as live delivery and new sign-up is
declined until a real SMTP host is configured.

1. Sign in to the Google account that will send ASLOOB messages. Enable
   2-Step Verification in its security settings yourself.
2. Open [Google App Passwords](https://myaccount.google.com/apppasswords) and
   create one for ASLOOB SMTP. Some managed or Advanced Protection accounts do
   not offer this option. See [Google's requirements](https://support.google.com/accounts/answer/185833).
3. Put these values in the ignored local `.env` file. Replace the examples
   privately; do not use your normal Google password:

```dotenv
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USERNAME=your-address@gmail.com
SMTP_PASSWORD=your-private-app-password
SMTP_FROM=Asloob <your-address@gmail.com>
SMTP_STARTTLS=true
SMTP_SSL=false
```

4. After active jobs finish, restart the protected API so it reloads `.env`.
   The public launcher sets the verification-link base to the Amplify HTTPS
   address. Register through the website and open the verification email;
   check Spam if needed. Gmail sending limits/deliverability still apply.

SMTP sending and **Continue with Google** are separate integrations. If Google
sign-in is configured, its OAuth web client must also permit the redirect
`https://asloob-ai.amplify.app/api/auth/google/callback`. No public sign-in or
email-delivery success is claimed until tested with the actual configuration.

## Return to local-only use

Stop the cloudflared process associated with this project to close the public
tunnel. Let jobs finish, stop the protected API, then use the normal local
launcher. Public-mode environment changes are confined to the API process;
the launcher does not rewrite the local `.env` public URL or expose Qdrant.
