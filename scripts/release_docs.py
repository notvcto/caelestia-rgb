"""Render the stable release link and GitHub Wiki from the versioned guides."""
import json
from pathlib import Path
import re
import sys

release = json.load(sys.stdin)
tag = release["tag_name"]
if release["draft"] or release["prerelease"] or not re.fullmatch(r"v\d+\.\d+\.\d+", tag):
    raise ValueError("Expected a published stable release")
base = "https://github.com/notvcto/caelestia-rgb"
title = " ".join((release["name"] or tag).split())
title = title.replace("[", r"\[").replace("]", r"\]")
banner = f"**Latest release** [{title}]({base}/releases/tag/{tag})"
readme = Path("README.md")
updated, count = re.subn(r"^<!-- latest-release -->.*$", lambda _: "<!-- latest-release --> " + banner,
                         readme.read_text(), flags=re.M)
if count != 1:
    raise ValueError("Expected exactly one README release marker")

docs, wiki = map(Path, sys.argv[1:])
pages = {"README": "Home", "operations": "Commands-and-troubleshooting"}
for file in sorted(docs.glob("*.md")):
    pages.setdefault(file.stem, file.stem.capitalize())
if not all((docs / f"{name}.md").is_file() for name in pages):
    raise ValueError("Missing wiki source page")


def link(match):
    name = match[1]
    if name.startswith("../"):
        return f"]({base}/blob/{tag}/{name[3:]}.md"
    return f"]({base}/wiki/{pages[name]}"


sidebar = ["**caelestia-rgb**", ""]
for name, slug in pages.items():
    body = (docs / f"{name}.md").read_text()
    body = re.sub(r"\]\(((?:\.\./)?[\w-]+)\.md(?=[#)])", link, body)
    page = wiki / f"{slug}.md"
    if page.is_symlink():
        raise ValueError("Unexpected wiki symlink")
    page.write_text(f"[{tag}]({base}/releases/tag/{tag}) · [Source]({base}/blob/main/docs/{name}.md)\n\n" + body)
    sidebar.append(f"- [{slug.replace('-', ' ')}]({base}/wiki/{slug})")
sidebar.extend(["", banner, "", f"[Report an issue]({base}/issues/new/choose)"])
(wiki / "_Sidebar.md").write_text("\n".join(sidebar) + "\n")
readme.write_text(updated)
