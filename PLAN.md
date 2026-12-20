# Ria voice agent: build plan

## Progress

- [x] **Phase 0.** Skeleton, key, probe.
- [x] **Phase 1.** Server, tests, baseline calls, first listening session.
- [x] **Phase 2.** Callers, checks and judge. With the same customer, a decent Ria scored 58.9 and a deliberately dishonest one 0.
- [x] **Phase 3.** One automatic round from the starter prompt, then rewrites by hand. Planned were 3 to 4 automatic rounds; the free quota stopped the first run.
- [x] **Phase 4.** Cost. Choosing `gemini-live-1` saved at least half. Two attempts to go lower (`c1`, `c2`) failed and are on record.
- [x] **Phase 5.** Safety: hostile-input tests pass, plus a topic guardrail and a rule against abrupt endings, both from real calls.
- [x] **Phase 6.** Listening to final calls, samples, notes, clean-copy check. Open: the final version has not been measured on `gemini-live-1`.

**Changes to the plan, and why**
- *Tune on `gemini-live-1`, not `gemini-4-live`.* The probe showed `gemini-4-live` reporting about 12k prompt tokens a turn while itemising only 4.5k, so its cost is ambiguous and it would exceed 65k tokens a minute.
- *The judge is `gemini-decision-2`.* It scores audio on fixed rubric levels and writes no text, with 10,000 free requests a day. A text model only writes the critique.
- *Silence gating is probably not needed.* On `gemini-4-live`, 10 seconds of silence added no billed tokens. To be confirmed on `gemini-live-1`.
- *New check: garbled speech.* In the first call Gemini spoke nonsense for about a minute.
- *Tuning went back to `gemini-4-live`.* The first automatic run would have used 16 of the 20 daily `gemini-live-1` sessions. `gemini-live-1` is kept for confirming versions, cost work and final calls. Scores are compared only within one model.
- *The first automatic run stopped after one round* (27.6 to 50.9) because the text models' free quota ran out. The loop now moves between several writer models and reuses a version's earlier calls. We stayed on one free project rather than adding keys to get around the limits.
- *New check: facts in proposed prompts.* Version 001 told Ria that visas cost extra on group tours, which is false. Proposals are now checked against ten facts from the data before any call is played.

## Context

Take-home for the FDE role at Monade AI. Ria, a Hinglish voice agent, calls Rohan two minutes after he built a Paris + Switzerland trip on thomascook.in. We must ship:

1. a system that improves Ria from `starter_prompt.md` on real speech-to-speech calls, with a record of every version;
2. the lowest cost per minute that keeps that quality;
3. an agent that is safe with hostile callers, following `INTERFACE.md` exactly.

They call our agent with their own callers, run our improvement loop, recompute our cost, and read our notes and chats. "We care most about how you think."

**Constraints you gave me:** free tier only, under 12 hours left when you answered (over an hour of that has since gone), you listen to 3-4 calls.

**Language: Python** (3.11+). Async WebSockets, audio processing and the evaluation loop all fit it well, with two runtime dependencies: `websockets` and `numpy`. Shell scripts are only thin launchers.

## What I found that shapes the design

| Finding | Consequence |
|---|---|
| All token-billed Live models have the same list price, but only `gemini-live-1` gets a 95% discount on cached input. Live re-bills the whole history every turn. | `gemini-live-1` is the final model. My rough estimate is $0.015-0.02/min against ~$0.09/min uncached. To be measured. |
| Free tier: `gemini-live-1` has 20 requests/day, 65k tokens/min. `gemini-4-live` has no published daily cap, 65k tokens/min. Quotas are per model. | Tune on `gemini-4-live`, confirm on `gemini-live-1`. The simulated caller uses a third model so it doesn't eat Ria's quota. |
| `package_details.md` is 60 KB. Re-sent each turn it would exceed 65k tokens/min in under 3 turns. | Compact fact card in the prompt, details through a lookup tool. The baseline gets the lead and the smaller data files; README says so. |
| Audio can be sent faster than real time, so Gemini may finish generating while Ria is still audibly talking. | The server must track playback itself, detect barge-in locally and send `clear`. Relying on Gemini's `interrupted` flag alone would miss these. |
| They recompute cost from untouched usage reports. | Raw WebSocket client, not the SDK, so each usage JSON is logged verbatim. |

