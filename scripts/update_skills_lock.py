"""Regenerate skills-lock.json from .claude/skills (run from repo root)."""

import hashlib
import json
import pathlib
import sys

root = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".")
skills = root / ".claude" / "skills"
PSTACK = {
    "source": "github.com/cursor/plugins (pstack)",
    "commit": "ecaecf2a4bcdf75d2e0ebfcd3a20dcdbcb2320a8",
    "author": "Lauren Tan (poteto)",
    "license": "MIT",
}
SEC = {
    "source": "github.com/openai/skills (skills/.curated/security-best-practices), trimmed: see TRIMMED.md",
    "commit": "5c8f1e26803bcfaffeceef1e7accbcf7e388417a",
    "license": "Apache-2.0",
}
FRONTEND = {
    "source": "github.com/anthropics/skills (skills/frontend-design)",
    "commit": "41bbe19d1a1a7eaab5e7bb9050a417e5c6cffc8f",
    "author": "Anthropic",
    "license": "Apache-2.0",
}
PROJECT = {"source": "this repository", "author": "Đoàn Hoàng Việt"}
PROJECT_SKILLS = {"add-legal-rule", "trustagent-harness", "verify-trustagent"}
out = {}
for d in sorted(p for p in skills.iterdir() if p.is_dir()):
    if d.name == "viet-van-tu-nhien":
        continue
    f = d / "SKILL.md"
    meta = {"security-best-practices": SEC, "frontend-design": FRONTEND}.get(d.name)
    meta = meta or (PROJECT if d.name in PROJECT_SKILLS else PSTACK)
    digest = hashlib.sha256(f.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    out[d.name] = {**meta, "file": f.relative_to(root).as_posix(), "sha256": digest}
text = json.dumps({"version": 1, "skills": out}, indent=2, ensure_ascii=False) + "\n"
(root / "skills-lock.json").write_text(text, encoding="utf-8")
print(len(out))
