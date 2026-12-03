"""
My Coding Harness - Python starter (Phase 0)
============================================

This file makes ONE call to an LLM and prints the answer. That's all.
Your job over the day is to grow it into a full coding agent.

Run it:
    python main.py

Before running, set three environment variables (or put them in a .env file
in the folder you run from - see .env.example in the repo root):
    LLM_BASE_URL   e.g. https://api.groq.com/openai/v1
    LLM_API_KEY    your key from the provider's website
    LLM_MODEL      a model name from the provider, e.g. openai/gpt-oss-120b

Only the Python standard library is used, so there is nothing to install.
(You may switch to the `requests` or `openai` package later if you prefer -
 but doing it by hand first teaches you what those libraries hide.)
"""

import json
import os
import sys
import urllib.error
import urllib.request
import time
import platform
import subprocess
from pathlib import Path


TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read a text file from the project and return its contents.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Path to the file, relative to the project folder"
                    }
                },
                "required": ["path"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Create or overwrite a file with the given content.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Path to the file, relative to the project folder"
                    },
                    "content": {
                        "type": "string",
                        "description": "The complete content to write into the file"
                    }
                },
                "required": ["path", "content"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "run_command",
            "description": "Run a shell command in the project folder and return its output.",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {
                        "type": "string",
                        "description": "The shell command to execute"
                    }
                },
                "required": ["command"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "use_skill",
            "description": "Load the full instructions for an available skill.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Name of the skill to load"}
                },
                "required": ["name"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "run_subagent",
            "description": "Delegate an independent search or subtask to an agent with a fresh conversation.",
            "parameters": {
                "type": "object",
                "properties": {"task": {"type": "string", "description": "Complete description of the subtask"}},
                "required": ["task"]
            }
        }
    }
]

MAX_STEPS = 20
COMMAND_TIMEOUT = int(os.environ.get("LLM_COMMAND_TIMEOUT", "30"))
CONTEXT_LIMIT = int(os.environ.get("LLM_CONTEXT_LIMIT", "100000"))
LAST_AGENT_ERROR = False

def load_dotenv(path):
    """
    Tiny .env loader: reads KEY=VALUE lines into os.environ.

    IMPORTANT: it never overwrites a variable that is already set. The test
    runner sets LLM_BASE_URL etc. to point at a fake server, and your .env
    must not override that.
    """
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def call_llm(base_url, api_key, model, messages, tools):
    """
    Send a Chat Completions request and return the parsed JSON response.

    The request is a plain HTTP POST:
        URL:     <base_url>/chat/completions
        Headers: Content-Type: application/json
                 Authorization: Bearer <api_key>
        Body:    {"model": "...", "messages": [ {"role": "user", "content": "..."} ]}
    """
    url = base_url.rstrip("/") + "/chat/completions"
    body = {"model": model, "messages": messages}
    if tools is not None:
        body["tools"] = tools
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),    # Python dict -> JSON text -> bytes
        headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer " + api_key,
            # Some providers block Python's default User-Agent, so send our own.
            "User-Agent": "my-coding-harness/0.1",
        },
        method="POST",
    )
    # urlopen raises urllib.error.HTTPError for 4xx/5xx responses and
    # urllib.error.URLError when the server can't be reached.
    # TODO(phase 0): catch those and print a friendly message instead of a crash.
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                return json.loads(response.read().decode("utf-8"))

        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 2:
                print("Rate limit reached. Retrying in 2 seconds...", file=sys.stderr)
                time.sleep(2)
                continue

            print(f"HTTP Error: {e.code}", file=sys.stderr)
            return None

        except (urllib.error.URLError, OSError, TimeoutError) as e:
            print(f"Network Error: {e}", file=sys.stderr)
            return None

    return None


