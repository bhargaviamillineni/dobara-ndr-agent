# Dobara: NDR rescue agent

Messages customers after a failed delivery, agrees a fix, confirms it, and writes it to the TMS.

## Run (Python 3.10+, no packages needed)
    ENABLE_EVAL=1 python -m app.server

Windows PowerShell:

    $env:ENABLE_EVAL="1"; python -m app.server

## Settings
See `.env.example`. Set these as environment variables (the file is not loaded automatically).
The console is at `/` and works only when `CONSOLE_PASSWORD` is set. Customer chats open from the console.

## Check against the real sandbox
    python -m scripts.sandbox_check

## Test
    python -m unittest discover -s tests
    python -m tests.eval_flow path/to/sample_conversations.jsonl
    python -m tests.hard_cases

## Feature status
Live app: https://dobara-ndr-agent.onrender.com/

| Feature | Status |
|---|---|
| Re-attempt, address update, prepaid, return, STOP | Passed on the live app against the sandbox, 25 Dec (`python scripts/live_check.py`) |
| Ops console and customer chat | Used by hand on the live app |
| Retries, reminders, polling after restart | Automated tests with a fake TMS |
| AI fallback | Written, not tried with a real model |
| Brand config, voice calls | Not built |

On the free host, chat history is lost on restart. Opt-outs and booked re-attempts are read back from the TMS.

The pilot chats repeat a small set of sentences, so a full score on them does not show the agent
handles new wording. Some rules were added after running tests/hard_cases.py, so it is no longer unseen data.

## AI usage log
- 24-25 Dec: Claude wrote the first version of the code, tests and documents.
- 25 Dec: Claude added write retries, STOP retry, takeover warning and more Hinglish/Tanglish words, after a review of the code.
