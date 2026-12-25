# Discovery note: Dellivery NDR rescue

## Users
- **NDR desk** (40 people, Gurugram): calls customers from a spreadsheet; needs a queue and takeover.
- **Ops head** (Ritu Malhotra): needs rescue numbers and cost per rescue.
- **Customers** on cash-on-delivery: reply in Hinglish, Tamil, Hindi or English; some are angry.
- **Couriers**: act on the TMS; a double booking penalises them.

## Today
About 18% of COD shipments fail on the first attempt. The desk reaches about 35% of customers, often after
the parcel is already marked for return. Each return costs the brand INR 150-200.

## Success metrics (4 weeks, pilot brands)
| Metric | Now | Target |
|---|---|---|
| RTO rate | 31% | below 24% |
| Re-attempt success | not given | above 70% |
| Median time to resolve | not given | under 2 hours |
| Time to first message | not given | within 30 minutes |
| Cost per rescued shipment | not measured | at most INR 10 |

The console's "rescued" means the customer agreed a fix. Real delivery success must come from TMS status.

## In scope
Chat outreach, four outcomes (new slot, new address, prepaid, return), STOP, one reminder, human takeover.

## Out of scope for the pilot
Voice calls, real WhatsApp Business onboarding, discounts or refunds, courier performance scoring.

## Risks and answers
| Risk | Answer |
|---|---|
| Double booking | Same idempotency key on every retry, saved before the call |
| Flaky TMS, 30 requests/minute | Backoff, per-key limiter, capacity kept for live chats |
| Wrong return of a parcel | Explicit customer confirmation |
| Personal data reaching an AI provider | Address-like messages are never sent; numbers are masked |
| Courier's failure reason is wrong | Neutral wording; ops can review the chat |
| Customer says they never ordered | Confirm once, then mark return |

## Week 1 of a real rollout
Reply rate, share of messages not understood, wrong-action reports, failed writes, time to first message.

## Open questions for Dellivery
Which hours may we message customers? How fast does the desk act on handoffs? Which brands go first?
