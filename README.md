# Dobara: NDR rescue agent

Messages customers after a failed delivery, agrees a fix, confirms it, and writes it to the TMS.

## Run (Python 3.10+, no packages needed)
    ENABLE_EVAL=1 python -m app.server

Windows PowerShell:

    $env:ENABLE_EVAL="1"; python -m app.server

## Test
    python -m unittest tests.test_core tests.test_server
    python -m tests.eval_flow path/to/sample_conversations.jsonl
    python -m tests.hard_cases

## Feature status
| Feature | Status |
|---|---|
| TMS client, chat flow, two test endpoints | Written, tested only against a fake TMS |
| Reminder and handoff | Written, not yet tested |
| Ops console, AI fallback, brand config, deployment | Not built |

The pilot chats repeat a small set of sentences, so a full score on them does not show the agent
handles new wording. See tests/hard_cases.py for messages it still gets wrong.

## AI usage log
- 24-25 Dec: Claude wrote the first version of the TMS client, message rules, chat flow, server and tests.
