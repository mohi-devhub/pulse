# /pulse

A Claude Code skill that searches X (Twitter) for mentions of a project, product, or
general topic, classifies them (problem raised / suggestion / praise / question /
noise / spam), enriches them with author follower/verification data, and writes a
markdown digest so feedback buried in reply threads doesn't get missed. Works equally
well for tracking an open-source repo's feedback or just keeping an eye on chatter
about a topic — nothing in the config assumes "software."

It's read-only end to end: `/pulse` never posts, replies, likes, or writes anything to
X. Bring your own X developer app and API access — this repo has no credentials or
project data baked in.

**Prerequisites**: [Claude Code](https://claude.com/claude-code), Python 3 (standard
library only, no dependencies to install), and an X developer account. X's API has no
free tier as of Feb 2026 — new accounts use pay-per-use billing (~$0.005 per post
read). A single `/pulse` run reads on the order of ~100-150 posts total (search results
plus author lookups), so expect well under $1 per run — put a small amount of credit
(e.g. $5) on the account before starting.

## One-time setup

You need four things: `xurl` installed, an X developer app, an app-only Bearer Token
registered with `xurl` (for search), and the X API MCP server added to Claude Code
(for user lookups). Two separate auth mechanisms are needed because X's search
endpoints require App-Only auth while `xurl`'s MCP bridge only supports OAuth2
user-context — see "How search actually works" below.

### 1. Install xurl

```bash
brew install --cask xdevplatform/tap/xurl        # macOS
# or: npm install -g @xdevplatform/xurl
# or: curl -fsSL https://raw.githubusercontent.com/xdevplatform/xurl/main/install.sh | bash
```

### 2. Create an X developer app

