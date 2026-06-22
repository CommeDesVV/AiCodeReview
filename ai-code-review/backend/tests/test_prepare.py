"""Tests for the code preparation service."""

import os
import subprocess
from unittest.mock import patch, Mock

from app.services.prepare import (
    ChangeType,
    detect_language,
    prepare_from_git,
    prepare_from_paste,
    should_ignore,
)


class TestDetectLanguage:
    def test_python(self):
        assert detect_language("main.py") == "Python"
        assert detect_language("src/utils/helper.py") == "Python"

    def test_java(self):
        assert detect_language("Main.java") == "Java"
        assert detect_language("src/com/example/App.java") == "Java"

    def test_go(self):
        assert detect_language("main.go") == "Go"

    def test_cpp(self):
        assert detect_language("main.cpp") == "C++"
        assert detect_language("header.hpp") == "C++"
        assert detect_language("source.cc") == "C++"

    def test_javascript(self):
        assert detect_language("app.js") == "JavaScript"
        assert detect_language("component.jsx") == "JavaScript"

    def test_typescript(self):
        assert detect_language("app.ts") == "TypeScript"
        assert detect_language("component.tsx") == "TypeScript"

    def test_unknown(self):
        assert detect_language("file.xyz") == "Unknown"
        assert detect_language("Makefile") == "Unknown"

    def test_dockerfile(self):
        assert detect_language("Dockerfile") == "Dockerfile"
        assert detect_language("path/to/Dockerfile") == "Dockerfile"


class TestShouldIgnore:
    def test_node_modules(self):
        assert should_ignore("node_modules/express/index.js")

    def test_vendor(self):
        assert should_ignore("vendor/golang.org/x/net/http2")

    def test_pycache(self):
        assert should_ignore("__pycache__/main.cpython-311.pyc")

    def test_lock_file(self):
        assert not should_ignore("package-lock.json")  # .json not ignored

    def test_lock_file_not_ignored(self):
        assert not should_ignore("package-lock.json")  # .json not ignored

    def test_binary_image(self):
        assert should_ignore("logo.png")
        assert should_ignore("images/photo.jpg")

    def test_source_file_not_ignored(self):
        assert not should_ignore("src/main.py")
        assert not should_ignore("src/App.tsx")
        assert not should_ignore("pom.xml")


class TestPrepareFromPaste:
    def test_python_code(self, sample_python_code):
        diff = prepare_from_paste(sample_python_code, "python", "user.py")
        assert len(diff.files) == 1
        assert diff.files[0].path == "user.py"
        assert diff.files[0].language == "python"
        assert diff.source.value == "paste"

    def test_js_code(self, sample_js_code):
        diff = prepare_from_paste(sample_js_code, None, "app.js")
        assert len(diff.files) == 1
        assert diff.files[0].path == "app.js"
        # Should auto-detect from extension
        assert diff.files[0].language == "JavaScript"

    def test_no_filename_uses_default(self):
        diff = prepare_from_paste("print('hello')", "python", None)
        assert diff.files[0].path is not None
        assert diff.files[0].insertions >= 0

    def test_empty_content(self):
        diff = prepare_from_paste("", "text", "empty.txt")
        assert len(diff.files) == 1
        assert diff.total_insertions == 0


# ─── Git ───────────────────────────────────────────

_SAMPLE_DIFF = """diff --git a/src/main.py b/src/main.py
new file mode 100644
--- /dev/null
+++ b/src/main.py
@@ -0,0 +1,3 @@
+def hello():
+    print("hello world")
+
diff --git a/src/utils.py b/src/utils.py
--- a/src/utils.py
+++ b/src/utils.py
@@ -1,5 +1,6 @@
 def add(a, b):
-    return a + b
+    result = a + b
+    return result
"""

_SAMPLE_DELETED_DIFF = """diff --git a/src/old.py b/src/old.py
deleted file mode 100644
--- a/src/old.py
+++ /dev/null
@@ -1,3 +0,0 @@
-def old_func():
-def helper():
-def unused():
"""


