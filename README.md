# Coding Harness

A small, terminal-based coding assistant built with Python’s standard library. It connects to an OpenAI-compatible Chat Completions API, gives the model a set of project tools, and runs a controlled agent loop so it can inspect files, make changes, run commands, and use project-specific instructions.

The active implementation is `harness/main.py`. The repository also includes the original Python and JavaScript starter files and phase-by-phase learning materials.

## How it works

The model does not access the filesystem or shell directly. It requests a tool call, and the harness decides whether and how to perform it. Tool results are added to the conversation, and the model can then take another step.

```mermaid
flowchart LR
    U[User prompt or chat] --> H[Harness]
    H -->|messages and tool schemas| L[Chat Completions API]
    L -->|text or tool calls| H
    H -->|read, write, run, load skill| P[Project files and processes]
    P -->|tool results| H
    H -->|updated conversation| L
    H -->|final answer| U
```

## Features

- One-shot prompts with `-p` and interactive chat with conversation history.
- Tool calling, including multiple tool calls in one model response, with a maximum of 20 agent-loop steps.
- `read_file(path)` for reading text files.
- `write_file(path, content)` for creating or replacing files and parent folders. The harness asks before writing.
- `run_command(command)` for shell commands in the current working directory. It captures stdout and stderr, includes the exit code, truncates output over 10,000 characters, and stops commands at the configured timeout. The harness asks before running commands.
- `--yes` to automatically approve file writes and shell commands.
- Skills discovered from `skills/*/SKILL.md`. Load them with `/skill-name [arguments]` or let the model load them with `use_skill(name)`.
- `/help`, `/clear`, and `/exit` chat commands. `/tokens` shows an approximate history size, and `/compact` requests a summary of the conversation.
- `run_subagent(task)` for a separate, fresh conversation. A subagent receives the other tools but cannot start another subagent.
- Project instructions from `AGENTS.md`, when that file exists in the current working directory.
- API request token counts in the terminal output. These are per-response counts; `/tokens` is a rough estimate of conversation size.

## Technology

- Python 3.8 or newer for the active harness and test runner.
- Python standard library only; no package installation is required.
- `urllib` for HTTP requests, `subprocess` for shell commands, and `pathlib`/`os` for project files.
- An OpenAI-compatible Chat Completions endpoint whose model supports tool calling.
- A local Python mock server and test runner; tests do not require a real API key or internet access.

The repository contains a JavaScript starter for the learning exercises. The active implementation and `harness.json` configuration use Python.

## Project layout

```text
coding-harness/
├── harness/
│   └── main.py                 Active Python harness
├── skills/
│   └── review-change/
│       └── SKILL.md            Included review skill
├── my-skills/
│   └── review-change/
│       └── SKILL.md            Copy of the included skill
├── docs/
│   ├── setup.md                Provider and setup notes
│   ├── contract.md             Test and behavior contract
│   ├── phase-0.md ... phase-5.md
│   ├── primer.md
│   ├── glossary.md
│   └── troubleshooting.md
├── tests/
│   ├── run.py                  Test runner
│   ├── cases.py                Phase test cases
│   ├── framework.py            Test helpers
│   └── mock_server.py          Local fake model server
├── examples/
│   ├── playground/             Small project for practice
│   └── skills/                 Sample skills
├── starter/
│   ├── python/main.py          Phase 0 Python starter
│   └── javascript/index.js     Phase 0 JavaScript starter
├── hello.py                    Small standalone example script
├── harness.example.json        Example test-runner configuration
├── harness.json                Active test-runner configuration
└── .env.example                Environment-variable template
```

## Windows setup

### 1. Install Python

Install Python 3.8 or newer and make sure the Python launcher or `python` command is available. In PowerShell, check with:

```powershell
py -3 --version
```

If `py` is unavailable but `python` works, use `python` in the commands below.
Open PowerShell in the repository folder before continuing:

```powershell
Set-Location C:\path\to\coding-harness
```

### 2. Configure a model endpoint

Copy the environment template, then edit `.env`:

