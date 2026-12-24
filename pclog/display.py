from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text
from rich import box

console = Console()
error_console = Console(stderr=True)


def _status_badge(status: str) -> Text:
    """Return a colored status label."""
    if status == "open":
        return Text("● OPEN", style="bold green")
    return Text("✔ RESOLVED", style="bold dim")


def print_jobs_table(jobs: list, show_all: bool = False) -> None:
    """Print a summary table of jobs."""
    if not jobs:
        label = "all jobs" if show_all else "open jobs"
        console.print(f"[dim]No {label} found.[/dim]")
        return

    title = "All Repair Jobs" if show_all else "Open Repair Jobs"
    table = Table(
        title=title,
        box=box.ROUNDED,
        show_lines=True,
        header_style="bold cyan",
        title_style="bold white",
    )

    table.add_column("ID",     style="dim",         min_width=4, justify="right")
    table.add_column("Device", style="bold white",  min_width=12)
    table.add_column("Issue",                       min_width=14)
    table.add_column("Status",                      width=12)
    table.add_column("Created",style="dim",         width=16)

    for job in jobs:
        table.add_row(
            str(job["id"]),
            Text(job["device"]),
            Text(job["issue"]),
            _status_badge(job["status"]),
            job["created_at"],
        )

    console.print()
    console.print(table)
    console.print()


def print_job_detail(job) -> None:
    """Print a detailed panel for a single job."""
    # Build with Text, not markup strings, so brackets in user input print as typed.
    label = "bold cyan"
    content = Text()
    content.append("Device:   ", label).append(job["device"])
    content.append("\nIssue:    ", label).append(job["issue"])
    content.append("\nStatus:   ", label).append_text(_status_badge(job["status"]))
    content.append("\nCreated:  ", label).append(job["created_at"])

    if job["resolved_at"]:
        content.append("\nResolved: ", label).append(job["resolved_at"])

    if job["notes"]:
        content.append("\n\nNotes:", label)
        for line in job["notes"].splitlines():
            content.append(f"\n  {line}")

    panel_style = "green" if job["status"] == "open" else "dim"
    console.print()
    console.print(Panel(
        content,
        title=f"[bold]Job #{job['id']}[/bold]",
        border_style=panel_style,
        padding=(1, 2),
    ))
    console.print()


def _message(icon: str, style: str, message: str) -> Text:
    return Text.assemble((icon, style), "  ", message)


def print_success(message: str) -> None:
    console.print(_message("✔", "bold green", message))


def print_error(message: str) -> None:
    error_console.print(_message("✖", "bold red", message))


def print_info(message: str) -> None:
    console.print(_message("ℹ", "bold cyan", message))


def print_proposal(title: str, fields: dict) -> None:
    """Show what is about to be saved. Empty fields are left out."""
    content = Text()
    for label, value in fields.items():
        if value:
            content.append(f"{label}: ", "bold cyan").append(f"{value}\n")
    content.rstrip()
    console.print(Panel(content, title=Text(title), border_style="yellow", padding=(0, 2)))


def print_chat_welcome(model: str) -> None:
    console.print(Text.assemble(("pclog chat", "bold cyan"), f"  ({model}, running on this PC)"))
    console.print(Text('Try: "Dell Latitude 5490 came in, no POST" or "what\'s open?"', "dim"))
    console.print(Text("Ctrl+C stops a reply. Type exit to leave.", "dim"))


def thinking():
    """A spinner to show while waiting for the model."""
    return console.status(Text("Thinking…", "dim"), spinner="line")


def print_chunk(text: str) -> None:
    """Print part of a streamed reply exactly as received."""
    console.out(text, end="", highlight=False)
