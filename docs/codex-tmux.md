# Codex frontend persistence

New interactive zsh shells wrap `codex` in a uniquely named `codex-*` tmux
session. Losing the terminal leaves the frontend running. Existing frontends
are not moved into tmux; this applies to new invocations after loading the shell
configuration.

Run `codex-attach` to reconnect without selecting a native Codex conversation.
It chooses the most recently active detached Codex frontend in the current
working directory, otherwise the most recently active detached Codex frontend
anywhere. It prints the chosen session and directory. `codex-attach --list`
lists frontends; `codex-attach NAME` selects an exact tmux session, including an
already attached session. Within tmux this switches the current client.

`codex resume` and interactive arguments use the wrapper. Batch/administrative
commands such as `exec`, `mcp`, `completion`, help and version pass through.
Pipes, redirected input/output and missing tmux run directly. Calls already
inside tmux run directly unless an explicit resume finds an existing frontend
and switches the current client to it. Arguments and working directories retain spaces. `CODEX_BIN`
overrides the binary for testing or local installations.

A normal Codex exit closes its tmux session. Direct calls preserve the program's
exit status. Wrapped calls return tmux's client status: a successful detach or
normal frontend termination generally returns zero even if Codex failed. Use
`codex exec` for scripts requiring Codex's exit status.

The local `~/.zshrc.local` symlink points at the repository file. `install.sh`
includes `.zshrc.local` in its normal symlink installation loop. Existing
`sync-ai-agents` and `sync-workstations` pull the dot-files Git checkout; this
shell configuration is supplied through that Git checkout and its installed
symlink, rather than a separate file-copy rule. A workstation with a copied
Home rc file must first use the normal dot-files installation. This
change requires the usual committed/published dot-files update before another
workstation can receive it. No remote rollout is part of this change.

Validation: `zsh -n .zshrc.local` and `python3 tests/codex-tmux.test.py`.
The integration test starts only a fake Codex on a private tmux socket and
checks argument handling, direct exit status, terminal-client loss, same-PID
reattachment, directory preference, and cleanup on normal exit.

## Resume an existing frontend

The shell functions try to reconnect for `codex resume UUID`,
`claude -r UUID` / `claude --resume UUID`, and `agy -r UUID` /
`agy --conversation UUID` / `agy --resume UUID`. Recognized global options may
precede the resume option or command. UUIDs are matched in full, together with
the agent. Names, picker/continue modes, forks, remote sessions and unknown
option syntax keep the normal CLI behavior.

`bin/ai-tmux-resume` checks live Linux `/proc` argument lists beneath tmux panes.
The process must have the pane's TTY on stdin/stdout and belong to its foreground
process group. Exactly one matching interactive frontend selects its window and
pane and attaches the existing session, or switches clients inside tmux. Zero
matches or multiple matching panes leave the original resume start unchanged.
Once attachment is attempted, an error is returned without starting a replacement.
Headless/batch resumes and redirected calls do not reconnect.

An existing frontend must expose its exact UUID in startup arguments (resume,
or Claude's explicit `--session-id`). A fresh frontend whose UUID was generated
internally cannot be proven from argv and uses the normal resume fallback.
This does not discover native conversation records or control an application
server. `codex-attach` remains available for unnamed fresh Codex frontends.
Missing Python, unavailable `/proc`, and unsupported CLI forms fall back safely.

The shell reads the helper directly from
`~/git/dot-files/bin/ai-tmux-resume`, the same checkout updated by the existing
workstation sync. It does not depend on refreshing PATH or creating another
local executable symlink. `AI_TMUX_RESUME_HELPER` overrides that location.
`AI_TMUX_SOCKET` is an isolated-test override; normally tmux uses its current
socket. Run `python3 tests/ai-tmux-resume.test.py` for all three agents' exact
matching, same-PID reattachment, headless exclusion, ambiguous/missing fallback,
inside-tmux switching and attachment-error checks.

Resume selectors keep their native meaning: `codex resume` and `claude --resume`
retain their pickers. `--last`, `--continue`, names and unknown selectors pass
through unchanged when the helper cannot prove a unique UUID and live frontend.
Antigravity 1.6 has no `resume` subcommand or no-ID resume picker: the shell
convenience `agy resume ID` maps to `agy --resume ID`; `agy resume` starts a
normal agent. Native `agy --resume` / `-r` arguments otherwise remain unchanged.