```powershell
Copy-Item .env.example .env
notepad .env
```

Set the three values for a provider that supports the OpenAI-compatible Chat Completions format and tool calling:

```dotenv
LLM_BASE_URL=https://provider.example/v1
LLM_API_KEY=your_key_here
LLM_MODEL=your_tool-capable_model
```

Use the actual endpoint, key, and model name from your provider. The values above are placeholders, not working credentials. `.env` is ignored by Git; keep your real key there or in your shell environment, and do not paste it into source files or commit it.

Optional settings:

| Variable | Purpose | Default |
|---|---|---:|
| `LLM_COMMAND_TIMEOUT` | Maximum seconds for one `run_command` call | `30` |
| `LLM_CONTEXT_LIMIT` | Approximate history size before automatic compaction | `100000` |

Set optional limits in the process environment before launching the harness. For example:

```powershell
$env:LLM_COMMAND_TIMEOUT = "60"
$env:LLM_CONTEXT_LIMIT = "50000"
```

The harness honors API settings already set in the process environment instead of replacing them with `.env` values. This lets the test runner point the harness at its mock server.

### 3. Start the harness

Run commands from the project folder. The current working directory is the project the harness reads and modifies.

```powershell
# Interactive chat
py -3 harness/main.py

# One request, then exit
py -3 harness/main.py -p "Explain the files in this project"

# Automatically approve writes and commands
py -3 harness/main.py --yes -p "Run the project's tests"
```

For normal use, leave `--yes` off so the harness can ask before writing or running commands. At a permission prompt, only `y` or `yes` approves; other input and end-of-input deny the action.

## Commands and tools

In interactive chat:

| Command | Action |
|---|---|
| `/help` | List chat commands and available skills |
| `/clear` | Clear conversation history |
| `/exit` | Exit chat |
| `/tokens` | Show an approximate history-size estimate |
| `/compact` | Ask the model to summarize the conversation |

For example, the included skill can be loaded with:

```text
/review-change harness/main.py
```

Skills can also be loaded by the model through `use_skill`. Their instructions are loaded on demand rather than included in full in every request.

The model can use `read_file` without approval. `write_file` and `run_command` require approval unless `--yes` is set. Commands run in the directory from which the harness was started.

## Practical example

Try the included playground in a copy so the original example stays intact:

```powershell
$Repo = (Resolve-Path .).Path
$Practice = Join-Path $env:TEMP "coding-harness-playground"
Copy-Item -Recurse (Join-Path $Repo "examples\playground") $Practice
$Harness = Join-Path $Repo "harness\main.py"
Set-Location $Practice
py -3 $Harness
```

Then ask the harness:

```text
Run the tests with python -m unittest -v. Read the failing tests and relevant source files, fix the bugs, then run the tests again and summarize the changes.
```

Review each permission prompt before answering. Use `/exit` when finished.

## Tests

The tests use a local mock model server, so they do not use your provider key or make API requests to a real model. From the repository root:

```powershell
py -3 tests/run.py all
```

`all` runs the required phases, 0 through 4. Phase 5 contains optional stretch tests and must be selected separately:

```powershell
py -3 tests/run.py 5
```

You can run one phase or request verbose output:

```powershell
py -3 tests/run.py 3
py -3 tests/run.py 3 -v
py -3 tests/run.py 3 -k timeout
```

## Limitations and future work

- The model and its tool-calling ability affect how well tasks go. Small or incompatible models may not use tools reliably.
- Shell commands run with the current user's permissions. Approval prompts reduce accidental actions, but they do not sandbox commands; review each command carefully.
- `--yes` skips all write and command confirmations.
- Conversation size and token estimates are approximate. Automatic compaction happens before a new user turn, not during a long sequence of tool calls.
- The harness does not stream model output, show file diffs, or provide an `edit_file` tool.
- Token counts are printed per model response; `/tokens` estimates history size rather than a cumulative usage total.

Possible next improvements include file-diff previews, exact-match editing, a safer command policy, compaction during long agent loops, saved conversations, and cumulative token reporting.
