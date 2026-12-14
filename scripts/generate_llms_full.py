#!/usr/bin/env python3
"""Generate llms-full.txt and zh/llms-full.txt from Hugo's rendered Markdown outputs."""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urlparse

LINK_RE = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+\.md)\)")


def build_llms_full(public_dir: Path, llms_txt_path: Path, out_path: Path) -> int:
    if not llms_txt_path.exists():
        return 0

    text = llms_txt_path.read_text(encoding="utf-8")
    seen: set[Path] = set()
    sections: list[str] = []

    # Preserve the header/summary from llms.txt
    header_lines: list[str] = []
    for line in text.splitlines():
        if line.startswith("## "):
            break
        header_lines.append(line)
    if header_lines:
        sections.append("\n".join(header_lines).strip())

    for title, url in LINK_RE.findall(text):
        parsed = urlparse(url)
        # Strip the /TerraBound-Docs/ base path prefix if present
        rel = parsed.path.lstrip("/")
        if rel.startswith("TerraBound-Docs/"):
            rel = rel[len("TerraBound-Docs/") :]
        md_file = public_dir / rel
        if not md_file.exists() or md_file in seen:
            continue
        seen.add(md_file)
        content = md_file.read_text(encoding="utf-8").strip()
        if not content:
            continue
        sections.append(f"---\n\n<!-- source: {url} | title: {title} -->\n\n{content}")

    out_path.write_text("\n\n".join(sections) + "\n", encoding="utf-8")
    return len(seen)


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    public_dir = root / "public"
    en_count = build_llms_full(public_dir, public_dir / "llms.txt", public_dir / "llms-full.txt")
    zh_count = build_llms_full(public_dir, public_dir / "zh" / "llms.txt", public_dir / "zh" / "llms-full.txt")
    print(f"Generated llms-full.txt ({en_count} pages) and zh/llms-full.txt ({zh_count} pages)")


if __name__ == "__main__":
    main()
