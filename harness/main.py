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
    }
]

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
    body = {
        "model": model,
        "messages": messages,
        "tools": tools
    }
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

def read_file(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError as e:
        return f"Error: {e}"


def execute_tool(name, arguments_json):
    arguments = json.loads(arguments_json)

    if name == "read_file":
        return read_file(arguments["path"])

    return f"Error: Unknown tool: {name}"


def main():
    # Look for .env in the current folder, then in the folder above this file
    # (the repo root), so it is found even when you run the harness elsewhere.
    load_dotenv(".env")
    load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env"))
    base_url = os.environ.get("LLM_BASE_URL", "")
    api_key = os.environ.get("LLM_API_KEY", "")
    model = os.environ.get("LLM_MODEL", "")

    if not base_url or not model:
        print("Error: please set LLM_BASE_URL and LLM_MODEL (see .env.example).", file=sys.stderr)
        return 1

    # TODO(phase 0): read the prompt from the command line:  python main.py -p "your prompt"
    #                (look at sys.argv)
    if len(sys.argv) > 2 and sys.argv[1] == "-p":
        prompt = sys.argv[2]
    else:
        prompt = "Say hello in one short sentence."

    # A conversation is just a list of messages. Each has a role and some content.
    messages = [
        {"role": "user", "content": prompt},
    ]

    data = call_llm(base_url, api_key, model, messages, TOOLS)

    # The response looks like:
    # {
    #   "choices": [ { "message": { "role": "assistant", "content": "Hello!" }, "finish_reason": "stop" } ],
    #   "usage":   { "prompt_tokens": 12, "completion_tokens": 3, "total_tokens": 15 }
    # }
    if data is None:
        return 1
    
    message = data["choices"][0]["message"]

    if message.get("tool_calls"):
        messages.append({
            "role": "assistant",
            "content": message.get("content"),
            "tool_calls": message["tool_calls"]
        })

        for tool_call in message["tool_calls"]:
            tool_name = tool_call["function"]["name"]
            arguments_json = tool_call["function"]["arguments"]

            print(f"Executing tool: {tool_name}", file=sys.stderr)

            result = execute_tool(tool_name, arguments_json)

        messages.append({
            "role": "tool",
            "tool_call_id": tool_call["id"],
            "content": result
        })

        data = call_llm(base_url, api_key, model, messages, TOOLS)

        if data is None:
            return 1

        message = data["choices"][0]["message"]

    reply = message.get("content", "")
    print(reply)

    usage = data.get("usage", {})
    prompt_tokens = usage.get("prompt_tokens", 0)
    completion_tokens = usage.get("completion_tokens", 0)
    print(f"[tokens: {prompt_tokens} in, {completion_tokens} out]", file=sys.stderr)

    # TODO(phase 0): print the token usage (data["usage"]) to stderr, so it does
    #                not mix with the answer on stdout.
    return 0


if __name__ == "__main__":
    sys.exit(main())
