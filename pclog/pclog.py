import argparse
import sqlite3
import sys

if __package__ in (None, ""):
    import chat
    import db
    import display
else:
    from . import chat, db, display


def cmd_add(args):
    db.init_db()
    job_id = db.add_job(args.device, args.issue, args.notes)
    display.print_success(f"Job #{job_id} added — {args.device}")


def cmd_list(args):
    db.init_db()
    jobs = db.list_jobs(show_all=args.all)
    display.print_jobs_table(jobs, show_all=args.all)


def cmd_view(args):
    db.init_db()
    job = db.get_job(args.id)
    if job is None:
        display.print_error(f"Job #{args.id} not found.")
        sys.exit(1)
    display.print_job_detail(job)


def cmd_resolve(args):
    db.init_db()
    ok = db.resolve_job(args.id, args.notes)
    if ok:
        display.print_success(f"Job #{args.id} marked as resolved.")
    else:
        display.print_error(f"Job #{args.id} not found or already resolved.")
        sys.exit(1)


def cmd_export(args):
    db.init_db()
    count = db.export_to_csv(args.file)
    if count == 0:
        display.print_info("No jobs to export.")
    else:
        display.print_success(f"Exported {count} job(s) to {args.file}")


def cmd_chat(args):
    db.init_db()
    chat.run(args.model)


def non_blank(value: str) -> str:
    """argparse type: strip whitespace and reject empty text."""
    value = value.strip()
    if not value:
        raise argparse.ArgumentTypeError("must not be blank")
    return value


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pclog",
        description="PC repair job tracker — log, view, and resolve repair jobs.",
    )
    sub = parser.add_subparsers(dest="command", metavar="COMMAND")
    sub.required = True

    # --- add ---
    p_add = sub.add_parser("add", help="Add a new repair job")
    p_add.add_argument("device", type=non_blank, help='Device name, e.g. "Dell Latitude 5490"')
    p_add.add_argument("issue",  type=non_blank, help='Issue description, e.g. "No POST"')
    p_add.add_argument("-n", "--notes", default=None, help="Optional notes")
    p_add.set_defaults(func=cmd_add)

    # --- list ---
    p_list = sub.add_parser("list", help="List repair jobs")
    p_list.add_argument(
        "-a", "--all",
        action="store_true",
        help="Show all jobs including resolved ones",
    )
    p_list.set_defaults(func=cmd_list)

    # --- view ---
    p_view = sub.add_parser("view", help="Show full details of a job")
    p_view.add_argument("id", type=int, help="Job ID")
    p_view.set_defaults(func=cmd_view)

    # --- resolve ---
    p_resolve = sub.add_parser("resolve", help="Mark a job as resolved")
    p_resolve.add_argument("id", type=int, help="Job ID")
    p_resolve.add_argument("-n", "--notes", default=None, help="Resolution notes (added after any intake notes)")
    p_resolve.set_defaults(func=cmd_resolve)

    # --- export ---
    p_export = sub.add_parser("export", help="Export all jobs to a CSV file")
    p_export.add_argument("file", help="Output file path, e.g. jobs.csv")
    p_export.set_defaults(func=cmd_export)

    # --- chat ---
    p_chat = sub.add_parser("chat", help="Manage jobs by chatting with a local AI model")
    p_chat.add_argument(
        "-m", "--model",
        default=chat.DEFAULT_MODEL,
        help="Ollama model to use (default: %(default)s)",
    )
    p_chat.set_defaults(func=cmd_chat)

    return parser


def main(argv=None):
    # Consoles and pipes using a legacy code page can't encode symbols like ✔.
    # Print a placeholder for those instead of crashing.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")

    args = build_parser().parse_args(argv)
    try:
        args.func(args)
    except (OSError, sqlite3.Error, chat.ChatError) as exc:
        display.print_error(str(exc))
        sys.exit(1)


if __name__ == "__main__":
    main()