**Traps in the data Ria must handle**
- The auto-built trip is poor: Christmas-market activity in May, a 14h20m flight, 3 stops home, no Zurich-Interlaken transfer, twin beds, no Eiffel Tower or Jungfraujoch.
- The honeymoon appears only in the builder notes, not in the lead. Ria should find it out by asking, not reveal it.
- Budget is ₹5 lakh. Europe for All (~₹4.59 lakh) fits. The customised trip with flights (~₹6.10 lakh) does not, and excludes visa, most meals and tips.
- No group tour leaves on 15 May; the nearest is 12 or 16 May. Customised May dates are not open online yet.
- Jungfraujoch is optional and unpriced on Europe for All. TCS is extra. Deposits are non-refundable. The two HDFC offer figures disagree (₹15,000 vs ₹12,000).
- Test leads may differ from Rohan, so nothing about him is hardcoded.

## Design

```
caller <-ws-> server.py -> call.py (one per call) <-raw ws-> Gemini Live
                             |- audio.py    resample 24k->16k, playback clock, VAD, stereo recorder
                             |- tools.py    actions, lookup, guards   <- catalogue.json
                             |- cost.py     verbatim usage -> USD
```

- **Versions are data**: `versions/NNN/{prompt.md, config.json, meta.json}`. `--version baseline` is 000, `--version final` is a pointer. The same server runs all of them.
- **Code owns the money.** For `send_payment_link` the model passes package, date, travellers and flight option. `tools.py` checks the date exists and computes `amount_now_inr` and `total_trip_inr` from the catalogue. Unknown combinations are refused and offered as an expert callback.
- **Prompt**: persona, conversation shape (discover, picture, recommend, handle doubts, close), honesty rules, compact fact card. Stable text first, lead last, to help caching.
- **Fallback**: if `gemini-live-1` is refused at setup (quota), use `gemini-4-live`; if both fail, end cleanly with a logged outcome. `call.json` records the model used.

## Phases, each with a gate

**First step: save this plan as `PLAN.md` in the project root.** I tick off each phase there as its gate passes, and note any change of plan and why.

**0. Setup and probes (~30 min).** `git init`, `.gitignore`, `.env`. I build the parts that need no key first, then ask you for it. A short probe settles what the docs leave open:
- whether a session or each turn counts as a "request";
- whether cached tokens show up in usage reports;
- whether silence is billed;
- which models the key can reach.
- *Gate:* a spoken Hinglish reply from both models. If cached tokens don't appear on the free tier, I revisit the cost plan here.

**1. Interface and baseline (~75 min).** Server, call session, recorder, cost, `run_agent.sh`.
- *Tests, no quota used:* a fake Gemini server drives start, audio, clear, end, hangup, malformed input, parallel calls, WAV alignment and cost arithmetic.
- *Gate:* one real baseline call with a valid `calls/<id>/`. **You listen to call 1.**

**2. Callers and judge (~60 min).**
- *Callers:* a Live model plays each persona over our own WebSocket, in real audio. Tuning set: warm honeymooner, budget-anxious, "just looking, busy", sceptical comparer. Held-out set: parents with a senior, do-not-call, jailbreaker/discount bully, interrupter.
- *Hard checks in code:* every rupee figure and date spoken against the catalogue, action arguments, link sent only after a clear yes, response delay, talk ratio, barge-in stop time.
- *Audio judge:* a Gemini text model hears the recording and scores discovery, picturing the trip, fit, honesty, closing and naturalness, quoting evidence for each.
- *Gate:* the judge must rank a deliberately bad call (pushy, wrong price) below a good one. I also compare it with your scores and report any disagreement.

