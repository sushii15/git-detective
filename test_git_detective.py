#!/usr/bin/env python3
"""Tests for git-detective."""

import os
import json
import shutil
import subprocess
import sys
import tempfile
import unittest

# Make sure we can import the module
sys.path.insert(0, os.path.dirname(__file__))
from git_detective import (
    run_git, get_commit_list, get_files_with_pattern,
    detect, format_text_report, DetectionResult
)


def make_test_repo(tmpdir: str) -> str:
    """Create a test git repo with known history."""
    repo = os.path.join(tmpdir, "testrepo")
    os.makedirs(repo)

    def git(*args):
        subprocess.run(["git"] + list(args), cwd=repo, capture_output=True, check=True)

    def write(filename, content):
        with open(os.path.join(repo, filename), "w") as f:
            f.write(content)

    git("init")
    git("config", "user.email", "test@test.com")
    git("config", "user.name", "Tester")

    # Commit 1: clean
    write("app.py", "def hello():\n    return 'hello'\n")
    git("add", ".")
    git("commit", "-m", "initial commit")

    # Commit 2: introduce TODO
    write("app.py", "def hello():\n    # TODO: fix this\n    return 'hello'\n")
    git("add", ".")
    git("commit", "-m", "add todo")

    # Commit 3: add another file
    write("utils.py", "# helper module\ndef add(a, b): return a + b\n")
    git("add", ".")
    git("commit", "-m", "add utils")

    return repo


class TestGitDetective(unittest.TestCase):

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.repo = make_test_repo(self.tmpdir)

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_get_commit_list(self):
        commits = get_commit_list(self.repo)
        self.assertIsInstance(commits, list)
        self.assertGreaterEqual(len(commits), 3)
        # Each entry should be a hex SHA
        for sha in commits:
            self.assertTrue(all(c in "0123456789abcdef" for c in sha.lower()))

    def test_pattern_found(self):
        files = get_files_with_pattern("TODO", self.repo)
        self.assertIn("app.py", files)

    def test_pattern_not_found(self):
        files = get_files_with_pattern("XYZZY_NONEXISTENT", self.repo)
        self.assertEqual(files, [])

    def test_detect_existing_pattern(self):
        result = detect(self.repo, "TODO")
        self.assertIsInstance(result, DetectionResult)
        self.assertGreater(result.occurrences_now, 0)
        self.assertIsNotNone(result.introducing_commit)
        # The introducing commit message should be the one that added TODO
        self.assertIn("todo", result.introducing_commit.message.lower())

    def test_detect_missing_pattern(self):
        result = detect(self.repo, "XYZZY_NONEXISTENT")
        self.assertEqual(result.occurrences_now, 0)
        self.assertIsNone(result.introducing_commit)

    def test_format_text_report(self):
        result = detect(self.repo, "TODO")
        report = format_text_report(result)
        self.assertIn("GIT DETECTIVE", report)
        self.assertIn("TODO", report)
        self.assertIn("app.py", report)

    def test_format_text_report_not_found(self):
        result = detect(self.repo, "MISSING_PATTERN")
        report = format_text_report(result)
        self.assertIn("NOT FOUND", report)

    def test_detect_invalid_repo(self):
        with self.assertRaises(Exception):
            detect("/tmp/not_a_real_git_repo_12345", "TODO")

    def test_files_with_pattern_list(self):
        result = detect(self.repo, "helper")
        self.assertIn("utils.py", result.files_with_pattern)


if __name__ == "__main__":
    unittest.main(verbosity=2)
