import importlib.util
from pathlib import Path
import socket
import sys
import pytest

spec=importlib.util.spec_from_file_location('launch_local',Path(__file__).resolve().parents[1]/'scripts'/'launch_local.py')
launcher=importlib.util.module_from_spec(spec);spec.loader.exec_module(launcher)


def test_local_environment_isolated(tmp_path):
    source={k:'secret' for k in launcher.DISTRIBUTED+launcher.MODEL}
    source['AGENTFORGE_API_KEY']='existing';source['OTHER']='keep'
    env=launcher.environment(source,database=tmp_path/'db.sqlite')
    assert all(k not in env for k in launcher.DISTRIBUTED+launcher.MODEL)
    assert env['QUEUE_BACKEND']=='local' and env['WORKFLOW_ENGINE']=='native'
    assert env['SQLITE_PATH']==str(tmp_path/'db.sqlite') and env['LOCAL_WORKER_THREADS']=='2'
    assert env['AGENTFORGE_API_KEY']=='existing' and env['OTHER']=='keep'
    assert source['GEMINI_API_KEY']=='secret'


def test_direct_with_explicit_model():
    env=launcher.environment({'GEMINI_API_KEY':'fake','LLM_AGENT_MODE':'1','DATABASE_URL':'remote'},direct=True,enable_llm=True)
    assert env['QUEUE_BACKEND']=='disabled' and env['GEMINI_API_KEY']=='fake' and 'DATABASE_URL' not in env


def test_port_conflict():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));sock.listen(1)
        with pytest.raises(RuntimeError,match='already in use'):launcher.free_port(sock.getsockname()[1])


def test_dead_process_readiness():
    class Dead:
        returncode=7
        def poll(self):return self.returncode
    with pytest.raises(RuntimeError,match='code 7'):launcher.wait_ready(Dead(),'http://127.0.0.1:8000')


@pytest.mark.parametrize('bad',['0','1023','65536'])
def test_invalid_port(bad):
    with pytest.raises(Exception):launcher.valid_port(bad)


def test_distinct_ports():
    with pytest.raises(SystemExit) as exc:launcher.main(['--port','8000','--worker-port','8000','--no-browser'])
    assert exc.value.code==2
