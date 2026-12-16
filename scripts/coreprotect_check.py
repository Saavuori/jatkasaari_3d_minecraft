"""Count CoreProtect player block changes in a world before it is replaced.

    python scripts/coreprotect_check.py [world] [--since EPOCH] [--regions r.0.1.mca,r.1.1.mca]

--since: only changes at or after that Unix time (deploy.sh passes the time of the last deploy, which
replaced everything older). --regions: only changes inside these region files (deploy.sh --changed,
which replaces only them). Natural events (users starting with "#", e.g. #fall, #kill) never count.

Copies plugins/CoreProtect/database.duckdb and its .wal from the NAS into data/work/coreprotect/
(the live files are never opened) and counts co_block rows whose wid is the world's id in co_world.
Exit code 1 if players changed blocks there.
"""
import os
import subprocess
import sys
from pathlib import Path

import duckdb

import config as C

def _server_env():
    """MC_SSH / MC_DATA from the environment (deploy.sh exports them) or from ../server.env."""
    env = {}
    f = Path(__file__).resolve().parent.parent / "server.env"
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            line = line.split("#", 1)[0].strip()
            if "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip("'\"")
    return {k: os.environ.get(k, env.get(k, "")) for k in ("MC_SSH", "MC_DATA")}


SERVER = _server_env()
DB = f"{SERVER['MC_DATA']}/plugins/CoreProtect/database.duckdb"


def fetch():
    d = C.WORK / "coreprotect"
    d.mkdir(parents=True, exist_ok=True)
    for suffix in ("", ".wal"):
        dst = d / f"database.duckdb{suffix}"
        with open(dst, "wb") as fh:
            cmd = f"cat {DB}{suffix} 2>/dev/null || true"
            r = subprocess.run(["ssh", SERVER["MC_SSH"], cmd] if SERVER["MC_SSH"] else ["sh", "-c", cmd], stdout=fh,
                               stderr=subprocess.DEVNULL)
        if r.returncode:
            sys.exit(f"copy failed: {DB}{suffix}")
    wal = d / "database.duckdb.wal"
    if wal.stat().st_size == 0:
        wal.unlink()
    return d / "database.duckdb"


def main():
    args = sys.argv[1:]
    since = 0
    if "--since" in args:
        i = args.index("--since")
        since = int(args[i + 1])
        del args[i:i + 2]
    boxes = []
    if "--regions" in args:
        i = args.index("--regions")
        for name in args[i + 1].split(","):
            if name.strip():
                _, rx, rz, _ = name.strip().split(".")
                boxes.append((int(rx) * 512, int(rz) * 512))
        del args[i:i + 2]
    world = args[0] if args else C.WORLD
    con = duckdb.connect(str(fetch()))
    worlds = con.execute("select id, world from co_world").fetchall()
    ids = [i for i, w in worlds if w in (world, f"minecraft:{world}") or w.endswith(f"/{world}")]
    print("co_world:", worlds)
    if not ids:
        print(f"{world}: not in co_world -> no logged changes")
        return 0
    where = (f"b.wid in ({','.join(map(str, ids))}) and b.time >= {since} "
             f"and u.user not like '#%'")
    if boxes:
        where += " and (" + " or ".join(f"(b.x between {x} and {x + 511} and b.z between {z} and {z + 511})"
                                         for x, z in boxes) + ")"
    q = (f"select count(*), count(distinct b.user), min(b.time), max(b.time) from co_block b "
         f"join co_user u on u.rowid = b.user where {where}")
    n, users, t0, t1 = con.execute(q).fetchone()
    print(f"{world}: wid {ids}, {n} player block changes by {users} players since {since} (time {t0}..{t1})")
    if n:
        rows = con.execute(f"select u.user, count(*) from co_block b join co_user u on u.rowid = b.user "
                           f"where {where} group by u.user order by 2 desc").fetchall()
        print("  by user:", rows)
    return 1 if n else 0


if __name__ == "__main__":
    sys.exit(main())
