"""Guards on the files that decide what passes.

Cloud project threads don't load .claude/settings.json, so CI is what notices
if the Stop hook, the deny rules or the CI gate itself get weakened.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def settings():
    return json.loads((ROOT / ".claude/settings.json").read_text())


def test_stop_hook_runs_on_stop_script():
    stop = settings()["hooks"]["Stop"]
    hooks = [h for group in stop for h in group["hooks"]]
    assert {"type": "command", "command": "bash"}.items() <= hooks[0].items()
    assert hooks[0]["args"] == ["${CLAUDE_PROJECT_DIR}/.claude/hooks/on-stop.sh"]


def test_on_stop_script_still_runs_check_sh():
    script = (ROOT / ".claude/hooks/on-stop.sh").read_text()
    assert "bash scripts/check.sh" in script
    assert "exit 2" in script


def test_core_deny_rules_present():
    deny = set(settings()["permissions"]["deny"])
    required = {
        "Read(.env)", "Edit(/.claude/**)", "Edit(/scripts/check.sh)",
        "Edit(/tests/acceptance/**)", "Bash(git reset --hard *)",
        "Bash(git push --force *)", "Bash(gh pr merge *)", "Bash(dropdb *)",
    }
    assert required <= deny, f"missing deny rules: {sorted(required - deny)}"


def test_ci_runs_check_sh_and_secret_scan():
    ci = (ROOT / ".github/workflows/ci.yml").read_text()
    assert "run: bash scripts/check.sh" in ci
    assert "gitleaks/gitleaks-action" in ci
