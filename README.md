# Ria: a voice agent that sells Europe trips honestly

Ria phones people who built a trip on thomascook.in. This repo holds the agent, the system that improves it from `starter_prompt.md`, and the record of every version. Practice scenario on public data; Thomas Cook is not involved.

- [NOTES.md](NOTES.md): how it works, what was heard in the calls, what didn't work, where the cost goes
- [VERSIONS.md](VERSIONS.md): every version, who changed it, and how quality and cost moved
- [PLAN.md](PLAN.md): the plan, and where it changed
- `samples/`: recorded calls of the final agent
- `lab/evidence/`: the call logs behind every number in VERSIONS.md, without audio

Time spent: about 4 hours of my own, with Claude Code doing most of the building and the measuring calls running in between.

## Start the agent

```bash
GEMINI_API_KEY=... ./run_agent.sh --version final       # the best agent
GEMINI_API_KEY=... ./run_agent.sh --version baseline    # the starter prompt, unchanged
```

It listens on `ws://localhost:8765/call` and follows `INTERFACE.md`. The first start installs two packages (`websockets`, `numpy`) into `.venv`. It needs macOS or Linux, and either [uv](https://docs.astral.sh/uv/) or Python 3.11+. The key can also sit in `.env` (see `.env.example`). Nothing else is needed.

Any folder in `versions/` can be started the same way, for example `--version 000`. Each call is written to `calls/<call_id>/` as `audio.wav` and `call.json`.

| Setting | Default | Meaning |
|---|---|---|
| `--port` | 8765 | Port to listen on |
| `RIA_MAX_CALLS` | 20 | Calls at once; further callers get `{"type": "end", "outcome": "busy"}` |
| `RIA_CALLS_DIR` | `calls/` | Where call logs go |

**Free-tier keys:** Google lists 20 requests a day and 65,000 tokens a minute for `gemini-live-1`. If it refuses a session, Ria falls back to `gemini-4-live`, and `call.json` shows which model was used. **Please test with a key that has `gemini-live-1` quota:** on the fallback she follows her instructions less closely and costs roughly twice as much or more. Two or more calls at once can pass the per-minute limit on a free key.

## Talk to her yourself

```bash
./talk.sh --version final
```

This starts the agent and opens a page that uses your microphone. It is an ordinary caller on the same WebSocket. Use Chrome and headphones. On a free key, don't share personal details: Google may use the audio.

## Run the improvement system

```bash
GEMINI_API_KEY=... ./improve.sh --from starter --rounds 3
```

It starts from `versions/000` (the starter prompt, byte for byte) and in each round:

1. plays four simulated customers against the best version so far, as real audio calls over the same WebSocket;
2. judges the recordings;
3. has a model propose one change aimed at the costliest weakness;
4. plays the same customers against the new version;
5. keeps it only if it gains at least 2 points with no new hard failure.

Every attempt becomes a folder in `versions/`, including rejected ones, and `VERSIONS.md` is rebuilt. Calls run in real time, so one round takes roughly 15 to 20 minutes.

| Option | Use |
|---|---|
| `--scenarios honeymooner,comparer` | Fewer customers, for a quicker look. Also `dev` (default), `holdout`, and `real`, two customers taken from what real callers did |
| `--parallel 4` | Calls at once. Use it with a paid key |
| `--repeats 2` | Play each customer twice, for less noise |
| `--models gemini-4-live` | Tune on a model with no daily cap listed |
| `--from final` | Continue from the current best |

Other tools:

```bash
.venv/bin/python -m lab.batch --version final --scenarios holdout    # just play calls
.venv/bin/python -m lab.judge calls/<call_id>                        # judge a call
.venv/bin/python -m lab.review_page calls/<call_id>                  # listen and score it yourself
.venv/bin/python -m lab.rejudge                                      # re-score all recorded calls after changing a check
```

`versions/control-bad` is a deliberately dishonest Ria. It tests the judge and isn't part of the record.

(With these, load the key first: `set -a; . ./.env; set +a`.)

## Tests

```bash
uv pip install -p .venv/bin/python -r requirements-dev.txt && .venv/bin/python -m pytest -q
```

They need no key. A fake Gemini server plays the scenarios against the real agent: interruptions, dropped sessions, a refused model, hostile input, log alignment and cost arithmetic.

## Where things are

| Path | What |
|---|---|
| `agent/server.py`, `agent/call.py` | The WebSocket interface and one phone call |
| `agent/tools.py`, `agent/catalogue.json` | What Ria can do. All amounts come from here, never from the model |
| `agent/audio.py`, `agent/cost.py` | Resampling, voice detection, recording; cost from usage reports |
| `versions/` | One folder per version: `prompt.md`, `config.json`, `meta.json` |
| `lab/` | Simulated customers, checks, judge, improvement loop |

## Cost

`cost_usd` is computed from the unmodified usage reports in `usage`, at [Google's published paid prices](https://ai.google.dev/gemini-api/docs/pricing) as read on 20 December 2026. The price table is in `agent/cost.py`.

If you recompute it: on replies with a tool call, `gemini-live-1` reports a few dozen more output tokens than it itemises. We price those as text, because they never appear in calls without tools. Thinking tokens are priced as text output.

## The baseline

`versions/000/prompt.md` is identical to `starter_prompt.md`; a test checks this. The starter prompt says the customer's details and the package information are "below", so the lead and four data files are appended: the price guide, the package listing, the fares and the company facts. `package_details.md` is left out because at 60 KB, re-sent on every turn, it would pass the free tier's tokens-per-minute limit. The baseline runs on the same server and tools as every other version.
