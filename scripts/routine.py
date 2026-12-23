"""Helper for the Claude routine (standard library only).

    python3 scripts/routine.py prepare            what to do now, with fresh data requested and waited for
    python3 scripts/routine.py submit "message"   commit and push the result, verified and retried

prepare prints one last line:  POKRACUJ <slot>  |  CEKEJ (run prepare again)  |  KONEC <reason>
"""
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
CONTEXT, REQUEST = ROOT / "data" / "context.json", ROOT / "data" / "collect-request.json"
FRESH_MIN = 15       # data may be this old when the analysis starts
WAIT_S = 510         # one call stays under the 10-minute limit of the shell tool
ALLOWED = ["data/analysis.json", "docs/alerts.json", "docs/events.json", "docs/improvements.md"]


def git(*a):
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True)


def load(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def age_min(iso, now):
    try:
        t = datetime.fromisoformat(iso.replace("Z", "+00:00"))
        return (now - (t if t.tzinfo else t.replace(tzinfo=timezone.utc))).total_seconds() / 60
    except (AttributeError, ValueError):
        return 1e9


def plan(now, state):
    """(slot, reason to stop). Same rule as current_slot in briefing.py."""
    done = state.get("published_keys", [])
    day = now.date().isoformat()
    missed = f"{day}-morning" not in done
    slot = "morning" if now.hour < 9 or (now.hour < 15 and missed) else f"intraday-{now.hour:02d}"
    if f"{day}-{slot}" in done:
        return slot, "hotovo"
    if slot == "morning" and now.astimezone(ZoneInfo("Europe/Prague")).strftime("%H%M") < "0715":
        return slot, "na ranní email je brzy"
    return slot, None


def push():
    """Push HEAD to main; True only when the remote really has it."""
    for i in range(4):
        if git("pull", "--rebase", "--autostash", "origin", "main").returncode != 0:
            git("rebase", "--abort")
        r = git("push", "origin", "HEAD:main")
        head = git("rev-parse", "HEAD").stdout.strip()
        if head and git("ls-remote", "origin", "refs/heads/main").stdout.startswith(head):
            return True
        print(f"push {i + 1}/4 neprošel: {r.stderr.strip()[-200:]}")
        time.sleep(5 * (i + 1))
    return False


def prepare():
    git("pull", "--rebase", "--autostash", "origin", "main")
    now = datetime.now(timezone.utc)
    slot, stop = plan(now, load(ROOT / "data" / "state.json"))
    if stop:
        return f"KONEC {stop}"

    def ready():
        c, t = load(CONTEXT), datetime.now(timezone.utc)
        return c.get("date") == t.date().isoformat() and c.get("slot") == slot and age_min(c.get("collected_at"), t) <= FRESH_MIN

    if ready():
        return f"POKRACUJ {slot}"
    if age_min(load(REQUEST).get("requested"), now) > 12:
        REQUEST.write_text(json.dumps({"requested": now.strftime("%Y-%m-%dT%H:%M:%SZ")}) + "\n", encoding="utf-8")
        git("add", "data/collect-request.json")
        git("commit", "-m", f"request collect {now.date()}")
        if not push():
            return "KONEC žádost o data se nepodařilo nahrát na GitHub"
        print("žádost o čerstvá data odeslána")
    end = time.time() + WAIT_S
    while time.time() < end:
        time.sleep(20)
        git("pull", "--rebase", "--autostash", "origin", "main")
        if ready():
            return f"POKRACUJ {slot}"
    return "CEKEJ"


def submit(msg):
    json.loads((ROOT / "data" / "analysis.json").read_text(encoding="utf-8"))  # a broken file must not be pushed
    git("add", *[f for f in ALLOWED if (ROOT / f).exists()])
    if git("diff", "--cached", "--quiet").returncode == 0:
        return "KONEC není co nahrát"
    git("commit", "-m", msg)
    if push():
        return "HOTOVO nahráno na main"
    branch = f"claude/analysis-{datetime.now(timezone.utc):%Y%m%d-%H%M}"
    r = git("push", "origin", f"HEAD:refs/heads/{branch}")
    return f"HOTOVO nahráno do {branch}" if r.returncode == 0 else f"CHYBA nahrání selhalo: {r.stderr.strip()[-200:]}"


if __name__ == "__main__":
    print(prepare() if sys.argv[1:2] == ["prepare"] else submit(sys.argv[2]))
