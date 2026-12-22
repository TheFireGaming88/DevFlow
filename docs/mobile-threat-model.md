# The phone link: threat model (M9)

Status: the PC side is implemented (`src/devflow/mobile/`, `web/phone.py`, the Phone page).
This page says what each threat's control is, whether it is met, and which test proves it.
The messages are in [mobile-protocol.md](mobile-protocol.md). What the Android app has to do
itself (keep its key, hide texts on the lock screen) is marked "app": it is not proven by
the tests of this side.

## What the link does

A paired phone can send prompts and follow-ups (MOB-001, MOB-005), see what runs (MOB-002),
hear when everything is done, something failed, or an approval or an answer is needed
(MOB-003), allow or refuse with the action, target and consequences in view (MOB-004), and
tell that the PC cannot be reached (MOB-006), after pairing, over an encrypted link that can
be cut per device (MOB-007). Execution stays on the user's computer. Prompts from the phone
follow the same approval and safety rules as those of the page.

## Assets

| Asset | Why it matters |
|---|---|
| Project work trees | a submitted task runs Claude Code with write tools in them |
| Pending approvals | allowing one lets the runtime do a sensitive action (spec 9.1 categories) |
| The user's Claude plan usage | every task spends it |
| Conversations, task summaries, attachments, research bundles | private project content |
| Secret references in config and the values they resolve to | never leave the host |
| Device keys (`mobile/devices.json`, and the phone's copy) | whoever holds one acts as that phone |

## Actors

1. The user on a paired phone (trusted, but the phone can be lost).
2. Someone holding a lost or stolen phone that is still paired.
3. Someone on the same Wi-Fi or local network as the host.
4. Anyone on the internet.
5. A malicious web page open in the phone's or host's browser (CSRF, DNS rebinding).
6. The operator of the relay, and whoever can watch or change its traffic.
7. Content produced during a task (model output, fetched pages, repository files) that tries
   to steer the user, for example through the text of an approval request.
8. Another program running as the same Windows user on the host.

## Entry points

The web server still listens on loopback only and knows nothing of phones except the Phone
page. A phone's messages arrive over a connection that DevFlow itself opened to the relay,
and only `MobileService` reads them. Eight message types exist; anything else is ignored.

## Decisions taken

1. **Transport: a relay with end-to-end encryption**, not a tunnel. The relay is an ntfy
   server (`https://ntfy.sh` unless `[mobile] relay` says otherwise). No port is opened, and
   the user needs no account, no VPN and no router settings. The price: the relay sees that
   DevFlow is used (the name of the client), random topic names, sizes, times and the IP
   addresses of both sides, and it can delay or drop messages. It cannot read, change, invent or repeat one.
2. **No certificate on the host.** HTTPS protects the way to the relay, with the system's
   certificates; the content does not depend on it, because each message is encrypted with
   AES-256-GCM under keys that never travel on the link after pairing.
3. **The pairing code protects the device key once.** The phone makes the key and sends it
   encrypted under a key derived from the code (100 random bits), which is only on the PC's
   screen. Whoever photographs the code within its 5 minutes and is faster than the user can
   pair in the user's place; the page then shows a connected phone that is not theirs.
4. **The device key is stored readable**, in `mobile/devices.json` in the DevFlow home. The
   earlier draft wanted a hash. A hash is enough to check a password that arrives; here
   DevFlow must encrypt and decrypt with the key, so it needs the key itself. What it means:
   a program that runs as the user can read it and then act as that phone. Such a program can
   already read the projects, call the local API and use Claude Code, so it gains no new
   right on this computer, but it could go on reading the phone's messages from elsewhere
   until the device is removed. The file is created for its owner only (mode 600 on Linux and
   macOS; on Windows the user profile's own permissions apply, which also let administrators
   in). Whoever backs up or copies the DevFlow home copies the keys.
5. **No category is kept to the host only.** A phone with `approve` can answer every approval
   it can show in full. One that is too long for the phone can only be refused there. The
   user can switch `approve` off for each phone.
6. **Nothing is held for later.** When the PC cannot be reached the phone says so. See T11 for
   what remains.

## Threats and controls

| # | Threat | Control | State |
|---|---|---|---|
| T1 | The API is reachable without authentication from another machine | `devflow serve` refuses other addresses than loopback; the phone link opens no port | met; `cli/commands/serve.py` unchanged |
| T2 | A web page drives the local API (CSRF) or rebinds a DNS name to it | Host allow-list and the `X-DevFlow-Client` header, also for `/api/mobile` | met |
| T3 | Pairing is hijacked or guessed | A code of 100 random bits, shown on the loopback page only; works once; dead after 5 minutes, after a new one, or after 5 envelopes that are not a valid pairing | met; decision 3 says what remains |
| T4 | A stolen key or a recorded message is used again | Counters that only rise, stored across restarts; messages more than 10 minutes off are refused; removing a device deletes its key at once; keys, codes and topics are registered with the redaction filter and are in no API answer except the open code for the page | met in part: the key is stored readable (decision 4), and there is no expiry for a phone that is not used; its last contact is shown |
| T5 | The event stream needs a credential that browsers cannot send | There is no stream to the phone: it reads encrypted messages from the relay | no longer applies |
| T6 | A paired phone does more than it needs | `submit` and `approve` can be switched off per device and are checked for every request; settings, connections, skills, projects and deletion have no message type; only text, model, permission mode and delivery are taken from a request | met; reading cannot be switched off, short of removing the phone |
| T7 | A phone approval is broader than what the user saw | The snapshot and the notification carry category, target and the whole description; a longer one is marked `cut` and DevFlow itself refuses to allow it from the phone; one decision only (`conflict` after that), recorded with channel `phone` and the device's name | met on the PC; showing them apart from model text: app |
| T8 | Task content steers the user through notification or approval text | Texts travel as data and are never HTML; the lock screen shows only the kind | app. The PC sends the texts inside the encrypted envelope, unlike the earlier draft, which wanted an id only |
| T9 | The relay reads task content | End-to-end encryption; no title or tag on the message; `Firebase: no`, so that nothing goes on to Google | met; sizes, times and IP addresses stay visible |
| T10 | A phone prompt bypasses desktop policy | Phone requests go through `Turns`, like those of the page | met |
| T11 | The host is offline and a request is silently lost or runs unnoticed | The phone says after 20 seconds that nothing was started. What was sent before DevFlow started is not read. | met in part: when only the connection was interrupted, DevFlow still accepts a message for 10 minutes, so a request that the phone has called "not started" can start when the connection returns |
| T12 | Flooding the host from a paired device | 100 requests a minute per device, more are ignored; at most 4 MB per message, 3 MB per attachment, 100 waiting answers; `max_parallel` applies to tasks | met |
| T13 | The relay's daily limit is used up and an approval is not heard | What goes out is counted per day; the last 60 of 250 messages are for notifications, approvals and answers; HTTP 429 is shown on the Phone page | met for what DevFlow sends; ntfy.sh counts per IP address, so others on the same connection count too |

## Acceptance tests

In `tests/integration/test_mobile_link.py` unless another file is named. The phone in them is
written from the protocol page and shares no code with DevFlow (`tests/fakes/fake_phone.py`);
the relay is a small ntfy server on loopback (`tests/fakes/fake_ntfy.py`).

| What must hold | Test |
|---|---|
| The page's phone API keeps the web guard; other addresses than loopback are refused | `test_the_page_needs_its_header_like_everything_else`; `test_serve_refuses_non_loopback` in `test_web.py` |
| A pairing code works once, expires, and locks after wrong tries | `test_pairing_with_the_qr_code_works_once`, `test_a_code_dies_after_five_minutes_or_with_the_next_one`, `test_five_bad_envelopes_end_a_pairing` |
| Replays and old messages are refused, also after a restart | `test_replays_and_old_messages_are_refused`, `test_replays_are_refused_after_a_restart` |
| A changed envelope, another key or another direction does not open | `test_what_is_not_a_message_of_this_key_is_refused` in `tests/unit/test_mobile_crypto.py` |
| A removed phone is not heard any more | `test_permissions_and_removal` |
| Without `submit` nothing starts or stops, without `approve` nothing is decided | `test_permissions_and_removal` |
| Only the four allowed fields of a request count | `test_only_four_things_of_a_request_reach_devflow` |
| Keys, codes and topics are not in the database, logs or API answers | `test_no_secret_in_logs_answers_or_the_database`; `test_only_the_owner_reads_the_file_and_nobody_the_log` in `tests/unit/test_mobile_devices.py` |
| The relay sees no content and no title | `test_no_secret_in_logs_answers_or_the_database`; `test_messages_leave_in_order_without_a_title` in `tests/unit/test_mobile_relay.py` |
| An answer from the phone reaches the waiting run; the second one is a conflict | `test_an_approval_answered_on_the_phone_reaches_the_waiting_task`, `test_a_paused_task_goes_on_after_the_answer` |
| What the phone cannot show in full it cannot allow | `test_what_the_phone_cannot_show_in_full_it_cannot_allow` |
| A phone that floods is ignored, others are not | `test_too_many_requests_are_ignored` |
| The last messages of the day are kept; the limit is shown | `test_updates_come_while_the_phone_watches`, `test_the_limit_of_the_relay_is_shown` |
| One of two DevFlows answers | `test_two_devflows_on_one_home_do_not_both_answer` |
| Both sides read the same test vectors | `test_the_vectors_shared_with_the_android_app` in `tests/unit/test_mobile_crypto.py` |

Not proven by a test: how a real Android phone behaves, a real sleep of a Windows PC, and
that the page's reader notices a phone that is not theirs (decision 3).
