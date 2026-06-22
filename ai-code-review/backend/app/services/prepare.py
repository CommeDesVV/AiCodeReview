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
    import tempfile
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


def prepare_from_git(url: str, branch: str | None = None, incremental: bool = True, selected_paths: list[str] | None = None) -> CodeDiff:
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

        if incremental:
            # Show only changes from the last commit (works with depth 1 clones too)
            diff_cmd = ["git", "-C", tmp, "show", "--format=", "--unified=5", "HEAD"]
            diff_result = subprocess.run(diff_cmd, capture_output=True, text=True, timeout=30)
            diff_text = diff_result.stdout.strip()
            diff_files = _parse_diff_output(diff_text, tmp)
        else:
            # Full review: walk all source files
            diff_files = _scan_repo_files(tmp, selected_paths=selected_paths)

        total_ins = sum(f.insertions for f in diff_files)
        total_del = sum(f.deletions for f in diff_files)
        return CodeDiff(files=diff_files, total_insertions=total_ins, total_deletions=total_del, source=SourceType.git)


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
