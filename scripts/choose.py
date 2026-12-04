"""Apply Filip's choice between two improvement variants.

The Sunday improver prepares a proposal with variants A and B (branches claude/variant-<id>-a/-b,
previews in docs/lab/<id>/) and lists it in docs/lab/proposals.json. Filip picks one by opening
a GitHub issue titled "Volba <id>: a" (or b, or nic). The choose.yml workflow then runs:

    python scripts/choose.py "<issue title>" "<issue body>"

It merges the chosen branch into main only if it touches nothing but scripts/ and docs/ and the
offline selftest passes, then records the choice in docs/preferences.md so later proposals
follow Filip's taste. Prints a Czech message for the issue comment to stdout (last line).
"""
import json
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROPOSALS = ROOT / "docs" / "lab" / "proposals.json"
PREFS = ROOT / "docs" / "preferences.md"
ALLOWED = ("scripts/", "docs/")


def git(*args, check=True):
    return subprocess.run(["git", *args], cwd=ROOT, check=check, capture_output=True, text=True)


def record(p: dict, key: str, note: str) -> None:
    body = PREFS.read_text(encoding="utf-8") if PREFS.exists() else "# Filipův vkus\n\nCo si Filip vybral z návrhů vylepšení. Vylepšovatel se podle toho řídí u dalších návrhů.\n\n"
    if key == "nic":
        line = f"- {date.today()}: **{p['title']}**: nechtěl ani jednu variantu."
    else:
        v = next(v for v in p["variants"] if v["key"] == key)
        others = "; ".join(f"{o['label']} ({o['desc']})" for o in p["variants"] if o["key"] != key)
        line = f"- {date.today()}: **{p['title']}**: vybral **{v['label']}** ({v['desc']}). Nevybral: {others}."
    if note:
        line += f" Poznámka: „{note}“"
    PREFS.write_text(body.rstrip() + "\n" + line + "\n", encoding="utf-8")


def main(title: str, note: str) -> str:
    m = re.match(r"^\s*Volba\s+(\S+?):\s*([a-z]+)\s*$", title, re.I)
    if not m:
        return "Volbu jsem nepoznal. Název má vypadat třeba takhle: „Volba 2026-12-06-email: a“."
    pid, key = m.group(1), m.group(2).lower()
    data = json.loads(PROPOSALS.read_text(encoding="utf-8"))
    p = next((x for x in data["proposals"] if x["id"] == pid), None)
    if not p:
        return f"Návrh {pid} neznám."
    if p.get("status") != "open":
        return f"Návrh {pid} už je uzavřený ({p.get('status')})."
    keys = [v["key"] for v in p["variants"]]
    if key not in keys + ["nic"]:
        return f"Varianta {key} v návrhu {pid} není. Možnosti: {', '.join(keys)} nebo nic."
    note = note.strip()[:500]

    msg = ""
    if key == "nic":
        p["status"] = "rejected"
        msg = f"Beru na vědomí, návrh „{p['title']}“ zahazuji. Zapsal jsem si to, aby další návrhy šly jinou cestou."
    else:
        branch = next(v for v in p["variants"] if v["key"] == key)["branch"]
        if git("fetch", "origin", branch, check=False).returncode != 0:
            return f"Větev {branch} jsem nenašel, nic jsem neměnil. Vylepšovatel to v neděli opraví."
        changed = git("diff", "--name-only", "HEAD...FETCH_HEAD").stdout.split()
        bad = [f for f in changed if not f.startswith(ALLOWED)]
        if bad:
            p["status"] = "failed"
            msg = f"Varianta mění soubory mimo scripts/ a docs/ ({', '.join(bad)}), takže ji automaticky nepřijmu."
        elif git("merge", "--no-ff", "-m", f"Přijata varianta {key} návrhu {pid}", "FETCH_HEAD", check=False).returncode != 0:
            git("merge", "--abort", check=False)
            p["status"] = "failed"
            msg = "Variantu nešlo sloučit s aktuální verzí (konflikt). Vylepšovatel ji v neděli připraví znovu."
        else:
            test = subprocess.run([sys.executable, "scripts/selftest.py"], cwd=ROOT, capture_output=True, text=True)
            if test.returncode != 0:
                git("reset", "--hard", "HEAD~1")
                p["status"] = "failed"
                msg = "Varianta neprošla automatickým testem, takže jsem ji nepřijal. Vylepšovatel ji v neděli opraví."
            else:
                p["status"] = "chosen"
                msg = f"Hotovo, varianta {key.upper()} ({next(v for v in p['variants'] if v['key'] == key)['label']}) je nasazená. Dashboard se obnoví do pár minut, email od dalšího rána."
    p["chosen"], p["decided"], p["note"] = key, str(date.today()), note
    if p["status"] in ("chosen", "rejected"):
        record(p, key, note)
    PROPOSALS.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return msg


if __name__ == "__main__":
    print(main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else ""))
