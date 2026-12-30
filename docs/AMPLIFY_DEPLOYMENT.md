# AWS Amplify deployment handoff

The latest complete source is on `feat/document-passage-workflow` in
`Mahid-Imran/asloob-ai`. The local-model replacement is reviewed separately on
`feat/local-urdu-paraphrasing`. These are stacked feature branches; publishing
them does not merge the open pull requests or change protected `main`.

## Account setup

Use your own GitHub identity to complete Amplify sign-up and choose its free
Basic plan. Accept provider terms yourself. No account or AWS resources have
been created by this configuration file. Do not put AWS access keys, passwords,
model access tokens or the project `.env` in GitHub or browser build variables.

The [Amplify console](https://us-east-2.console.aws.amazon.com/amplifygen3/home)
and the official [creation guide](https://docs.aws.amazon.com/amplify/latest/userguide/deploy-your-app-app.html)
describe account and Git setup. Grant access to this repository rather than
unrelated repositories. Review the exact requested permissions before approval.

## Frontend build settings

Select GitHub as the source, `Mahid-Imran/asloob-ai` as the repository and
`feat/document-passage-workflow` as the branch. Use `frontend` as the root:

| Setting | Value |
| --- | --- |
| App name | `asloob-ai` |
| Install | `npm ci` |
| Build | `npm run build` |
| Output | `dist` |

`frontend/amplify.jsonc` records these settings using the current Amplify
[configuration format](https://docs.aws.amazon.com/amplify/latest/userguide/yml-specification-syntax.html).
It deliberately does not create an Amplify managed backend or replace existing
account data. The frontend uses hash routes, so its current routes do not need
a catch-all rule that accidentally serves HTML for API or asset requests.

Use the Basic plan and the supplied Amplify domain for an initial frontend
preview. Check [pricing and limits](https://docs.aws.amazon.com/amplify/latest/userguide/pricing.html)
in the actual account before deployment. Other AWS services and custom-domain
services can be billed separately. Do not provision a paid compute host as
part of a supposedly free frontend deployment.

## Required before the full website can work publicly

See [the PC backend connection guide](PC_BACKEND.md) for the implemented
same-origin proxy, temporary authenticated tunnel, revised `.amplify` build
output and private runtime-variable setup. The original static `dist` settings
above apply only to the frontend-only deployment.

Static frontend hosting alone does not run this project's Python API, Qdrant,
local Qwen3 process, private SQLite workspace or SMTP service. Current browser
requests use same-origin `/api/...` paths with same-origin session credentials.
They cannot reach the developer's localhost from a public Amplify URL.

Before calling a deployment a complete working website:

1. Establish a persistent HTTPS application API endpoint, on an appropriate
   server or an explicitly approved demo connection to the development PC.
2. Choose and implement the public routing/authentication topology. Preserve
   secure cookies, CSRF checks, exact trusted origins and ownership. An unrelated
   cross-site API can require third-party cookies that browsers block; adding
   an API URL alone is not sufficient. Current Amplify Gen 3 `routes` do not
   implement an external reverse proxy.
3. Configure `ASLOOB_PUBLIC_URL`, production HTTPS settings, Google OAuth
   redirects and real email delivery. Local Mailpit is a development inbox.
4. Keep Qdrant and the local inference service private. Do not expose ports
   6333 or 8081 directly as a public application API.
5. Verify sign-up, email verification, login/logout, CSRF rejection, user/report
   isolation, full corpus availability, document analysis and checked DOCX export
   through the actual public HTTPS address.

The corpus and model remain external deployment assets, restored separately
from the source repository. A developer-PC backend also requires the PC,
Docker, API and writing model to stay running. It is not an always-online
cloud deployment and its compute/hosting costs are not covered by Amplify's
frontend plan.
