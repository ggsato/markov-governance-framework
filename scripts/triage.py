#!/usr/bin/env python3
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Tuple

import yaml

ROOT = Path(__file__).resolve().parents[1]
FINDINGS_MD = ROOT / "specs" / "triage" / "findings.md"
REPORT_MD = ROOT / "specs" / "triage" / "triage_report.md"

YAML_BLOCK_RE = re.compile(r"```yaml\s*(.*?)\s*```", re.DOTALL | re.IGNORECASE)


@dataclass
class Finding:
    raw: Dict[str, Any]

    @property
    def id(self) -> str:
        return str(self.raw.get("id", "")).strip()

    @property
    def severity(self) -> str:
        return str(self.raw.get("severity", "minor")).strip()

    @property
    def decision(self) -> str:
        return str(self.raw.get("decision", "TBD")).strip().lower()

    @property
    def unknowns(self) -> List[str]:
        u = self.raw.get("unknowns") or []
        return [str(x).strip() for x in u if str(x).strip()]

    @property
    def spec_refs(self) -> List[str]:
        r = self.raw.get("spec_refs") or []
        return [str(x).strip() for x in r if str(x).strip()]

    @property
    def contract_refs(self) -> List[str]:
        r = self.raw.get("contract_refs") or []
        return [str(x).strip() for x in r if str(x).strip()]

    @property
    def drop_reason(self) -> str:
        return str(self.raw.get("drop_reason", "")).strip()

    def expected(self) -> str:
        return str(self.raw.get("expected", "")).strip()

    def actual(self) -> str:
        return str(self.raw.get("actual", "")).strip()


def load_findings(md_path: Path) -> List[Finding]:
    text = md_path.read_text(encoding="utf-8")
    blocks = YAML_BLOCK_RE.findall(text)
    findings: List[Finding] = []
    for b in blocks:
        try:
            data = yaml.safe_load(b) or {}
        except Exception as e:
            data = {"id": "PARSE_ERROR", "decision": "tbd", "notes": f"YAML parse error: {e}"}
        if not isinstance(data, dict):
            data = {"id": "INVALID_BLOCK", "decision": "tbd", "notes": "YAML block is not a mapping"}
        findings.append(Finding(raw=data))
    return findings


def validate(findings: List[Finding]) -> List[str]:
    errs: List[str] = []
    for f in findings:
        if not f.id:
            errs.append("Finding missing id")
            continue

        if f.decision not in {"in_spec_fix", "delta", "drop"}:
            errs.append(f"{f.id}: decision is not finalized (decision={f.raw.get('decision')!r})")

        if f.decision == "in_spec_fix":
            if not (f.spec_refs or f.contract_refs):
                errs.append(f"{f.id}: in_spec_fix requires spec_refs or contract_refs (at least 1)")

        if f.decision == "drop":
            if not f.drop_reason:
                errs.append(f"{f.id}: drop requires drop_reason")

        if f.unknowns:
            errs.append(f"{f.id}: unknowns still present (Step 4.1 should resolve or decide delta/drop)")

    return errs


def categorize(findings: List[Finding]) -> Tuple[List[Finding], List[Finding], List[Finding]]:
    in_spec: List[Finding] = []
    delta: List[Finding] = []
    drop: List[Finding] = []
    for f in findings:
        if f.decision == "in_spec_fix":
            in_spec.append(f)
        elif f.decision == "delta":
            delta.append(f)
        elif f.decision == "drop":
            drop.append(f)
    return in_spec, delta, drop


def render_report(findings: List[Finding], in_spec: List[Finding], delta: List[Finding], drop: List[Finding]) -> str:
    lines: List[str] = []
    lines.append("# Triage Report\n")
    lines.append("> Step 4.1 output. All findings must be finalized to proceed.\n")
    lines.append(f"- total: {len(findings)} / in_spec_fix: {len(in_spec)} / delta: {len(delta)} / drop: {len(drop)}\n")

    def add_item(f: Finding) -> None:
        lines.append(f"- **{f.id}** ({f.severity})")
        exp = f.expected()
        act = f.actual()
        if exp:
            lines.append(f"  - expected: {exp}")
        if act:
            lines.append(f"  - actual: {act}")
        if f.spec_refs:
            lines.append("  - spec_refs:")
            for r in f.spec_refs:
                lines.append(f"    - {r}")
        if f.contract_refs:
            lines.append("  - contract_refs:")
            for r in f.contract_refs:
                lines.append(f"    - {r}")
        if f.decision == "drop":
            lines.append(f"  - drop_reason: {f.drop_reason}")
        lines.append("")

    lines.append("## 1. In-spec fix\n")
    if not in_spec:
        lines.append("- (none)\n")
    else:
        for f in in_spec:
            add_item(f)

    lines.append("## 2. Delta\n")
    if not delta:
        lines.append("- (none)\n")
    else:
        for f in delta:
            add_item(f)

    lines.append("## 3. Drop\n")
    if not drop:
        lines.append("- (none)\n")
    else:
        for f in drop:
            add_item(f)

    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    if not FINDINGS_MD.exists():
        raise SystemExit(f"findings.md not found: {FINDINGS_MD}")

    findings = load_findings(FINDINGS_MD)

    errs = validate(findings)
    if errs:
        msg = ["❌ triage failed (unfinalized or invalid findings):"]
        msg.extend([f"- {e}" for e in errs])
        raise SystemExit("\n".join(msg))

    in_spec, delta, drop = categorize(findings)
    report = render_report(findings, in_spec, delta, drop)

    REPORT_MD.parent.mkdir(parents=True, exist_ok=True)
    REPORT_MD.write_text(report, encoding="utf-8")
    print(f"✅ generated: {REPORT_MD}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())