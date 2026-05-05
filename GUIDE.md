# Setup Guide: GitLab + GitHub Models

This guide walks through configuring `mr-creation-automation` to:

1. Auto-create merge requests on **GitLab**, and
2. Generate descriptions using the **GitHub Models** API (the public,
   token-authenticated API that exposes Copilot-class models like
   `openai/gpt-4o-mini`, `openai/gpt-4o`, Llama, Phi, etc.).

> **A note on naming.** GitHub's Copilot Chat API is an internal endpoint
> tied to a Copilot subscription and is not intended for general use.
> The supported public path is the **GitHub Models** API
> (`https://models.github.ai/inference`), which is OpenAI-compatible and
> authenticated with a `GITHUB_TOKEN`. This script targets that API.

---

## 1. Prerequisites

- Python 3.9+
- A clone of this repo and dependencies installed:
  ```
  pip install -r requirements.txt
  ```
- A feature branch with at least one commit ahead of your base branch
  (default `main`).

---

## 2. Set up GitHub Models (AI provider)

### 2a. Create a token

1. Go to **GitHub → Settings → Developer settings → Personal access tokens**.
2. Choose **Fine-grained tokens → Generate new token**.
3. Resource owner: your user (or an org with Models access enabled).
4. Repository access: any (Models tokens don't need repo access).
5. **Permissions → Account permissions → Models: Read-only.**
6. Generate and copy the token. It looks like `github_pat_…`.

Classic PATs also work — give them the equivalent scope.

### 2b. Configure the env

In your `.env`:

```
MR_AI_PROVIDER=github-models
GITHUB_TOKEN=github_pat_xxxxxxxxxxxxxxxxxxxx

# Optional — defaults shown
# GITHUB_MODEL=openai/gpt-4o-mini
# GITHUB_MODELS_BASE_URL=https://models.github.ai/inference
```

You can leave `OPENAI_API_KEY` unset; the `openai` Python package is loaded
lazily and is not required when `MR_AI_PROVIDER=github-models`.

### 2c. Pick a model

Common model identifiers on GitHub Models follow `<publisher>/<model>`:

| Model id                       | Notes                              |
| ------------------------------ | ---------------------------------- |
| `openai/gpt-4o-mini` (default) | Fast, cheap, fine for MR drafts    |
| `openai/gpt-4o`                | Higher quality, slower             |
| `meta/Llama-3.3-70B-Instruct`  | Open-weights option                |
| `microsoft/Phi-3.5-mini-instruct` | Small, fast                     |

Set with `GITHUB_MODEL=...` or `--model ...`. Browse the full catalog at
<https://github.com/marketplace/models>.

### 2d. Smoke test

On a feature branch with diff vs. `main`:

```
python generate_mr.py --ai-provider github-models --no-create
```

You should see a markdown MR description printed and copied to your clipboard.
`--no-create` ensures the script will not try to call any platform API even
if you happen to be on a GitLab remote.

---

## 3. Set up GitLab (MR creation)

### 3a. Create a token

1. Go to **GitLab → User Settings → Access Tokens** (or the project-level
   "Project Access Tokens" if you prefer scoping per project).
2. Name it something like `mr-automation`, set an expiry.
3. **Scopes: `api`** (this is the only scope needed; `read_api` is not
   sufficient because creating an MR is a write).
4. Create and copy the token. It looks like `glpat-…`.

### 3b. Configure the env

Append to your `.env`:

```
GITLAB_TOKEN=glpat-xxxxxxxxxxxxxxxxxxxx
```

### 3c. How the project is identified

When the `origin` remote points at a GitLab host, the script:

- Parses the remote URL to extract `<host>` and `<group>/<project>` path.
- Builds the API base as `https://<host>/api/v4`.
- URL-encodes the namespaced path and uses it as the project id
  (`POST /api/v4/projects/<encoded>/merge_requests`).

This works for both forms:

```
git@gitlab.com:my-group/my-project.git
https://gitlab.example.com/my-group/sub-group/my-project.git
```

If your origin is hosted on a domain without `gitlab` in the hostname (e.g.
`https://git.example.com/...`), pass `--platform gitlab` explicitly.

If auto-detection picks the wrong project id, override:

```
--gitlab-project-id my-group/my-project
# or numeric:
--gitlab-project-id 12345
# self-hosted with a custom host:
--gitlab-host gitlab.internal.corp --gitlab-project-id team/service
```

### 3d. First merge request

From your feature branch, **after pushing it to GitLab**:

```
git push -u origin HEAD
python generate_mr.py
```

The script will:

1. Diff `main...HEAD` and feed it to GitHub Models.
2. Print the generated description and copy it to your clipboard.
3. POST to GitLab to create an MR with:
   - `source_branch` = current branch
   - `target_branch` = `--base` (default `main`) — override with `--target-branch`
   - `title` = first commit subject — override with `--mr-title "..."`
   - `description` = the AI-generated markdown
4. Print the MR URL on success.

> If you forget to push first, GitLab returns `400` with a message about
> the source branch not existing. Push, then re-run.

---

## 4. End-to-end example

`.env`:

```
MR_AI_PROVIDER=github-models
GITHUB_TOKEN=github_pat_xxxxxxxxxxxx
GITHUB_MODEL=openai/gpt-4o
GITLAB_TOKEN=glpat-xxxxxxxxxxxxxxxx
```

Workflow on a feature branch:

```
git checkout -b feature/ABC-123-add-login
# ... make commits ...
git push -u origin HEAD
python generate_mr.py --mr-title "Add SSO login flow" --target-branch develop
```

Output:

```
## 📝 Description
Adds SAML-based single sign-on for the customer portal...

...

(copied to clipboard)
Creating merge request on gitlab.com...

Merge request: https://gitlab.com/my-group/my-project/-/merge_requests/42
```

---

## 5. Useful flag combinations

| Goal                                              | Command                                                    |
| ------------------------------------------------- | ---------------------------------------------------------- |
| Just preview the description, don't create the MR | `python generate_mr.py --no-create`                        |
| Diff against a non-`main` base                    | `python generate_mr.py --base develop`                     |
| Force the AI provider for one run                 | `python generate_mr.py --ai-provider github-models`        |
| Override a misdetected platform                   | `python generate_mr.py --platform gitlab`                  |
| Self-hosted GitLab on a non-obvious host          | `--gitlab-host git.corp.local --gitlab-project-id team/x`  |

---

## 6. Troubleshooting

| Symptom                                                  | Likely cause / fix                                                                                          |
| -------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------- |
| `Error: GITHUB_TOKEN is not set`                         | You set `--ai-provider github-models` (or `MR_AI_PROVIDER=...`) but didn't add `GITHUB_TOKEN` to `.env`.    |
| `GitHub Models API error (401)`                          | Token missing the **Models: Read-only** permission, expired, or for a user without Models access.           |
| `GitHub Models API error (404)` on `/chat/completions`   | Wrong model id (must be `<publisher>/<model>`) or wrong base URL — try the default `models.github.ai/inference`. |
| `GitLab API error (401)`                                 | `GITLAB_TOKEN` missing or lacks `api` scope (`read_api` is not enough).                                     |
| `GitLab API error (404)` on the project URL              | Project path/id wrong, or the token has no access to that project. Try `--gitlab-project-id <numeric-id>`. |
| `GitLab API error (409)` "Another open merge request..." | An MR already exists for this source/target pair. Close it or update it manually.                          |
| Auto-detection picked GitHub on a self-hosted GitLab     | Add `--platform gitlab --gitlab-host <host>` (and `--gitlab-project-id` if needed).                        |
| `Warning: 'git diff main...HEAD' is empty`               | No changes vs. base. Commit something or pass `--base`.                                                     |

---

## 7. Security notes

- Treat `GITHUB_TOKEN` and `GITLAB_TOKEN` like passwords. They live in `.env`,
  which is `.gitignore`d — keep it that way.
- Use **fine-grained / project-scoped tokens with short expirations** where
  possible. The Models token only needs `Models: Read-only`; the GitLab token
  only needs `api`. Don't reuse tokens that have broader scopes.
- The script never logs tokens, but error bodies from the APIs are printed
  verbatim — review CI logs before sharing them.
