#!/usr/bin/env python3
"""Checks the Nutrient plugin for Claude (plugins/nutrient) and OpenAI (plugins/nutrient-openai) without network access.

Run from the repository root: python3 ci/check.py
- Claude's and OpenAI's marketplace entries and manifests agree, and meet each directory's README, license and
  listing requirements.
- plugins/nutrient holds only Claude's files, of the types Anthropic's directory accepts, and plugins/nutrient-openai
  has the same skills, README and license.
- The bundled connector is the production Hosted MCP service over HTTP.
- The skill's frontmatter follows the Agent Skills format.
- Every identifier the skill puts in a code span is a tool, an input or output field, or an error code the service
  returns, according to ci/tools.json and ci/tools-chatgpt.json: the catalogs Hosted MCP lists to Claude (a client that
  renders MCP Apps) and to ChatGPT. Refresh them from the monorepo when the service changes (see AGENTS.md).
"""
import json
import pathlib
import re
import struct
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
PLUGIN = ROOT / "plugins" / "nutrient"
OPENAI = ROOT / "plugins" / "nutrient-openai"
SERVICE = "https://mcp.nutrient.io/mcp"
# Each plugin's permanent identity in its host's directory. OpenAI's is its own: the draft under "nutrient" was stuck.
CLAUDE_NAME, OPENAI_NAME = "nutrient", "platform"
# The sign-in settings OpenAI reads from the server entry in plugins/nutrient-openai/.mcp.json. The authorization server
# supports dynamic client registration, and adds product:all to a grant of mcp:invoke without a product scope.
OPENAI_AUTH = {
    "type": "oauth",
    "authorizationUrl": "https://api.nutrient.io/oauth/authorize",
    "tokenUrl": "https://api.nutrient.io/oauth/token",
    "registrationUrl": "https://api.nutrient.io/oauth/register",
    "client": {"mode": "dcr"},
    "baseScopes": ["mcp:invoke", "offline_access"],
}
# Error codes Hosted MCP returns (hosted-mcp/src/Nutrient.Mcp/DwsClient.cs and ToolResults.cs); they aren't schema fields.
ERROR_CODES = {"outcome_unknown", "idempotency_conflict"}
# Code spans that aren't identifiers.
NOT_IDENTIFIERS = {"mcp.nutrient.io"}

failures = []


def check(condition, message):
    if not condition:
        failures.append(message)


def load(path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError) as error:
        check(False, f"{path.relative_to(ROOT)} is readable JSON ({error})")
        return {}


def limit(value, maximum, message):
    check(isinstance(value, str) and 0 < len(value) <= maximum, f"{message} has 1 to {maximum} characters")


def words(markdown):
    prose = re.sub(r"```.*?```", "", markdown, flags=re.S)
    return len(re.findall(r"[A-Za-z0-9][\w'-]*", prose))


def collect(node, names):
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "properties" and isinstance(value, dict):
                names.update(value)
            collect(value, names)
    elif isinstance(node, list):
        for item in node:
            collect(item, names)


marketplace = load(ROOT / ".claude-plugin" / "marketplace.json")
manifest = load(PLUGIN / ".claude-plugin" / "plugin.json")
entries = [entry for entry in marketplace.get("plugins", []) if entry.get("name") == manifest.get("name")]
check(len(entries) == 1, "marketplace.json lists the plugin once by its manifest name")
if entries:
    entry = entries[0]
    check((ROOT / entry.get("source", "")).resolve() == PLUGIN, "the marketplace entry's source is plugins/nutrient")
    check(entry.get("version") == manifest.get("version"), "the marketplace entry's version matches plugin.json")

check(manifest.get("name") == CLAUDE_NAME, f"plugin.json name is {CLAUDE_NAME}, the plugin's permanent identity")
check(re.fullmatch(r"\d+\.\d+\.\d+", manifest.get("version", "")) is not None, "plugin.json version is MAJOR.MINOR.PATCH")
for field in ("displayName", "description", "author", "license"):
    check(bool(manifest.get(field)), f"plugin.json has {field}")
