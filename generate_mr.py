#!/usr/bin/env python3
"""Generate a merge/pull request description from git diff and recent commits."""

import argparse
import os
import subprocess
import sys

from dotenv import load_dotenv
from openai import OpenAI, OpenAIError
import pyperclip


TEMPLATE = """## 📝 Description
<!-- Provide a brief description of the purpose of this pull request, and what changes you've implemented. -->

## 🔗 Jira
<!-- Link related issues using GitLab syntax (- https://robustbomgov.atlassian.net/browse/oh-snap-imagine-this-was-legit). -->
-

## 📸 Screenshots
<!-- Attach screenshots or GIFs to show UI changes or important results. -->

## 💡 Changes
<!-- List changes and explain why they were necessary. -->
-
-

## 📝 Notes
<!-- Add any other relevant details. -->
"""


def run_git(args):
    result = subprocess.run(["git", *args], capture_output=True, text=True)
    if result.returncode != 0:
        stderr = (result.stderr or "").strip()
        if "not a git repository" in stderr.lower():
            sys.exit("Error: not inside a git repository. Run this from your project root.")
        sys.exit(f"git {' '.join(args)} failed:\n{stderr}")
    return result.stdout


def build_prompt(branch, commits, diff):
    return f"""You are drafting a merge/pull request description for a developer.

Fill out the template below using the branch name, commits, and diff. Be concise and technical.

Rules:
- Keep every heading, emoji, and HTML comment exactly as written.
- Replace placeholder dashes with real content where you can infer it.
- Description: 1-3 sentences summarizing intent and impact.
- Changes: one bullet per meaningful change, each with a brief rationale.
- Jira: if the branch name or any commit message mentions a key like ABC-123,
  add a bullet linking to https://robustbomgov.atlassian.net/browse/ABC-123.
  Otherwise leave the dash.
- Screenshots: leave empty unless the diff clearly changes UI.
- Notes: add caveats, follow-ups, or migration steps if any; otherwise leave empty.
- Output only the filled markdown. No code fences, no preamble.

Template:
{TEMPLATE}

Branch name:
{branch}
Commits (with full messages):
{commits}
Diff (git diff main...HEAD):
{diff}
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="main", help="Base branch to diff against (default: main)")
    parser.add_argument("--model", default=None, help="Override OpenAI model (default: $OPENAI_MODEL or gpt-4o-mini)")
    parser.add_argument("--no-clipboard", action="store_true", help="Skip copying output to clipboard")
    args = parser.parse_args()

    load_dotenv()
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        sys.exit(
            "Error: OPENAI_API_KEY is not set.\n"
            "Copy .env.example to .env and add your key, or export OPENAI_API_KEY."
        )

    branch = run_git(["rev-parse", "--abbrev-ref", "HEAD"]).strip()
    diff = run_git(["diff", f"{args.base}...HEAD"])
    commits = run_git(["log", f"{args.base}..HEAD", "--format=%s%n%b%n---"])

    if not diff.strip():
        sys.exit(f"Warning: 'git diff {args.base}...HEAD' is empty — nothing to describe.")

    model = args.model or os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    client = OpenAI(api_key=api_key)

    try:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": "You write clear, concise merge request descriptions."},
                {"role": "user", "content": build_prompt(branch, commits, diff)},
            ],
            temperature=0.2,
        )
    except OpenAIError as exc:
        sys.exit(f"OpenAI API error: {exc}")

    output = (response.choices[0].message.content or "").strip()
    print(output)

    if not args.no_clipboard:
        try:
            pyperclip.copy(output)
            print("\n(copied to clipboard)", file=sys.stderr)
        except pyperclip.PyperclipException as exc:
            print(f"\n(clipboard copy failed: {exc})", file=sys.stderr)


if __name__ == "__main__":
    main()
