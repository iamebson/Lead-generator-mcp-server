"""
Entry point to run the Lead Generator web UI.

Finds a free TCP port dynamically so the server never fails because a
hardcoded port is already in use. The chosen port is written to
``web/.server_port`` so the launcher can open the right URL.

Usage:
    myenv\\Scripts\\python.exe web/run.py
"""

import socket
import os
import webbrowser

import uvicorn
from app import app


def find_free_port(preferred: int = 8000, max_attempts: int = 100) -> int:
    """
    Return a free TCP port on localhost.

    First tries the preferred port. If it is taken, scans upward until an
    available port is found. Falls back to asking the OS for an ephemeral
    port (bind to port 0) if the scan exhausts all attempts.
    """
    for port in range(preferred, preferred + max_attempts):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue

    # Fallback: let the OS pick an ephemeral port.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


if __name__ == "__main__":
    port = find_free_port()

    # Persist the port so the launcher (start_web.bat) can open the right URL.
    port_file = os.path.join(os.path.dirname(__file__), ".server_port")
    try:
        with open(port_file, "w", encoding="utf-8") as f:
            f.write(str(port))
    except OSError:
        pass

    url = f"http://127.0.0.1:{port}"
    print(f"Lead Generator web UI starting on {url}")

    # Open the browser automatically once the server is ready.
    try:
        webbrowser.open(url)
    except Exception:
        pass

    uvicorn.run(app, host="127.0.0.1", port=port)
