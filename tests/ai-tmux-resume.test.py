#!/usr/bin/env python3
"""Exact identity matching and wrapper integration against a private tmux server."""
import json
import os
from pathlib import Path
import pty
import runpy
import select
import signal
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / 'bin/ai-tmux-resume'
parse = runpy.run_path(str(HELPER))['conversation']
ID = '12345678-1234-4234-8234-123456789abc'
OTHER = '12345678-1234-4234-8234-123456789abd'
for agent, args in [('codex',['--model','model with spaces','resume',ID]), ('claude',['--model','model with spaces','--resume='+ID]), ('agy',['--project','project with spaces','--conversation',ID])]:
    assert parse(agent,args)==ID
for agent,args in [('codex',['exec','resume',ID]), ('codex',['--remote','unix:///other','resume',ID]), ('codex',['resume',ID,'--cloud']), ('claude',['--resume',ID,'--fork-session']), ('claude',['--session-id',ID]), ('claude',['--resume',ID,'--print']), ('claude',['--resume',ID,'--resume',OTHER]), ('agy',['--conversation',ID,'--hub']), ('agy',['--conversation',ID,'--print']), ('agy',['conversations','list']), ('codex',['resume','name']), ('codex',['--model','resume',ID])]:
    assert parse(agent,args) is None, (agent,args)