1. Go to the [X API developer portal](https://developer.x.com/en/portal/dashboard) and
   create a new Project + App.
2. Under **App Settings → User authentication settings**, click Set up. Choose **Read**
   permissions, and set **Type of App** to "Web App, Automated App or Bot" (confidential
   client) — not "Native App," which doesn't get you a client secret.
3. The portal rejects `localhost`/`127.0.0.1` as a callback hostname outright, even
   though that's exactly what `xurl` listens on. Work around it with a fake local
   hostname mapped to loopback:
   ```bash
   echo "127.0.0.1 pulse.test" | sudo tee -a /etc/hosts      # macOS/Linux
   ```
   On Windows, add the same line (`127.0.0.1 pulse.test`) to
   `C:\Windows\System32\drivers\etc\hosts` using an editor run as Administrator.

   Then set the **Callback URI / Redirect URL** to `http://pulse.test:8080/callback`.
   Fill in **Website URL** (any URL works, e.g. your GitHub profile) — it's required,
   the rest of the fields on that form aren't. Save.
4. Copy the **OAuth 2.0 Client ID** and **Client Secret** shown after saving (not the
   OAuth 1.0 Consumer Key/Access Token shown elsewhere on the Keys & Tokens tab). On
   the same Keys & Tokens tab, also click **Generate** under **App-Only Authentication
   → Bearer Token** and copy it — you'll need it in step 3.
5. Note which access plan you're on (pay-per-use is the default for new developers).
   Full-archive search requires pay-per-use or a legacy Basic+/Pro/Enterprise plan;
   recent search (last 7 days) works on any plan. `/pulse` tries full-archive first and
   automatically falls back to recent search if it's not available on your plan — it
   will tell you in the digest which mode actually ran.

### 3. Authenticate xurl

```bash
xurl auth apps add pulse \
  --client-id YOUR_CLIENT_ID \
  --client-secret YOUR_CLIENT_SECRET \
  --redirect-uri http://pulse.test:8080/callback

xurl auth oauth2 --app pulse
xurl auth app-only YOUR_BEARER_TOKEN --app pulse
```

The second command opens your browser for a one-time login; the third stores the
Bearer Token from step 2 above. xurl caches and auto-refreshes the OAuth2 token after
that — you don't repeat these steps. Both are needed: user-context OAuth2 for
everything except search, app-only for search (see below).

### 4. Add the MCP server to Claude Code

```bash
claude mcp add xapi \
  -e CLIENT_ID=YOUR_CLIENT_ID \
  -e CLIENT_SECRET=YOUR_CLIENT_SECRET \
  -- npx -y @xdevplatform/xurl mcp https://api.x.com/mcp
```

Add `-s user` if you want this available across all your projects, not just this one.
Run `claude mcp list` to confirm it shows as connected.

### How search actually works

The hosted MCP server's search tool only accepts OAuth2 user-context auth, but X's
search endpoints (`/2/tweets/search/all` and `/2/tweets/search/recent`) require
App-Only auth — calling search through MCP fails with a 403
(`"Supported authentication types are [OAuth 2.0 Application-Only]"`). So `/pulse`
calls `xurl --auth app --app pulse "/2/tweets/search/..."` directly for the search
step, and only uses the MCP tools for user lookups (which do work fine over
user-context). This is why step 3 above registers both an OAuth2 login *and* an
app-only Bearer Token.

## Configure your projects

```bash
cp pulse-config.example.json pulse-config.json
```

`pulse-config.json` is gitignored — it's yours, never committed. Edit it to add your
own projects:

```json
{
  "myproject": {
    "search_terms": ["myproject", "\"my project\""],
    "context_terms": ["claude code", "@yourhandle", "your-github-org"],
    "require_context": false,
    "github": "your-github-org/myproject"
  }
}
```

- `search_terms` — the name(s)/aliases people would actually use.
- `context_terms` — used to help sort/flag results; also used as a *required*
  co-occurrence filter when `require_context` is `true`. Keep these specific (handles,
  org names, multi-word phrases like `"claude code"`) — a single common English word
  (e.g. just `"skill"`) is generic enough to match unrelated posts on its own and
  defeats the point of requiring co-occurrence.
- `require_context` — set this `true` for generic project names that collide with
  unrelated results. In testing, even a name that sounds distinctive turned out to be
  common internet chatter unrelated to the project it was meant to track (compound
  English words in particular tend to already mean something to someone, somewhere).
  Requiring a context term cut the false-positive rate sharply. Default to `true`
  unless your project name is genuinely unambiguous, and check the "Noise / irrelevant"
  section of your first few digests to see whether your terms need tightening further.
- `github` — fully optional. Useful metadata if you're tracking a repo; leave it out
  entirely for a general topic that has no associated project. Not currently used by
  the digest itself — it's just there for your own reference in the config.

## Running it

Inside Claude Code, from this project directory:

```
/pulse myproject
```

This prints a digest to the chat and saves it to `digests/myproject-<date>.md`
(also gitignored — it's your local mention history, not something this repo ships
with).

The digest has four sections: a one-line summary, **Needs attention** (problems
raised + suggestions — a bug/feature ask for a software project, a correction/idea for
a general topic — so you don't have to read everything to find action items),
**Influential mentions** (10k+ followers or verified, regardless of category), and a
**Full list** grouped by category — including a **Noise / irrelevant** group, so you
can see when your search terms are picking up false positives and tighten
`context_terms` accordingly.

## Rate limits & bounded calls

Each run fetches a small, bounded number of results (roughly ~100 posts, a few pages)
rather than paginating exhaustively — this is meant to be a quick daily/weekly check,
not a full historical crawl. If full-archive search isn't available on your plan, it
falls back to recent search (last 7 days) and says so in the digest rather than
silently returning fewer results than you'd expect.

## Path to a scheduled version

Nothing here is interactive-only. `/pulse <project>` run by a human and
`claude -p "/pulse <project>"` run headlessly by a cron job hit the exact same
`SKILL.md` instructions and the same `scripts/config.py` / `scripts/digest.py` helpers.
A future scheduled version (e.g. a daily GitHub Action per project) is a thin wrapper
around this skill, not a rewrite — no separate service or duplicate MCP/LLM client to
maintain.

## Project layout

```
.claude/skills/pulse/
  SKILL.md              # orchestration instructions Claude Code follows
  scripts/
    config.py           # loads pulse-config.json, builds the scoped X search query
    digest.py            # renders + saves the markdown digest from structured JSON
pulse-config.example.json  # template — copy to pulse-config.json and edit
digests/                    # generated digests land here (gitignored)
LICENSE                     # MIT
```

## License

MIT — see [LICENSE](LICENSE).
