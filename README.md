# mr-creation-automation

A small Python CLI that drafts a merge / pull request description from your
branch's `git diff` and recent commit messages, using the OpenAI API.

## Setup

1. Install dependencies (a virtualenv is recommended):

   ```
   pip install -r requirements.txt
   ```

2. Copy the example env file and add your OpenAI key:

   ```
   cp .env.example .env
   # then edit .env and set OPENAI_API_KEY
   ```

## Usage

From inside a git repository, on your feature branch:

```
python generate_mr.py
```

The script will:

1. Run `git diff main...HEAD` and `git log --oneline -5`.
2. Send them to the OpenAI API.
3. Print a markdown MR description to your terminal.
4. Copy the same output to your clipboard.

### Options

| Flag             | Description                                            |
| ---------------- | ------------------------------------------------------ |
| `--base <name>`  | Diff against a different base branch (default: `main`) |
| `--model <name>` | Override the OpenAI model                              |
| `--no-clipboard` | Skip copying the output to the clipboard               |

## Requirements

- Python 3.9+
- An OpenAI API key
- On Linux, `pyperclip` needs `xclip` or `xsel` installed for clipboard support.
  Windows and macOS work out of the box.

## Troubleshooting

- **`Error: not inside a git repository`** — `cd` into your project first.
- **`Warning: 'git diff main...HEAD' is empty`** — your branch has no changes
  vs. `main`. Commit something or use `--base` to point at a different branch.
- **`Error: OPENAI_API_KEY is not set`** — create `.env` from `.env.example`
  or export the variable in your shell.
