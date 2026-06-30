import io
import os
import re
import subprocess
import tempfile
import zipfile
from pathlib import Path

from app.models import ChangeType, CodeDiff, FileDiff, SourceType

# Extensions that are clearly not source code
_BINARY_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".ico", ".svg",
    ".pdf", ".doc", ".docx", ".xls", ".xlsx",
    ".zip", ".tar", ".gz", ".bz2",
    ".exe", ".dll", ".so", ".dylib",
    ".mp3", ".mp4", ".avi", ".mov",
    ".woff", ".woff2", ".eot", ".ttf",
}

_GENERATED_PATTERNS = [
    re.compile(r"node_modules/"),
    re.compile(r"vendor/"),
    re.compile(r"\.git/"),
    re.compile(r"__pycache__/"),
    re.compile(r"\.next/"),
    re.compile(r"dist/"),
    re.compile(r"build/"),
    re.compile(r"target/"),
    re.compile(r"test_Code_origin/"),
    re.compile(r"test_Code/"),
    re.compile(r"test_upload/"),
    re.compile(r"(?:^|/)test/"),
]

_EXTENSION_LANGUAGE_MAP = {
    ".py": "Python",
    ".java": "Java",
    ".go": "Go",
    ".cpp": "C++", ".cc": "C++", ".cxx": "C++", ".hpp": "C++", ".h": "C++",
    ".js": "JavaScript",
    ".ts": "TypeScript", ".tsx": "TypeScript",
    ".jsx": "JavaScript",
    ".rs": "Rust",
    ".rb": "Ruby",
    ".php": "PHP",
    ".swift": "Swift",
    ".kt": "Kotlin",
    ".scala": "Scala",
    ".cs": "C#",
    ".c": "C",
    ".sh": "Shell",
    ".yaml": "YAML", ".yml": "YAML",
    ".json": "JSON",
    ".xml": "XML",
    ".sql": "SQL",
    ".md": "Markdown",
    ".dockerfile": "Dockerfile",
    ".tf": "Terraform",
    ".proto": "Protobuf",
}


def detect_language(path: str) -> str:
    ext = Path(path).suffix.lower()
    if path.endswith("Dockerfile") or "dockerfile" in path:
        return "Dockerfile"
    return _EXTENSION_LANGUAGE_MAP.get(ext, "Unknown")


def should_ignore(path: str) -> bool:
    # Normalize path separators to forward slash (cross-platform)
    norm = path.replace("\\", "/")
    for pat in _GENERATED_PATTERNS:
        if pat.search(norm):
            return True
    ext = Path(path).suffix.lower()
    if ext in _BINARY_EXTENSIONS:
        return True
    return False


def _parse_diff_stat(diff_text: str) -> tuple[int, int]:
    inserts = deletions = 0
    for line in diff_text.splitlines():
        if line.startswith("+") and not line.startswith("+++"):
            inserts += 1
        elif line.startswith("-") and not line.startswith("---"):
            deletions += 1
    return inserts, deletions


# ─── Source: Paste ──────────────────────────────────────

def prepare_from_paste(content: str, language: str | None, filename: str | None) -> CodeDiff:
    lang = language or (detect_language(filename) if filename else "Unknown")
    fname = filename or f"code.{_ext_for_language(lang)}"

    inserts, deletions = _parse_diff_stat(content)
    # If it looks like a unified diff, use it as-is
    is_diff = any(line.startswith("--- ") or line.startswith("+++ ") for line in content.splitlines()[:5])

    fd = FileDiff(
        path=fname,
        change_type=ChangeType.added,
        language=lang,
        diff_text=content if is_diff else "",
        source_lines=content if not is_diff else "",
        insertions=inserts,
        deletions=deletions,
    )
    return CodeDiff(files=[fd], total_insertions=inserts, total_deletions=deletions, source=SourceType.paste)


def _ext_for_language(lang: str) -> str:
    rev = {v: k for k, v in _EXTENSION_LANGUAGE_MAP.items()}
    return rev.get(lang, ".txt")


# ─── Source: Upload (zip / file) ─────────────────────────

def _is_binary_content(text: str, threshold: float = 0.10) -> bool:
    """Check if decoded text is likely binary (too many replacement chars or null bytes)."""
    if not text:
        return False
    replacement = text.count("�")  # Unicode replacement character
    nulls = text.count("\x00")
    return (replacement / len(text)) > threshold or (nulls / len(text)) > 0.05


