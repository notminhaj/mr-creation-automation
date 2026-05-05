#!/usr/bin/env python3
"""Generate a merge/pull request description from git diff and recent commits.

Supports OpenAI and GitHub Models as AI providers. Prints the generated
description for GitHub remotes, and additionally creates a merge request via
the GitLab API when the origin remote is on GitLab.
"""

import argparse
import json
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

from dotenv import load_dotenv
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

SYSTEM_PROMPT = "You write clear, concise merge request descriptions."

DEFAULT_OPENAI_MODEL = "gpt-4o-mini"
DEFAULT_GITHUB_MODEL = "openai/gpt-4o-mini"
DEFAULT_GITHUB_MODELS_BASE = "https://models.github.ai/inference"


def run_git(args, *, allow_fail=False):
    result = subprocess.run(["git", *args], capture_output=True, text=True)
    if result.returncode != 0:
        if allow_fail:
            return ""
        stderr = (result.stderr or "").strip()
        if "not a git repository" in stderr.lower():
            sys.exit("Error: not inside a git repository. Run this from your project root.")
        sys.exit(f"git {' '.join(args)} failed:\n{stderr}")
    return result.stdout


def build_prompt(branch, commits, diff, base):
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
Diff (git diff {base}...HEAD):
{diff}
"""


def generate_with_openai(prompt, model, api_key):
    try:
        from openai import OpenAI, OpenAIError
    except ImportError:
        sys.exit(
            "Error: 'openai' package is not installed.\n"
            "Run 'pip install openai' or use --ai-provider github-models."
        )

    client = OpenAI(api_key=api_key)
    try:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            temperature=0.2,
        )
    except OpenAIError as exc:
        sys.exit(f"OpenAI API error: {exc}")

    return response.choices[0].message.content or ""


def _post_json(url, payload, headers, *, error_label):
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Accept": "application/json", **headers},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace") if exc.fp else ""
        sys.exit(f"{error_label} ({exc.code}): {body or exc.reason}")
    except urllib.error.URLError as exc:
        sys.exit(f"{error_label} connection error: {exc.reason}")


def generate_with_github_models(prompt, model, token, base_url):
    url = f"{base_url.rstrip('/')}/chat/completions"
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.2,
    }
    data = _post_json(
        url,
        payload,
        {"Authorization": f"Bearer {token}"},
        error_label="GitHub Models API error",
    )
    try:
        return data["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, TypeError):
        sys.exit(f"GitHub Models API: unexpected response shape: {str(data)[:500]}")


def parse_remote_url(url):
    """Parse a git remote URL into (host, project_path). Returns (None, None) on failure."""
    if not url:
        return None, None
    url = url.strip().rstrip("/")
    if url.endswith(".git"):
        url = url[:-4]
    if "://" not in url and "@" in url and ":" in url:
        # SCP-like SSH form: git@host:group/proj
        host_part, _, path = url.partition(":")
        _, _, host = host_part.partition("@")
        return (host or None), (path or None)
    parsed = urllib.parse.urlparse(url)
    return parsed.hostname, (parsed.path.lstrip("/") or None)


def detect_platform(host):
    if not host:
        return None
    h = host.lower()
    if h == "github.com" or h.endswith(".github.com"):
        return "github"
    if "gitlab" in h:
        return "gitlab"
    return None


def derive_mr_title(base, branch):
    log = run_git(["log", f"{base}..HEAD", "--reverse", "--format=%s"], allow_fail=True)
    first = log.strip().split("\n", 1)[0].strip()
    if first:
        return first
    cleaned = branch.replace("-", " ").replace("_", " ").strip()
    return (cleaned[:1].upper() + cleaned[1:]) if cleaned else (branch or "Merge request")


def create_gitlab_mr(api_base, project_id, token, *, title, description, source_branch, target_branch):
    encoded_id = urllib.parse.quote(str(project_id), safe="")
    url = f"{api_base.rstrip('/')}/projects/{encoded_id}/merge_requests"
    payload = {
        "source_branch": source_branch,
        "target_branch": target_branch,
        "title": title,
        "description": description,
    }
    data = _post_json(
        url,
        payload,
        {"PRIVATE-TOKEN": token},
        error_label="GitLab API error",
    )
    return data.get("web_url") or "(merge request created — URL missing from response)"


def main():
    parser = argparse.ArgumentParser(description="Generate an MR description from git diff and commits.")
    parser.add_argument("--base", default="main", help="Base branch to diff against (default: main)")
    parser.add_argument("--model", default=None, help="Override AI model")
    parser.add_argument("--no-clipboard", action="store_true", help="Skip copying output to clipboard")
    parser.add_argument(
        "--ai-provider",
        choices=["openai", "github-models"],
        default=None,
        help="AI provider (default: $MR_AI_PROVIDER, else 'openai')",
    )
    parser.add_argument(
        "--platform",
        choices=["auto", "github", "gitlab"],
        default="auto",
        help="Git platform (default: auto-detect from origin remote)",
    )
    parser.add_argument(
        "--gitlab-project-id",
        default=None,
        help="GitLab project ID or namespaced path (default: derived from origin URL)",
    )
    parser.add_argument(
        "--gitlab-host",
        default=None,
        help="GitLab host for self-hosted instances (default: from origin URL)",
    )
    parser.add_argument(
        "--target-branch",
        default=None,
        help="Target branch for the GitLab MR (default: same as --base)",
    )
    parser.add_argument("--mr-title", default=None, help="Title for the GitLab merge request")
    parser.add_argument(
        "--no-create",
        action="store_true",
        help="Print description without creating a GitLab MR",
    )
    args = parser.parse_args()

    load_dotenv()

    provider = args.ai_provider or os.getenv("MR_AI_PROVIDER", "openai")
    if provider not in ("openai", "github-models"):
        sys.exit(f"Error: unknown AI provider '{provider}'. Choose 'openai' or 'github-models'.")

    branch = run_git(["rev-parse", "--abbrev-ref", "HEAD"]).strip()
    diff = run_git(["diff", f"{args.base}...HEAD"])
    commits = run_git(["log", f"{args.base}..HEAD", "--format=%s%n%b%n---"])

    if not diff.strip():
        sys.exit(f"Warning: 'git diff {args.base}...HEAD' is empty — nothing to describe.")

    remote_url = run_git(["remote", "get-url", "origin"], allow_fail=True).strip()
    remote_host, remote_path = parse_remote_url(remote_url)

    platform = args.platform
    if platform == "auto":
        platform = detect_platform(remote_host) or "github"

    prompt = build_prompt(branch, commits, diff, args.base)

    if provider == "openai":
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            sys.exit(
                "Error: OPENAI_API_KEY is not set.\n"
                "Copy .env.example to .env and add your key, or export OPENAI_API_KEY.\n"
                "Alternatively, use --ai-provider github-models with GITHUB_TOKEN."
            )
        model = args.model or os.getenv("OPENAI_MODEL", DEFAULT_OPENAI_MODEL)
        output = generate_with_openai(prompt, model, api_key).strip()
    else:
        token = os.getenv("GITHUB_TOKEN")
        if not token:
            sys.exit(
                "Error: GITHUB_TOKEN is not set.\n"
                "Set GITHUB_TOKEN to a token with the 'models' scope to use GitHub Models."
            )
        model = args.model or os.getenv("GITHUB_MODEL", DEFAULT_GITHUB_MODEL)
        base_url = os.getenv("GITHUB_MODELS_BASE_URL", DEFAULT_GITHUB_MODELS_BASE)
        output = generate_with_github_models(prompt, model, token, base_url).strip()

    print(output)

    if not args.no_clipboard:
        try:
            pyperclip.copy(output)
            print("\n(copied to clipboard)", file=sys.stderr)
        except pyperclip.PyperclipException as exc:
            print(f"\n(clipboard copy failed: {exc})", file=sys.stderr)

    if platform == "gitlab" and not args.no_create:
        gitlab_token = os.getenv("GITLAB_TOKEN")
        if not gitlab_token:
            sys.exit(
                "\nError: GITLAB_TOKEN is not set.\n"
                "Set GITLAB_TOKEN to create the merge request, or pass --no-create."
            )

        host = args.gitlab_host or remote_host
        project_id = args.gitlab_project_id or remote_path
        if not host:
            sys.exit("\nError: could not determine GitLab host. Use --gitlab-host.")
        if not project_id:
            sys.exit("\nError: could not determine GitLab project. Use --gitlab-project-id.")

        api_base = f"https://{host}/api/v4"
        title = args.mr_title or derive_mr_title(args.base, branch)
        target = args.target_branch or args.base

        print(f"\nCreating merge request on {host}...", file=sys.stderr)
        mr_url = create_gitlab_mr(
            api_base=api_base,
            project_id=project_id,
            token=gitlab_token,
            title=title,
            description=output,
            source_branch=branch,
            target_branch=target,
        )
        print(f"\nMerge request: {mr_url}")


if __name__ == "__main__":
    main()
