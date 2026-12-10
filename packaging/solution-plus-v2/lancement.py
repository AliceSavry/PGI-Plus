"""Launch the same V2 engine with independent, user-owned data."""
import fcntl
import json
import os
from pathlib import Path
import tempfile
import webbrowser
import urllib.request
from solution_plus import Server

def app_home():
    env=os.environ.get("SOLUTION_PLUS_DATA_DIR") or os.environ.get("SOLUTION_PLUS_HOME")
    if env:
        return Path(env).expanduser().resolve()
    if __import__("sys").platform=="darwin":
        return Path.home()/"Library/Application Support/Solution Plus V2"
    return Path(os.environ.get("XDG_DATA_HOME",Path.home()/".local/share"))/"solution-plus-v2"

def open_local(url):
    if os.environ.get("SOLUTION_PLUS_NATIVE"):
        print(f"SOLUTION_PLUS_READY {url}",flush=True)
    if not os.environ.get("SOLUTION_PLUS_NO_OPEN"):
        webbrowser.open(url)

def main():
    data=app_home()
    data.mkdir(mode=0o700,parents=True,exist_ok=True)
    metadata=data/".instance.json"
    os.environ["GESTION_PLUS_DATA"]=str(data/"gestion")
    with (data/".instance.lock").open("a+b") as lock:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            try:
                info=json.loads(metadata.read_text())
                port=int(info["port"])
                if not 1<=port<=65535: raise ValueError()
                url=f"http://127.0.0.1:{port}/"
                opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
                with opener.open(url+"api/dossiers",timeout=2) as res:
                    if not isinstance(json.load(res),list): raise ValueError()
                open_local(url)
                return
            except (OSError,ValueError,KeyError):
                raise SystemExit("Solution Plus V2 tourne déjà mais ne répond pas.")
        try:
            port=int(metadata.read_text() and json.loads(metadata.read_text())["port"])
            if not 1<=port<=65535: raise ValueError()
        except (OSError,ValueError,KeyError):
            port=8794
        try:
            server=Server(("127.0.0.1",port),data)
        except OSError as exc:
            import errno
            if exc.errno!=errno.EADDRINUSE: raise
            server=Server(("127.0.0.1",0),data)
        with server:
            port=server.server_port
            with tempfile.NamedTemporaryFile(mode="w",dir=data,delete=False) as out:
                json.dump({"port":port},out)
            Path(out.name).replace(metadata)
            url=f"http://127.0.0.1:{port}/"
            print(f"Solution Plus V2 · {url}\nDonnées : {data}",flush=True)
            open_local(url)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass

if __name__=="__main__":
    main()
