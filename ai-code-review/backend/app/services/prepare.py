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
    for pat in _GENERATED_PATTERNS:
        if pat.search(path):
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

def prepare_from_git(url: str, branch: str | None = None) -> CodeDiff:
    with tempfile.TemporaryDirectory(prefix="code-review-") as tmp:
        # Shallow clone the specific branch (depth 1 is enough with diff-tree below)
        clone_cmd = ["git", "clone", "--depth", "1"]
        if branch:
            clone_cmd += ["--branch", branch]
        clone_cmd += [url, tmp]

        clone_result = subprocess.run(clone_cmd, capture_output=True, text=True, timeout=120)
        if clone_result.returncode != 0:
            raise RuntimeError(
                f"Git clone failed (exit {clone_result.returncode}): {clone_result.stderr.strip()}"
            )

        # Show the diff of HEAD commit.
        # Uses git show instead of three-dot diff because --depth 1 shallow clones
        # don't have the merge-base needed for origin/branch...HEAD.
        # git show works with depth 1 because Git stores parent tree hashes in the commit object.
        diff_cmd = ["git", "-C", tmp, "show", "--format=", "--unified=5", "HEAD"]
        result = subprocess.run(diff_cmd, capture_output=True, text=True, timeout=30)
        diff_text = result.stdout

        files: list[FileDiff] = []
        total_ins = total_del = 0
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

            # Extract file path — use +++ b/ for normal files,
            # fall back to --- a/ for deleted files (where +++ is /dev/null)
            m = re.match(r"^\+\+\+ b/(.+)", line)
            if not m and current_change_type == ChangeType.deleted:
                m = re.match(r"^--- a/(.+)", line)
            if m:
                if current_path:
                    _finalize_file_diff(current_path, current_diff_lines, files, tmp, current_change_type)
                current_path = m.group(1).strip()
                current_diff_lines = [line]
                if not change_type_set:
                    current_change_type = ChangeType.modified
                change_type_set = False
            elif current_path:
                current_diff_lines.append(line)

        if current_path:
            _finalize_file_diff(current_path, current_diff_lines, files, tmp, current_change_type)

        for f in files:
            total_ins += f.insertions
            total_del += f.deletions

        return CodeDiff(files=files, total_insertions=total_ins, total_deletions=total_del, source=SourceType.git)


def _get_default_branch(repo_path: str) -> str:
    r = subprocess.run(
        ["git", "-C", repo_path, "symbolic-ref", "refs/remotes/origin/HEAD"],
        capture_output=True, text=True, timeout=10,
    )
    if r.returncode == 0:
        return r.stdout.strip().removeprefix("refs/remotes/origin/")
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
