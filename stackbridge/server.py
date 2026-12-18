"""Waitress entry point with automatic import retention maintenance."""
from threading import Event, Thread

from django.core.management import call_command
from django.db import close_old_connections
from waitress import serve

from services.runtime import logger
from stackbridge.wsgi import application


def maintain_imports(stop):
    while not stop.is_set():
        close_old_connections()
        try:
            call_command("maintain_documents")
        except Exception:
            logger.exception("Document retention maintenance failed")
        finally:
            close_old_connections()
        stop.wait(60)


if __name__ == "__main__":
    stop = Event()
    Thread(target=maintain_imports, args=(stop,), daemon=True).start()
    try:
        serve(application, host="0.0.0.0", port=5050, threads=8)
    finally:
        stop.set()
