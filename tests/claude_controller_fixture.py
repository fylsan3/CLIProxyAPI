"""Separate disposable controller process, enabling real SIGKILL/restart tests."""
import json,os,signal,sys,threading
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from claude_code_integration import FixtureBroker,Unix,Handler
import claude_async
folder,sock,bindings=map(Path,sys.argv[1:]);os.umask(0o077)
broker=FixtureBroker(json.loads(bindings.read_text()),folder)
original=claude_async.command

def fixture_command(*args,**kwargs):
    if (folder/'control-offline').exists():return 503,{'error':'fixture_control_offline'}
    if (folder/'control-missing').exists():return 409,{'error':'job_not_found'}
    return original(*args,**kwargs)
claude_async.command=fixture_command
broker.claude_tasks=claude_async.Tasks(broker)
sock.unlink(missing_ok=True);server=Unix(str(sock),Handler);server.broker=broker
(folder/'controller-ready').write_text(str(os.getpid()))
def stop(*args):threading.Thread(target=server.shutdown,daemon=True).start()
signal.signal(signal.SIGTERM,stop)
try:server.serve_forever(poll_interval=.1)
finally:server.server_close();broker.claude_tasks.close();sock.unlink(missing_ok=True)
