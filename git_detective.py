#!/usr/bin/env python3
"""
git-detective: Automated bug archaeology for git repositories.

Given a pattern (regex or string), automatically traces through git history
using bisect-style binary search to find when it was introduced, plus
generates a blame report with author/date context.
"""

import argparse
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, asdict
from datetime import datetime
from typing import Optional


@dataclass
class CommitInfo:
    sha: str
    author: str
    date: str
    message: str
    files_changed: int


@dataclass
class DetectionResult:
    pattern: str
    repo_path: str
    introducing_commit: Optional[CommitInfo]
    first_seen_date: Optional[str]
    occurrences_now: int
    search_depth: int
    files_with_pattern: list


def run_git(args: list, cwd: str, check=False) -> subprocess.CompletedProcess:
    """Run a git command in the given directory."""
    return subprocess.run(
        ["git"] + args,
        cwd=cwd,
        capture_output=True,
        text=True,
        check=check
    )


def get_commit_info(sha: str, cwd: str) -> CommitInfo:
    """Get metadata for a specific commit."""
    result = run_git(
        ["show", "--stat", "--format=%an|%ai|%s", "-s", sha],
        cwd=cwd
    )
    lines = result.stdout.strip().split("\n")
    parts = lines[0].split("|", 2) if lines else ["Unknown", "Unknown", "Unknown"]
    author = parts[0] if len(parts) > 0 else "Unknown"
    date = parts[1] if len(parts) > 1 else "Unknown"
    message = parts[2] if len(parts) > 2 else "Unknown"

    # Count files changed
    stat_result = run_git(["show", "--stat", "--format=", sha], cwd=cwd)
    files_changed = sum(
        1 for line in stat_result.stdout.split("\n")
        if "|" in line or "changed" in line
    )

    return CommitInfo(
        sha=sha[:12],
        author=author,
        date=date[:10] if len(date) >= 10 else date,
        message=message[:80],
        files_changed=max(0, files_changed - 1)
    )


def pattern_exists_in_commit(sha: str, pattern: str, cwd: str, case_sensitive: bool = True) -> bool:
    """Check if a pattern exists in the codebase at a given commit."""
    flags = [] if case_sensitive else ["-i"]
    result = run_git(
        ["grep"] + flags + ["-l", pattern, sha],
        cwd=cwd
    )
    return result.returncode == 0


def get_files_with_pattern(pattern: str, cwd: str, case_sensitive: bool = True) -> list:
    """Get list of files currently containing the pattern."""
    flags = [] if case_sensitive else ["-i"]
    result = run_git(["grep"] + flags + ["-l", pattern], cwd=cwd)
    if result.returncode != 0:
        return []
    return [f.strip() for f in result.stdout.strip().split("\n") if f.strip()]


def count_pattern_occurrences(pattern: str, cwd: str, case_sensitive: bool = True) -> int:
    """Count total occurrences of pattern in current state."""
    flags = [] if case_sensitive else ["-i"]
    result = run_git(["grep"] + flags + "-c", pattern, cwd=cwd)
    if result.returncode != 0:
        return 0
    total = 0
    for line in result.stdout.strip().split("\n"):
        if ":" in line:
            try:
                total += int(line.split(":")[-1])
            except ValueError:
                pass
    return total


def get_commit_list(cwd: str, max_commits: int = 200) -> list:
    """Get list of commit SHAs from newest to oldest."""
    result = run_git(
        ["log", f"--max-count={max_commits}", "--format=%H"],
        cwd=cwd
    )
    if result.returncode != 0:
        return []
    return [sha.strip() for sha in result.stdout.strip().split("\n") if sha.strip()]


def bisect_find_introduction(
    commits: list,
    pattern: str,
    cwd: str,
    case_sensitive: bool = True
) -> tuple[Optional[str], int]:
    """
    Binary search through commits to find when pattern was introduced.
    Returns (introducing_sha, search_depth).
    commits[0] is newest, commits[-1] is oldest.
    """
    if not commits:
        return None, 0

    # Verify pattern exists now
    if not pattern_exists_in_commit(commits[0], pattern, cwd, case_sensitive):
        return None, 0

    # Check if pattern existed from the very beginning
    if pattern_exists_in_commit(commits[-1], pattern, cwd, case_sensitive):
        return commits[-1], len(commits)

    # Binary search: find earliest commit that has the pattern
    lo, hi = 0, len(commits) - 1
    depth = 0

    while lo < hi:
        mid = (lo + hi) // 2
        depth += 1
        if pattern_exists_in_commit(commits[mid], pattern, cwd, case_sensitive):
            lo = mid + 1  # pattern exists here, go older
        else:
            hi = mid  # pattern doesn't exist here, go newer

    # lo is the index of the commit that first doesn't have the pattern
    # so lo-1 is the introducing commit
    introducing_idx = lo - 1
    if introducing_idx < 0:
        introducing_idx = 0

    return commits[introducing_idx], depth


