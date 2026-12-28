# The phone protocol (version 1)

How the DevFlow Android app and DevFlow on the PC talk. The PC side is
`src/devflow/mobile/`, the phone side is `android/`. Both follow this page; change
the page first.

## Shape

The PC and the phone never connect to each other. Both keep an outgoing HTTPS
connection to a relay that speaks the [ntfy](https://docs.ntfy.sh) publish and
subscribe API (default `https://ntfy.sh`, which permits use in apps; a self-hosted
server works too). No port is opened on the PC and no account is needed. The relay
carries encrypted envelopes only: it sees random topic names, sizes, times and IP
addresses, never content.

ntfy.sh refuses publishing from web pages of other sites, so the phone side is a
native app, not a web app.

## Keys

`HKDF(ikm, info, n)` is HKDF-SHA256 with salt `devflow-mobile-v1` (UTF-8), `info` as
UTF-8, output `n` bytes. `hex` is lower case. `b64` is base64url without padding.

Pairing code: 20 characters of `0123456789ABCDEFGHJKMNPQRSTVWXYZ` (100 random bits),
shown on the PC only, as a QR code and as text in groups of four. Before use, upper-case
it and drop spaces and dashes. The QR text is:

    devflow://pair?v=1&c=<code>&r=<percent-encoded relay URL>

| From | Name | Value |
|---|---|---|
| the code (its 20 ASCII characters) | pairing topic | `dfp` + hex(HKDF(code, "pair-topic", 16)) |
| | pairing key | HKDF(code, "pair-key", 32) |
| the device key (32 random bytes made by the phone) | up topic (phone to PC) | `dfu` + hex(HKDF(key, "topic-up", 16)) |
| | down topic (PC to phone) | `dfd` + hex(HKDF(key, "topic-down", 16)) |
| | up key | HKDF(key, "key-up", 32) |
| | down key | HKDF(key, "key-down", 32) |

## Envelope

    "1." + b64(nonce || AES-256-GCM(key, nonce, plaintext, aad))

`nonce` is 12 random bytes, `aad` is the UTF-8 text `devflow1|` + topic, the 16 byte tag
follows the ciphertext. `plaintext` is zlib (RFC 1950) of the UTF-8 JSON message. A
receiver refuses more than 4 MB of decompressed JSON.

Every message is a JSON object with:

| Field | Meaning |
|---|---|
| `id` | 16 random hex characters |
| `n` | counter, strictly increasing per topic: `max(last + 1, unix time in ms)`; the receiver stores the highest `n` it accepted and ignores anything not above it (no replays) |
| `t` | unix time in ms when it was made |
| `type` | what it is, below |

The PC ignores phone messages older than 10 minutes (a `send`: 2 minutes) or more than 10 minutes in the
future and answers them with `code: "expired"`. Anything that does not decrypt is dropped
without an answer.

## On the relay

- Publish: `POST {relay}/{topic}`, body = the envelope, header `Firebase: no`. No title, no
  tags. An envelope over 4,096 bytes becomes an attachment on the server by itself.
- Subscribe: `GET {relay}/{topic},{topic}/json?since=<last message id, or a duration>`;
  one JSON object per line; only `event: "message"` counts. `keepalive` comes about every
  45 seconds: a connection silent for 100 seconds is dead, so reconnect (1, 2, 5, 15, 30,
  then 60 seconds; at once when the network comes back).
- When a message has `attachment.url`, the envelope is the body of that URL. Fetch it only
  if its scheme and host are the relay's, and at most 3 MB.
- ntfy.sh allows 250 messages a day per IP address, 60 at once, then one per 5 seconds, and
  attachments up to 2 MB. HTTP 429 means the limit was reached: say so, do not retry fast.

## Pairing

1. The PC makes a code, subscribes to the pairing topic, shows the code for 5 minutes.
2. The phone makes the device key, subscribes to its down topic, then publishes to the
   pairing topic, under the pairing key:
   `{"type": "pair", "device_key": b64, "name": "Galaxy S24 Ultra", "model": "SM-S928B"}`.
3. The PC stores the device, forgets the code, and publishes under the down key:
   `{"type": "paired", "device_id": "...", "host": "PC name", "permissions": {"submit": true, "approve": true}}`.
4. A code works once. After 5 minutes, a new code, or 5 envelopes that do not decrypt, it is dead.

The PC lists its devices, can switch `submit` and `approve` off for each, and can remove a
device: it publishes `{"type": "revoked"}` and deletes the key. The phone then forgets its
key and shows the pairing page.

## Phone to PC

Each gets exactly one answer:
`{"type": "reply", "re": <id>, "ok": true, "data": {...}}` or
`{"type": "reply", "re": <id>, "ok": false, "code": "...", "error": "text to show"}`.
Codes: `expired`, `not_allowed`, `not_found`, `conflict` (already decided), `invalid`, `failed`.
The phone shows a request as delivered only after its answer; with none after 20 seconds it
says that the PC cannot be reached and that nothing was started.

| `type` | Fields | `data` in the answer |
|---|---|---|
| `hello` | none | the snapshot. The phone is now watching for 5 minutes; it repeats `hello` every 4 minutes while its app is on screen |
| `bye` | none | `{}`; the app left the screen, the PC stops sending `update` and `message` |
| `open` | `conversation_id` | `{"conversation": C, "messages": [M], "queued": 0}`: the last 20 messages, oldest first; the phone now watches this conversation |
| `work` | `task_id` or null (the details were closed), `after`: the last step the phone has, or 0 | `{"task": T, "steps": [S], "last": n, "live": bool}`: at most the last 60 steps. Until the details are closed the PC sends `work` messages; not when `live` is false |
| `send` | `text`, `conversation_id` or null for a new one, `project_id` or null (new ones only), `delivery`: `queue` or `live`, `model` or null, `permission_mode`: `auto`, `acceptEdits` or null, `effort` or null, `limit_windows` 1 to 20 or null | `{"conversation_id": "...", "task_id": "...", "delivery": "started", "queued" or "live"}` |
| `decide` | `approval_id`, `approve`, `for_task` (true: the same for the rest of the task) | `{}` |
| `cancel` | `task_id` | `{}` |
| `image` | `image_id` | `{"media_type": "image/jpeg", "data": b64}`, made smaller to fit 1 MB |
| `unpair` | none | `{}`, then the PC deletes the device |

`send` and `cancel` need the `submit` permission, `decide` needs `approve`. They go through the
same services as the page on the PC, with the same rules. An answer to a question of a task is
a `send` in its conversation.

The snapshot:

    {"host": "PC name", "version": "1.1.0", "permissions": {"submit": true, "approve": true},
     "running": [R], "approvals": [A], "questions": [Q], "conversations": [C],
     "projects": [{"id": "...", "name": "..."}], "models": ["opus", "sonnet", "haiku"],
     "limit": {"five_hour": 0.42, "seven_day": 0.31}, "efforts": ["low", ...],
     "chosen": {"model", "effort", "windows"}, "programs": {"studio": "connected", "waiting" or "closed"}}

- `R`: `{"task_id", "conversation_id", "title", "state", "since", "activity"}`; `activity` is one short line or "".
- `A`: `{"id", "task_id", "conversation_id", "title", "category", "target", "description", "consequences", "remember": label or null, "at"}`;
  `description` up to 4,000 characters, with `"cut": true` when it was longer. A cut one can be
  refused from the phone but allowed only on the PC, because the user cannot see all of it.
  With `advice` (`{"model", "effort", "why", "chosen"}`) or `program` (`{"name"}`) it is no permission but a
  question with buttons of its own: true takes the advice or tries again, false keeps the choice or goes on without.
- `T`: `{"id", "conversation_id", "title", "state", "done", "since", "until", "model", "effort", "actions", "areas": [{"en", "it"}], "asked": [text], "images": [image_id]}`.
- `S`: `{"id", "at", "k", ...}`: `say` (`text`), `tool` (`name`, `detail`, `by`), `helper` (`name`, `detail`), `shots`
  (`n`), or the kind of an event with a few values, see `src/devflow/mobile/work.py`. An unknown `k` is left out.
- `Q`: `{"task_id", "conversation_id", "title", "text"}`.
- `C`: `{"id", "title", "project_id", "project", "at", "busy"}`, the 30 most recent.
- `M`: `{"id", "role": "user", "assistant" or "system", "text", "at", "task_id", "state", "images": [image_id]}`;
  `text` is Markdown, up to 8,000 characters. The phone shows it as text and safe Markdown,
  never as HTML.

Times are ISO 8601 in UTC. A receiver ignores fields and types it does not know.

## PC to phone, unasked

| `type` | When | Fields |
|---|---|---|
| `notify` | always | `kind`, `title`, `text`, `task_id`, `conversation_id`, `approval_id` for approvals |
| `resolved` | an approval was answered or ended | `approval_id`; the phone removes its notification |
| `update` | something changed while the phone watches, at most every 5 seconds | the snapshot fields that changed |
| `message` | a message was added to the watched conversation | `conversation_id`, `message`: M |
| `work` | the phone shows the details of a task and it went on; every 5 seconds, 10 and 30 when the day's messages run low | `task_id`, `task`: T, `steps`: the new ones, `last` |
| `revoked` | the device was removed on the PC | none |

`notify` kinds: `all_done` (the last running task ended and none waits in a queue), `approval`,
`question`, `failed`. `title` is the task's title. The phone writes the notification in its own
language. An approval notification has the buttons Allow and Refuse, which send `decide`;
Allow is left out when the description was cut. On the lock screen the notification shows only
its kind, not the text.

To stay inside the relay's daily limit the PC counts what it publishes and keeps the last 60
messages of the day for `notify`, `resolved` and answers: from there on it sends no `update`, `message` or `work`.
