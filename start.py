"""
One-click launcher for the Lead Generator web UI.

Creates the venv (if missing), installs dependencies (first time only),
installs Playwright Chromium, then starts the web server on a dynamic
port and opens your browser.

Usage:
    myenv/Scripts/python.exe start.py
    # or simply:
    python start.py
"""

import os
import subprocess
import sys
import webbrowser

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
VENV_PY = os.path.join(PROJECT_ROOT, "myenv", "Scripts", "python.exe")
MARKER = os.path.join(PROJECT_ROOT, "myenv", ".launcher_ready")
WEB_APP = os.path.join(PROJECT_ROOT, "web", "run.py")


def run(cmd, **kwargs):
    """Run a command and return its return code."""
    print(f"> {' '.join(cmd) if isinstance(cmd, list) else cmd}")
    return subprocess.call(cmd, cwd=PROJECT_ROOT, **kwargs)


def main():
    print("=" * 50)
    print("  Lead Generator - Starting...")
    print("=" * 50)
    print()

    # Step 1: Create venv if missing
    if not os.path.exists(VENV_PY):
        print("[1/3] Creating virtual environment...")
        rc = run([sys.executable, "-m", "venv", "myenv"])
        if rc != 0:
            print("\nERROR: Could not create virtual environment.")
            input("Press Enter to exit.")
            return 1
    else:
        print("[1/3] Virtual environment already present - skipping creation.")

    # Step 2: Install dependencies (first time only)
    if not os.path.exists(MARKER):
        print("[2/3] Installing dependencies (first time only)...")
        rc = run([VENV_PY, "-m", "pip", "install", "--disable-pip-version-check",
                  "-q", "-r", "requirements_relaxed.txt"])
        if rc != 0:
            print("\nERROR: Failed to install dependencies.")
            input("Press Enter to exit.")
            return 1
        run([VENV_PY, "-m", "playwright", "install", "chromium"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        with open(MARKER, "w") as f:
            f.write("setup complete\n")
        print("      Dependencies installed.")
    else:
        print("[2/3] Dependencies already installed - skipping.")

    # Step 3: Start the web server
    print("[3/3] Starting web interface...")
    print("      The browser will open automatically once the server is ready.")
    print("      Close this window or press Ctrl+C to stop the server.")
    print("=" * 50)
    print()

    # Run web/run.py using the venv python (this blocks until server stops)
    rc = run([VENV_PY, WEB_APP])

    print()
    print("Server stopped.")
    input("Press Enter to exit.")
    return rc


if __name__ == "__main__":
    sys.exit(main())
