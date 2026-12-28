"""A public https address for this laptop, through a free Cloudflare quick tunnel. No account needed.

cloudflared connects outwards, so the router and firewall stay as they are. The address is new on every start.
"""
import re
import subprocess
import time


def open_tunnel(port, log_path):
    """Returns the running cloudflared process and its public address."""
    # An empty --config: a tunnel set up in ~/.cloudflared would otherwise change what this one serves.
    command = ["cloudflared", "tunnel", "--config", "/dev/null", "--no-autoupdate", "--url", f"http://127.0.0.1:{port}"]
    try:
        with open(log_path, "w") as log:
            process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT)
    except FileNotFoundError:
        raise SystemExit("cloudflared is missing. Install it with: brew install cloudflared")
    for _ in range(60):
        log = log_path.read_text()
        address = re.search(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com", log)
        if address and "Registered tunnel connection" in log:
            return process, address[0]
        if process.poll() is not None:
            break
        time.sleep(0.5)
    process.terminate()
    raise SystemExit(f"The public address could not be opened; see {log_path}")
