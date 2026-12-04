# Liushanmen

[简体中文](README.md) · **English**

Liushanmen is a local-first intelligence workspace. Give it a topic to follow and an Agno agent team searches news, checks individual claims, and links findings to the original reporting, a knowledge-base passage, or a PDF page. Turn on monitoring to receive change alerts and a daily briefing.

**Cross-border seller example.** An Irish CCPC recall identifies model PZ-473 and batch 20250501-1. Compare both fields with a stock list and request missing batch details from the supplier. Import the [worked example](examples/toy-recall.md) into Knowledge base, search for the model and open its passage. The inventory rows are fictional. [Original CCPC notice](https://www.ccpc.ie/consumer-advice/product-safety/product-safety-notifications/details/david-fun-max-limited-t-a-hugmie-recalls-pinvi-cute-kawaii-food-squishies)

The repository also includes [Flow Studio](apps/flow-studio/README.md), a standalone LangGraph workspace for planning, reviewing and monitoring X posts.

## Screenshots

Market topics and entry quotes come from Polymarket at capture time. Holdings, wallets, and monitoring tasks use demo data. Select any image to open it at full size.

| Home and task overview | Task chat and intelligence inbox |
| --- | --- |
| [![Home screen with a natural-language input and example scenarios](docs/screenshots/en-home.webp)](docs/screenshots/en-home.webp) | [![Task chat with saved memory and evidence citations](docs/screenshots/en-chat.webp)](docs/screenshots/en-chat.webp) |
| [![Task overview with evidence activity, check trends, and source distribution](docs/screenshots/en-dashboard.webp)](docs/screenshots/en-dashboard.webp) | [![Daily intelligence inbox with priority developments and source status](docs/screenshots/en-inbox.webp)](docs/screenshots/en-inbox.webp) |

### Prediction markets

Choose a contract and outcome on the home page, then enter paper points and a rationale. My predictions shows entry and current prices, estimated P&L, and links to related evidence. Sync wallet holdings with a public Polymarket address. No signature is required.

| Open a paper position | My predictions | Read-only wallet |
| --- | --- | --- |
| [![Open a paper position](docs/screenshots/en-paper.webp)](docs/screenshots/en-paper.webp) | [![My predictions](docs/screenshots/en-predictions.webp)](docs/screenshots/en-predictions.webp) | [![Read-only wallet](docs/screenshots/en-wallet.webp)](docs/screenshots/en-wallet.webp) |

## Run locally

Requires Python 3.11+. The commands below use Python 3.11. The backend uses the Agno SDK. The frontend uses plain HTML, CSS, and JavaScript.

```sh
git clone https://github.com/Ryan-fm/liushanmen.git
cd liushanmen
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

Open the [local workspace](http://127.0.0.1:8765/) and try “Track news about EU toy recalls.” Use `--empty` to skip demo data or `--db` to select a database. The service binds to loopback and stores data in `data/` by default.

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

**Team assessment** is available from Home and the Agent workspace. Enter a public news topic and select Team assessment. An Agno Team lead delegates to a news researcher and an evidence verifier. The researcher searches feeds, and the verifier checks claims against quoted feed titles and excerpts. The lead synthesizes supported claims. Expand the reviews for excerpts, verdicts and source links. The team uses the task chat model configuration.

## Knowledge base

Enter a public topic and choose **Find and index online sources**. General search retrieves a revision-linked Wikipedia introduction. F1 topics also search the FIA catalogue for the specified season’s latest listed sporting or technical rules PDF. Each imported passage links to its publisher. On a local miss the verifier searches online for the public topic and retries retrieval.

Open Knowledge base in the sidebar, choose the workspace or a task, and upload UTF-8 Markdown or a text PDF (up to 5 MB per file). SQLite FTS5 ranks passages with BM25 and indexes adjacent characters for Chinese search. PDF citations retain physical page numbers, and Markdown citations retain headings and paragraph locations. Identical uploads in a scope reuse the index. Changed files have independent versions.

Search for a passage or start Team assessment from the library. The verifier searches shared documents plus those belonging to the selected task. Assessments from Home or the Agent workspace use shared documents only. Matching passages go to the configured model. Follow a K citation to see its indexed passage or open the original PDF page.

In gold task chat or the workspace assistant, say “Notify me when gold reaches 700 CNY/g”. Agno tools persist one-time alerts in SQLite. While running, the service checks official SGE Au99.99 daily closes every 15 minutes and posts in the originating conversation when a threshold is reached or crossed. Enabled macOS alerts also use the desktop delivery queue. Use “List reminders” and “Cancel reminder ID” to manage them.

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