def read_file(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()

    except OSError as e:
        return f"Error: {e}"

def write_file(path, content):
    if not ask_permission(f"Allow write_file to {path} ({len(content)} characters)?"):
        return "Denied: the user did not allow this write."
    try:
        folder = os.path.dirname(path)

        if folder:
            os.makedirs(folder, exist_ok=True)

        with open(path, "w", encoding="utf-8") as f:
            f.write(content)

        return f"Wrote {len(content)} characters to {path}"

    except OSError as e:
        return f"Error: {e}"

def run_command(command):
    if not ask_permission(f"Allow run_command: {command} ?"):
        return "Denied: the user did not allow this command."
    try:
        process = subprocess.Popen(
            command,
            shell=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=(os.name != "nt"),
        )

        try:
            stdout, stderr = process.communicate(timeout=COMMAND_TIMEOUT)
        except subprocess.TimeoutExpired:
            if os.name == "nt":
                try:
                    subprocess.run(
                        ["taskkill", "/F", "/T", "/PID", str(process.pid)],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=5,
                        check=False,
                    )
                except (OSError, subprocess.TimeoutExpired):
                    process.kill()
            else:
                import signal
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except OSError:
                    process.kill()
            process.communicate()
            return f"Error: command timed out after {COMMAND_TIMEOUT} seconds"

        output = stdout + stderr

        if len(output) > 10000:
            remaining = len(output) - 10000
            output = output[:10000] + f"\n[output truncated: {remaining} more characters]"

        return f"exit code: {process.returncode}\n{output}"

    except OSError as e:
        return f"Error: {e}"

def ask_permission(question):
    if "--yes" in sys.argv:
        return True

    print(question + " [y/N] ", end="", flush=True)

    try:
        answer = input().strip().lower()
    except EOFError:
        return False

    return answer in ("y", "yes")


def execute_tool(name, arguments_json, llm_context=None, tools=None):
    try:
        arguments = json.loads(arguments_json)

        if name == "read_file":
            return read_file(arguments["path"])

        elif name == "write_file":
            return write_file(arguments["path"], arguments["content"])

        elif name == "run_command":
            return run_command(arguments["command"])

        elif name == "use_skill":
            return render_skill(arguments["name"])

        elif name == "run_subagent":
            if not llm_context:
                return "Error: subagent model configuration is unavailable."
            base_url, api_key, model = llm_context
            child_tools = [tool for tool in (tools or TOOLS)
                           if tool["function"]["name"] != "run_subagent"]
            child_messages = [
                {"role": "system", "content": build_system_prompt() +
                 "\n\nYou are a subagent. Complete the task and return a short summary."},
                {"role": "user", "content": arguments["task"]},
            ]
            return agent_loop(child_messages, base_url, api_key, model, child_tools)

        return f"Error: Unknown tool: {name}"

    except Exception as e:
        return f"Error: {e}"

def agent_loop(messages, base_url, api_key, model, tools=None):
    global LAST_AGENT_ERROR
    if tools is None:
        tools = TOOLS

    for step in range(MAX_STEPS):

        data = call_llm(base_url, api_key, model, messages, tools)

        if data is None:
            LAST_AGENT_ERROR = True
            return "Error: Could not get a response from the model."

        usage = data.get("usage", {})
        prompt_tokens = usage.get("prompt_tokens", 0)
        completion_tokens = usage.get("completion_tokens", 0)

        print(
            f"[tokens: {prompt_tokens} in, {completion_tokens} out]",
            file=sys.stderr
        )

        message = data["choices"][0]["message"]
        tool_calls = message.get("tool_calls")

        if not tool_calls:
            messages.append({
                "role": "assistant",
                "content": message.get("content", "")
            })
            return message.get("content", "")

        messages.append({
            "role": "assistant",
            "content": message.get("content", ""),
            "tool_calls": tool_calls
        })
        

        for tool_call in tool_calls:

            tool_name = tool_call["function"]["name"]
            arguments_json = tool_call["function"]["arguments"]

            print(
                f"  -> {tool_name}({arguments_json})",
                file=sys.stderr
            )

            result = execute_tool(tool_name, arguments_json,
                                  (base_url, api_key, model), tools)

            messages.append({
                "role": "tool",
                "tool_call_id": tool_call["id"],
                "content": result
            })

    return "Stopped: reached the step limit."

def load_skills():
    skills = {}
    skills_dir = Path("skills")
    if not skills_dir.is_dir():
        return skills

    for skill_file in sorted(skills_dir.glob("*/SKILL.md")):
        try:
            contents = skill_file.read_text(encoding="utf-8")
        except OSError:
            continue
        header, instructions = split_frontmatter(contents)
        fields = {}
        for line in header.splitlines():
            key, separator, value = line.partition(":")
            if separator:
                fields[key.strip()] = value.strip()
        name = fields.get("name") or skill_file.parent.name
        skills[name] = {
            "name": name,
            "description": fields.get("description", ""),
            "instructions": instructions.strip(),
            "folder": skill_file.parent.as_posix(),
        }
    return skills


def split_frontmatter(contents):
    if not contents.startswith("---"):
        return "", contents
    parts = contents.split("---", 2)
    if len(parts) != 3:
        return "", contents
    return parts[1], parts[2]


SKILLS = load_skills()


def render_skill(name, arguments=""):
    skill = SKILLS.get(name)
    if skill is None:
        available = ", ".join(sorted(SKILLS)) or "none"
        return f"Error: unknown skill {name}. Available skills: {available}"

    instructions = skill["instructions"]
    if "$ARGUMENTS" in instructions:
        instructions = instructions.replace("$ARGUMENTS", arguments)
    elif arguments:
        instructions += "\n\nARGUMENTS: " + arguments
    return f"Skill folder: {skill['folder']}\n\n{instructions}"


def build_system_prompt():
    prompt = f"""You are a coding assistant running in the user's terminal.

The current working directory is {os.getcwd()}.
The operating system is {platform.system()}.

You have access to these tools:

1. read_file(path): Read the contents of a file.
2. write_file(path, content): Create or overwrite a file after permission is granted.
3. run_command(command): Execute a shell command after permission is granted.
4. use_skill(name): Load a skill's detailed instructions when relevant.
5. run_subagent(task): Delegate a broad search or independent task; the subagent returns a short result.

Instructions:
- Use read_file to inspect files instead of guessing their contents.
- When using write_file, provide the complete file content.
- Use run_command to execute commands such as running tests.
- After writing code, run it or its tests with run_command when appropriate.
- Make sure commands are appropriate for the current operating system.
- Write files and run commands only when they are necessary for the user's request.
- Keep your answers short and explain important changes.
- Give a subagent a separate, self-contained task when it can work independently.

The user will be asked for permission before files are written or commands are executed, unless --yes is enabled.

Available skills (load details with use_skill):"""
    if SKILLS:
        prompt += "\n" + "\n".join(
            f"- {skill['name']}: {skill['description']}" for skill in SKILLS.values()
        )
    else:
        prompt += "\n- None"

    agents_path = Path("AGENTS.md")
    if agents_path.is_file():
        try:
            instructions = agents_path.read_text(encoding="utf-8")
            prompt += "\n\nProject instructions (from AGENTS.md):\n" + instructions
        except OSError:
            pass
    return prompt


def estimate_tokens(messages):
    return len(json.dumps(messages, ensure_ascii=False)) // 4


def compact_messages(messages, base_url, api_key, model):
    """Summarize completed conversation history while preserving the system prompt."""
    if len(messages) <= 1:
        return messages
    summary_request = [
        {"role": "system", "content": "Summarize the conversation. Keep important facts, decisions, file names, and pending work."},
        {"role": "user", "content": json.dumps(messages[1:], ensure_ascii=False)},
    ]
    data = call_llm(base_url, api_key, model, summary_request, None)
    if data is None:
        return messages
    summary = data.get("choices", [{}])[0].get("message", {}).get("content", "")
    if not summary:
        return messages
    return [
        messages[0],
        {"role": "user", "content": "Summary of the earlier conversation: " + summary},
        {"role": "assistant", "content": "Understood. I will use this summary as context."},
    ]

def handle_input(line, messages, base_url, api_key, model):

    if line.startswith("/"):
        command, _, arguments = line.partition(" ")
        name = command[1:]
        if command == "/exit":
            return True

        elif command == "/clear":
            del messages[1:]
            print("Conversation cleared.")

        elif command == "/help":
            print("Available commands:")
            print("  /help  - Show available commands")
            print("  /clear - Clear conversation history")
            print("  /exit  - Exit the program")
            print("  /compact - Summarize conversation history")
            print("  /tokens - Estimate conversation size")
            if SKILLS:
                print("Skills:")
                for skill in SKILLS.values():
                    print(f"  /{skill['name']} - {skill['description']}")

        elif name in SKILLS:
            line = render_skill(name, arguments.strip())
        elif command == "/compact":
            messages[:] = compact_messages(messages, base_url, api_key, model)
            print("Conversation compacted.")
            return False
        elif command == "/tokens":
            print(f"Estimated conversation size: {estimate_tokens(messages)} tokens")
            return False
        else:
            print(f"Unknown command: {command}")
            return False

        if command in ("/help", "/clear"):
            return False

    if estimate_tokens(messages + [{"role": "user", "content": line}]) > CONTEXT_LIMIT:
        messages[:] = compact_messages(messages, base_url, api_key, model)

    messages.append({
        "role": "user",
        "content": line
    })

    print(agent_loop(messages, base_url, api_key, model))

    return False

def main():
    global LAST_AGENT_ERROR
    # Load environment variables
    load_dotenv(".env")
    load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env"))

    base_url = os.environ.get("LLM_BASE_URL", "")
    api_key = os.environ.get("LLM_API_KEY", "")
    model = os.environ.get("LLM_MODEL", "")

    if not base_url or not model:
        print("Error: please set LLM_BASE_URL and LLM_MODEL (see .env.example).", file=sys.stderr)
        return 1

    # Create conversation history
    messages = [
        {"role": "system", "content": build_system_prompt()}
    ]

    # One-time prompt mode
    if "-p" in sys.argv:
        prompt_index = sys.argv.index("-p")
        if prompt_index + 1 >= len(sys.argv):
            print("Error: -p requires a prompt.", file=sys.stderr)
            return 2
        handle_input(
            sys.argv[prompt_index + 1], messages, base_url, api_key, model
        )
        return 1 if LAST_AGENT_ERROR else 0

    # Interactive chat mode
    while True:
        try:
            line = input("> ")
        except EOFError:
            break

        if not line.strip():
            continue

        should_exit = handle_input(
            line, messages, base_url, api_key, model
        )

        if should_exit:
            break

    return 0

if __name__ == "__main__":
    sys.exit(main())