def prepare_from_upload(file_bytes: bytes, filename: str) -> CodeDiff:
    files: list[FileDiff] = []
    total_ins = total_del = 0

    if filename.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(file_bytes)) as z:
            for info in z.infolist():
                if info.is_dir():
                    continue
                path = info.filename
                if should_ignore(path):
                    continue
                content = z.read(info.filename).decode("utf-8", errors="replace")
                if _is_binary_content(content):
                    continue
                lang = detect_language(path)
                ins, dels = _parse_diff_stat(content)
                fd = FileDiff(
                    path=path, change_type=ChangeType.added, language=lang,
                    diff_text="", source_lines=content, insertions=ins, deletions=dels,
                )
                files.append(fd)
                total_ins += ins
                total_del += dels
    else:
        content = file_bytes.decode("utf-8", errors="replace")
        if _is_binary_content(content):
            return CodeDiff(files=[], total_insertions=0, total_deletions=0, source=SourceType.upload)
        lang = detect_language(filename)
        ins, dels = _parse_diff_stat(content)
        fd = FileDiff(
            path=filename, change_type=ChangeType.added, language=lang,
            diff_text="", source_lines=content, insertions=ins, deletions=dels,
        )
        files.append(fd)
        total_ins += ins
        total_del += dels

    return CodeDiff(files=files, total_insertions=total_ins, total_deletions=total_del, source=SourceType.upload)


# ─── Source: Git ─────────────────────────────────────────

def list_git_files(url: str, branch: str | None = None) -> list[str]:
    """Clone a repo (shallow) and return sorted source file paths (no content read)."""
    url = url.replace("\\", "/")
    # Resolve local path to git working tree root
    if "://" not in url and not url.startswith("git@"):
        try:
            # rev-parse --show-toplevel works for both regular and bare repos
            top = subprocess.run(["git", "-C", url, "rev-parse", "--show-toplevel"],
                                 capture_output=True, text=True, timeout=10)
            if top.returncode == 0:
                url = top.stdout.strip()
        except Exception:
            pass
    with tempfile.TemporaryDirectory(prefix="code-review-") as tmp:
        clone_cmd = ["git", "clone", "--depth", "1"]
        if branch:
            clone_cmd += ["--branch", branch]
        clone_cmd += [url, tmp]

        clone_result = subprocess.run(clone_cmd, capture_output=True, text=True, timeout=120)
        if clone_result.returncode != 0:
            raise RuntimeError(
                f"Git clone failed (exit {clone_result.returncode}): {clone_result.stderr.strip()}"
            )

        files: list[str] = []
        for root, dirs, filenames in os.walk(tmp):
            if ".git" in dirs:
                dirs.remove(".git")
            for fn in filenames:
                rel_path = os.path.relpath(os.path.join(root, fn), tmp).replace("\\", "/")
                if not should_ignore(rel_path):
                    files.append(rel_path)
        return sorted(files)


def _scan_repo_files(repo_path: str, selected_paths: list[str] | None = None) -> list[FileDiff]:
    """Walk all source files in a cloned repo (used for full review)."""
    files: list[FileDiff] = []
    for root, dirs, filenames in os.walk(repo_path):
        if ".git" in dirs:
            dirs.remove(".git")
        for fn in filenames:
            path = os.path.join(root, fn)
            rel_path = os.path.relpath(path, repo_path).replace("\\", "/")
            if should_ignore(rel_path):
                continue
            if selected_paths is not None and rel_path not in selected_paths:
                continue
            content = open(path, "r", encoding="utf-8", errors="replace").read()
            lang = detect_language(rel_path)
            lines = content.splitlines()
            files.append(FileDiff(
                path=rel_path, change_type=ChangeType.added, language=lang,
                diff_text="", source_lines=content,
                insertions=len(lines), deletions=0,
            ))
    return files


def _parse_diff_output(diff_text: str, repo_path: str) -> list[FileDiff]:
    """Parse unified diff output into FileDiff list."""
    files: list[FileDiff] = []
    current_path = None
    current_diff_lines: list[str] = []
    current_change_type = ChangeType.modified
    change_type_set = False

    for line in diff_text.splitlines(True):
        if line.startswith("new file mode"):
            current_change_type = ChangeType.added
            change_type_set = True
        elif line.startswith("deleted file mode"):
            current_change_type = ChangeType.deleted
            change_type_set = True
        elif line.startswith("rename from"):
            current_change_type = ChangeType.renamed
            change_type_set = True

        m = re.match(r"^\+\+\+ b/(.+)", line)
        if not m and current_change_type == ChangeType.deleted:
            m = re.match(r"^--- a/(.+)", line)
        if m:
            if current_path:
                _finalize_file_diff(current_path, current_diff_lines, files, repo_path, current_change_type)
            current_path = m.group(1).strip()
            current_diff_lines = [line]
            if not change_type_set:
                current_change_type = ChangeType.modified
            change_type_set = False
        elif current_path:
            current_diff_lines.append(line)

    if current_path:
        _finalize_file_diff(current_path, current_diff_lines, files, repo_path, current_change_type)

    return files


