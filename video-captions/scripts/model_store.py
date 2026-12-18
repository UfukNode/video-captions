"""Where the default speech model comes from and where it is kept.

claude.ai's sandbox reaches github.com with its default network setting, but not Hugging Face, where Whisper models
usually live. So the default model, Whisper large-v3-turbo converted to CTranslate2 with int8 weights, is kept in
this skill's GitHub repository (model/), split into parts under 50 MB. fetch() clones that folder with git, joins
the parts and checks every file against the sizes and SHA-256 sums below. setup falls back to the float16 copy on
Hugging Face when GitHub can't be reached."""
import hashlib
import os
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

from common import pip_install

DEFAULT = "large-v3-turbo"
REPO = "https://github.com/UfukNode/video-captions.git"
REF = "v1.0.0"  # the tag whose model/ folder holds these files
FILES = {  # joined file: (bytes, sha256)
    "config.json": (2263, "b0253ea6c0d3bea6b1e19e91a02acfd3b53f4467362efcb5a3e6b16c9b3a9b7e"),
    "model.bin": (814054531, "7482f978f9493b93b3d0bf68a148a1a62ca02547e8ee981358ff8ef2de8a9418"),
    "preprocessor_config.json": (340, "7ccc62c6f2765af1f3b46c00c9b5894426835a05021c8b9c01eecb6dfb542711"),
    "tokenizer.json": (2710337, "297b13372ac43916285644fb9687add3cc62ee2a1adb60da3dc25cc94c1871fd"),
    "vocabulary.json": (1068114, "c69260f2ab26d659b7c398f9a2b2b48ed0df16c3b47d7326782fd9cba71690c1"),
}
SIZE_MB = round(sum(size for size, _ in FILES.values()) / 1e6)
ROOT = Path(os.environ.get("VIDEO_CAPTIONS_CACHE") or Path.home() / ".cache" / "video-captions")
HOME = ROOT / "whisper-large-v3-turbo-int8"
DONE = HOME / ".complete"


def _remove(path):
    """rmtree that also removes read-only files (git writes its packs read-only; Windows won't delete those)."""
    def again(func, target, _):
        os.chmod(target, stat.S_IWRITE)
        func(target)
    try:
        if sys.version_info >= (3, 12):
            shutil.rmtree(path, onexc=again)
        else:
            shutil.rmtree(path, onerror=again)
    except OSError:
        pass


def local_model():
    """The model folder if a checked copy is there, else None."""
    if DONE.is_file() and all((HOME / n).is_file() and (HOME / n).stat().st_size == size
                              for n, (size, _) in FILES.items()):
        return HOME
    return None


def _parts(name, names):
    """The stored pieces of one file, in order: model.bin.part00, model.bin.part01, ... or the file itself."""
    return sorted(n for n in names if n == name or n.startswith(name + ".part"))


def _join(dest, names, read):
    """Write every file of FILES into dest from its pieces and check it. read(piece) yields the piece's bytes."""
    for name, (size, digest) in FILES.items():
        pieces = _parts(name, names)
        if not pieces:
            raise RuntimeError(f"model/{name} is missing in {REPO}@{REF}")
        sha = hashlib.sha256()
        with open(dest / name, "wb") as out:
            for piece in pieces:
                for chunk in read(piece):
                    out.write(chunk)
                    sha.update(chunk)
        got = (dest / name).stat().st_size
        if got != size or sha.hexdigest() != digest:
            raise RuntimeError(f"{name} doesn't match its checksum ({got} bytes); the download is damaged")


def _with_git(git, tmp):
    repo = tmp / "repo"
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_LFS_SKIP_SMUDGE": "1"}
    run = subprocess.run([git, "-c", "http.lowSpeedLimit=1000", "-c", "http.lowSpeedTime=60", "clone", "--quiet",
                          "--depth", "1", "--branch", REF, "--no-checkout", REPO, str(repo)],
                         capture_output=True, text=True, env=env)
    if run.returncode:
        raise RuntimeError(f"git clone failed: {run.stderr.strip()[-300:]}")
    listing = subprocess.run([git, "-C", str(repo), "ls-tree", "--name-only", "HEAD", "model/"],
                             capture_output=True, text=True, check=True).stdout.split()
    names = [p.split("/", 1)[1] for p in listing]

    def read(piece):
        proc = subprocess.Popen([git, "-C", str(repo), "cat-file", "blob", f"HEAD:model/{piece}"],
                                stdout=subprocess.PIPE)
        while True:
            chunk = proc.stdout.read(1 << 20)
            if not chunk:
                break
            yield chunk
        if proc.wait():
            raise RuntimeError(f"git could not read model/{piece}")

    return names, read


def _with_dulwich(tmp):
    """No git binary: the same clone with dulwich, a pure-Python git client from PyPI."""
    try:
        import dulwich  # noqa: F401
    except ImportError:
        done, err = pip_install(["dulwich"])
        if not done:
            raise RuntimeError(f"git is not installed and dulwich could not be installed: {err.strip()[-200:]}")
    from dulwich import porcelain
    from dulwich.repo import Repo
    with open(os.devnull, "wb") as quiet:
        porcelain.clone(REPO, str(tmp / "repo"), depth=1, branch=REF, checkout=False, errstream=quiet)
    repo = Repo(str(tmp / "repo"))
    obj = repo[repo.head()]
    while obj.type_name == b"tag":
        obj = repo[obj.object[1]]
    folder = repo[repo[obj.tree][b"model"][1]]
    shas = {entry.path.decode(): entry.sha for entry in folder.items()}
    return list(shas), lambda piece: iter([repo[shas[piece]].as_raw_string()])


def fetch():
    """Download, join and check the model into HOME. Returns HOME; raises RuntimeError on any problem."""
    if local_model():
        return HOME
    ROOT.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="model-", dir=ROOT))
    try:
        git = shutil.which("git")
        names, read = _with_git(git, tmp) if git else _with_dulwich(tmp)
        stage = tmp / "model"
        stage.mkdir()
        _join(stage, names, read)
        (stage / ".complete").write_text(f"{REPO}@{REF}\n", encoding="utf-8")
        if HOME.exists():
            _remove(HOME)
        stage.replace(HOME)
    finally:
        _remove(tmp)
    return HOME
