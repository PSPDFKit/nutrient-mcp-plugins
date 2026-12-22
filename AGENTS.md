# Nutrient MCP plugins: agent guidance

This repository publishes one plugin to Claude, as `nutrient`, and to OpenAI (ChatGPT and Codex), as `platform`, from
one folder for each.
Claude reads `plugins/nutrient`: `.claude-plugin/plugin.json` and `icon.png`, `.mcp.json`, `skills/`, the README and
the license.
OpenAI reads `plugins/nutrient-openai`: `.codex-plugin/plugin.json`, its own `.mcp.json`, the icon in `assets/`, and
copies of Claude's `skills/`, README and license. `.claude-plugin/marketplace.json` and
`.agents/plugins/marketplace.json` list each folder for its host.
Anthropic's directory tracks this repository's default branch, so every merge to `main` is a release candidate there;
OpenAI's directory takes a ZIP of `plugins/nutrient-openai`, uploaded for each release.

## Changing the plugin

1. Edit the skill in `plugins/nutrient/skills/nutrient-documents/SKILL.md`. Its `description` decides when Claude loads
   it: write it as the requests a user makes. Keep the body to what Claude must do differently from the tool
   descriptions; the service's own instructions and tool descriptions carry the rest. Keep it host-neutral: it runs in
   Claude, ChatGPT and Codex, and each takes a file differently (`chat_file`, `upload_documents`, `attached_file`).
   Then copy it to OpenAI's folder with `rsync -a --delete plugins/nutrient/skills/ plugins/nutrient-openai/skills/`,
   and `cp` the README or license there too if you changed them; `ci/check.py` fails while the copies differ.
2. Put every tool, argument, result field and error code in a code span. `ci/check.py` fails on any that the service
   doesn't list, so a renamed tool or field shows up in CI instead of in a conversation.
3. Raise `version` in `plugins/nutrient/.claude-plugin/plugin.json`, `plugins/nutrient-openai/.codex-plugin/plugin.json`
   and the Claude marketplace entry, together.
4. Run `python3 ci/check.py` and `claude plugin validate ./plugins/nutrient` before opening a pull request. To try the
   OpenAI side without touching your Codex setup, run `codex plugin marketplace add .` and
   `codex plugin add platform@nutrient` with `CODEX_HOME` set to an empty folder.

Never change `name` in either `plugin.json`: it is the plugin's permanent identity in its host's directory. Claude's is
`nutrient`. OpenAI's is `platform`, its own since 1.0.6: the first draft, under `nutrient`, got stuck in OpenAI's
dashboard, and a ZIP with a new `name` makes a new draft. `ci/check.py` checks both.

Keep `plugins/nutrient` to Claude's own files. Anthropic's directory scans every file in it and, from an organization it
hasn't Verified (Nutrient isn't, and there's no way to apply), refuses the release for any file outside its list: only
Markdown, text, JSON, YAML and images, nothing that starts with `#!`, and no `CLAUDE.md`, `CLAUDE.local.md` or
`AGENTS.md`. Anything only OpenAI reads goes in `plugins/nutrient-openai`. `ci/check.py` checks it.

Never tell Claude to run shell text that a server returns, such as the `command` in a tool's `document_request`: the
directory refuses it ("Runs script text returned by a server"). Write the command in the skill instead, so the server
fills in only an address or a token, each in single quotes, and the user names each file it sends. `ci/check.py` fails
on "as returned" or "exactly as given" in a skill.

Put OpenAI's sign-in settings in `plugins/nutrient-openai/.mcp.json`, under `extensions["com.openai"].auth` on the server
entry: OAuth with dynamic client registration at `https://api.nutrient.io`, and `baseScopes` `mcp:invoke` and
`offline_access`. The authorization server adds `product:all` to that grant, so every tool is listed. OpenAI asked for no
`scopes` at the top of the server entry. Codex reads neither field: since 0.179 it asks for the scopes in the service's
protected-resource metadata, which the service accepts (older Codex asked for every scope the authorization server
lists, and the service couldn't exchange that grant). Claude Code asks for `mcp:invoke offline_access`, taken from the
service's sign-in challenge. Keep all of this out of `plugins/nutrient/.mcp.json`: Anthropic's directory refuses fields
outside its list there too, and a remote server may have only `type`, `url`, `headers`, `timeout`, `alwaysLoad`,
`oauth` and text fields. `ci/check.py` checks both files.

## Refreshing the tool snapshot

`ci/tools.json` and `ci/tools-chatgpt.json` are the catalogs Hosted MCP (`hosted-mcp/` in the private Nutrient monorepo)
lists to a client that renders MCP Apps (Claude) and to ChatGPT. When the service changes its tools, inputs or result fields, regenerate it from the monorepo's `hosted-mcp/`:

```sh
MCP_TEST_APPS_CATALOG_PATH=/path/to/nutrient-mcp-plugins/ci/tools.json \
MCP_TEST_CHATGPT_CATALOG_PATH=/path/to/nutrient-mcp-plugins/ci/tools-chatgpt.json \
  dotnet run --project tests/Nutrient.Mcp.Tests --no-build --no-restore
```

The snapshot should match the service that is live in production, since the plugin connects to production.

## Submitting to OpenAI

Build the ZIP with `python3 ci/package_openai.py`. It runs `ci/check.py`, then writes
`dist/nutrient-openai-<version>.zip` from `plugins/nutrient-openai`, and prints its files and SHA-256. The same commit
always produces the same bytes.

Upload it in OpenAI's developer dashboard from a project with global data residency; an organization owner or a member
with Apps Management Write submits, after the organization's identity is verified. The review metadata lives in
`.codex-plugin/plugin.json` under `extensions.com.openai`: five positive and three negative test cases, `commerce`, the
release notes and, once recorded, `demo_recording_url`. `ci/check.py` enforces the case counts and fields, and that each
case triggers a tool ChatGPT is listed. Imported cases are read-only in the dashboard, so change them here and upload a
new ZIP. Run every positive case with the reviewer account before submitting. Reviewer credentials go only in the
dashboard's Review details; the ZIP rejects them. OpenAI also verifies the domain: the dashboard issues a challenge token that must be served as plain text at
`https://mcp.nutrient.io/.well-known/openai-apps-challenge` (or on an eligible parent domain) before review.
