"""Nothing private may leave this computer: the guard that runs before every upload, and on GitHub."""
import importlib.util
import re
import subprocess

import pytest

from conftest import PROJECT

spec = importlib.util.spec_from_file_location("check_private", PROJECT / "ops/check_private.py")
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)
ME = "1+someone@users.noreply.github.com"
FAKE_JWT = "eyJ" + "a" * 30 + ".eyJ" + "b" * 30 + "." + "c" * 30          # put together here, so that no token-like text is stored


@pytest.fixture
def repo(tmp_path):
    def git(*a):
        return subprocess.run(["git", *a], cwd=tmp_path, capture_output=True, text=True, check=True).stdout.strip()
    git("init", "-q", "-b", "main")
    git("config", "user.name", "someone")
    git("config", "user.email", ME)

    def commit(name, text, email=ME):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text)
        git("add", "-f", name)
        git("-c", f"user.email={email}", "commit", "-q", "-m", "x")
        return git("rev-parse", "HEAD")
    commit("README.md", "hello")
    return tmp_path, commit


def test_ordinary_work_passes(repo):
    root, commit = repo
    commit("src/a.py", "print(1)")
    assert guard.problems(root, ["main"]) == []


@pytest.mark.parametrize("name", [".env", ".env 2", "env.nosync", "simulator.html", "data/bars/TCS.parquet", "state/accounts/x.json", "signals/x/1.json",
                                  "docs/simulator.png", "research/s1_trades.csv"])
def test_private_files_are_stopped_even_if_forced_in(repo, name):
    root, commit = repo
    commit(name, "x")
    (found,) = guard.problems(root, ["main"])
    assert name in found


def test_a_secret_from_env_is_stopped_and_never_printed(repo):
    root, commit = repo
    (root / ".env").write_text('UPSTOX_TOKEN="not-a-jwt-but-secret"\n')
    commit("src/a.py", "token = 'not-a-jwt-but-secret'")
    commit("src/a.py", "token = None")                                     # removed again, but still in the history
    (found,) = guard.problems(root, ["main"])
    assert "UPSTOX_TOKEN" in found and "not-a-jwt" not in found


def test_a_token_is_recognised_without_an_env_file(repo):
    root, commit = repo
    commit("notes.txt", FAKE_JWT)
    (found,) = guard.problems(root, ["main"])
    assert "token" in found and FAKE_JWT not in found


def test_a_private_email_is_stopped_only_for_someone_who_hides_theirs(repo):
    root, commit = repo
    commit("a.txt", "x", email="me@example.com")
    (found,) = guard.problems(root, ["main"])
    assert "email" in found and "me@example.com" not in found
    subprocess.run(["git", "config", "user.email", "me@example.com"], cwd=root, check=True)
    assert guard.problems(root, ["main"]) == []


def test_this_repository_holds_nothing_private():
    if not (PROJECT / ".git").exists():
        pytest.skip("not a git checkout")
    assert guard.problems(PROJECT, ["HEAD"], emails=False) == []


def test_the_page_cannot_contact_any_server():
    page = (PROJECT / "sim/template.html").read_text()
    policy = re.search(r'http-equiv="Content-Security-Policy" content="([^"]+)"', page).group(1)
    assert "default-src 'none'" in policy and "http" not in policy and "connect-src" not in policy
