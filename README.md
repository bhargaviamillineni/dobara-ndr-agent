# Dobara: rescuing failed deliveries over chat

*Dobara* means "once again". When a cash-on-delivery parcel is not delivered, Dobara chats with the customer in their
language, agrees a fix, confirms it, and updates the transport management system (TMS).

**Live app:** https://dobara-ndr-agent.onrender.com/ (ops console). The free host sleeps when idle, so the first visit can take about a minute.

## The problem
Every failed delivery that turns into a return costs the brand INR 150 to 200. Today a calling desk reaches only about
35% of these customers, often too late.

## How it works
```mermaid
flowchart LR
  A[Failed delivery in TMS] --> B[Message the customer]
  B --> C[Understand the reply]
  C --> D[Ask the customer to confirm]
  D -- yes --> E[Update the TMS safely]
  E --> F[Ops console and timeline]
  B -. no reply .-> G[One reminder, then ops]
```

| Customer says | What Dobara does |
|---|---|
| "kal shaam ko bhej do" | Books a re-delivery tomorrow evening |
| A corrected address | Checks the pincode, then updates the address |
| "Can I pay online?" | Switches to prepaid; the TMS sends the payment link |
| "I don't want it" | Marks the parcel for return |
| "STOP" | Opts them out at once and stops messaging |
| Abuse, or asks for a discount | Closes politely, or declines; changes nothing |

## Design decisions
1. **Nothing changes without a "yes".** STOP is the one exception.
2. **No double bookings.** Every update carries an idempotency key that is saved first and reused on retries.
3. **No false promises.** All replies are fixed templates, so no refund or discount can be invented.
4. **STOP survives restarts.** The TMS is checked for opt-out before anyone is messaged.
5. **Works with a slow, flaky TMS.** Backoff, a 28-per-minute limiter (the TMS allows 30) and capacity kept for live chats.
6. **Sunday aware.** Dates use India time, and a Sunday request is questioned, not silently moved.

## Try it
1. Open the live app and enter the console password.
2. Pick a conversation in the `waiting` state and click **Open customer chat**.
3. Reply `kal shaam ko bhej do`, then `haan sahi hai`.
4. Return to the console: the state is `done` and the timeline shows each step.

**Test login:** the console password is not published here yet.

## Run locally
Needs Python 3.10 or newer. No packages to install.

    git clone https://github.com/bhargaviamillineni/dobara-ndr-agent
    cd dobara-ndr-agent
    ENABLE_EVAL=1 CONSOLE_PASSWORD=choose-one TMS_API_KEY=your-sandbox-key python -m app.server

Windows PowerShell:

    $env:ENABLE_EVAL="1"; $env:CONSOLE_PASSWORD="choose-one"; $env:TMS_API_KEY="your-sandbox-key"; python -m app.server

Then open http://localhost:8000. All settings are listed in [.env.example](.env.example).

## Test hooks
Enabled with `ENABLE_EVAL=1`.

| Request | Body | Returns |
|---|---|---|
| `POST /api/eval/conversations` | `{"awb", "tms_api_key"}` | `{"conversation_id", "messages"}` |
| `POST /api/eval/conversations/{id}/messages` | `{"text"}` | `{"messages"}` |

## Testing
| Check | Command | Result (25 Dec) |
|---|---|---|
| Automated tests | `python -m unittest discover -s tests` | 18 of 18 pass |
| 300 pilot chats, fake TMS | `python -m tests.eval_flow <sample_conversations.jsonl>` | 300 of 300 |
| Five actions, live app and sandbox | `python scripts/live_check.py` | 5 of 5 |
| New, harder wording | `python -m tests.hard_cases` | 12 of 16 |

**Read the 300 of 300 with care.** The pilot chats repeat a small set of sentences, so this does not show how the agent
handles new wording. The harder cases show where it still fails, and some rules were added after seeing them.

## Feature status
| Feature | Status |
|---|---|
| Re-delivery, address, prepaid, return, STOP | Working on the live app |
| Ops console: list, filters, chat, takeover, metrics, timeline | Working |
| Replies in English, Hinglish, Hindi and Tamil | Working, using templates |
| Pincode serviceability check | Built into the address flow |
| Retries, reminder, automatic polling | Tested with a fake TMS |
| AI fallback for unclear messages | Switched on for the live app (Gemini) |
| Brand settings, voice calls | Not built |

## Privacy
- Phone numbers are stored only as salted hashes, and 10-digit numbers in customer messages are masked.
- Request paths are not logged.
- The AI fallback is only used when the rules cannot read a message. It is not sent messages that look like addresses, and long numbers are withheld or masked.
- The console needs a password. A customer chat opens with a long random link.

## Known limits
- Chat history is lost when the free host restarts.
- The customer chat is a web page; no real WhatsApp messages are sent.
- Polling starts only a few chats every 5 minutes (`POLL_LIMIT`), which is far below the pilot's target volume.

## Project layout
| Path | Purpose |
|---|---|
| `app/agent.py` | Conversation flow |
| `app/understand.py` | Reads customer messages |
| `app/tms.py` | TMS client: retries, rate limit, safe writes |
| `app/messages.py` | Reply templates |
| `app/server.py`, `app/console.py` | Web server, console and polling |
| `docs/discovery.md` | Discovery note |
| `ARCHITECTURE.md` | Data model and trade-offs |

## AI usage log
| Date | What AI (Claude) did |
|---|---|
| 24 Dec | Analysed the pilot pack; wrote the first TMS client, message rules and tests |
| 25 Dec | Wrote the conversation flow, console, chat page, documents and deployment file; fixed retry and STOP issues |

The author ran the sandbox and live checks and deployed the app.
