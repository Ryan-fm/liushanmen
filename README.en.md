# Liushanmen

[简体中文](README.md) · **English**

A local-first intelligence monitoring agent. Define a topic in natural language, review a preview with sources, and confirm before starting scheduled checks. Task chat answers follow-ups using saved evidence and shared memory.

## Screenshots

Home shows public market topics at capture time. The other screenshots use sample data. Select any image to open it at full size.

| Home and task overview | Task chat and intelligence inbox |
| --- | --- |
| [![Home screen with a natural-language input and example scenarios](docs/screenshots/en-home.webp)](docs/screenshots/en-home.webp) | [![Task chat with saved memory and evidence citations](docs/screenshots/en-chat.webp)](docs/screenshots/en-chat.webp) |
| [![Task overview with evidence activity, check trends, and source distribution](docs/screenshots/en-dashboard.webp)](docs/screenshots/en-dashboard.webp) | [![Daily intelligence inbox with priority developments and source status](docs/screenshots/en-inbox.webp)](docs/screenshots/en-inbox.webp) |

## Run locally

Requires Python 3.11+. The commands below use Python 3.11. The backend uses the Agno SDK. The frontend uses plain HTML, CSS, and JavaScript.

```sh
git clone https://github.com/Ryan-fm/liushanmen.git
cd liushanmen
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

Open the [local workspace](http://127.0.0.1:8765/) and try “Track the latest F1 news.” Use `--empty` to skip demo data or `--db` to select a database. The service binds to loopback and stores data in `data/` by default.

Home features Polymarket events ranked by 24-hour volume or listing time. The service fetches them on first launch and refreshes daily at 08:00 Beijing time, catching up after a restart. SQLite holds the last successful snapshot. Failed refreshes retry after 15 minutes. Open a topic to view its market or search related news and confirm ongoing monitoring.

## Technical architecture

| Layer | Implementation |
| --- | --- |
| Web and API | The [web interface](static/) calls a [Python HTTP server](app.py). Request `application/x-ndjson` from `POST /api/discover` to stream source status, sample records, and the final preview. |
| Intent and retrieval | [Search routing](intel/news.py) identifies the topic and queries Google News, Bing News, and relevant RSS/Atom feeds in parallel. Dedicated adapters read [official F1 results](intel/f1_results.py) and [daily Au99.99 quotes from the Shanghai Gold Exchange](intel/gold_quotes.py). |
| Monitoring and delivery | The [monitoring engine](intel/engine.py) evaluates lookback windows and thresholds for independent records and sources. Live checks persist evidence and events. The [daily inbox](intel/inbox.py) groups similar coverage and surfaces source failures. [Delivery](intel/delivery.py) handles macOS notifications and Markdown briefings. |
| Chat and memory | [Task chat](intel/task_chat.py) reads task evidence, recent conversation, and memory. It validates citation IDs in model answers, with a local evidence fallback. The app writes explicit memory commands directly. Shared memory carries across tasks, while task memory informs task-level retrieval and analysis. |
| Persistence | [SQLite storage](intel/store.py) tracks plans, evidence, events, runs, chat, memory, and the notification queue. Scheduled checks start after confirmation. Scheduling and delivery run inside the local service. |

### Agent workflow

[Agno workflows](intel/workflows.py) route discovery and task conversations. Manual and scheduled checks share a workflow that collects a time window, assesses it, and commits the result. The [evidence agent](intel/evidence_agent.py) uses the configured Codex CLI or compatible HTTP transport to generate a structured response. The application validates citation IDs before saving the turn. Agno telemetry is disabled for these runs.

SQLite retains up to 32 discovery previews for 30 minutes. A client with the preview ID can confirm after a backend restart. Task creation, evidence ingestion, and confirmation share one transaction.

1. Enter a goal and follow the retrieval progress. The preview includes original sources, matching interests, and failed reads.
2. Confirm a monitoring plan. Adjust the sources, check cadence, and thresholds, or run a trial first.
3. Review trends, evidence, and events in the task overview or ask follow-ups in Chat. Say “Remember: keep replies short” for a shared preference, or “Task memory: focus on driver changes” for a task-specific note.

Open Workspace assistant from Home or the sidebar for an independent conversation using all shared memories and saved task notes. Preferences saved here are available in task chat, and task notes retain their origin. The assistant uses the same model configuration.

## Model configuration

Copy the [configuration template](.env.example) to `.env` and choose one setup. Task chat reads the file on the next question. Environment variables inherited at startup take precedence.

- **Codex CLI** — Set `LSM_TASK_PROVIDER=codex` to use a local CLI signed in with ChatGPT. Set `LSM_TASK_CODEX_BIN` or `LSM_TASK_CODEX_MODEL` to select a binary or model. Inference goes to OpenAI through that login.
- **OpenAI-compatible API** — Set `LSM_TASK_LLM_ENDPOINT`, `LSM_TASK_LLM_MODEL`, and `LSM_TASK_LLM_KEY` if the provider requires it. Use the full Chat Completions URL. For the official OpenAI endpoint, `OPENAI_MODEL` and `OPENAI_API_KEY` also work.

External models receive the current question, recent conversation, relevant task material, and selected shared memories. Git ignores `.env` and local data.

## Development checks

```sh
.venv/bin/python -m unittest discover -s tests -v
```

Tests cover source parsing, checks and briefings, task isolation, shared memory, and citation validation. The analysis modules draw on the separation of responsibilities in [BettaFish](https://github.com/666ghj/BettaFish).
