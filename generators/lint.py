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


def by_passed(by):
    """Every `passed` list a rule names, through any_of / all_of. A `{passed: [item ids]}`
    leaf matches anyone who has passed every listed item (optionally narrowed by role/tree)."""
    if isinstance(by, list):
        return [p for b in by for p in by_passed(b)]
    if not isinstance(by, dict):
        return []
    found = [by["passed"]] if "passed" in by else []
    for key in ("any_of", "all_of"):
        found += by_passed(by.get(key, []))
    return found


def strip_passed(by):
    """The rule without its `passed` leaves, so by_roles sees only plain role rules."""
    if isinstance(by, list):
        return [strip_passed(b) for b in by if not (isinstance(b, dict) and "passed" in b)]
    if not isinstance(by, dict) or "passed" in by:
        return {}
    return {k: strip_passed(v) if k in ("any_of", "all_of") else v for k, v in by.items()}


def passed_leaves(by):
    """Every `{passed: ...}` leaf in a rule, through any_of / all_of."""
    if isinstance(by, list):
        return [leaf for b in by for leaf in passed_leaves(b)]
    if not isinstance(by, dict):
        return []
    leaves = [by] if "passed" in by else []
    for key in ("any_of", "all_of"):
        leaves += passed_leaves(by.get(key, []))
    return leaves


def passed_leaf_roles(by):
    """Roles that narrow a `passed` leaf, which may be any member role."""
    if isinstance(by, list):
        return [r for b in by for r in passed_leaf_roles(b)]
    if not isinstance(by, dict):
        return []
    roles = [by["role"]] if "passed" in by and "role" in by else []
    for key in ("any_of", "all_of"):
        roles += passed_leaf_roles(by.get(key, []))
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
                if by_passed(by):
                    problems.append(f"{tree_id}: {item['id']}{where}: `passed` is only for a session's run_by")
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


SESSION_FIELDS = {"id", "name", "tree", "for", "length", "summary", "run_by", "subject_mentor", "before", "assumes",
                  "prepare", "plan", "signs_off", "self_report"}


def session_items(entries):
    """signs_off / self_report entries -> (item id, label) pairs; an entry is an id or {item, part}."""
    out = []
    for e in entries or []:
        if isinstance(e, dict):
            out.append((e.get("item"), f"{e.get('item')} part {e.get('part')}"))
        else:
            out.append((e, e))
    return out


def lint_sessions():
    """Sessions (content/<team>/sessions/*.yml) that name unknown things, run in a
    loop, have no subject mentor, or sign off an item before its prerequisites."""
    trees = common.load_v2_trees()
    items = common.own_items(trees)
    homes = {i["id"]: tid for tid, d in trees.items() for i in d["items"] if "ref" not in i}
    member = {r["id"] for r in common.load_roles()["member_roles"]}
    allowed = SIGNER_MEMBER_ROLES | {r["id"] for r in common.load_roles()["signoff_roles"]}
    sessions = common.load_sessions()
    by_id = {}
    problems = []
    for sn in sessions:
        sid = sn.get("id")
        if sid in by_id or sid in items:
            problems.append(f"session {sid}: id already used by another session or an item")
        by_id[sid] = sn
    for sid, sn in by_id.items():
        where = f"session {sid}"
        problems += [f"{where}: unknown field '{k}'" for k in sorted(set(sn) - SESSION_FIELDS)]
        problems += [f"{where}: missing '{k}'" for k in ("name", "tree", "for", "length", "run_by", "subject_mentor", "plan",
                                                               "signs_off")
                     if k not in sn]
        if sn.get("tree") not in trees:
            problems.append(f"{where}: unknown tree '{sn.get('tree')}'")
        problems += [f"{where}: '{r}' isn't a member role" for r in sn.get("for", []) if r not in member]
        # run_by is who may lead it, students included; subject_mentor is the accountable adult
        roles = set(by_roles(strip_passed(sn.get("run_by"))))
        problems += [f"{where}: run_by '{r}' isn't a sign-off role" for r in sorted(roles - allowed)]
        problems += [f"{where}: run_by passed with a tree needs a role" for leaf in passed_leaves(sn.get("run_by"))
                     if "tree" in leaf and "role" not in leaf]
        problems += [f"{where}: run_by passed has unknown key '{k}'" for leaf in passed_leaves(sn.get("run_by"))
                     for k in sorted(set(leaf) - {"passed", "role", "tree"})]
        problems += [f"{where}: run_by passed role '{r}' isn't a role" for r in
                     sorted(set(passed_leaf_roles(sn.get("run_by"))) - allowed - member)]
        for passed in by_passed(sn.get("run_by")):
            if not isinstance(passed, list) or not passed:
                problems.append(f"{where}: run_by `passed` needs a list of item ids")
                continue
            for p in passed:
                if (items.get(p, {}).get("verify") or {}).get("method") != "signoff":
                    problems.append(f"{where}: run_by passed '{p}' isn't a signed-off item")
        if "subject_mentor" in sn:
            if by_passed(sn["subject_mentor"]):
                problems.append(f"{where}: subject_mentor can't use `passed` - name mentor roles")
            mentors = set(by_roles(sn["subject_mentor"]))
            if not mentors:
                problems.append(f"{where}: subject_mentor names no role")
            problems += [f"{where}: subject_mentor '{r}' isn't a mentor role" for r in sorted(mentors - MENTOR_SIGNERS)]
        problems += [f"{where}: before '{b}' isn't a session" for b in sn.get("before", []) if b not in by_id]
        for step in sn.get("plan", []):
            problems += [f"{where}: plan training '{t}' isn't an item" for t in step.get("training", []) if t not in items]
        for item_id, label in session_items(sn.get("signs_off")):
            item = items.get(item_id)
            if item is None:
                problems.append(f"{where}: signs off unknown item '{label}'")
            elif (item.get("verify") or {}).get("method") != "signoff":
                problems.append(f"{where}: {label} isn't signed off - put it in self_report or assumes")
        for item_id, label in session_items(sn.get("self_report")):
            if (items.get(item_id, {}).get("verify") or {}).get("method") != "self":
                problems.append(f"{where}: self_report {label} isn't a self-reported item")
        problems += [f"{where}: assumes unknown item '{a}'" for a in sn.get("assumes", []) if a not in items]

    def earlier(sid, seen=()):
        """Every session that comes before `sid`, or None on a loop."""
        out = set()
        for b in by_id.get(sid, {}).get("before", []):
            if b == sid or b in seen:
                return None
            sub = earlier(b, seen + (sid,))
            if sub is None:
                return None
            out |= {b} | sub
        return out

    for sid, sn in by_id.items():
        prior = earlier(sid)
        if prior is None:
            problems.append(f"session {sid}: `before` runs into a loop")
            continue
        covered = set()
        for s_id in prior | {sid}:
            s = by_id.get(s_id, {})
            covered |= {i for i, _ in session_items(s.get("signs_off")) + session_items(s.get("self_report"))}
            covered |= set(s.get("assumes", []))
        for item_id, label in session_items(sn.get("signs_off")) + session_items(sn.get("self_report")):
            item = items.get(item_id)
            if item is None:
                continue
            needs = [r for r in item.get("requires") or [] if isinstance(r, str)]
            needs += trees[homes[item_id]]["tree"].get("requires", [])
            problems += [f"session {sid}: {label} needs {r}, which no earlier session or `assumes` covers"
                         for r in needs if r not in covered]
    return problems


def main():
    sessions = lint_sessions()
    for p in sessions:
        print(p)
    if sessions:
        sys.exit(f"{len(sessions)} session problem(s)")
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
