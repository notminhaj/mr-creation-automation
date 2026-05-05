# mr-creation-automation

A small Python CLI that drafts a merge / pull request description from your
branch's `git diff` and recent commit messages. Supports both OpenAI and
GitHub Models as AI providers, and can auto-create merge requests on GitLab.

## Setup

1. Install dependencies (a virtualenv is recommended):

   ```
   pip install -r requirements.txt
   ```

   The `openai` package is only required when using the OpenAI provider
   (the default). If you only plan to use GitHub Models, you can skip it
   — the GitHub Models path uses the Python standard library.

2. Copy the example env file and fill in the values you need:

   ```
   cp .env.example .env
   ```

   At minimum, set one of:
   - `OPENAI_API_KEY` (for the default OpenAI provider), or
   - `GITHUB_TOKEN` together with `MR_AI_PROVIDER=github-models` (or
     `--ai-provider github-models`) to use GitHub Models.

   To create merge requests on GitLab, also set `GITLAB_TOKEN`.

## Usage

From inside a git repository, on your feature branch:

```
python generate_mr.py
```

The script will:

1. Run `git diff <base>...HEAD` and `git log <base>..HEAD` to gather context.
2. Send them to the configured AI provider (OpenAI by default).
3. Print the markdown MR description and copy it to your clipboard.
4. If `origin` points at GitLab, also create a merge request via the GitLab
   API and print the MR URL.

### Options

| Flag                                   | Description                                                            |
| -------------------------------------- | ---------------------------------------------------------------------- |
| `--base <name>`                        | Diff against a different base branch (default: `main`)                 |
| `--model <name>`                       | Override the AI model                                                  |
| `--no-clipboard`                       | Skip copying the output to the clipboard                               |
| `--ai-provider {openai,github-models}` | Pick the AI provider (default: `$MR_AI_PROVIDER`, else `openai`)       |
| `--platform {auto,github,gitlab}`      | Override platform detection (default: auto-detect from `origin`)       |
| `--gitlab-project-id <id>`             | GitLab project ID or namespaced path (default: derived from origin)    |
| `--gitlab-host <host>`                 | GitLab host for self-hosted instances (default: from origin URL)       |
| `--target-branch <name>`               | Target branch for the GitLab MR (default: same as `--base`)            |
| `--mr-title <title>`                   | Title for the GitLab merge request (default: first commit subject)     |
| `--no-create`                          | Print description without creating a GitLab MR                         |

### AI Providers

#### OpenAI (default)

Set `OPENAI_API_KEY`. Optionally override the model with `OPENAI_MODEL` or
`--model`.

#### GitHub Models

Set `GITHUB_TOKEN` to a token with the `models` scope (fine-grained PAT) or
an equivalently-scoped classic PAT. Then run with `--ai-provider github-models`,
or set `MR_AI_PROVIDER=github-models` in your environment.

Optional env overrides: `GITHUB_MODEL` (defaults to `openai/gpt-4o-mini`) and
`GITHUB_MODELS_BASE_URL` (defaults to `https://models.github.ai/inference`).

### Platforms

The platform is auto-detected from the `origin` remote URL.

#### GitHub

Prints the generated description to stdout and (by default) copies it to
your clipboard. You then create the PR yourself in the GitHub UI.

#### GitLab

In addition to printing the description, the script creates a merge request
via the GitLab API. Set `GITLAB_TOKEN` to a personal access token with the
`api` scope. The host and project path are derived from the `origin` remote
URL by default; override with `--gitlab-host` and `--gitlab-project-id`.

To skip MR creation and just print the description, pass `--no-create`.

## Requirements

- Python 3.9+
- An `OPENAI_API_KEY` (default provider) or a `GITHUB_TOKEN` (for GitHub Models)
- A `GITLAB_TOKEN` to auto-create MRs on GitLab
- On Linux, `pyperclip` needs `xclip` or `xsel` installed for clipboard support.
  Windows and macOS work out of the box.

## Troubleshooting

- **`Error: not inside a git repository`** — `cd` into your project first.
- **`Warning: 'git diff <base>...HEAD' is empty`** — your branch has no
  changes vs. the base. Commit something or use `--base` to point at a
  different branch.
- **`Error: OPENAI_API_KEY is not set`** — set `OPENAI_API_KEY` in `.env`,
  or switch to GitHub Models with `--ai-provider github-models`.
- **`Error: GITHUB_TOKEN is not set`** — needed when using
  `--ai-provider github-models`. Generate a token with the `models` scope at
  https://github.com/settings/tokens.
- **`Error: GITLAB_TOKEN is not set`** — needed to create merge requests on
  GitLab. Pass `--no-create` to skip MR creation, or generate a PAT with the
  `api` scope.
- **`GitLab API error (404)`** — verify the project ID/path
  (`--gitlab-project-id`) and that your token has access to it.
