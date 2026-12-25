# Architecture

```mermaid
flowchart LR
  TMS[(TMS)] -- poll / lookup --> A[Agent]
  C[Customer chat] <--> A
  A -- rules first --> U[Understand]
  U -. unclear, masked .-> L[AI model, optional]
  A -- confirmed writes, idempotency key --> TMS
  A <--> D[(SQLite: conversations and timeline)]
  O[Ops console] <--> D
```

## Data model
One record per conversation: id, tenant hash, salted phone hash, AWB, reason, language, state
(waiting, done, closed, opted_out, human), pending action, address draft, revision, timeline.

## Trade-offs
| Choice | Gain | Cost |
|---|---|---|
| Rules before AI | cheap, predictable | weak on new wording without the AI |
| Fixed reply templates | no invented promises | less natural |
| Confirm before writing | fewer wrong actions | one extra message |
| SQLite, one process | simple to explain and run | cannot scale to several servers; needs a persistent disk |
| Polling, no webhook | the TMS webhook drops events | new failures are seen with a delay |
| TMS keys of test tenants kept in memory | not stored on disk | those chats cannot write after a restart |

## Known limits
- A failed opt-out write is recorded on the timeline but not retried.
- Brand configuration and voice calls are not built.
