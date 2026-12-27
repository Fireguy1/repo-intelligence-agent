# Repo Intelligence Agent

A local browser app for searching Python, JavaScript, TypeScript and Go code with Tree-sitter and MiniLM, summarizing sample issues, and reviewing issue drafts. LangGraph routes requests and remembers the last code match in each thread. Chroma stores code embeddings, and SQLite stores the sample data, thread checkpoints, and issue publication records.

## Docker quick start

Start Docker Desktop in Linux container mode and open PowerShell. You can use the published image without cloning the repository or installing Python. Choose one option at a time.

| Feature | Option 1 · No keys | Option 2 · Your own keys |
| --- | --- | --- |
| Semantic code search, thread memory and sample issue counts | Yes | Yes |
| Issue approval | Simulated | Simulated or real GitHub issues |
| AI routing and custom SQL reports | No | With Gemini |
| Per-node traces | No | With LangSmith |

Both options start with the bundled code and 32 sample issues. Connecting GitHub enables issue creation. It does not import your repository or its issues. To search your own files, see [Docker Compose](#docker-compose).

### Option 1 — Try the demo without API keys

Run this command in PowerShell. Docker downloads the image if needed. No `.env` file is required.

```powershell
docker run --rm -p 127.0.0.1:8000:8000 -e REPO_AGENT_DEMO_APPROVAL=1 ghcr.io/fireguy1/repo-intelligence-agent:latest
```

When the server starts, open [http://127.0.0.1:8000](http://127.0.0.1:8000). Leave the terminal open. Try these requests in order.

1. **Find function normalize_label** — look for `labels.py`. The first search downloads MiniLM and may take a moment.
2. **Show me that function** — the assistant recalls the previous match.
3. **Count issues by status** — expect 22 open and 10 closed sample issues.
4. **Draft an issue: Improve setup instructions** — click **Approve** to see a simulated result. Nothing is sent to GitHub.

Press **Ctrl+C** in PowerShell to stop the demo before starting another container.

### Option 2 — Run with your own API keys

**1. Create a private configuration file.** Open PowerShell in a folder where you want to keep your settings. Run `notepad .env` and accept the prompt to create the file. Save it as `.env`, without a `.txt` extension. Keep it out of Git.

Paste the following settings. Replace `REPLACE_WITH_A_LONG_RANDOM_SECRET` with a private password you generate for this app. This is the only value you enter in the web interface.

```dotenv
REPO_AGENT_ACCESS_TOKEN=REPLACE_WITH_A_LONG_RANDOM_SECRET
REPO_AGENT_DEMO_APPROVAL=1
GEMINI_API_KEY=
REPO_AGENT_GEMINI_MODEL=
GITHUB_REPO=
GITHUB_TOKEN=
REPO_AGENT_LANGSMITH=0
LANGSMITH_API_KEY=
```

**2. Enable only the services you need.** Leave the other settings as shown.

- **Gemini** — get a key from [Google AI Studio](https://aistudio.google.com/apikey). Set `GEMINI_API_KEY` and enter a model ID that supports structured output in `REPO_AGENT_GEMINI_MODEL`. Try **How many open bugs are there?** Gemini receives your request and the sample database schema.
- **GitHub** — for real issue creation, set `GITHUB_REPO=owner/repository` using your test repository, create a [fine-grained token](https://github.com/settings/personal-access-tokens/new) scoped to that repository with **Issues: Read and write**, and set `GITHUB_TOKEN`. **Change `REPO_AGENT_DEMO_APPROVAL` to `0`.** The app refuses to start with a GitHub token in demo mode. Approving a draft now creates a real issue. To keep simulating approvals, leave the token blank and keep demo mode at `1`.
- **LangSmith** — create an API key in [LangSmith](https://smith.langchain.com/), set `LANGSMITH_API_KEY` and change `REPO_AGENT_LANGSMITH` to `1`. Check the `repo-intelligence-agent` project after sending a request.

**3. Start the app** from the folder containing `.env`.

```powershell
docker run --rm --env-file .env -p 127.0.0.1:8000:8000 ghcr.io/fireguy1/repo-intelligence-agent:latest
```

**4. Sign in.** Open [http://127.0.0.1:8000](http://127.0.0.1:8000), expand **Connection settings**, enter your `REPO_AGENT_ACCESS_TOKEN` value and press **Tab**. After editing `.env`, stop the container with **Ctrl+C** and run the command again.

### Troubleshooting

- **Image unavailable or access denied?** If the package is private, sign in with `docker login ghcr.io` using an account with package access. Alternatively, [build from source](#docker-compose) with a local clone.
- **Port 8000 in use?** Change `127.0.0.1:8000:8000` to `127.0.0.1:8001:8000` and open [http://127.0.0.1:8001](http://127.0.0.1:8001).
- **Want to keep your data?** Both quick starts remove the container and its local data when stopped. [Docker Compose](#docker-compose) keeps your threads, index and model cache between runs.

## Run locally with Python

Use Python 3.12 and open [the local app](http://127.0.0.1:8000) after starting the server.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:REPO_AGENT_DEMO_APPROVAL = '1'
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

The example workspace runs without API keys. On first semantic search, Chroma downloads its default local embedding model. The app uses the bundled Python repository and synthetic issues unless you configure a different code root.

- **Find function normalize_label** returns the matching file and line. Follow with **show me that function** to recall the last result in that thread.
- **Find format_title; count issues by label** runs both tools in order.
- **Draft an issue: Improve search help** shows a draft and pauses for approval. Demo mode records a simulated result. Without demo mode or a GitHub writer, drafts remain previews.

The existing command-line tools also work. Try `python -m repo_agent search "normalize label" --root examples` for the dependency-free keyword search.

## Configuration

Put settings in a local `.env` file or supply them through the environment. Leave credentials blank until you need the corresponding integration.

| Setting | Purpose |
| --- | --- |
| `REPO_AGENT_DATA_DIR` | Directory for SQLite and Chroma data. Defaults to `.repo-agent`. |
| `REPO_AGENT_ACCESS_TOKEN` | Set a long random operator secret. Enter it in Connection settings and press Tab. Required for custom code or live integrations. |
| `REPO_AGENT_CODE_ROOT` | Local repository folder to index. By default the app indexes `examples/`. |
| `REPO_AGENT_DEMO_APPROVAL=1` | Exercise the approval UI with a simulated writer. |
| `GITHUB_REPO`, `GITHUB_TOKEN` | Set REPO_AGENT_DEMO_APPROVAL=0 to enable real writes to one configured repository. Use an Issues-write token for that repository. |
| `REPO_AGENT_GEMINI_MODEL`, `GEMINI_API_KEY` | Send questions to Gemini for tool planning and SQLite query generation. Choose a model with structured output support. |
| `REPO_AGENT_LANGSMITH=1`, `LANGSMITH_API_KEY` | Send parent and per-node traces with routing source, selected tools, approval outcome and timing to LangSmith. Request text, drafts, code, and credentials stay out of those traces. |

GitHub writes require a separate approval for the specific draft. An action ID is stored before the network request. An ambiguous result asks the operator to check GitHub for that ID before trying another write. This setup assumes one application process and one trusted operator or team sharing a token.

## Run tests and benchmark

```sh
python -m pytest tests -q
python -m evaluation.run --split development
python -m evaluation.run --split held_out
```

The benchmark uses fixed sample issues, the bundled code fixture, and a simulated GitHub writer. Its [scorecard](evaluation/results.md) reports tool routing and result correctness. It does not measure semantic ranking quality or Gemini accuracy.

## Authentication and data

Copy `.env.example` to `.env` if you need configuration. Keep this file private. The bundled demo accepts requests without login on localhost. When authentication is enabled, `POST /api/token` exchanges the operator secret in an Authorization Bearer header for a 30-minute HS256 JWT. Use the JWT as the bearer value for `/ask` and the message, thread and approval endpoints. Sessions expire on server restart. The browser holds the JWT in memory, so sign in again after reloading. This is a single-operator application.

The assistant seeds 32 synthetic issues on startup. With Gemini configured, try **How many open bugs are there?** The SQLDatabaseToolkit supplies the table schema. Only a single SELECT can run, through a separate SQLite read-only connection with a table and function allowlist, an execution budget and a 50-row display limit. The browser displays SQL and results. Gemini receives the request and schema. Without a model, or if planning fails, the local router handles search, fixed reports and drafts. The CLI and `/ask` retain a smaller four-issue example.

Tree-sitter indexes named declarations up to 1 MB per file. The search results include source excerpts. Use a folder you trust and remove secrets from source before indexing. GitHub publication uses the REST issues endpoint after approval. The draft and the response are stored locally. To check an integration, use a sandbox repository, cancel a draft first, then approve a separate test draft and check its issue URL. LangSmith traces show the node sequence and decision metadata without raw request bodies.

## Docker Compose

Clone the repository and open PowerShell in its root folder. For a key-free demo, leave the app credentials unset. To use your keys, save the Option 2 settings in the repository root as `.env`. Compose reads this file automatically. Build both services and start the web app.

```powershell
docker compose --profile mcp build
docker compose up -d assistant
```

Open [the local app](http://127.0.0.1:8000). To stop it, run `docker compose down`. SQLite, Chroma and the MiniLM cache persist in named volumes. The first search needs network access for the model download. Set `REPO_AGENT_HOST_ROOT=C:/path/to/repo` in `.env` to mount another folder read-only for both services. Set the operator secret for the web app and recreate the service after changing settings. Native Python uses `REPO_AGENT_CODE_ROOT` instead.

## MCP over Docker stdio

The client starts its own container on demand. The web app can be stopped. The MCP service exposes only `search_code`, receives no app API keys, and uses a separate Chroma index. Run one MCP process per index. Keep stdin open and disable the TTY to preserve protocol messages. Configure a compatible desktop client as follows, replacing the example path with the absolute path to your clone.

```json
{
  "mcpServers": {
    "repo-intelligence": {
      "command": "docker",
      "args": ["compose", "-f", "C:/path/to/repo-intelligence-agent/compose.yaml",
               "run", "--rm", "--no-deps", "-T", "mcp"]
    }
  }
}
```

Ask the client to call `search_code` with `{"query":"normalize_label","limit":3}`. The bundled example should return `labels.py` with line numbers and source. Allow time for the initial model download. No HTTP port is required for MCP. For native stdio use `python -m repo_agent.mcp_server` from the project folder.

## Integration checks

- `python -m evaluation.smoke` checks local embeddings, reports, simulated approval and thread recovery after restart.
- `python -m evaluation.mcp_smoke` starts a native MCP subprocess and checks discovery and semantic retrieval.
- `python -m evaluation.docker_smoke` needs Docker Compose and port 8000 free. CI builds both services, recreates the web container, resumes a simulated approval and calls the MCP tool over Docker stdio. The check uses an isolated project and removes its temporary volumes.

## Container releases

Pull requests run tests only. After a successful push to main, GitHub Actions publishes the tested Linux image to GitHub Packages. The release job uses the built-in GitHub token. No personal token or model credentials are needed for publishing.

Run `docker pull ghcr.io/fireguy1/repo-intelligence-agent:latest` to fetch the newest image before starting the app. For a specific release, replace `latest` with `sha-` followed by the full commit hash.

For an MCP client, use this stdio command instead.

~~~powershell
docker run --rm -i ghcr.io/fireguy1/repo-intelligence-agent:latest python -m repo_agent.mcp_server
~~~