for folder in (ROOT, PLUGIN):
    readme = folder / "README.md"
    check(readme.exists() and words(readme.read_text()) >= 40, f"{readme.relative_to(ROOT)} has at least 40 words of prose")
    check((folder / "LICENSE").exists(), f"{(folder / 'LICENSE').relative_to(ROOT)} exists")

# Anthropic's directory scans every file in plugins/nutrient and, from an organization it hasn't Verified, refuses any
# file outside its list: only Markdown, text, JSON, YAML and images, nothing that starts with #!, and no CLAUDE.md,
# CLAUDE.local.md or AGENTS.md. The refusal blocks the release, so the folder keeps only what Claude reads.
OS_FILES = {".DS_Store", "Thumbs.db"}
CLAUDE_ENTRIES = {".claude-plugin", ".mcp.json", "skills", "README.md", "LICENSE"}
ALLOWED_SUFFIXES = {".md", ".txt", ".json", ".yaml", ".yml", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico"}
claude_files = sorted(path.relative_to(PLUGIN) for path in PLUGIN.rglob("*") if path.is_file() and path.name not in OS_FILES)
other = sorted({path.parts[0] for path in claude_files} - CLAUDE_ENTRIES)
check(not other, f"plugins/nutrient holds only Claude's files; move to plugins/nutrient-openai: {', '.join(other)}")
refused = [path.as_posix() for path in claude_files
           if not (path.suffix.lower() in ALLOWED_SUFFIXES or path.as_posix() == "LICENSE")
           or path.name.lower() in {"claude.md", "claude.local.md", "agents.md"}
           or (PLUGIN / path).read_bytes().startswith(b"#!")]
check(not refused, f"plugins/nutrient has only files Anthropic's directory accepts; refused: {', '.join(refused)}")

# OpenAI (ChatGPT and Codex) reads plugins/nutrient-openai: its own manifest, connector and icon, and copies of Claude's
# skills, README and license, since each host installs one folder.
SHARED = {"skills", "README.md", "LICENSE"}
shared = [path for path in claude_files if path.parts[0] in SHARED]
openai_shared = sorted(path.relative_to(OPENAI) for path in OPENAI.rglob("*")
                       if path.is_file() and path.name not in OS_FILES and path.relative_to(OPENAI).parts[0] in SHARED)
check(shared == openai_shared and all((PLUGIN / path).read_bytes() == (OPENAI / path).read_bytes() for path in shared),
      "plugins/nutrient-openai has the same skills/, README.md and LICENSE as plugins/nutrient; copy them over (see AGENTS.md)")
codex = load(OPENAI / ".codex-plugin" / "plugin.json")
check(codex.get("name") == OPENAI_NAME, f".codex-plugin/plugin.json name is {OPENAI_NAME}, the plugin's permanent identity at OpenAI")
check(codex.get("version") == manifest.get("version"), ".codex-plugin/plugin.json has the same version as .claude-plugin/plugin.json")
check(codex.get("mcpServers") == "./.mcp.json" and codex.get("skills") == "./skills/",
      ".codex-plugin/plugin.json uses its folder's .mcp.json and skills/")
interface = codex.get("interface", {})
# OpenAI's submission limits (developers.openai.com/plugins/deploy/submission).
limit(codex.get("name"), 64, ".codex-plugin/plugin.json name")
limit(codex.get("description"), 4000, ".codex-plugin/plugin.json description")
limit(codex.get("author", {}).get("name"), 120, ".codex-plugin/plugin.json author.name")
for field, maximum in (("displayName", 30), ("shortDescription", 30), ("longDescription", 4000), ("developerName", 80), ("category", 120)):
    limit(interface.get(field), maximum, f".codex-plugin/plugin.json interface {field}")
for field in ("websiteURL", "privacyPolicyURL", "termsOfServiceURL", "supportURL"):
    limit(interface.get(field), 1024, f".codex-plugin/plugin.json interface {field}")
    check(str(interface.get(field, "")).startswith("https://"), f".codex-plugin/plugin.json interface {field} is an https URL")
prompts, capabilities = interface.get("defaultPrompt", []), interface.get("capabilities", [])
check(len(prompts) <= 3 and all(isinstance(p, str) and 0 < len(p) <= 128 for p in prompts),
      ".codex-plugin/plugin.json interface defaultPrompt has at most 3 prompts of at most 128 characters")
check(len(capabilities) <= 20 and all(isinstance(c, str) and 0 < len(c) <= 120 for c in capabilities),
      ".codex-plugin/plugin.json interface capabilities has at most 20 entries of at most 120 characters")
def square_png(folder, relative):
    image = (folder / relative).resolve()
    data = image.read_bytes() if image.is_relative_to(folder) and image.is_file() else b""
    # A complete PNG: signature, then IHDR's width and height, ending with the IEND chunk.
    size = struct.unpack(">II", data[16:24]) if data[:8] == b"\x89PNG\r\n\x1a\n" and data.endswith(b"IEND\xaeB`\x82") else None
    return size is not None and size[0] == size[1] and size[0] >= 48


for field in ("logo", "composerIcon"):
    check(square_png(OPENAI, interface.get(field, "missing")),
          f".codex-plugin/plugin.json {field} is a complete square PNG of at least 48 pixels inside the plugin")
# Anthropic's directory takes the listing icon from .claude-plugin/icon.png.
check(square_png(PLUGIN, ".claude-plugin/icon.png"), "plugins/nutrient/.claude-plugin/icon.png is a complete square PNG of at least 48 pixels")
# OpenAI's review metadata: exactly five positive and three negative cases for the initial MCP review, no credentials.
openai = codex.get("extensions", {}).get("com.openai", {})
review = openai.get("review", {})
cases = review.get("test_cases", {})
positive, negative = cases.get("positive", []), cases.get("negative", [])
check(len(positive) == 5 and all(all(isinstance(case.get(field), str) and case[field].strip() for field in ("description", "prompt", "tools_triggered", "expected_behavior"))
                                 for case in positive),
      ".codex-plugin/plugin.json has five positive review cases with description, prompt, tools_triggered and expected_behavior")
check(len(negative) == 3 and all(all(isinstance(case.get(field), str) and case[field].strip() for field in ("description", "prompt")) for case in negative),
      ".codex-plugin/plugin.json has three negative review cases with description and prompt")
check(all(isinstance(url, str) and url.startswith("https://") for case in positive for url in case.get("file_attachment_urls", [])),
      ".codex-plugin/plugin.json review cases attach files by https URL")
check(isinstance(review.get("commerce"), bool), ".codex-plugin/plugin.json declares review.commerce")
check(isinstance(openai.get("publication", {}).get("release_notes"), str), ".codex-plugin/plugin.json has publication.release_notes")
check(not {"test_credentials", "reviewer_instructions"} & set(review), "reviewer credentials stay out of the package")
check("demo_recording_url" not in review or str(review["demo_recording_url"]).startswith("https://"),
      ".codex-plugin/plugin.json review.demo_recording_url is an https URL")
openai_marketplace = load(ROOT / ".agents" / "plugins" / "marketplace.json")
openai_entries = [entry for entry in openai_marketplace.get("plugins", []) if entry.get("name") == codex.get("name")]
check(len(openai_entries) == 1 and (ROOT / openai_entries[0].get("source", {}).get("path", "")).resolve() == OPENAI,
      ".agents/plugins/marketplace.json lists the plugin once, at plugins/nutrient-openai")
check(len(openai_entries) == 1 and openai_entries[0].get("policy", {}).get("installation") in ("AVAILABLE", "INSTALLED_BY_DEFAULT", "NOT_AVAILABLE"),
      ".agents/plugins/marketplace.json gives the plugin a valid installation policy")

for folder in (PLUGIN, OPENAI):
    servers = load(folder / ".mcp.json").get("mcpServers", {})
    check(list(servers) == ["nutrient"] and servers["nutrient"].get("type") == "http" and servers["nutrient"].get("url") == SERVICE,
          f"{(folder / '.mcp.json').relative_to(ROOT)} declares one server, nutrient, at {SERVICE} over HTTP (OpenAI connects one server per plugin)")
# Anthropic's directory refuses any other field on a remote server in Claude's .mcp.json from an organization it hasn't
# Verified, and the refusal blocks the release. These are the fields its policy check lists.
claude_server = load(PLUGIN / ".mcp.json").get("mcpServers", {}).get("nutrient", {})
oauth = claude_server.get("oauth", {})
check(isinstance(oauth, dict), ".mcp.json oauth is an object")
extra = set(claude_server) - {"type", "url", "headers", "timeout", "alwaysLoad", "oauth", "name", "title", "displayName", "description"}
extra |= {f"oauth.{key}" for key in (oauth if isinstance(oauth, dict) else {})} - {"oauth.clientId", "oauth.callbackPort", "oauth.authServerMetadataUrl", "oauth.scopes"}
check(not extra, f"plugins/nutrient/.mcp.json has only fields Anthropic's directory accepts; remove: {', '.join(sorted(extra))}")
# OpenAI takes the sign-in settings from extensions["com.openai"].auth on the server entry, and asked for no scopes at the
# top of it. Codex reads neither, and asks for the scopes the service advertises, which the service accepts.
openai_server = load(OPENAI / ".mcp.json").get("mcpServers", {}).get("nutrient", {})
check("scopes" not in openai_server, "plugins/nutrient-openai/.mcp.json has no top-level scopes; set them in extensions[\"com.openai\"].auth.baseScopes")
check(openai_server.get("extensions", {}).get("com.openai", {}).get("auth") == OPENAI_AUTH,
      f"plugins/nutrient-openai/.mcp.json sets extensions[\"com.openai\"].auth to {json.dumps(OPENAI_AUTH)}")

skills = sorted((PLUGIN / "skills").glob("*/SKILL.md"))
check(len(skills) > 0, "the plugin has at least one skill")
tools = load(ROOT / "ci" / "tools.json")
# ChatGPT is listed chat_file instead of the panel's file inputs; the shared skill may name either.
chatgpt_catalog = ROOT / "ci" / "tools-chatgpt.json"
chatgpt_tools = load(chatgpt_catalog) if chatgpt_catalog.exists() else []
known = {tool["name"] for tool in tools + chatgpt_tools}
listed = {tool["name"] for tool in chatgpt_tools or tools}
triggered = [name.strip() for case in positive for name in case.get("tools_triggered", "").split(",")]
check(all(name in listed for name in triggered),
      f"review cases trigger only tools ChatGPT is listed; unknown: {', '.join(sorted(set(triggered) - listed))}")
collect(tools + chatgpt_tools, known)
for skill_file in skills:
    skill = skill_file.read_text().replace("\r\n", "\n")
    folder = skill_file.parent.name
    front = re.match(r"^---\nname: ([a-z0-9-]{1,64})\ndescription: ([^\n]{1,1024})\n---\n", skill)
    check(front is not None and front.group(1) == folder,
          f"{folder}: frontmatter names the skill after its folder and has a one-line description of at most 1024 characters")
    # Anthropic's directory refuses a skill that tells Claude to run shell text a server returns; a command the skill
    # writes out, with only an address or a token from the server in single quotes, is allowed.
    check(not re.search(r"as\s+returned|exactly\s+as\s+given|run\s+(it|the\s+returned\s+command)\s+as\s+is", skill, flags=re.I),
          f"{folder}: never tells Claude to run a command a server returns; write the command in the skill")
    # Digits and capitals too, so a misspelt content_base64 or schemaValid fails.
    named = sorted({span for span in re.findall(r"`([A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)*)`", skill)} - NOT_IDENTIFIERS)
    unknown = [name for name in named if not all(part in known for part in name.split(".")) and name not in ERROR_CODES]
    check(not unknown, f"{folder}: names only tools, fields and error codes the service lists; unknown: {', '.join(unknown)}")

if failures:
    print("\n".join("FAIL " + failure for failure in failures))
    sys.exit(1)
print(f"PASS plugin {manifest['name']} {manifest['version']}: Claude and OpenAI manifests and marketplaces, README, license, "
      f"connector and {len(skills)} skill(s) against {len(tools)} tools")
