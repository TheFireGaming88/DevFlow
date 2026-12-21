# Mobile companion: threat model (M9, draft)

Status: design only. Nothing in this document is implemented unless the
"Today" column says so. It is the first step of roadmap item M9 and has to be
agreed before any code lets a phone reach DevFlow (spec 4.4, MOB-001..008).

## What the companion must do

From the spec: submit prompts and follow-ups (MOB-001, MOB-005), see task
status in near real time (MOB-002), get notified on finish, failure, pause and
approval requests (MOB-003), approve or deny with the action, target and
consequences shown (MOB-004), see whether the host is reachable (MOB-006), all
behind device pairing, strong authentication, encrypted transport, revocable
sessions and least privilege (MOB-007). Execution stays on the user's
computer; the phone never runs Claude Code, Maya or Roblox Studio. Phone
prompts follow the same approval and safety policy as desktop prompts.

## Assets

| Asset | Why it matters |
|---|---|
| Project work trees | a submitted task runs Claude Code with write tools in them |
| Pending approvals | approving one lets the runtime do a sensitive action (spec 9.1 categories) |
| The user's Claude plan usage | every task spends it |
| Conversations, task summaries, attachments, research bundles | private project content |
| Secret references in config and the values they resolve to | never leave the host today |
| Device credentials (future) | whoever holds one acts as the user |

## Actors

1. The user on a paired phone (trusted, but the phone can be lost).
2. Someone holding a lost or stolen phone that is still paired.
3. Someone on the same Wi-Fi or local network as the host.
4. Anyone on the internet, if a port were ever exposed.
5. A malicious web page open in the phone's or host's browser (CSRF, DNS
   rebinding).
6. The operator of any relay or push service in the path.
7. Content produced during a task (model output, fetched pages, repository
   files) that tries to steer the user, for example through the text of an
   approval request.

## Entry points

The local FastAPI app is the only one today: REST under `/api`, the event
streams (`/api/stream`, `/api/notices/stream`), attachment upload, and
the static UI. A companion adds a pairing endpoint and whatever transport
carries phone traffic to the host.

## Threats and required controls

| # | Threat | Control | Today |
|---|---|---|---|
| T1 | The API is reachable without authentication from another machine | `devflow serve` refuses non-loopback addresses; remote access only through a transport that authenticates before traffic reaches DevFlow, and DevFlow authenticates the device as well (two layers) | loopback only, enforced in `cli/commands/serve.py` |
| T2 | A web page drives the local API (CSRF) or rebinds a DNS name to it | Host allow-list; state-changing requests need the `X-DevFlow-Client` header, which needs a CORS preflight the server never approves | done (`web/app.py` `_Guard`) |
| T3 | Pairing is hijacked or guessed | One-time pairing code shown only on the host (CLI or loopback UI), single use, expires in minutes, attempts rate-limited and locked after a few failures; the phone receives a long random device credential in exchange | not started |
| T4 | A stolen credential is replayed | The host stores only a hash of each device credential; credentials travel only over encrypted transport, never in URLs or logs; idle expiry; per-device revocation from the host; the redaction filter covers them | not started (redaction exists for registered secrets) |
| T5 | The event stream needs a credential but browser `EventSource` cannot send custom headers | Use an `HttpOnly`, `Secure`, `SameSite=Strict` cookie for the stream plus the client header on mutating requests, or read the stream with `fetch`; never put the credential in the query string | not started |
| T6 | A paired phone does more than it needs | Scopes per device: `read` (status, notices, summaries), `submit` (messages, queue), `approve` (decide approvals); each request checked against them; settings, MCP registration, capability approval and retention stay host-only | not started |
| T7 | A phone approval is broader than what the user saw | The phone shows the approval's stored fields (category, target, consequences) apart from any model-written description; deciding names the approval id, works once (a decided approval answers with a conflict), and records `channel` and `decided_by` | single-use decisions and the `channel`/`decided_by` fields exist; no phone channel yet |
| T8 | Task content steers the user through notification or approval text | Notifications carry a category and an id, not task text; the phone fetches details over the authenticated channel and renders them as text, never as markup it executes (the web UI already builds chat Markdown from DOM nodes, never parsing HTML) | notices exist on the host; no phone delivery |
| T9 | A relay or push provider reads task content | Push payloads hold no prompt, output or file names; if a relay is used, it forwards encrypted traffic it cannot read, or it is not used | not decided |
| T10 | A phone prompt bypasses desktop policy | Phone requests enter the same `ChatService` and `TaskService` paths as desktop ones, so routing, approvals, budgets and file scope apply unchanged; no phone-only flags | holds by construction for any client of the API |
| T11 | The host is asleep or offline and a request is silently lost or silently queued | The phone reports "host unreachable, not started"; queuing while offline needs somewhere to hold the request, which means a relay that stores prompts (T9); until that is decided, nothing is queued off-host | not started |
| T12 | Flooding the host from a paired device | Per-device request limits; the existing attachment size and count limits and `max_parallel` slots apply | attachment limits and slots exist |

## Open decisions

1. Transport: a private network or tunnel the user already runs between phone
   and host, versus a DevFlow relay. A user-run tunnel keeps content off third
   parties and needs no service from DevFlow; a relay could queue requests
   while the host is offline (T11) but holds or forwards private content (T9).
   Current preference: user-run tunnel first, relay only with end-to-end
   encryption.
2. TLS on the host side: who issues the certificate the phone trusts when the
   tunnel does not provide one.
3. Push (MOB-008): which platform provider, and whether a PWA's web push is
   enough before a native wrapper.
4. Whether some approval categories stay host-only regardless of scope (for
   example deleting files or anything touching secrets).

## Acceptance tests before any non-loopback bind is allowed

- An unpaired request to every `/api` route is refused.
- A pairing code works once, expires, and locks after repeated wrong tries.
- A revoked device is refused on its next request and its open stream closes.
- A `read` device cannot submit, a `submit` device cannot decide approvals.
- A credential never appears in the database in clear, in logs, or in URLs.
- A phone-submitted task produces the same approvals and checks as the same
  prompt from the desktop.
- A notification payload contains no task text.
