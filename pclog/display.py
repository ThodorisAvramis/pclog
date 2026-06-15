from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text
from rich import box

console = Console()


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

    table.add_column("ID",     style="dim",         width=4,  justify="right")
    table.add_column("Device", style="bold white",  min_width=22)
    table.add_column("Issue",                       min_width=30)
    table.add_column("Status",                      width=12)
    table.add_column("Created",style="dim",         width=16)

    for job in jobs:
        table.add_row(
            str(job["id"]),
            job["device"],
            job["issue"],
            _status_badge(job["status"]),
            job["created_at"],
        )

    console.print()
    console.print(table)
    console.print()


def print_job_detail(job) -> None:
    """Print a detailed panel for a single job."""
    status = _status_badge(job["status"])

    lines = []
    lines.append(f"[bold cyan]Device:[/bold cyan]  {job['device']}")
    lines.append(f"[bold cyan]Issue:[/bold cyan]   {job['issue']}")
    lines.append(f"[bold cyan]Status:[/bold cyan]  {status.plain}")
    lines.append(f"[bold cyan]Created:[/bold cyan] {job['created_at']}")

    if job["resolved_at"]:
        lines.append(f"[bold cyan]Resolved:[/bold cyan] {job['resolved_at']}")

    if job["notes"]:
        lines.append(f"\n[bold cyan]Notes:[/bold cyan]\n  {job['notes']}")

    content = "\n".join(lines)

    panel_style = "green" if job["status"] == "open" else "dim"
    console.print()
    console.print(Panel(
        content,
        title=f"[bold]Job #{job['id']}[/bold]",
        border_style=panel_style,
        padding=(1, 2),
    ))
    console.print()


def print_success(message: str) -> None:
    console.print(f"[bold green]✔[/bold green]  {message}")


def print_error(message: str) -> None:
    console.print(f"[bold red]✖[/bold red]  {message}")


def print_info(message: str) -> None:
    console.print(f"[bold cyan]ℹ[/bold cyan]  {message}")
