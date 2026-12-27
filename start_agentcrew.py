"""Run the local workbench and open its address. Stop the server with Ctrl+C."""

import threading
import webbrowser

from agentcrew.server import CrewServer


def open_workbench(preferred_port=8765):
    """Start a distinct instance even when the preferred address is occupied."""
    try:
        return CrewServer(preferred_port)
    except OSError:
        return CrewServer(0)


def main():
    with open_workbench() as server:
        url = f"http://127.0.0.1:{server.server_port}/"
        print(
            f"AgentCrew is running at {url}\nKeep this window open. Press Ctrl+C to stop.",
            flush=True,
        )
        threading.Timer(0.3, webbrowser.open, args=(url,)).start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
