# `ai-profile` (`aip`)

Parallele Nutzung mehrerer AI-CLI-Accounts mit isoliertem Auth- und Runtime-State (`auth.json`, Sessions, SQLite-DBs, Locks) bei geteilter Konfiguration (`config.toml`, `skills`, `plugins` etc.) per Symlink.

## Speicherort

- Standard: `${XDG_DATA_HOME:-~/.local/share}/ai-profiles/<provider>/<profile>` (`0700`)
- Überschreibbar über `AI_PROFILES_DIR`.

## Provider

| Provider | Env-Var | Status |
| --- | --- | --- |
| `codex` | `CODEX_HOME` | Aktiv |
| `claude` | `CLAUDE_CONFIG_DIR` | Vorbereitet |
| `agy` | `ANTIGRAVITY_HOME` | Vorbereitet (experimentell) |

## Beispiele

```bash
# Profile anlegen und einloggen
aip init codex work
aip init codex private
aip login codex work
aip login codex private

# Parallel in verschiedenen Terminals / tmux-Panes starten
aip run codex work
aip run codex private -- --model o3

# Profile auflisten
aip list
aip list codex --json

# Fehlende geteilte Symlinks nachziehen
aip sync codex work

# Env in aktueller Shell setzen
eval "$(aip env codex work)"

# Profil entfernen (Symlink-Ziele in ~/.codex bleiben erhalten)
aip rm codex private
```