def _git_clone(url: str, tmp: str, branch: str | None = None, depth: int | None = 1):
    """Clone a git repo into tmp directory. Default shallow clone."""
    clone_cmd = ["git", "clone"]
    if depth:
        clone_cmd += ["--depth", str(depth)]
    if branch:
        clone_cmd += ["--branch", branch]
    clone_cmd += [url, tmp]
    r = subprocess.run(clone_cmd, capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise RuntimeError(f"Git clone failed (exit {r.returncode}): {r.stderr.strip()}")


def _git_diff(tmp: str, ref: str = "HEAD") -> list[FileDiff]:
    """Run git show/diff for a ref and parse output.

    Supports single ref (git show) and range ``A..B`` (git diff).
    Falls back to ``git diff --root`` if ``git show`` returns empty
    (e.g. initial commit with no parent).
    """
    if ".." in ref:
        r = subprocess.run(
            ["git", "-C", tmp, "diff", "--unified=5", ref],
            capture_output=True, text=True, timeout=30,
        )
        return _parse_diff_output(r.stdout.strip(), tmp)

    r = subprocess.run(
        ["git", "-C", tmp, "show", "--format=", "--unified=5", ref],
        capture_output=True, text=True, timeout=30,
    )
    diff_text = r.stdout.strip()
    if not diff_text:
        # Initial commit: show all files against empty tree
        r = subprocess.run(
            ["git", "-C", tmp, "diff", "--unified=5", "--root", ref],
            capture_output=True, text=True, timeout=30,
        )
        diff_text = r.stdout.strip()
    return _parse_diff_output(diff_text, tmp)


def prepare_from_git(
    url: str,
    branch: str | None = None,
    incremental: bool = True,
    selected_paths: list[str] | None = None,
    commit_hash: str | None = None,
    from_ref: str | None = None,
    to_ref: str | None = None,
) -> CodeDiff:
    # Normalize Windows paths (d:\path → d:/path) for git clone
    url = url.replace("\\", "/")
    # For local paths, resolve to git working tree root
    if "://" not in url and not url.startswith("git@"):
        try:
            top = subprocess.run(["git", "-C", url, "rev-parse", "--show-toplevel"],
                                 capture_output=True, text=True, timeout=10)
            if top.returncode == 0:
                url = top.stdout.strip()
        except Exception:
            pass

    with tempfile.TemporaryDirectory(prefix="code-review-") as tmp:
        # ── Mode 1: Specific commit ──────────────────────────
        if commit_hash:
            subprocess.run(["git", "init", tmp], check=True, capture_output=True)
            subprocess.run(["git", "-C", tmp, "remote", "add", "origin", url],
                           check=True, capture_output=True)
            fetch_cmd = ["git", "-C", tmp, "fetch", "--depth", "1", "origin", commit_hash]
            subprocess.run(fetch_cmd, check=True, capture_output=True, timeout=120)
            subprocess.run(["git", "-C", tmp, "checkout", "FETCH_HEAD"],
                           check=True, capture_output=True)
            diff_files = _git_diff(tmp)

        # ── Mode 2: Branch comparison ────────────────────────
        elif from_ref and to_ref:
            _git_clone(url, tmp, branch=branch, depth=None)  # full clone
            mb_r = subprocess.run(
                ["git", "-C", tmp, "merge-base", from_ref, to_ref],
                capture_output=True, text=True, timeout=30,
            )
            if mb_r.returncode != 0:
                raise RuntimeError(
                    f"Cannot find merge-base between {from_ref} and {to_ref}"
                )
            merge_base = mb_r.stdout.strip()
            diff_files = _git_diff(tmp, ref=f"{merge_base}..{to_ref}")

        # ── Mode 3: Default (incremental or full) ────────────
        else:
            _git_clone(url, tmp, branch=branch, depth=1)
            if incremental:
                diff_files = _git_diff(tmp)
            else:
                diff_files = _scan_repo_files(tmp, selected_paths=selected_paths)

        total_ins = sum(f.insertions for f in diff_files)
        total_del = sum(f.deletions for f in diff_files)
        return CodeDiff(files=diff_files, total_insertions=total_ins, total_deletions=total_del, source=SourceType.git)


def prepare_from_workspace(repo_path: str, selected_paths: list[str] | None = None) -> CodeDiff:
    """Review local uncommitted changes: staged + unstaged + untracked."""
    repo_path = repo_path.replace("\\", "/")

    # Validate it's a git repo
    r = subprocess.run(
        ["git", "-C", repo_path, "rev-parse", "--git-dir"],
        capture_output=True, text=True, timeout=10,
    )
    if r.returncode != 0:
        raise ValueError(f"不是有效的 git 仓库: {repo_path}")

    # All changes against HEAD (staged + unstaged combined)
    r1 = subprocess.run(
        ["git", "-C", repo_path, "diff", "HEAD"],
        capture_output=True, text=True, timeout=30,
    )
    changed_files: dict[str, FileDiff] = {}
    if r1.stdout.strip():
        for f in _parse_diff_output(r1.stdout, repo_path):
            if selected_paths is None or f.path in selected_paths:
                changed_files[f.path] = f

    # Untracked new files
    r2 = subprocess.run(
        ["git", "-C", repo_path, "ls-files", "--others", "--exclude-standard"],
        capture_output=True, text=True, timeout=30,
    )
    for path in r2.stdout.strip().splitlines():
        if not path:
            continue
        rel_path = path.replace("\\", "/")
        if rel_path in changed_files:
            continue
        if should_ignore(rel_path):
            continue
        if selected_paths is not None and rel_path not in selected_paths:
            continue
        full_path = os.path.join(repo_path, rel_path)
        try:
            with open(full_path, "r", encoding="utf-8", errors="replace") as f:
                content = f.read()
        except Exception:
            continue
        lang = detect_language(rel_path)
        lines = content.splitlines()
        changed_files[rel_path] = FileDiff(
            path=rel_path, change_type=ChangeType.added, language=lang,
            diff_text="", source_lines=content,
            insertions=len(lines), deletions=0,
        )

    merged = list(changed_files.values())
    total_ins = sum(f.insertions for f in merged)
    total_del = sum(f.deletions for f in merged)

    return CodeDiff(files=merged, total_insertions=total_ins, total_deletions=total_del, source=SourceType.workspace)


def list_workspace_files(repo_path: str) -> list[str]:
    """List all reviewable files in a local git workspace: tracked + untracked.

    Unlike list_git_files() which clones a remote repo, this operates directly
    on a local git repository to also capture untracked files.
    """
    repo_path = repo_path.replace("\\", "/")
    # Resolve to git root
    try:
        top = subprocess.run(
            ["git", "-C", repo_path, "rev-parse", "--show-toplevel"],
            capture_output=True, text=True, timeout=10,
        )
        if top.returncode != 0:
            raise ValueError(f"不是有效的 git 仓库: {repo_path}")
        repo_path = top.stdout.strip()
    except Exception as e:
        raise ValueError(f"不是有效的 git 仓库: {repo_path}") from e

    seen: set[str] = set()

    # Use -c core.quotepath=false so non-ASCII filenames aren't escaped
    git_cfg = ["git", "-c", "core.quotepath=false"]

    # 1. Tracked files
    r1 = subprocess.run(
        [*git_cfg, "-C", repo_path, "ls-files"],
        capture_output=True, text=True, timeout=30,
    )
    if r1.stdout:
        for path in r1.stdout.strip().splitlines():
            if not path:
                continue
            path = path.replace("\\", "/")
            if not should_ignore(path):
                seen.add(path)

    # 2. Untracked files (respect .gitignore)
    r2 = subprocess.run(
        [*git_cfg, "-C", repo_path, "ls-files", "--others", "--exclude-standard"],
        capture_output=True, text=True, timeout=30,
    )
    if r2.stdout:
        for path in r2.stdout.strip().splitlines():
            if not path:
                continue
            path = path.replace("\\", "/")
            if not should_ignore(path):
                seen.add(path)

    return sorted(seen)


def _get_default_branch(repo_path: str) -> str:
    r = subprocess.run(
        ["git", "-C", repo_path, "symbolic-ref", "refs/remotes/origin/HEAD"],
        capture_output=True, text=True, timeout=10,
    )
    if r.returncode == 0:
        return r.stdout.strip().removeprefix("refs/remotes/origin/")
    # Try common default branch names
    for name in ("main", "master"):
        r2 = subprocess.run(
            ["git", "-C", repo_path, "show-ref", f"refs/heads/{name}"],
            capture_output=True, text=True, timeout=5,
        )
        if r2.returncode == 0:
            return name
    return "main"


def _finalize_file_diff(path: str, lines: list[str], files: list[FileDiff], repo_path: str,
                        change_type: ChangeType = ChangeType.modified):
    if should_ignore(path):
        return
    diff_text = "".join(lines)
    ins, dels = _parse_diff_stat(diff_text)

    source_lines = ""
    full_path = os.path.join(repo_path, path)
    if change_type != ChangeType.deleted and os.path.exists(full_path):
        with open(full_path, "r", encoding="utf-8", errors="replace") as f:
            source_lines = f.read()

    files.append(FileDiff(
        path=path,
        change_type=change_type,
        language=detect_language(path),
        diff_text=diff_text,
        source_lines=source_lines,
        insertions=ins,
        deletions=dels,
    ))
