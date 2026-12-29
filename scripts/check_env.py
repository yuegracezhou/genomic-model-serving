"""Read-only local tool checks. Does not print credentials, paths or repo URLs."""
import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(*args):
    cmd = shutil.which(args[0])
    if not cmd:
        return None
    try:
        p = subprocess.run([cmd, *args[1:]], cwd=ROOT, timeout=10,
                           stdin=subprocess.DEVNULL, capture_output=True,
                           text=True, errors="replace")
        if p.returncode == 0:
            return p.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        pass
    return None


def main():
    print(platform.system(), platform.machine(), "Python", platform.python_version())
    ok = True
    for cmd in [("git", "--version"), ("docker", "--version"),
                ("kubectl", "version", "--client"), ("kind", "version"),
                ("helm", "version", "--short"), ("gh", "--version"),
                ("conda", "--version")]:
        optional = cmd[0] in ("gh", "conda")
        out = run(*cmd)
        print(cmd[0] + (" (optional)" if optional else ""), "-",
              out.splitlines()[0] if out else "missing or unavailable")
        if not optional and not out:
            ok = False
    if shutil.which("docker"):
        server = run("docker", "version", "--format", "{{.Server.Version}}")
        print("Docker engine -", server or "unreachable, check Docker Desktop or context")
        ok = ok and bool(server)
    if shutil.which("git"):
        for field in ("user.name", "user.email"):
            print("Git", field, "-", "set" if run("git", "config", "--get", field) else "missing")
        repo = run("git", "rev-parse", "--show-toplevel")
        if repo and Path(repo).resolve() == ROOT:
            print("Git branch -", run("git", "branch", "--show-current") or "unknown")
            print("Git origin -", "configured" if run("git", "remote", "get-url", "origin") else "missing")
        else:
            print("Git - no repository initialized at project root")
    if shutil.which("gh"):
        auth = run("gh", "auth", "status", "--hostname", "github.com")
        print("GitHub CLI -", "authenticated" if auth is not None else "not signed in or unable to verify")
    print("Deployment tools -", "available" if ok else "review missing tools above")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
