"""A separate checkout per feature, so several agents can work at the same time without touching each
other's files.

    python scripts/worktree.py new ID        # branch feature/ID in ../jatkasaari-wt/ID, data linked in
    python scripts/worktree.py list
    python scripts/worktree.py remove ID     # after the branch is merged (keeps the branch)

The new checkout shares with this one (links, nothing is copied):
    data/raw                    the downloaded open data (read only)
    data/work/ortho_1m.png      inputs made by fetch_data.py / mesh_voxels.py
    data/work/mesh_vox.npz, mesh2024_vox.npz
    data/work/cache             the per-tile cache of the plain map (safe to share, see tilecache.py)
and has its own .venv link, data/work (previews, reports) and out/ (regions). Nothing in a worktree
deploys: only the main checkout runs deploy.sh, after the branch is merged.
"""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WT = ROOT.parent / "jatkasaari-wt"
SHARED_DIRS = ["data/raw", "data/work/cache", ".venv"]
SHARED_FILES = ["data/work/ortho_1m.png", "data/work/mesh_vox.npz", "data/work/mesh2024_vox.npz"]


def git(*args, cwd=ROOT):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


def link_dir(target, link):
    link.parent.mkdir(parents=True, exist_ok=True)
    if link.exists():
        return
    if os.name == "nt":       # a junction needs no admin rights
        subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], check=True, capture_output=True)
    else:
        link.symlink_to(target, target_is_directory=True)


def link_file(target, link):
    link.parent.mkdir(parents=True, exist_ok=True)
    if link.exists() or not target.exists():
        return
    try:
        os.link(target, link)            # hard link: same file, no copy
    except OSError:
        link.symlink_to(target)


def new(fid):
    path = WT / fid
    if path.exists():
        sys.exit(f"{path} exists already")
    branch = f"feature/{fid}"
    exists = subprocess.run(["git", "rev-parse", "--verify", "--quiet", branch], cwd=ROOT,
                            capture_output=True).returncode == 0
    WT.mkdir(exist_ok=True)
    git("worktree", "add", str(path), branch) if exists else git("worktree", "add", "-b", branch, str(path))
    main_raw = (ROOT / "data" / "raw").resolve()
    link_dir(main_raw, path / "data" / "raw")
    (ROOT / "data" / "work" / "cache").mkdir(parents=True, exist_ok=True)
    link_dir((ROOT / "data" / "work" / "cache").resolve(), path / "data" / "work" / "cache")
    if (ROOT / ".venv").exists():
        link_dir((ROOT / ".venv").resolve(), path / ".venv")
    for rel in SHARED_FILES:
        link_file(ROOT / rel, path / rel)
    print(f"worktree {path}\nbranch   {branch}")


def remove(fid):
    path = WT / fid
    # remove the links first so `git worktree remove` cannot touch the shared folders
    for rel in SHARED_DIRS:
        p = path / rel
        if p.exists() or p.is_symlink():
            if os.name == "nt":
                os.rmdir(p)          # removes the junction only, not its target
            else:
                p.unlink()
    git("worktree", "remove", "--force", str(path))
    print(f"removed {path} (branch feature/{fid} kept)")


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "list"
    if cmd == "new":
        new(sys.argv[2])
    elif cmd == "remove":
        remove(sys.argv[2])
    else:
        print(git("worktree", "list"))


if __name__ == "__main__":
    main()
