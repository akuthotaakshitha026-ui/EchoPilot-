# EchoPilot

**A Hindsight-powered content strategy agent for digital marketing agencies**

EchoPilot helps agency marketers carry client context from one campaign to the next. It keeps client and campaign records in SQLite and uses a separate Hindsight Cloud memory bank for each client.

## The problem

Agencies work with multiple brands at once. Campaign results, audience responses, brand preferences, and lessons from previous work can be difficult to keep track of. As a result, teams may repeat approaches that did not work or overlook approaches that performed well.

## The solution

EchoPilot gives each client a persistent memory. A marketer can record campaign outcomes and feedback, then ask for new content or creative ideas. EchoPilot recalls relevant information from the selected client's Hindsight bank and uses Hindsight Reflect to produce recommendations grounded in that context.

## Features

- **Multi-client management** — Save each client's brand description, voice, audience, and marketing goals in SQLite. Each client is assigned a separate Hindsight memory bank.
- **Campaign history tracking** — Record a campaign's channel, objective, content approach, date, and performance observations.
- **Persistent Hindsight memory** — Retain client profiles, campaign information, and marketer feedback in the corresponding client's bank.
- **AI content strategy recommendations** — Recall client-specific history and use Hindsight Reflect to draft a strategy for a new brief.
- **Feedback-based learning** — Save ratings and comments locally, then retain useful feedback in the same client's Hindsight bank.
- **Creative Strategy Studio** — Generate three structured visual concepts with a suggested background, palette, style, subject, layout, headline, image-generation prompt, and explanation of past learning. Prompts can be copied. The Studio generates text only; it does not generate images or previews.
- **Hindsight Memory Center** — Search one client's bank and inspect the memories returned by Hindsight.
- **Dashboard** — View client, campaign, recommendation, and pending memory-sync counts.

## How Hindsight is used

EchoPilot uses the Hindsight Cloud Python SDK through `hindsight_service.py`:

1. **Create a bank:** Client setup creates a dedicated bank for that client.
2. **Retain:** Client profile details, campaign history, and feedback are retained in the relevant client's bank.
3. **Recall:** Before generating a recommendation, EchoPilot searches that same bank for relevant memories. The Memory Center also performs recall for inspection.
4. **Reflect:** Hindsight Reflect uses the request and recalled context to generate a content strategy or structured creative concepts.
5. **Learn from feedback:** Feedback is saved in SQLite and retained in the selected client's bank so it can inform future recalls and recommendations.

SQLite tracks whether profile, campaign, and feedback records have been synced to Hindsight. If a retain request times out, Hindsight may have accepted it even though EchoPilot did not receive confirmation. Check the client's Memory Center before manually retrying a timed-out retain to reduce the chance of duplicates.

## Technology

- Python
- Streamlit
- SQLite
- Hindsight Cloud Python SDK
- `python-dotenv` for loading local environment variables

## Project architecture

```text
Browser
  |
  v
Streamlit UI (app.py)
  |                         |
  v                         v
SQLite layer (db.py)    Hindsight service (hindsight_service.py)
                            |
                            v
                       Hindsight Cloud

Creative Strategy Studio logic and response validation:
creative_strategy.py
```

### Typical workflow

1. Add a client. EchoPilot creates that client's Hindsight bank and saves the local profile.
2. Add campaign history. EchoPilot saves the campaign in SQLite and attempts to retain it in the client's bank.
3. Submit a strategy brief or a Creative Strategy Studio request. EchoPilot recalls from the selected client's bank, then calls Reflect with the profile, request, and recalled memories.
4. Review the recommendation and provide feedback. EchoPilot saves the feedback in SQLite and retains it in the same client's bank.

The local database is created at `data\echopilot.db` when the app initializes. The database and `.env` files are excluded from Git by `.gitignore`.

## Windows installation and setup

Open PowerShell in the project folder.

### 1. Create and activate a virtual environment

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 2. Install dependencies

```powershell
python -m pip install -r requirements.txt
```

If PowerShell does not allow activating the environment, use its Python executable directly:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 3. Configure Hindsight Cloud credentials

Copy the example environment file and edit the local copy:

```powershell
Copy-Item .env.example .env
notepad .env
```

Set `HINDSIGHT_API_KEY` to the API key from your Hindsight Cloud account. The example file also includes `HINDSIGHT_BASE_URL`, which defaults to `https://api.hindsight.ai`.

```dotenv
HINDSIGHT_API_KEY=your-key-goes-here
HINDSIGHT_BASE_URL=https://api.hindsight.ai
```

Keep the real key in `.env`; do not commit or share that file. `.env` is ignored by Git.

## Run the application

With the virtual environment activated:

```powershell
streamlit run app.py
```

Or, without activating the environment:

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Streamlit will print a local URL to open in your browser. Hindsight-backed actions require a valid API key and network access to Hindsight Cloud.

## Optional Hindsight connection test

The project includes a real SDK smoke test that creates a uniquely named test bank, retains one test memory, recalls it, and reflects on it:

```powershell
python scripts\test_hindsight.py
```

This test performs real Hindsight operations and leaves its uniquely named test bank in Hindsight Cloud.

## Run the local tests

```powershell
python -m unittest discover -s tests -v
```

The tests cover SQLite persistence and migrations, creative concept validation, and Hindsight error handling. Hindsight API operations in the error-handling tests are mocked; the optional connection test above is the real Cloud smoke test.

## Demo-data note

Any campaign performance examples entered for a hackathon presentation are **simulated demo data**, not verified results from real campaigns or customers. Do not present simulated performance observations as actual marketing outcomes.