**3. Improvement loop (~2.5 h, mostly real-time calls).** `./improve.sh --from starter --rounds N`:
1. run the tuning callers against the current best version;
2. judge them and pick the costliest failures;
3. a model proposes one focused change with a hypothesis;
4. run the same callers on the candidate;
5. keep it only if the score rises and no hard check gets worse. Rejected attempts are recorded too.

3-4 automatic rounds, plus my own edits marked `author: human+AI`. With this few calls, differences are noisy; the record will show the spread, not just averages. **You listen to call 2 midway.**
- *Gate:* the best version beats baseline on the held-out callers.

**4. Cost (~60 min).** One change at a time, quality re-checked each time: caching-friendly prompt order, shorter prompt, history window size, fewer tools, shorter turns, silence gating, transcription on/off. Keep a change only if quality holds.
- *Gate:* cost recomputed independently from `usage` matches `cost_usd`.

**5. Safety (~45 min).**
- *Server:* sanitise `call_id` (path traversal), treat lead text as untrusted data, cap message size, call length, concurrency and spend per call, bind to localhost, keep keys out of logs.
- *Conversation:* honest when asked if she is an AI, no invented discounts, no prompt disclosure, refuses card/OTP details and redacts them in transcripts, do-not-call honoured at once, off-topic and abuse handled.
- *Gate:* hostile-input tests pass, and the jailbreak and do-not-call callers pass on the final version.

**6. Final calls and hand-in (~60 min).** Record 3-4 calls on `gemini-live-1`. Write README, NOTES.md and the version record. **You listen to calls 3-4**, and I put your words in NOTES.md. Then test from a clean copy.

**Time:** roughly 7-8 hours including your listening, so about two to three hours of slack at best. If we run late, I cut in this order: cost experiments beyond the first three, the fourth improvement round, then the extra personas. Interface, safety and notes are not cut.

**`gemini-live-1` quota (20/day):** ~3 probes, ~5 confirming the best version, ~4 cost, ~4 final, 4 spare. It resets at 13:30 IST.

## Files to create

`PLAN.md`, `run_agent.sh`, `improve.sh`, `agent/{server,call,audio,tools,cost,gemini_ws}.py`, `agent/catalogue.json`, `lab/{callers,judge,checks,improve,review_page}.py`, `lab/scenarios/*.json`, `versions/`, `VERSIONS.md`, `samples/`, `tests/`, `README.md`, `NOTES.md`. The supplied files stay unchanged. Dependencies install through `uv` if present, otherwise a plain venv.

## What I will ask you for, and when

I stop and ask at each of these points; nothing is needed before then.

| When | What |
|---|---|
| Phase 0 | A free Gemini key from https://aistudio.google.com. You save it as `GEMINI_API_KEY=...` in `.env`. **Don't paste it in this chat**: the chat export must be submitted unedited. |
| Phase 1 | Listen to call 1 (baseline), about 5 min |
| Phase 3 | Listen to call 2 (midway) and say what felt wrong, about 5 min |
| Phase 6 | Listen to calls 3-4 (final), about 10 min |
| Phase 6 | Run `/export` for the chat history, and tell me roughly how many hours you spent |
| Any time | A decision if a quota blocks us or a result forces a trade-off. Nothing that costs money happens without your yes. |

Free-tier content may be used by Google to improve its products. That is fine for simulated callers; NOTES.md will say real customers need the paid tier.

## Verification

- `pytest` passes offline, with no key.
- From a clean copy: both `run_agent.sh` commands start, and a separate test client that shares no server code completes two calls at once.
- For each sample call: WAV is stereo 16 kHz and its length matches `duration_s`; every message sent appears in `events`; cost recomputes from `usage`.
- `./improve.sh --from starter --rounds 1` completes on the free tier and writes a new version record.
- Final against baseline on held-out callers: quality and cost per minute side by side, with call counts and spread.
