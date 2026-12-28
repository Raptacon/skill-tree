#!/usr/bin/env python3
"""Fail if anything that looks like personal data is in content/ - this repo is
public, so people data belongs in the team roster (Google Sheets), never here.

Flags emails, phone numbers and 8-digit numbers (school IDs). People in YAML are
`{name, github}` only (docs/adr/0004).

Also fails on sign-off rules the members portal would refuse: a `signoff` item
or part with no `by`, or a `by` naming anyone but a mentor, the board or a
sign-off role from roles.yml (never a student, parent, volunteer or condition).
An item signed off part by part needs a `by` on each part.
"""

import os
import re
import sys

import common

CHECKS = [
    ("email address", re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")),
    ("phone number", re.compile(r"\(?\b\d{3}\)?[-. ]\d{3}[-. ]\d{4}\b")),
    ("8-digit ID", re.compile(r"(?<![\d.])\d{8}(?![\d.])")),
]

ALLOWED = set()


def lint_file(path):
    problems = []
    with open(path) as f:
        for lineno, line in enumerate(f, 1):
            for label, pattern in CHECKS:
                for match in pattern.findall(line):
                    if match not in ALLOWED:
                        problems.append(f"{path}:{lineno}: {label} '{match}'")
    return problems


SIGNER_MEMBER_ROLES = {"mentor", "board"}
MENTOR_SIGNERS = {"mentor", "lead-mentor", "subteam-mentor", "safety-officer"}
# signers who own items no mentor needs to sign: board business and the food sign-up
NON_MENTOR_OWNERS = {"board", "board-president", "board-president-elect", "board-treasurer", "board-secretary",
                     "board-at-large", "food-coordinator"}


def by_roles(by):
    """Every role a `verify.by` rule names, through any_of / all_of."""
    if isinstance(by, list):
        return [r for b in by for r in by_roles(b)]
    if not isinstance(by, dict):
        return [str(by)]
    roles = [by["role"]] if "role" in by else []
    for key in ("any_of", "all_of"):
        roles += by_roles(by.get(key, []))
    return roles


def lint_signers():
    """Sign-off rules that name no signer, or a signer the portal refuses."""
    allowed = SIGNER_MEMBER_ROLES | {r["id"] for r in common.load_roles()["signoff_roles"]}
    problems = []
    for tree_id, doc in common.load_v2_trees().items():
        for item in doc["items"]:
            verify = item.get("verify") or {}
            if "ref" in item or verify.get("method") != "signoff":
                continue
            parts = item.get("parts", [])
            # an item signed off part by part needs a `by` on every part instead
            rules = [(f" part {p['id']}", p.get("by")) for p in parts]
            if not parts or "by" in verify:
                rules.insert(0, ("", verify.get("by")))
            for where, by in rules:
                if by is None:
                    problems.append(f"{tree_id}: {item['id']}{where}: signoff with no `by` - nobody can sign it off")
                    continue
                roles = set(by_roles(by))
                for role in sorted(roles):
                    if role not in allowed:
                        problems.append(f"{tree_id}: {item['id']}{where}: '{role}' can't sign off - use mentor, board or a signoff role")
                if not roles & MENTOR_SIGNERS and not roles <= NON_MENTOR_OWNERS:
                    problems.append(f"{tree_id}: {item['id']}{where}: no mentor can sign it off - add the subteam mentor")
                elif "subteam-lead" in roles and not roles & {"mentor", "subteam-mentor"}:
                    problems.append(f"{tree_id}: {item['id']}{where}: a subteam lead can sign it but no subteam mentor can")
    return problems


def lint_prerequisites():
    """Items above Novice (and side quests in tiered trees) with no `requires`: the
    members portal blocks a pass until its prerequisites are done, so an item
    with none is open to everyone in the tree."""
    warnings = []
    for tree_id, doc in common.load_v2_trees().items():
        tiered = any("tier" in i for i in doc["items"])
        for item in doc["items"]:
            if "ref" in item or item.get("requires"):
                continue
            if (item.get("tier") or 0) >= 2 or (tiered and item.get("side_quest")):
                warnings.append(f"warning: {tree_id}: {item['id']}: no `requires` - anyone in the tree can be signed off")
    return warnings


def lint_practicals():
    """Items in a tier verified by practical test (tiers.yml) with no `practical`:
    the signer has nothing written down to test against."""
    tested = {t["id"] for t in common.load_yaml("tiers.yml")["tiers"] if t.get("verification") == "practical_test"}
    return [f"warning: {tree_id}: {item['id']}: tier {item['tier']} is verified by a practical test, but it has no `practical`"
            for tree_id, doc in common.load_v2_trees().items() for item in doc["items"]
            if "ref" not in item and item.get("tier") in tested and not item.get("practical")]


def main():
    for w in lint_practicals():
        print(w)
    for w in lint_prerequisites():
        print(w)
    signers = lint_signers()
    for p in signers:
        print(p)
    if signers:
        sys.exit(f"{len(signers)} sign-off rule problem(s)")
    problems = []
    for dirpath, _, files in os.walk(common.DATA):
        for name in sorted(files):
            if name.endswith((".yml", ".yaml")):
                problems += lint_file(os.path.join(dirpath, name))
    for p in problems:
        print(p)
    if problems:
        sys.exit(f"{len(problems)} possible personal-data finding(s) - people data goes in the roster, not the repo")
    print("no personal data found")


if __name__ == "__main__":
    main()
