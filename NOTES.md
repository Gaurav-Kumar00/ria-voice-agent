# Notes

## How it works, and why

**A version of Ria is a folder** (prompt, config, record). One server runs them all, so any two can be compared.

**Code owns what must not go wrong.** Ria names a package, date and number of adults; the code checks the departure and works out the amounts. If we have no exact price (children, three adults, a better hotel), it refuses, and she offers a human expert. After she books or sends something, the code also refuses to hang up until the customer has spoken again.

**The server tracks what the caller has heard.** Gemini sends audio faster than it plays, so it has often finished a turn while Ria is still talking. The server keeps a playback clock, stops her when the caller talks over her, and cuts the transcript to what was heard.

**Testing is real calls.** Ten simulated customers phone Ria over the public WebSocket: four for tuning, four held out, and two built from what real people did.

**Judging is split**, because each part fails differently. *Code* checks every rupee amount, even in Hindi words, garbled speech and abrupt endings. *Gemini Decision 2* scores the audio on fixed levels and checks ten facts and two conduct rules; on repeat it gave identical scores. *A text model* writes the critique for the next change and never touches the score.

**The loop** (`improve.sh`) plays, judges, proposes one change, replays the same customers, and keeps the change only for a gain of 2 points with no new hard failure.

## Results

Scores out of 100, one call per customer:

| | Customers | Baseline `000` | `h2` | Final `h4` |
|---|---|---|---|---|
| `gemini-live-1` (main model) | tuning | 35.9 | 59.8 | not measured |
| `gemini-4-live` (fallback) | tuning | 27.4 | 28.5 | **48.4** |
| | held out | 39.7 | 41.2 | **52.1** |
| | from real calls | - | 45.3 | **55.6** |

On its own, the system took the starter prompt from 27.4 to 46.9 in one round (`001`). The later versions are rewrites made with Claude from what we heard, measured by the same system.

**Not proven:** the final version was never played on `gemini-live-1`, its main model, because the free daily quota ran out. With so few calls, differences under about 10 points mean little.

## What we heard

**I listened to three calls.** My scores and the judge's at the time: baseline 33.3 / 28.6, `h2` 65.0 / 73.3 and 73.3 / 69.3.
- The baseline quoted a price before asking who was travelling, ignored the honeymoon, and sounded robotic. "Land ka kharcha" is trade jargon; she no longer says it.
- "Sab private rahega" was false. The judge and the checks had missed it.
- In `h2` I heard ₹4.69 lakh. She had said 4.59: on the phone "unsath" (59) sounds like "unhattar" (69). She now says thousands in English.
- I credited her for being open about the Jungfraujoch ticket costing extra. That was false too, and only the fact check caught it.

**Then people phoned her through a microphone,** which taught us more than any simulation. She explained goroutines. She booked a callback and hung up without asking if there was anything else. She promised she wasn't listening to a private chat, then showed that she was. She kept leaving English after being asked to stay in it. She guessed a price for the website trip. Noise cut her off up to 13 times in a call. `h4` addresses these. In the new off-topic test it declined every off-topic question and said "I can still hear you, so feel free to mute".

**Calls to `h4` found more, not fixed yet:**
- Asked "TCS kya hota hai?", she answered "bilkul sahi samjhe aap". Gemini had misheard the question as the customer explaining TCS. Its transcript shows a full definition that was never spoken; the recording has only the question.
- She claimed she could ignore other voices in the room, took the HDFC discount off the total although the amount is only known at checkout, and answered "2 + 2" before declining other maths.
- One call was cut off mid-sentence by the spending limit. That is fixed: she now gets told to wrap up at 70% of it.

## What didn't work

- **More rules made her worse.** `h3` fixed every fault I saw in `h2` and scored 13 points lower. `h4` changed less, and only what we had heard.
- **A prompt tuned on one model didn't carry over.** `h2` gained 24 points on `gemini-live-1` and almost nothing on `gemini-4-live`.
- **Shorter turns didn't save money** (`c1`). Each reply has a fixed cost, and shorter turns mean more replies per minute.
- **The system wrote a false fact.** `001` told Ria that visas cost extra on group tours. Proposed prompts are now checked against ten facts first.
- **My checks were wrong before Ria was.** They misread Hindi numbers, punished her for not questioning a man who wanted to get back to dinner, and once scored calls that never connected. After each fix, all recorded calls were judged again.
- **Free quota** stopped the first automatic run and left the final version unmeasured on its main model.

## Where the cost goes

`h2` on `gemini-live-1`: **$0.036/min**, about the same as the baseline ($0.037). `h4`'s prompt is about a fifth longer; its cost there is not measured.

| Ria's speech | Re-reading past audio | Re-reading prompt and tools | Hidden thinking |
|---|---|---|---|
| 32% | 29% | 21% | 17% |

**The model choice made the difference.** Live re-bills the whole conversation on every reply, and only `gemini-live-1` discounts repeats (95%). `gemini-4-live` cost at least $0.06 to $0.10/min, a lower bound because it doesn't itemise most of its prompt. Shorter prompts, shorter turns, a lower thinking level and silent tool results did not lower the cost per minute. On `gemini-4-live`, silence isn't billed.

## Safety

The server listens on localhost only and refuses other web origins; call ids can't leave the log folder; message size, call length, number of calls and spend per call are capped; the lead is treated as data. Ria sticks to Europe trips, says she is an AI when asked, and refuses card numbers, which are removed from transcripts **but not from the recordings**. Payment links, WhatsApp messages and callbacks are only events: a real system must connect them to a CRM. Real customers need a paid key, because Google may use free-tier audio.

## With another week

1. Play each version 20 or more times on `gemini-live-1` with a paid key before trusting small differences.
2. More calls with real people, and background noise in every simulation.
3. Let the code supply facts about inclusions, as it does for prices.
4. Try a cheaper chain of speech-to-text, text model and text-to-speech. From published prices I estimate $0.015 to $0.02/min, with slower replies.
5. Remove card numbers from the audio too.