def detect(
    repo_path: str,
    pattern: str,
    max_commits: int = 100,
    case_sensitive: bool = True,
    output_format: str = "text"
) -> DetectionResult:
    """Main detection function."""
    # Verify it's a git repo
    result = run_git(["rev-parse", "--git-dir"], cwd=repo_path)
    if result.returncode != 0:
        raise ValueError(f"{repo_path} is not a git repository")

    files_with_pattern = get_files_with_pattern(pattern, repo_path, case_sensitive)
    occurrences = len(files_with_pattern)

    if occurrences == 0:
        return DetectionResult(
            pattern=pattern,
            repo_path=repo_path,
            introducing_commit=None,
            first_seen_date=None,
            occurrences_now=0,
            search_depth=0,
            files_with_pattern=[]
        )

    commits = get_commit_list(repo_path, max_commits)
    introducing_sha, depth = bisect_find_introduction(commits, pattern, repo_path, case_sensitive)

    if introducing_sha:
        commit_info = get_commit_info(introducing_sha, repo_path)
        first_seen = commit_info.date
    else:
        commit_info = None
        first_seen = None

    return DetectionResult(
        pattern=pattern,
        repo_path=repo_path,
        introducing_commit=commit_info,
        first_seen_date=first_seen,
        occurrences_now=occurrences,
        search_depth=depth,
        files_with_pattern=files_with_pattern
    )


def format_text_report(result: DetectionResult) -> str:
    """Format detection result as human-readable text."""
    lines = [
        "=" * 60,
        "  🔍 GIT DETECTIVE — Bug Archaeology Report",
        "=" * 60,
        f"  Pattern   : {result.pattern}",
        f"  Repo      : {result.repo_path}",
        f"  Files hit : {result.occurrences_now}",
        "-" * 60,
    ]

    if result.introducing_commit is None:
        if result.occurrences_now == 0:
            lines.append("  ✅ Pattern NOT FOUND in current codebase.")
        else:
            lines.append("  ⚠️  Could not determine introduction commit.")
    else:
        c = result.introducing_commit
        lines += [
            "  📌 INTRODUCING COMMIT",
            f"     SHA     : {c.sha}",
            f"     Author  : {c.author}",
            f"     Date    : {c.date}",
            f"     Message : {c.message}",
            f"     Files Δ : {c.files_changed}",
            "",
            f"  🗂  FILES CONTAINING PATTERN ({result.occurrences_now} files):",
        ]
        for f in result.files_with_pattern[:20]:
            lines.append(f"     • {f}")
        if len(result.files_with_pattern) > 20:
            lines.append(f"     ... and {len(result.files_with_pattern) - 20} more")

    lines += [
        "-" * 60,
        f"  Search depth: {result.search_depth} bisection steps",
        "=" * 60,
    ]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(
        description="git-detective: Find when a pattern was introduced into a git repo",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  git-detective . "TODO:"
  git-detective /path/to/repo "password" --max-commits 200 --case-insensitive
  git-detective . "eval(" --format json
        """
    )
    parser.add_argument("repo", help="Path to git repository")
    parser.add_argument("pattern", help="Regex pattern or string to search for")
    parser.add_argument(
        "--max-commits", type=int, default=100,
        help="Max commits to search (default: 100)"
    )
    parser.add_argument(
        "--case-insensitive", "-i", action="store_true",
        help="Case-insensitive search"
    )
    parser.add_argument(
        "--format", choices=["text", "json"], default="text",
        help="Output format (default: text)"
    )

    args = parser.parse_args()

    repo_path = os.path.abspath(args.repo)

    result = detect(
        repo_path=repo_path,
        pattern=args.pattern,
        max_commits=args.max_commits,
        case_sensitive=not args.case_insensitive,
        output_format=args.format
    )

    if args.format == "json":
        d = asdict(result)
        print(json.dumps(d, indent=2))
    else:
        print(format_text_report(result))


if __name__ == "__main__":
    main()
