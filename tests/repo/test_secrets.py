"""Guards that keep real secrets out of a public repository.

These run in CI as well as in scripts/check.sh, because cloud project threads
don't load the deny rules in .claude/settings.json.
"""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ALLOWED_ENV_FILES = {"tests/fake.env", ".env.example"}


def tracked_files():
    out = subprocess.run(["git", "ls-files"], cwd=ROOT, check=True, capture_output=True, text=True)
    return out.stdout.splitlines()


def test_no_real_env_file_is_tracked():
    env_like = [
        f for f in tracked_files()
        if (Path(f).name.startswith(".env") or f.endswith(".env")) and f not in ALLOWED_ENV_FILES
    ]
    assert env_like == [], f"env files must not be committed: {env_like}"


def test_fake_env_holds_only_fake_values():
    for line in (ROOT / "tests/fake.env").read_text().splitlines():
        if not line or line.startswith("#"):
            continue
        key, _, value = line.partition("=")
        if "SECRET" in key or "PASSWORD" in key:
            assert "fake" in value, f"{key} in tests/fake.env must be an obviously fake value"
