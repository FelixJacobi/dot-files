# .dot files
This is just a bunch of my currently used dot files on \*nix systems.

If it is not described differently in this readme file you can use all these files as descriped in the LICENSE file in the top level of this repository.

## .zshrc
My .zshrc is based on the one of Grml. The template is taken from [here](https://github.com/grml/grml-etc-core/blob/master/etc/zsh/zshrc) and also irregulary refeshed from there.

You may use this file under the terms of [GNU General Public License v2](https://www.gnu.org/licenses/old-licenses/gpl-2.0.de.html).

## AI tools

Run `~/bin/setup-claude-ai` to configure the local Claude Code installation from the
existing Codex and Antigravity setup. Use `--dry-run` to preview the skill count
and MCP server names. The setup requires Python 3.11 or later.

Claude uses links to the shared skill directories, including their supporting
files. The generated user rule points Claude to the knowledge repositories
and local memory files. The Engram MCP entry uses the same local memory store
as Codex and Antigravity.

MCP entries are added at Claude user scope. Existing entries take precedence.
If a source definition changes, remove its old user entry with
`claude mcp remove --scope user <name>` and run the setup again. Authenticate
OAuth servers from Claude's `/mcp` screen. Services provided exclusively by
the Codex or Antigravity host need a standalone MCP server to work in Claude.

`~/bin/sync-ai-agents [host...]` configures Claude on the source workstation and
on each synced workstation that has Claude Code installed. Each workstation
keeps its own Claude credentials and session history.

The same sync prepares the desktop apps. To run just the desktop setup on this
workstation, use `~/bin/setup-claude-ai --desktop-only` (add `--dry-run` to preview).

- Claude Desktop Chat gets portable local MCP servers in
  `claude_desktop_config.json`. The sync updates entries it owns and preserves
  manual entries. Configure HTTP and OAuth connectors in Claude's connector UI.
  Restart Claude Desktop to load the configuration.
- Claude Desktop Code shares Claude Code's user skills, MCPs, and plugins.
  The sync installs enabled plugins from local Codex marketplaces that also
  have a native Claude catalog and plugin manifest.
- The ChatGPT desktop app's local Codex sessions share Codex's MCP servers
  and plugins. The sync also links additional Claude and Antigravity skills
  under `~/.agents/skills`, including skills in their local plugins. Start a
  new session to check the available skills.

The sync also installs [Felix AI Skills](https://git.jacobi-bs.de/ai/skills)
and [Agent Handoff](https://git.jacobi-bs.de/ai/agent-handoff) in the supported
clients on each workstation. To update just those two plugins locally, run
`bin/setup-public-ai-plugins` from this checkout. The installer uses public
HTTPS checkouts and fetches updates without overwriting local changes.

Interactive frontends survive terminal loss through the shell tmux wrappers.
See [Codex persistence and AI-agent resume](docs/codex-tmux.md) for
`codex-attach` and reconnecting an explicit conversation UUID.