def _mock_run(side_effects):
    """Helper to create a mock subprocess.run with given side effects."""
    m = Mock(side_effect=side_effects)
    return patch("app.services.prepare.subprocess.run", m, create=True)


class TestPrepareFromGit:
    def test_normal_diff(self):
        """Parse a normal multi-file diff correctly (incremental mode)."""
        with _mock_run([
            Mock(returncode=0),                                  # clone
            Mock(returncode=0, stdout=_SAMPLE_DIFF),             # git show HEAD
        ]):
            diff = prepare_from_git("https://example.com/repo.git")

        assert diff.source.value == "git"
        assert len(diff.files) == 2

        f0 = diff.files[0]
        assert f0.path == "src/main.py"
        assert f0.change_type == ChangeType.added
        assert f0.language == "Python"
        assert f0.insertions == 3

        f1 = diff.files[1]
        assert f1.path == "src/utils.py"
        assert f1.change_type == ChangeType.modified
        assert f1.language == "Python"
        assert f1.insertions == 2
        assert f1.deletions == 1
        assert "return a + b" in f1.diff_text

    def test_specified_branch(self):
        """Branch parameter is passed to git clone."""
        with _mock_run([
            Mock(returncode=0),                                  # clone
            Mock(returncode=0, stdout=""),                       # git show HEAD (empty)
        ]) as mock_run:
            diff = prepare_from_git("https://example.com/repo.git", branch="dev")

        clone_call = mock_run.call_args_list[0][0][0]
        assert "--branch" in clone_call
        assert "dev" in clone_call
        assert len(diff.files) == 0

    def test_clone_failure(self):
        """Raise RuntimeError when git clone fails."""
        with _mock_run([
            Mock(returncode=128, stderr="fatal: Authentication failed\n"),
        ]):
            import pytest
            with pytest.raises(RuntimeError, match="Git clone failed"):
                prepare_from_git("https://example.com/invalid.git")

    def test_deleted_file_diff(self):
        """Detect deleted files correctly (incremental mode)."""
        with _mock_run([
            Mock(returncode=0),                                  # clone
            Mock(returncode=0, stdout=_SAMPLE_DELETED_DIFF),    # git show HEAD
        ]):
            diff = prepare_from_git("https://example.com/repo.git")

        assert len(diff.files) == 1
        assert diff.files[0].change_type == ChangeType.deleted
        assert diff.files[0].deletions == 3

    def test_full_scan(self):
        """Walk all files in repo when incremental=False."""
        import tempfile
        with tempfile.TemporaryDirectory() as tmpdir:
            os.makedirs(os.path.join(tmpdir, "src"))
            with open(os.path.join(tmpdir, "src/main.py"), "w") as f:
                f.write("def hello():\n    print('hi')\n")
            with open(os.path.join(tmpdir, "src/utils.js"), "w") as f:
                f.write("function add(a, b) { return a + b; }\n")
            with open(os.path.join(tmpdir, "README.md"), "w") as f:
                f.write("# Test\n")
            os.makedirs(os.path.join(tmpdir, "node_modules"))
            with open(os.path.join(tmpdir, "node_modules/pkg.js"), "w") as f:
                f.write("ignored")

            with patch("app.services.prepare.tempfile.TemporaryDirectory") as mock_tmp:
                mock_tmp.return_value.__enter__.return_value = tmpdir
                with _mock_run([
                    Mock(returncode=0),  # git clone (mocked to avoid real clone)
                ]):
                    diff = prepare_from_git("https://example.com/repo.git", incremental=False)

        assert diff.source.value == "git"
        # main.py, utils.js, README.md (node_modules/pkg.js should be ignored)
        assert len(diff.files) == 3
        paths = {f.path for f in diff.files}
        assert "src/main.py" in paths
        assert "src/utils.js" in paths
        assert "README.md" in paths
        assert all(f.change_type == ChangeType.added for f in diff.files)
