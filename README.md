# pclog 🔧

A command-line repair job tracker for PC technicians. Log devices, describe issues, track resolution, and export your job history — all from the terminal, with no internet connection required.

Built with Python, SQLite, and [Rich](https://github.com/Textualize/rich).

---

## Table of Contents

- [Features](#features)
- [Requirements](#requirements)
- [Installation](#installation)
- [Usage](#usage)
  - [Add a job](#add-a-job)
  - [List jobs](#list-jobs)
  - [View a job](#view-a-job)
  - [Resolve a job](#resolve-a-job)
  - [Export to CSV](#export-to-csv)
  - [Chat mode](#chat-mode)
- [Project Structure](#project-structure)
- [Data Storage](#data-storage)
- [Example Workflow](#example-workflow)
- [License](#license)

---

## Features

- **Add repair jobs** with device name, issue description, and optional intake notes
- **List open jobs** at a glance in a color-coded table
- **View full details** of any job in a formatted panel
- **Resolve jobs** and attach resolution notes
- **Export** the full job history to CSV for reporting or archiving
- **Chat mode** to manage jobs in plain language with a local AI model (optional)
- **Persistent local storage** via SQLite — no server, no account, no sync required
- **Clean terminal UI** powered by Rich, with colored status badges and bordered panels

---

## Requirements

- Python 3.10 or higher
- pip
- [Ollama](https://ollama.com), only for [chat mode](#chat-mode)

---

## Installation

Install the latest version straight from GitHub (requires [Git](https://git-scm.com)):

```bash
pip install git+https://github.com/ThodorisAvramis/pclog.git
```

To update later:

```bash
pip install --force-reinstall --no-deps git+https://github.com/ThodorisAvramis/pclog.git
```

> **Warning:** Do not run `pip install pclog`. That installs an unrelated package with the same name from PyPI. If you already did, run `pip uninstall pclog` first.

### Install from a local copy

**1. Clone the repository:**

```bash
git clone https://github.com/ThodorisAvramis/pclog.git
cd pclog
```

**2. (Recommended) Create and activate a virtual environment:**

```bash
python3 -m venv venv
source venv/bin/activate        # Linux / macOS
venv\Scripts\activate           # Windows
```

**3. Install pclog and its dependencies:**

```bash
pip install .
```

**4. Run it:**

```bash
pclog --help
```

To run it without installing, use `pip install -r pclog/requirements.txt` and then `python pclog/pclog.py --help`.

---

## Usage

All commands follow this pattern:

```
pclog COMMAND [arguments] [options]
```

---

### Add a job

```bash
pclog add "DEVICE" "ISSUE"
```

| Argument | Description |
|---|---|
| `DEVICE` | Name of the device (e.g. `"Dell Latitude 5490"`) |
| `ISSUE` | Short description of the problem |
| `-n`, `--notes` | Optional intake notes |

**Examples:**

```bash
pclog add "Dell Latitude 5490" "No POST, stuck at BIOS screen"

pclog add "Canon PIXMA MG3650" "Streaking on all prints" -n "Customer says it started after refill ink"

pclog add "HP OfficeJet Pro 8130e" "Cannot connect to Wi-Fi" --notes "Tried WPS reset, no luck"
```

**Output:**
```
✔  Job #1 added — Dell Latitude 5490
```

---

### List jobs

```bash
pclog list
```

By default, only **open** jobs are shown. Use `--all` to include resolved ones.

| Option | Description |
|---|---|
| `-a`, `--all` | Show all jobs including resolved |

**Examples:**

```bash
pclog list          # open jobs only
pclog list --all    # full history
```

**Output:**
```
╭──────┬────────────────────────┬───────────────────────────────┬────────────┬──────────────────╮
│   ID │ Device                 │ Issue                         │ Status     │ Created          │
├──────┼────────────────────────┼───────────────────────────────┼────────────┼──────────────────┤
│    3 │ HP OfficeJet Pro 8130e │ Cannot connect to Wi-Fi       │ ● OPEN     │ 2026-06-15 09:07 │
│    1 │ Dell Latitude 5490     │ No POST, stuck at BIOS screen │ ● OPEN     │ 2026-06-15 09:07 │
╰──────┴────────────────────────┴───────────────────────────────┴────────────┴──────────────────╯
```

---

### View a job

```bash
pclog view ID
```

Shows all fields for a single job, including notes and resolution timestamp if applicable.

**Example:**

```bash
pclog view 2
```

**Output:**
```
╭──────────────────────────── Job #2 ─────────────────────────────╮
│                                                                  │
│  Device:   Canon PIXMA MG3650                                    │
│  Issue:    Streaking on all prints                               │
│  Status:   ✔ RESOLVED                                            │
│  Created:  2026-06-15 09:07                                      │
│  Resolved: 2026-06-15 11:43                                      │
│                                                                  │
│  Notes:                                                          │
│    Resolution: Replaced ink cartridge, fixed                     │
│                                                                  │
╰──────────────────────────────────────────────────────────────────╯
```

---

### Resolve a job

```bash
pclog resolve ID
```

Marks a job as resolved and records the timestamp. Optionally attach a note describing the fix.

| Argument | Description |
|---|---|
| `ID` | Job ID to resolve |
| `-n`, `--notes` | Optional resolution notes (added after any intake notes) |

**Examples:**

```bash
pclog resolve 2

pclog resolve 2 -n "Replaced ink cartridge, issue resolved"
```

**Output:**
```
✔  Job #2 marked as resolved.
```

Attempting to resolve an already-resolved job or a non-existent ID will return an error and exit with code `1`.

---

### Export to CSV

```bash
pclog export FILE
```

Exports the full job history (all statuses) to a CSV file. Useful for handing off reports or keeping external records.

**Example:**

```bash
pclog export jobs.csv
pclog export ~/Desktop/june_jobs.csv
```

**Output:**
```
✔  Exported 3 job(s) to jobs.csv
```

The CSV includes all fields: `id`, `device`, `issue`, `status`, `notes`, `created_at`, `resolved_at`. It is saved as UTF-8 with a byte order mark so Excel displays non-English text correctly.

---

### Chat mode

```bash
pclog chat
```

Manage jobs in plain language instead of typing commands. Chat mode uses [Ollama](https://ollama.com) to run an AI model on your own PC, so job details never leave it.

**Setup (once):** install Ollama from [ollama.com/download](https://ollama.com/download), then download the default model (about 3.5 GB):

```bash
ollama pull qwen3.5:4b
```

**Things you can type:**

```
Got a Dell Latitude 5490 in, no POST. Customer left the charger.
what's open?
the canon is fixed, replaced the ink cartridge
```

- pclog shows what it is about to save and only saves it if you answer `y`. Check the details, because the model can reword or misread things.
- Chat can add, list, view and resolve jobs. It uses the same database as the other commands.
- Without a dedicated graphics card, the first reply can take a minute or so and later ones 10 to 30 seconds.
- `-m, --model` picks another Ollama model that supports tools, e.g. `pclog chat -m qwen3.5:2b`.

---

## Project Structure

```
pclog/
├── pclog/
│   ├── pclog.py          # CLI entry point — argument parsing and command dispatch
│   ├── chat.py           # Chat mode — talks to Ollama and runs the actions it asks for
│   ├── db.py             # Database layer — all SQLite read/write operations
│   ├── display.py        # Display layer — Rich-formatted tables, panels, and feedback
│   └── requirements.txt  # Python dependencies
├── tests/
│   ├── test_chat.py
│   └── test_pclog.py
├── pyproject.toml        # Package metadata and the `pclog` command
├── LICENSE
└── README.md
```

The project is intentionally split into three layers so each file has a single responsibility:

- `db.py` knows nothing about the terminal — it only talks to SQLite
- `display.py` knows nothing about the database — it only formats and prints
- `pclog.py` wires them together and handles user input

This makes it easy to extend: swapping out the UI (e.g. adding a web frontend) only touches `display.py`, and changing the storage backend only touches `db.py`.

Run the tests with:

```bash
python -m unittest discover tests
```

---

## Data Storage

The database is stored at:

```
~/.pclog/jobs.db
```

This is a standard SQLite file. It is created automatically on first run. You can inspect it directly with any SQLite client:

```bash
sqlite3 ~/.pclog/jobs.db "SELECT * FROM jobs;"
```

To reset all data:

```bash
rm ~/.pclog/jobs.db
```

---

## Example Workflow

A typical day at the shop:

```bash
# Morning — log incoming devices
pclog add "Lenovo ThinkPad E14" "Keyboard not responding after liquid spill"
pclog add "HP ProDesk 600 G6" "Won't boot, no display output"
pclog add "Brother MFC-L2710DW" "Paper jam error, tray empty" -n "Customer says it jams every 10 pages"

# Check what's open
pclog list

# Look at the details of job 2 before starting work
pclog view 2

# End of day — mark completed jobs as resolved
pclog resolve 1 -n "Cleaned contacts, replaced keycap membrane"
pclog resolve 3 -n "Cleared jam, realigned paper guides"

# Export the week's log
pclog export week_june_15.csv
```

---

## License

MIT License. See [LICENSE](LICENSE) for details
