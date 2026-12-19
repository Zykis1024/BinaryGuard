"""Check both guides offline. With --demo, run the documented Linux quickstart."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import unquote
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
HOMES = ("README.md", "README.zh-CN.md")


def links(page):
    # Guides use inline links and unique, punctuation-free heading anchors.
    text = re.sub(r"^```.*?^```", "", page.read_text(encoding="utf-8"), flags=re.M | re.S)
    for link in re.findall(r"\]\(([^)]+)\)", text):
        if link.startswith("https://"):
            continue
        path, _, anchor = unquote(link).partition("#")
        target = (page.parent / path).resolve() if path else page
        if not target.is_relative_to(ROOT) or not target.is_file():
            raise ValueError(f"{page.name} has a broken local link {link}")
        if anchor:
            titles = re.findall(r"^#+ (.+)$", target.read_text(encoding="utf-8"), re.M)
            if anchor not in {title.lower().replace(" ", "-") for title in titles}:
                raise ValueError(f"{page.name} has a broken heading link {link}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true")
    args = parser.parse_args()
    example = json.loads((ROOT / "experiments/phase-5/arm64/negative.json").read_bytes())
    for name in HOMES:
        links(ROOT / name)
        page = (ROOT / name).read_text(encoding="utf-8")
        for row in example["artifacts"]:
            status = row["rules"]["elf.dependencies"]
            if f'| `{row["path"]}` | `{row["sha256"][:12]}` | **{status}** | pass |' not in page:
                raise ValueError(f"stale paired example in {name}")
    for page in (ROOT / "docs").glob("*.md"):
        links(page)
    for asset in (ROOT / "docs/media").glob("*.svg"):
        ET.parse(asset)
    subprocess.run([sys.executable, "-I", "tools/readme_chart.py", "--check"], cwd=ROOT, check=True)
    if args.demo:
        output = subprocess.check_output(["sh", "examples/quickstart.sh"], cwd=ROOT, text=True)
        for name in HOMES:
            snippet, = re.findall(r"^```text\n(.*?)^```", (ROOT / name).read_text(encoding="utf-8"),
                                  re.M | re.S)
            if not output.endswith(snippet):
                raise ValueError(f"unexpected demo transcript in {name}")
        print(snippet, end="")
    print("Documentation links, SVGs and measured chart passed")


if __name__ == "__main__":
    main()