with tempfile.TemporaryDirectory(prefix='ai resume test ') as folder:
    d=Path(folder); socket=str(d/'socket'); log=d/'calls'
    env=dict(os.environ,TERM='xterm-256color',AI_TMUX_SOCKET=socket,AI_TMUX_RESUME_HELPER=str(HELPER),FAKE_LOG=str(log))
    env.pop('TMUX',None)
    binaries={}
    for agent in ('codex','claude','agy'):
        fake=d/agent
        fake.write_text("#!/usr/bin/python3\nimport os,sys,json,time\nwith open(os.environ['FAKE_LOG'],'a') as f: f.write(json.dumps([os.getpid(),sys.argv[0],sys.argv[1:]])+'\\n')\nif os.environ.get('DIRECT'): sys.exit(7)\nif os.environ.get('HOLD'): time.sleep(30)\nsys.exit(int(input()))\n")
        fake.chmod(0o755); binaries[agent]=str(fake)
        env[agent.upper()+'_BIN']=str(fake)
    source=(ROOT/'.zshrc.local').read_text()
    functions=d/'functions'
    functions.write_text(source[source.index('_ai_tmux_resume() {'):source.index('if command -v brew',source.index('_ai_tmux_resume() {'))])
    prelude='source "$1"; function tmux { command tmux -S "$AI_TMUX_SOCKET" -f /dev/null "$@"; }; '
    def tmux(*args):
        return subprocess.run(['tmux','-S',socket,'-f','/dev/null',*args],env=env,text=True,capture_output=True)
    def wait(predicate):
        end=time.monotonic()+8
        while time.monotonic()<end:
            if predicate(): return
            time.sleep(.05)
        raise AssertionError('timeout')
    def calls():
        return [json.loads(x) for x in log.read_text().splitlines()] if log.exists() else []
    def lookup(agent,args):
        return subprocess.run(['python3',str(HELPER),agent,binaries[agent],*args],env=env,capture_output=True,text=True)
    def start(command):
        pid,fd=pty.fork()
        if pid==0:
            os.execvpe('zsh',['zsh','-f','-c',prelude+command,'test',str(functions)],env)
        return pid,fd
    def finish(pid,fd):
        end=time.monotonic()+8
        while time.monotonic()<end:
            done,status=os.waitpid(pid,os.WNOHANG)
            if done:
                os.close(fd); return os.waitstatus_to_exitcode(status)
            if select.select([fd],[],[],.05)[0]:
                try: os.read(fd,65536)
                except OSError: pass
        os.kill(pid,signal.SIGKILL); os.waitpid(pid,0); os.close(fd)
        raise AssertionError('client hung')
    resume={'codex':['--model','model with spaces','resume',ID], 'claude':['--model','model with spaces','--resume',ID], 'agy':['--project','project with spaces','--conversation',ID]}
    try:
        for agent,args in resume.items():
            name='existing-'+agent
            before=len(calls())
            assert tmux('new-session','-d','-s',name,'--','env',binaries[agent],*args).returncode==0
            wait(lambda: len(calls())==before+1)
            original=calls()[-1][0]
            match=lookup(agent,args)
            assert match.returncode==0,match.stderr
            # Same ID in another agent is insufficient proof.
            wrong='agy' if agent=='codex' else 'codex'
            if wrong=='agy':
                assert lookup(wrong,['--conversation',ID]).returncode==1
            command=agent+' '+('resume '+ID if agent in ('codex','agy') else '--resume '+ID)
            # An attach failure must propagate, without starting a second frontend.
            pid,fd=start('function tmux { if [[ $1 == attach-session ]]; then return 42; fi; command tmux -S "$AI_TMUX_SOCKET" "$@"; }; '+command)
            assert finish(pid,fd)==42
            assert len(calls())==before+1
            # Inside tmux, switch clients instead of starting/nesting a frontend.
            pid,fd=start('export TMUX=test-client; function tmux { if [[ $1 == switch-client ]]; then return 0; fi; command tmux -S "$AI_TMUX_SOCKET" "$@"; }; '+command)
            assert finish(pid,fd)==0
            assert len(calls())==before+1
            pid,fd=start(command)
            try:
                wait(lambda: tmux('list-clients','-F','#{session_name}').stdout.strip()==name)
            except AssertionError:
                if select.select([fd],[],[],0)[0]:
                    print(os.read(fd,65536).decode(errors='replace'))
                raise
            assert len(calls())==before+1
            os.kill(original,0)
            tmux('send-keys','-t',name,'0','Enter')
            assert finish(pid,fd)==0
            wait(lambda: tmux('has-session','-t',name).returncode!=0)
        for agent,args in [('codex',['exec','resume',ID]),('claude',['--resume',ID,'-p']),('agy',['--conversation',ID,'--print'])]:
            before=len(calls())
            name='headless-'+agent
            tmux('new-session','-d','-s',name,'--','env',binaries[agent],*args)
            wait(lambda: len(calls())==before+1)
            assert lookup(agent,resume[agent]).returncode==1
            tmux('kill-session','-t',name)
        # Interactive-looking argv with redirected descriptors is not a frontend.
        import shlex
        for agent,args in resume.items():
            before=len(calls()); name='redirected-'+agent
            command=shlex.join(['env','HOLD=1',binaries[agent],*args])+' </dev/null >'+shlex.quote(str(d/'output'))+' & wait'
            tmux('new-session','-d','-s',name,'--','sh','-c',command)
            wait(lambda: len(calls())==before+1)
            assert lookup(agent,args).returncode==1
            os.kill(calls()[-1][0],signal.SIGTERM)
            tmux('kill-session','-t',name)
        # Two living frontends with identical agent+ID must fall back, never choose.
        duplicates_before=len(calls())
        for name in ('duplicate-one','duplicate-two'):
            tmux('new-session','-d','-s',name,'--','env',binaries['codex'],'resume',ID)
        wait(lambda: len(calls())==duplicates_before+2)
        assert lookup('codex',['resume',ID]).returncode==1
        before=len(calls()); pid,fd=start('codex resume '+ID)
        wait(lambda: len(calls())==before+1)
        fallback=tmux('list-clients','-F','#{session_name}').stdout.strip()
        assert fallback.startswith('codex-')
        tmux('send-keys','-t',fallback,'0','Enter'); assert finish(pid,fd)==0
        for name in ('duplicate-one','duplicate-two'): tmux('kill-session','-t',name)
        # Absent identity retains the normal resume start and arguments.
        before=len(calls()); pid,fd=start('codex resume '+OTHER)
        wait(lambda: len(calls())==before+1)
        fallback=tmux('list-clients','-F','#{session_name}').stdout.strip()
        assert calls()[-1][2]==['resume',OTHER]
        tmux('send-keys','-t',fallback,'0','Enter'); assert finish(pid,fd)==0
        # Unmatched explicit IDs/options reach the native process byte-for-byte.
        for agent,args in [('agy',['resume',OTHER]),('agy',['--model','model with spaces','--resume',OTHER]),('codex',['--model','model with spaces','resume',OTHER]),('claude',['-r',OTHER])]:
            before=len(calls()); pid,fd=start(shlex.join([agent,*args]))
            wait(lambda: len(calls())==before+1)
            target=tmux('list-clients','-F','#{session_name}').stdout.strip()
            expected=['--resume',*args[1:]] if agent=='agy' and args[0]=='resume' else args
            assert calls()[-1][2]==expected, (agent,args,calls()[-1])
            tmux('send-keys','-t',target,'0','Enter'); assert finish(pid,fd)==0
            # Existing tmux/noninteractive fallbacks keep the same argv and exit.
            result=subprocess.run(['zsh','-f','-c',prelude+shlex.join([agent,*args]),'test',str(functions)],env=env | {'DIRECT':'1','TMUX':'test-parent'},capture_output=True)
            assert result.returncode==7
            assert calls()[-1][2]==expected
        # Bare resume/picker arguments are preserved when no unique target is known.
        for agent, bare in [('agy','resume'),('agy','-r'),('agy','--resume'),('agy','--conversation'),('codex','resume'),('claude','-r'),('claude','--resume')]:
            before=len(calls()); pid,fd=start(agent+' '+bare)
            wait(lambda: len(calls())==before+1)
            target=tmux('list-clients','-F','#{session_name}').stdout.strip()
            assert calls()[-1][2]==([] if agent=='agy' and bare=='resume' else [bare]), (agent,bare,calls()[-1])
            tmux('send-keys','-t',target,'0','Enter'); assert finish(pid,fd)==0
        # Redirection/no-TTY never reconnects, and retains each CLI's status.
        for agent,args in resume.items():
            result=subprocess.run(['zsh','-f','-c',prelude+shlex.join([agent,*args]),'test',str(functions)],env=env | {'DIRECT':'1'},capture_output=True)
            assert result.returncode==7
        print('PASS: CLI parsing, exact agent/UUID, same frontend PID for all agents, ambiguous/absent fallback, spaced paths/options')
    finally:
        tmux('kill-server')
