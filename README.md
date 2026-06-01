# git-detective 🔍

[![Python](https://img.shields.io/badge/python-3.8%2B-blue.svg)](https://python.org)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![No Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen.svg)]()

> **Automated bug archaeology for git repositories.**  
> Instantly find *when* a pattern (bad code, secret, antipattern) was introduced, *who* introduced it, and *which files* are affected — using binary-search over commit history.

---

## Why?

You spot `eval(user_input)` in production. Git log has 3,000 commits. Where do you start?

`git-detective` does a binary search over your entire commit history to find the **exact commit** that introduced any pattern — in O(log n) git checkouts instead of O(n).

---

## Features

- 🔍 **Binary search** over git history — finds introduction in O(log n) steps
- 📋 **Blame report** — author, date, commit message, files changed
- 📁 **File list** — every file currently containing the pattern
- 🔡 **Case-insensitive mode** — for flexible matching
- 📊 **JSON output** — pipe into other tools or CI checks
- ⚡ **Zero dependencies** — pure Python stdlib + git

---

## Install

```bash
git clone https://github.com/sushii15/git-detective
cd git-detective
# No pip install needed — zero dependencies!
python3 git_detective.py --help
```

---

## Usage

```bash
python3 git_detective.py <repo_path> <pattern> [options]
```

### Options

| Flag | Description |
|------|-------------|
| `--max-commits N` | Max commits to search (default: 100) |
| `--case-insensitive` | Case-insensitive pattern matching |
| `--format json` | Output as JSON instead of text |

---

## Example Output

```
$ python3 git_detective.py /path/to/myrepo "TODO:"

============================================================
  🔍 GIT DETECTIVE — Bug Archaeology Report
============================================================
  Pattern   : TODO:
  Repo      : /path/to/myrepo
  Files hit : 3
------------------------------------------------------------
  📌 INTRODUCING COMMIT
     SHA     : a3f91b2c4d1e
     Author  : Jane Dev
     Date    : 2024-11-03
     Message : wip: quick fix for login (TODO: cleanup)
     Files Δ : 2

  🗂  FILES CONTAINING PATTERN (3 files):
     • src/auth/login.py
     • src/utils/helpers.py
     • tests/test_login.py
------------------------------------------------------------
  Search depth: 7 bisection steps
============================================================
```

### JSON Output

```bash
python3 git_detective.py . "eval(" --format json
```

```json
{
  "pattern": "eval(",
  "repo_path": "/path/to/repo",
  "introducing_commit": {
    "sha": "b7e3a91f2d",
    "author": "Dev User",
    "date": "2025-02-14",
    "message": "add dynamic expression evaluator",
    "files_changed": 1
  },
  "occurrences_now": 2,
  "search_depth": 6,
  "files_with_pattern": ["src/engine.py", "tests/test_engine.py"]
}
```

---

## Use Cases

- **Security audits**: When was `exec(`, `eval(`, or a hardcoded secret introduced?
- **Tech debt archaeology**: Track when `# HACK`, `# FIXME`, or deprecated APIs crept in
- **CI integration**: Fail builds if a forbidden pattern exists, with instant blame info
- **Code reviews**: Understand the history of a suspicious pattern before reviewing

---

## Running Tests

```bash
python3 test_git_detective.py -v
```

---

## Contributing

Pull requests welcome! Ideas:
- Support for regex patterns (currently literal string only)
- HTML report output
- Multi-pattern detection in one pass
- GitHub Actions integration example

---

## License

MIT © 2026
