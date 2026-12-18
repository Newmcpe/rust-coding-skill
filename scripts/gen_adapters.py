#!/usr/bin/env python3
"""Generate every adapter front door from SKILL.md, the single source of truth.

SKILL.md is the canonical ruleset. AGENTS.md, the Cursor/Cline/Windsurf/Copilot
adapters, and references/README.md are derived from it, so a rule can never be
updated in one front door and go stale in the others.

    python3 scripts/gen_adapters.py            # write the generated files
    python3 scripts/gen_adapters.py --check     # fail if they are out of date (CI)

Compact adapters are condensed mechanically: each procedure step keeps its bold
lead-in plus the reference it points at, and each non-negotiable keeps the clause
before its em dash. Nothing is retyped by hand.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "SKILL.md"

GENERATED_NOTE = "<!-- Generated from SKILL.md by scripts/gen_adapters.py — do not edit by hand. -->"


# --------------------------------------------------------------------------- parsing
def read_skill() -> tuple[str, dict[str, str]]:
    raw = SKILL.read_text(encoding="utf-8").replace("\r\n", "\n")
    _, front, body = raw.split("---\n", 2)
    sections: dict[str, str] = {}
    current = None
    buf: list[str] = []
    for line in body.split("\n"):
        if line.startswith("## "):
            if current:
                sections[current] = "\n".join(buf).strip("\n")
            current = line[3:].strip()
            buf = []
        elif current:
            buf.append(line)
    if current:
        sections[current] = "\n".join(buf).strip("\n")
    return front, sections


def procedure_steps(text: str) -> list[tuple[str, str]]:
    """(bold lead-in, reference file) for each numbered step."""
    out = []
    for item in re.findall(r"^\d+\.\s+(.*)$", text, re.M):
        lead = re.match(r"\*\*(.+?)\*\*", item)
        ref = re.findall(r"references/([a-z-]+\.md)", item)
        out.append((lead.group(1) if lead else item, ref[-1] if ref else ""))
    return out


def bullet_heads(text: str) -> list[str]:
    """Clause before the em dash of each top-level bullet, else its first sentence."""
    heads = []
    for item in re.findall(r"^- (.*)$", text, re.M):
        head = item.split(" — ", 1)[0]
        head = re.split(r"(?<=[a-z`\)])\. ", head, maxsplit=1)[0]
        heads.append(head.rstrip(".").strip())
    return heads


def first_sentence(text: str) -> str:
    prose = next(p for p in text.split("\n\n") if p.strip() and not p.startswith(("|", "```")))
    return prose.split(". ")[0].strip() + "."


def table(text: str) -> str:
    return "\n".join(l for l in text.split("\n") if l.startswith("|"))


# --------------------------------------------------------------------------- rendering
def render_agents(sections: dict[str, str]) -> str:
    order = [
        "Task triage",
        "Edition and toolchain baseline",
        "Core operating procedure",
        "Non-negotiables",
        "When the rules relax",
        "Reference map",
        "Verification",
    ]
    parts = [
        "# Idiomatic Rust — agent ruleset",
        "",
        GENERATED_NOTE,
        "",
        "Cross-agent instructions ([AGENTS.md](https://agents.md) standard) for any coding agent "
        "producing or changing Rust. Claude Code reads `SKILL.md`; this file is the portable "
        "equivalent for Codex, Zed, Aider, Jules, and anything else that honours `AGENTS.md`. "
        "The detailed rules live in `references/` — open the one a task needs rather than loading "
        "everything.",
        "",
    ]
    for name in order:
        parts += [f"## {name}", "", sections[name], ""]
    return "\n".join(parts).rstrip() + "\n"


def render_compact(sections: dict[str, str], title: str, intro: str, front_matter: str = "") -> str:
    steps = procedure_steps(sections["Core operating procedure"])
    lines = [front_matter] if front_matter else []
    lines += [f"# {title}", "", GENERATED_NOTE, "", intro, ""]

    lines += ["## Baseline", "", first_sentence(sections["Edition and toolchain baseline"]), ""]

    lines += ["## Triage", ""]
    for row in table(sections["Task triage"]).split("\n")[2:]:
        cells = [c.strip() for c in row.strip("|").split("|")]
        lines.append(f"- **{cells[0]}** → {cells[1]}")
    lines.append("")

    lines += ["## Procedure", ""]
    for n, (lead, ref) in enumerate(steps, 1):
        suffix = f" → `references/{ref}`" if ref else ""
        lines.append(f"{n}. **{lead}**{suffix}")
    lines.append("")

    lines += ["## Non-negotiables", ""]
    lines += [f"- {h}." for h in bullet_heads(sections["Non-negotiables"])]
    lines.append("")

    lines += [
        "## Relaxations",
        "",
        "Tests, benches, examples, `main`, build scripts, and proc macros may `expect`; "
        "prototypes may skip custom errors when asked. Never relaxed: a `// SAFETY:` comment on "
        "every `unsafe`, no swallowed errors, no unverified success claims.",
        "",
        "## Verification",
        "",
        "For compatible features run `cargo fmt --all -- --check`, `cargo clippy --all-targets --all-features -- -D warnings`, "
        "`cargo test --all-features`. Otherwise test supported combinations separately. (Bundled: `scripts/check.sh` / `scripts/check.ps1`). No crate to run it in? Compile "
        "the snippet in a scratch crate and say which checks you could not run.",
        "",
        "Full ruleset in `AGENTS.md`; per-topic detail on demand in `references/`.",
    ]
    return "\n".join(lines).rstrip() + "\n"


def render_reference_index() -> str:
    rows = []
    for path in sorted((ROOT / "references").glob("*.md")):
        if path.name == "README.md":
            continue
        text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
        body = text.split("\n", 1)[1]
        summary = next(p for p in body.split("\n\n") if p.strip() and not p.startswith("#"))
        summary = " ".join(summary.split())
        if len(summary) > 150:
            summary = summary[:147].rsplit(" ", 1)[0] + "…"
        rows.append((path.name, len(text.split("\n")), summary))

    out = [
        "# Reference index",
        "",
        GENERATED_NOTE,
        "",
        "Open a file when the task touches its area — not upfront. Line counts are here so you can "
        "budget context before reading.",
        "",
        "| Reference | Lines | Covers |",
        "| --- | ---: | --- |",
    ]
    out += [f"| `{name}` | {lines} | {summary} |" for name, lines, summary in rows]
    out += ["", f"Total: {sum(r[1] for r in rows)} lines across {len(rows)} files."]
    return "\n".join(out) + "\n"


# --------------------------------------------------------------------------- targets
def build() -> dict[Path, str]:
    _, sections = read_skill()
    cursor_front = (
        "---\n"
        "description: Idiomatic Rust ruleset — clean, correct, clippy-clean Rust\n"
        'globs: ["**/*.rs"]\n'
        "alwaysApply: false\n"
        "---\n"
    )
    intro = (
        "When writing, refactoring, reviewing, or debugging Rust, follow this ruleset."
    )
    return {
        ROOT / "AGENTS.md": render_agents(sections),
        ROOT / ".clinerules": render_compact(sections, "Idiomatic Rust", intro),
        ROOT / ".windsurfrules": render_compact(sections, "Idiomatic Rust", intro),
        ROOT / ".cursor/rules/idiomatic-rust.mdc": render_compact(
            sections, "Idiomatic Rust", intro, front_matter=cursor_front
        ),
        ROOT / ".github/copilot-instructions.md": render_compact(
            sections, "Idiomatic Rust", intro
        ),
        ROOT / "references/README.md": render_reference_index(),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="fail if a generated file is stale")
    args = parser.parse_args()

    stale = []
    for path, content in build().items():
        current = path.read_text(encoding="utf-8").replace("\r\n", "\n") if path.exists() else None
        if args.check:
            if current != content:
                stale.append(path.relative_to(ROOT))
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8", newline="\r\n")
            print(f"{'updated' if current != content else 'unchanged'} {path.relative_to(ROOT)}")

    if args.check and stale:
        print("stale generated files (run scripts/gen_adapters.py):", file=sys.stderr)
        for p in stale:
            print(f"  {p}", file=sys.stderr)
        return 1
    if args.check:
        print("generated files are up to date")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
