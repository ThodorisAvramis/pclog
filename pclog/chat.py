"""Chat mode: manage repair jobs in plain language using a local Ollama model."""

import json
import threading
import urllib.error
import urllib.request

if __package__ in (None, ""):
    import db
    import display
else:
    from . import db, display

OLLAMA_URL = "http://localhost:11434"
DEFAULT_MODEL = "qwen3.5:4b"
MAX_MODEL_CALLS = 5    # per user message, so a confused model can't loop forever
MAX_HISTORY = 30       # messages kept, so long chats stay within the context window
MAX_JOBS_SENT = 40     # jobs sent to the model per lookup

SYSTEM_PROMPT = """\
You are pclog, an assistant that keeps repair job records for a PC technician.
Use the tools to log, look up and resolve jobs. Never invent jobs, IDs or details.
- To log a job, call add_job. The issue is the fault. If the user only says a device arrived, leave issue out; pclog will ask for it.
- Write device, issue and notes in the same language the user used. Never translate them.
- Put extra details, such as accessories or customer remarks, in notes, in the user's own words.
- To resolve a job you need its ID. If the user describes the job instead, call list_jobs first. If several jobs match, ask which one.
- The user already sees the jobs that tools return, so do not repeat them. Answer in one or two short sentences.
- To delete, edit or reopen a job, call not_supported. Never add a job instead."""


class ChatError(Exception):
    """A problem talking to Ollama, with a message meant for the user."""


# --- Tools the model can call ---

def _tool(name: str, description: str, properties: dict, required: list) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required,
            },
        },
    }


TOOLS = [
    _tool("add_job", "Log a new repair job.", {
        "device": {"type": "string", "description": "Device name"},
        "issue": {"type": "string", "description": "The fault. Leave out if the user did not say what is wrong"},
        "notes": {"type": "string", "description": "Extra details, copied from the user's own words"},
    }, ["device"]),
    _tool("list_jobs", "Look up jobs. Shows open jobs unless include_resolved is true.", {
        "include_resolved": {"type": "boolean"},
        "search": {"type": "string", "description": "Only jobs containing this text"},
    }, []),
    _tool("view_job", "Show every detail of one job, including notes.", {
        "id": {"type": "integer"},
    }, ["id"]),
    _tool("resolve_job", "Mark an open job as resolved.", {
        "id": {"type": "integer"},
        "notes": {"type": "string", "description": "What fixed it, if the user said"},
    }, ["id"]),
    _tool("not_supported", "Call this when the user wants to delete, edit, rename or reopen a job.", {}, []),
]


def _text(args: dict, key: str) -> str | None:
    """Read an optional text argument, treating blank text as missing."""
    value = args.get(key)
    return (str(value).strip() or None) if value is not None else None


def _job_id(args: dict) -> int:
    try:
        return int(args.get("id"))
    except (TypeError, ValueError):
        raise ValueError("id must be a job number") from None


def _confirm(question: str) -> bool:
    return input(f"{question} [y/N] ").strip().lower() in ("y", "yes")


def _add_job(args: dict) -> tuple[str, bool]:
    device, issue, notes = (_text(args, key) for key in ("device", "issue", "notes"))
    if not device:
        return "Error: device is missing. Ask the user which device it is.", False
    if not issue:
        issue = input(f"What's wrong with the {device}? ").strip()
        if not issue:
            display.print_info("Not saved.")
            return "The user did not say what is wrong. Nothing was saved.", True

    display.print_proposal("New job", {"Device": device, "Issue": issue, "Notes": notes})
    if not _confirm("Save this job?"):
        display.print_info("Not saved.")
        return "The user declined. Nothing was saved.", True

    job_id = db.add_job(device, issue, notes)
    display.print_success(f"Job #{job_id} added — {device}")
    return f"Saved as job #{job_id}.", True


def _list_jobs(args: dict) -> tuple[str, bool]:
    show_all = args.get("include_resolved") is True
    search = _text(args, "search")
    jobs = db.list_jobs(show_all=show_all)
    if search:
        jobs = [
            job for job in jobs
            if search.casefold()
            in f"{job['device']}\n{job['issue']}\n{job['notes'] or ''}".casefold()
        ]
    display.print_jobs_table(jobs, show_all=show_all)

    result = {"count": len(jobs), "jobs": [dict(job) for job in jobs[:MAX_JOBS_SENT]]}
    if len(jobs) > MAX_JOBS_SENT:
        result["note"] = f"Only the newest {MAX_JOBS_SENT} are included here."
    return json.dumps(result, ensure_ascii=False), False


def _view_job(args: dict) -> tuple[str, bool]:
    job_id = _job_id(args)
    job = db.get_job(job_id)
    if job is None:
        return f"Error: job #{job_id} does not exist.", False
    display.print_job_detail(job)
    return json.dumps(dict(job), ensure_ascii=False), False


def _resolve_job(args: dict) -> tuple[str, bool]:
    job_id, notes = _job_id(args), _text(args, "notes")
    job = db.get_job(job_id)
    if job is None:
        return f"Error: job #{job_id} does not exist.", False
    if job["status"] != "open":
        return f"Error: job #{job_id} is already resolved.", False

    display.print_proposal(f"Resolve job #{job_id}", {
        "Device": job["device"], "Issue": job["issue"], "Resolution": notes,
    })
    if not _confirm("Mark as resolved?"):
        display.print_info("Not changed.")
        return "The user declined. The job is still open.", True

    db.resolve_job(job_id, notes)
    display.print_success(f"Job #{job_id} marked as resolved.")
    return f"Job #{job_id} is now resolved.", True


