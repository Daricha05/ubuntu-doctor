"""Point d'entrée : ``python -m app`` (lancé par l'application Tauri ou en développement).

Le port 0 demande un port libre au système. Une ligne JSON ``ready`` est écrite
sur la sortie standard pour que le processus parent connaisse le port effectif.
Le jeton de session n'est jamais écrit dans les journaux.
"""
from __future__ import annotations

import argparse
import json
import os
import socket
import sys

import uvicorn

from .core.config import get_settings
from .database.db import get_db
from .main import create_app


def main() -> None:
    ap = argparse.ArgumentParser(prog="ubuntu-doctor-engine")
    ap.add_argument("--port", type=int, default=None, help="port loopback (0 = automatique)")
    ap.add_argument("--print-token", action="store_true", help="développement : affiche le jeton généré")
    ap.add_argument("--exit-with-parent", action="store_true",
                    help="s'arrête si le processus parent (application desktop) disparaît")
    args = ap.parse_args()
    if args.exit_with_parent:
        _watch_parent()

    s = get_settings()
    if args.port is not None:
        s.port = args.port
    s.ensure_dirs()
    get_db()  # migrations

    family = socket.AF_INET6 if ":" in s.host else socket.AF_INET
    sock = socket.socket(family, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((s.host, s.port))
    port = sock.getsockname()[1]
    s.port = port

    ready = {"event": "ready", "host": s.host, "port": port, "pid": os.getpid()}
    if args.print_token or (s.dev_mode and not os.environ.get("UDA_SESSION_TOKEN")):
        ready["token"] = s.session_token
    print(json.dumps(ready), flush=True)

    config = uvicorn.Config(create_app(s), log_level="warning", access_log=False)
    uvicorn.Server(config).run(sockets=[sock])


def _watch_parent() -> None:
    """Évite un moteur orphelin si l'application desktop est tuée brutalement."""
    import threading
    import time

    parent = os.getppid()

    def loop() -> None:
        while True:
            time.sleep(2)
            if os.getppid() != parent:
                os._exit(0)

    threading.Thread(target=loop, name="uda-parent-watch", daemon=True).start()


if __name__ == "__main__":
    sys.exit(main())
