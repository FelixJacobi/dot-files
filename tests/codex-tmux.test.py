#!/usr/bin/env python3
"""Private tmux server and fake Codex; never starts an actual agent."""
import json, os, pty, select, signal, subprocess, tempfile, time
from pathlib import Path
root = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory(prefix="codex test ") as directory:
    d = Path(directory)
    socket = str(d / 'socket')
    log = d / 'calls'
    fake = d / 'fake codex'
    fake.write_text("#!/usr/bin/python3\nimport os,sys,json\nwith open(os.environ['FAKE_LOG'],'a') as f: f.write(json.dumps([os.getpid(),os.getcwd(),sys.argv[1:]])+'\\n')\nif os.environ.get('DIRECT'): sys.exit(7)\nsys.exit(int(input()))\n")
    fake.chmod(0o755)
    source = (root / '.zshrc.local').read_text()
    functions = d / 'functions'
    functions.write_text(source[source.index('_ai_tmux_resume() {'):source.index('# claude (Claude Code)')])
    env = dict(os.environ, TERM='xterm-256color', CODEX_BIN=str(fake), FAKE_LOG=str(log), TEST_SOCKET=socket, AI_TMUX_SOCKET=socket, AI_TMUX_RESUME_HELPER=str(root / 'bin/ai-tmux-resume'))
    env.pop('TMUX', None)
    prelude = 'source "$1"; function tmux { command tmux -S "$TEST_SOCKET" -f /dev/null "$@"; }; '
    def tmux(*args):
        return subprocess.run(['tmux','-S',socket,*args],capture_output=True,text=True)
    def calls():
        return [json.loads(x) for x in log.read_text().splitlines()] if log.exists() else []
    def wait(predicate):
        until = time.monotonic()+8
        while time.monotonic()<until:
            if predicate(): return
            time.sleep(.05)
        raise AssertionError('timeout')
    def start(command, extra=None):
        pid, fd = pty.fork()
        if pid == 0:
            os.chdir(d)
            os.execvpe('zsh',['zsh','-f','-c',prelude+command,'test',str(functions)],env | (extra or {}))
        return pid, fd
    def finish(pid, fd):
        until=time.monotonic()+8
        while time.monotonic()<until:
            done,status=os.waitpid(pid,os.WNOHANG)
            if done:
                os.close(fd)
                return os.waitstatus_to_exitcode(status)
            if select.select([fd],[],[],.05)[0]:
                try: os.read(fd,65536)
                except OSError: pass
        os.kill(pid,signal.SIGKILL); os.waitpid(pid,0); os.close(fd)
        raise AssertionError('client hung')
    try:
        for args in ('exec "a b"','mcp list','a patch-id','completion zsh','--help','--version','--model "a b" exec hi'):
            assert finish(*start('codex '+args,{'DIRECT':'1'}))==7
        assert finish(*start('codex resume abc',{'DIRECT':'1','TMUX':'existing'}))==7
        assert finish(*start('codex > /dev/null',{'DIRECT':'1'}))==7
        result=subprocess.run(['zsh','-f','-c',prelude+'codex resume abc','test',str(functions)],env=env | {'DIRECT':'1'},capture_output=True)
        assert result.returncode==7
        before=len(calls())
        pid,fd=start('codex --model cloud resume "a b" help')
        wait(lambda: len(calls())>before)
        frontend,cwd,args=calls()[-1]
        assert args==['--model','cloud','resume','a b','help'] and cwd==str(d)
        session=tmux('list-sessions','-F','#{session_name}').stdout.strip()
        client=int(tmux('list-clients','-F','#{client_pid}').stdout.strip())
        os.kill(client,signal.SIGHUP)
        finish(pid,fd)
        os.kill(frontend,0)
        assert tmux('list-panes','-t',session,'-F','#{pane_pid}').stdout.strip()==str(frontend)
        listing=subprocess.run(['zsh','-f','-c',prelude+'codex-attach --list','test',str(functions)],env=env,capture_output=True,text=True)
        assert listing.returncode==0 and session in listing.stdout
        pid,fd=start('codex-attach '+session)
        wait(lambda: tmux('list-clients','-F','#{session_name}').stdout.strip()==session)
        tmux('detach-client','-s',session)
        assert finish(pid,fd)==0
        # A detached frontend elsewhere must not displace the current-directory match.
        tmux('new-session','-d','-s','codex-other','-c','/','sleep','30')
        pid,fd=start('codex-attach')
        wait(lambda: tmux('list-clients','-F','#{session_name}').stdout.strip()==session)
        assert len(calls())==before+1
        tmux('kill-session','-t','=codex-other')
        tmux('send-keys','-t',session,'7','Enter')
        assert finish(pid,fd)==0  # Native tmux client status; documented limitation.
        wait(lambda: tmux('has-session','-t',session).returncode!=0)
        # No-argument invocation must support a binary path containing spaces.
        before=len(calls()); pid,fd=start('codex')
        wait(lambda: len(calls())>before)
        session=tmux('list-sessions','-F','#{session_name}').stdout.strip()
        tmux('send-keys','-t',session,'0','Enter')
        assert finish(pid,fd)==0
        print('PASS: bypass/status, argv/cwd, spaced binary, terminal-client loss, same PID reattach, session cleanup; native tmux status limitation verified')
    finally:
        tmux('kill-server')