def _not_supported(args: dict) -> tuple[str, bool]:
    display.print_info("pclog can't delete, edit or reopen jobs. Nothing was changed.")
    return "The user was told this is not possible.", True


HANDLERS = {
    "add_job": _add_job,
    "list_jobs": _list_jobs,
    "view_job": _view_job,
    "resolve_job": _resolve_job,
    "not_supported": _not_supported,
}


def run_tool(name: str, args: dict) -> tuple[str, bool]:
    """
    Run one tool call. Returns the result for the model, and whether the
    user has already seen the outcome, so no reply from the model is needed.
    """
    handler = HANDLERS.get(name)
    if handler is None:
        return f"Error: there is no tool called {name}.", False
    try:
        return handler(args if isinstance(args, dict) else {})
    except (ValueError, OverflowError) as exc:
        return f"Error: {exc}", False


# --- Talking to Ollama ---

def _open(path: str, payload: dict | None = None, timeout: int = 600):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        OLLAMA_URL + path, data=data, headers={"Content-Type": "application/json"}
    )
    try:
        return urllib.request.urlopen(request, timeout=timeout)
    except urllib.error.HTTPError as exc:
        try:
            detail = json.load(exc)["error"]
        except (ValueError, KeyError, TypeError):
            detail = str(exc)
        raise ChatError(f"Ollama reported a problem: {detail}") from None
    except OSError:
        raise ChatError(
            "Can't reach Ollama. Start the Ollama app and try again, "
            "or install it from https://ollama.com/download"
        ) from None


def check_model(model: str) -> None:
    """Raise ChatError unless Ollama is running and has the model."""
    with _open("/api/tags", timeout=10) as response:
        installed = {entry["name"] for entry in json.load(response)["models"]}
    if model not in installed and f"{model}:latest" not in installed:
        raise ChatError(
            f"The model {model} isn't installed. Download it with: ollama pull {model}"
        )


def _payload(model: str, messages: list, **options) -> dict:
    return {
        "model": model,
        "messages": messages,
        "tools": TOOLS,
        "think": False,
        "keep_alive": "30m",
        "options": {"num_ctx": 8192, "temperature": 0, **options},
    }


def _warm_up(model: str, messages: list) -> None:
    """Load the model and the fixed prompt ahead of the first message."""
    try:
        with _open("/api/chat", _payload(model, messages, num_predict=1)) as response:
            response.read()
    except (ChatError, OSError):
        pass  # the first real message will report the problem


def ask_model(model: str, messages: list) -> dict:
    """Send the conversation, printing the reply as it arrives. Returns the message."""
    content, tool_calls = "", []
    try:
        with display.thinking() as status:
            with _open("/api/chat", _payload(model, messages)) as response:
                for line in response:
                    chunk = json.loads(line)
                    if "error" in chunk:
                        raise ChatError(f"Ollama reported a problem: {chunk['error']}")
                    message = chunk.get("message", {})
                    tool_calls += message.get("tool_calls") or []
                    text = message.get("content") or ""
                    if not content:
                        text = text.lstrip()
                    if text:
                        status.stop()
                        display.print_chunk(text)
                        content += text
    except (OSError, ValueError) as exc:
        raise ChatError(f"Lost the connection to Ollama: {exc}") from None
    finally:
        if content:
            display.print_chunk("\n")

    reply = {"role": "assistant", "content": content}
    if tool_calls:
        reply["tool_calls"] = tool_calls
    return reply


# --- Conversation ---

def handle_message(model: str, messages: list, text: str) -> None:
    """Answer one user message, running whichever tools the model asks for."""
    messages.append({"role": "user", "content": text})
    for _ in range(MAX_MODEL_CALLS):
        reply = ask_model(model, messages)
        messages.append(reply)
        calls = reply.get("tool_calls", [])
        if not calls:
            if not reply["content"]:
                display.print_info("No answer came back. Try rephrasing that.")
            return

        finished = True
        for call in calls:
            name = call["function"]["name"]
            result, seen = run_tool(name, call["function"].get("arguments"))
            messages.append({"role": "tool", "tool_name": name, "content": result})
            finished = finished and seen
        if finished:
            return
    display.print_info("That took too many steps. Try asking for one thing at a time.")


def trim_history(messages: list) -> None:
    """Drop the oldest turns, keeping the system prompt and starting on a user message."""
    if len(messages) <= MAX_HISTORY:
        return
    start = len(messages) - MAX_HISTORY + 1
    while start < len(messages) and messages[start]["role"] != "user":
        start += 1
    del messages[1:start]


def run(model: str = DEFAULT_MODEL) -> None:
    """Chat until the user leaves."""
    check_model(model)
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    threading.Thread(target=_warm_up, args=(model, list(messages)), daemon=True).start()
    display.print_chat_welcome(model)

    while True:
        try:
            text = input("\nyou> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if not text:
            continue
        if text.lower() in ("exit", "quit", "bye"):
            return

        trim_history(messages)
        turn_start = len(messages)
        try:
            handle_message(model, messages, text)
        except ChatError as exc:
            del messages[turn_start:]
            display.print_error(str(exc))
        except (EOFError, KeyboardInterrupt):
            del messages[turn_start:]
            print()
            display.print_info("Stopped. Type exit to leave.")
