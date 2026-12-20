"""Check a feature before it is reviewed, and make its review image.

    python scripts/check.py ID [ID ...]      # check these features (drafts too)
    python scripts/check.py ID --measure     # also write the measured area into its feature.toml
    python scripts/check.py --all            # every reviewed/live feature
    python scripts/check.py ID --tiles=4,1;4,2   # only these tiles (x,z as build.py --tile; for a feature
                                             # that covers the whole map: neighbours check each other)

For each feature it builds every tile the feature's area touches (from the tile cache, nothing is
written to out/region) and records exactly which blocks the feature wrote. It then checks:

  area      every written block lies inside the declared area (an undeclared write fails)
  tiles     every tile that wrote a block agrees with the tile whose core holds that block, i.e. the
            region files get the whole feature, not a piece cut at a tile edge
  extras    its block entities and mobs (ctx["block_entities"], ctx["entities"], see extras.py) lie in
            the area, come out the same in every tile, and each block entity sits on a block
  overlap   which later features overwrote this one's blocks, and which this one overwrote
  states    block states it adds to the palette, and states without a review colour (blocks.py)
  size      bounding box, block count, seconds

and writes features/<id>/review.png: the top view next to the 2026 orthophoto, and the four
elevations (north, east, south, west faces). Exit code 1 if any check fails.
"""
import json
import sys
import time
import tomllib

import numpy as np
from PIL import Image, ImageDraw

import build as B
import config as C
import extras
import features as FT
from blocks import block_rgb

OFF = 1 << 14             # world x/z offset for packing cell keys


def key_of(x, z, y):
    return ((x.astype(np.int64) + OFF) * (2 * OFF) + (z.astype(np.int64) + OFF)) * 256 + y.astype(np.int64)


def unkey(k):
    y = k % 256
    xz = k // 256
    return xz // (2 * OFF) - OFF, xz % (2 * OFF) - OFF, y


class Tracker:
    """Collects, per tile, the cells each feature wrote (world keys -> state names)."""

    def __init__(self, ids):
        self.ids = set(ids)
        self.tiles = []           # per tile: dict(core, gx0, gz0, w, d, writes={id: (keys, states)}, later={...})
        self.cur = None
        self.final = None

    def start(self, core):
        self.cur = dict(core=core, writes={}, overwrote={}, overwritten_by={}, order=[], extras={})
        self.tiles.append(self.cur)
        self.n_extra = [0, 0]

    def __call__(self, f, before, ctx):
        G = ctx["G"]
        if f is None:                                    # end of tile
            self.cur.update(gx0=C.GX0, gz0=C.GZ0, w=G.shape[0], d=G.shape[1])
            self.final = G
            self.final_ctx = ctx
            # block entities must sit on a block of the finished tile
            for fid, items in self.cur["extras"].items():
                self.cur.setdefault("floating", {})[fid] = [
                    p for kind, p, _ in items if kind == "block entity"
                    and G[p[0] - C.GX0, p[2] - C.GZ0, p[1]] == 0]
            return
        # the block entities and mobs this feature added: (kind, world block, SNBT)
        lists = (ctx["block_entities"], ctx["entities"])
        self.cur["extras"][f.id] = [(kind, extras.position(it), extras.to_snbt(it))
                                    for kind, lst, n0 in zip(("block entity", "mob"), lists, self.n_extra)
                                    for it in lst[n0:]]
        self.n_extra = [len(l) for l in lists]
        x, z, y = np.nonzero(G != before)
        keys = key_of(x + C.GX0, z + C.GZ0, y)
        states = np.array(ctx["P"].states, object)[G[x, z, y]]
        # who overwrote whom (among features of this tile, in build order)
        for other in self.cur["order"]:
            ok, _ = self.cur["writes"][other]
            hit = np.isin(ok, keys, assume_unique=False).sum()
            if hit:
                self.cur["overwritten_by"].setdefault(other, {}).setdefault(f.id, 0)
                self.cur["overwritten_by"][other][f.id] += int(hit)
                self.cur["overwrote"].setdefault(f.id, {}).setdefault(other, 0)
                self.cur["overwrote"][f.id][other] += int(hit)
        self.cur["writes"][f.id] = (keys, states)
        self.cur["order"].append(f.id)


def render_review(fid, area, G, ctx, path):
    """Top view | orthophoto, then the four elevations of the area, from one tile's final grid."""
    x0, z0, x1, z1 = area
    gx0, gz0 = C.GX0, C.GZ0
    lx0, lz0 = max(x0 - gx0, 0), max(z0 - gz0, 0)
    lx1, lz1 = min(x1 - gx0, G.shape[0]), min(z1 - gz0, G.shape[1])
    sub = G[lx0:lx1, lz0:lz1]
    cols = np.array([block_rgb(s) for s in ctx["P"].states], np.uint8)
    nonair = sub != 0
    top_y = sub.shape[2] - 1 - np.argmax(nonair[:, :, ::-1], axis=2)
    ids = np.take_along_axis(sub, top_y[..., None], axis=2)[..., 0]
    shade = (0.75 + 0.25 * (top_y - 60) / 80).clip(0.6, 1.3)[..., None]
    top = (cols[ids] * shade).clip(0, 255).astype(np.uint8).transpose(1, 0, 2)
    ortho = ctx["ortho"][lx0:lx1, lz0:lz1].transpose(1, 0, 2)
    ys = np.nonzero(nonair.any(axis=(0, 1)))[0]
    ylo = max(int(ys.min()) if len(ys) else 50, 50)
    yhi = int(top_y.max()) + 4
    panels = [("top (north up)", top), ("orthophoto 2026", ortho)]

    def elevation(axis, rev):
        # look along axis (0 = x, 1 = z); rev: look from the far side
        s = sub[:, :, ylo:yhi]
        if axis == 0:
            s = s.transpose(1, 0, 2)                    # [z, x, y]: rows = z
        if rev:
            s = s[:, ::-1]
        hit = s != 0
        first = np.argmax(hit, axis=1)                  # depth of the first block
        has = hit.any(axis=1)
        idv = np.take_along_axis(s, first[:, None, :], axis=1)[:, 0, :]
        depth = (1.0 - 0.5 * first / max(s.shape[1], 1))[..., None]
        img = np.where(has[..., None], cols[idv] * depth, (200, 225, 255)).clip(0, 255).astype(np.uint8)
        return img.transpose(1, 0, 2)[::-1]             # [y (up), horizontal, 3]

    # facing north = seen from the north (looking south along +z), etc.
    panels += [("north face", elevation(1, False)[:, ::-1]), ("south face", elevation(1, True)),
               ("west face", elevation(0, False)), ("east face", elevation(0, True)[:, ::-1])]
    scale = 2 if max(top.shape) < 300 else 1
    imgs = [(t, Image.fromarray(a).resize((a.shape[1] * scale, a.shape[0] * scale), Image.NEAREST))
            for t, a in panels]
    rows = [imgs[0:2], imgs[2:4], imgs[4:6]]
    W = max(sum(i.width + 8 for _, i in r) for r in rows)
    H = sum(max(i.height for _, i in r) + 18 for r in rows) + 20
    out = Image.new("RGB", (W, H), (255, 255, 255))
    dr = ImageDraw.Draw(out)
    dr.text((4, 2), f"{fid}  area x {x0}..{x1} z {z0}..{z1}  y {ylo}..{yhi}", fill=(0, 0, 0))
    y = 20
    for r in rows:
        x = 0
        for t, i in r:
            dr.text((x + 2, y), t, fill=(0, 0, 0))
            out.paste(i, (x, y + 14))
            x += i.width + 8
        y += max(i.height for _, i in r) + 18
    out.save(path)


def check(ids, measure=False, only_tiles=None):
    feats_all = FT.discover(include_drafts=True)
    by_id = {f.id: f for f in feats_all}
    built = [f for f in feats_all if f.status in FT.BUILT_STATUS or f.id in ids]
    B.load_global()
    B.osm_all()
    states_before = None
    ok_all = True
    for fid in ids:
        f = by_id[fid]
        print(f"\n===== {fid}: {f.title}  ({f.phase}, order {f.order}, status {f.status})", flush=True)
        if f.phase == "dem":
            print("  dem-phase feature: changes the height model; checked through the features built on it")
            continue
        locate = f.area
        if locate is None:
            rep = C.WORK / "features_report.json"
            box = json.loads(rep.read_text(encoding="utf-8")).get(fid, {}).get("written") if rep.exists() else None
            if box:
                locate = tuple(box)
                print(f"  no declared area: building the tiles around the box the last build measured {box}")
            else:
                print("  no declared area and no measured box (data/work/features_report.json): every tile")

        def touches(c):
            gx0, gz0, w, d = c[0] - C.MARGIN, c[1] - C.MARGIN, c[2] - c[0] + 2 * C.MARGIN, c[3] - c[1] + 2 * C.MARGIN
            if locate is None:
                return True
            x0, z0, x1, z1 = locate
            return x0 < gx0 + w and x1 > gx0 and z0 < gz0 + d and z1 > gz0
        tiles = [c for c in C.tiles() if touches(c)]
        if only_tiles:
            rs = C.regions()
            rx0, rz0 = min(r[0] for r in rs), min(r[1] for r in rs)
            tiles = [c for c in tiles if ((c[0] // 512 - rx0) // 2, (c[1] // 512 - rz0) // 2) in only_tiles]
            print(f"  only the tiles {sorted(only_tiles)}: {len(tiles)} tile(s)")
        tr = Tracker([fid])
        t0 = time.time()
        review_src = None
        for core in tiles:
            tr.start(core)
            B.build_tile(core, False, built, True, tracker=tr)
            if fid in tr.cur["writes"] and len(tr.cur["writes"][fid][0]):
                keys = tr.cur["writes"][fid][0]
                xs, zs, _ = unkey(keys)
                cx, cz = int(np.median(xs)), int(np.median(zs))
                if core[0] <= cx < core[2] and core[1] <= cz < core[3]:
                    review_src = (core, xs.min(), zs.min(), xs.max(), zs.max())
                    bbox = (int(xs.min()), int(zs.min()), int(xs.max()) + 1, int(zs.max()) + 1)
                    area = f.area or (bbox[0] - 4, bbox[1] - 4, bbox[2] + 4, bbox[3] + 4)
                    render_review(fid, area, tr.final, tr.final_ctx, f.path / "review.png")
            if states_before is None:
                states_before = set(B.P.states)
        # ---- gather
        keys_all, states_all = [], []
        problems = []
        for t in tr.tiles:
            if fid not in t["writes"]:
                continue
            k, s = t["writes"][fid]
            keys_all.append(k)
            states_all.append(s)
        if not keys_all or not sum(len(k) for k in keys_all):
            print("  wrote no blocks in any tile")
            ok_all = False
            continue
        k = np.concatenate(keys_all)
        xs, zs, ys = unkey(k)
        bbox = (int(xs.min()), int(zs.min()), int(xs.max()) + 1, int(zs.max()) + 1)
        n_cells = len(np.unique(k))
        print(f"  wrote {n_cells} blocks  bbox x {bbox[0]}..{bbox[2]} z {bbox[1]}..{bbox[3]} "
              f"y {int(ys.min())}..{int(ys.max())}  in {len([t for t in tr.tiles if fid in t['writes']])} tile(s)"
              f"  {time.time() - t0:.0f}s")
        # area
        if f.area:
            x0, z0, x1, z1 = f.area
            out = (xs < x0) | (xs >= x1) | (zs < z0) | (zs >= z1)
            if out.any():
                problems.append(f"area: {int(out.sum())} writes outside the declared area {f.area} "
                                f"(written bbox {bbox})")
        else:
            print(f"  area: not declared; measured {bbox} (use --measure to store it)")
        # tiles: each block must come out the same in the tile whose core holds it
        owner = {}
        for t in tr.tiles:
            if fid not in t["writes"]:
                continue
            kk, ss = t["writes"][fid]
            cx0, cz0, cx1, cz1 = t["core"]
            x, z, _ = unkey(kk)
            inc = (x >= cx0) & (x < cx1) & (z >= cz0) & (z < cz1)
            owner[t["core"]] = dict(zip(kk[inc].tolist(), ss[inc].tolist()))
        mism = missing = 0
        for t in tr.tiles:
            if fid not in t["writes"]:
                continue
            kk, ss = t["writes"][fid]
            x, z, _ = unkey(kk)
            for core, own in owner.items():
                cx0, cz0, cx1, cz1 = core
                inc = (x >= cx0) & (x < cx1) & (z >= cz0) & (z < cz1)
                for kv, sv in zip(kk[inc].tolist(), ss[inc].tolist()):
                    got = own.get(kv)
                    if got is None:
                        missing += 1
                    elif got != sv:
                        mism += 1
            # cells in the core of a tile that did not write the feature at all
            for t2 in tr.tiles:
                if t2["core"] in owner or fid in t2["writes"]:
                    continue
        if mism or missing:
            problems.append(f"tiles: {missing} blocks written by one tile are missing in the tile that "
                            f"owns them, {mism} differ (the feature is cut or differs at a tile edge)")
        # extras: block entities and mobs, the same rules as for blocks
        ex_tiles = [(t["core"], t["extras"].get(fid, []), t.get("floating", {}).get(fid, [])) for t in tr.tiles]
        n_be = n_mob = 0
        ex_out = ex_mism = ex_float = 0
        for core, items, floating in ex_tiles:
            cx0, cz0, cx1, cz1 = core
            mine = {(k, p, sn) for k, p, sn in items if cx0 <= p[0] < cx1 and cz0 <= p[2] < cz1}
            n_be += sum(1 for k, _, _ in mine if k == "block entity")
            n_mob += sum(1 for k, _, _ in mine if k == "mob")
            ex_float += sum(1 for p in floating if cx0 <= p[0] < cx1 and cz0 <= p[2] < cz1)
            if f.area:
                ex_out += sum(1 for _, p, _ in mine if not (f.area[0] <= p[0] < f.area[2] and f.area[1] <= p[2] < f.area[3]))
            for _, other, _ in ex_tiles:      # what another tile made for this core must be what this tile made
                ex_mism += sum(1 for it in other if cx0 <= it[1][0] < cx1 and cz0 <= it[1][2] < cz1 and it not in mine)
        if n_be or n_mob:
            print(f"  {n_be} block entities, {n_mob} mobs")
        if ex_out:
            problems.append(f"extras: {ex_out} block entities or mobs outside the declared area {f.area}")
        if ex_mism:
            problems.append(f"extras: {ex_mism} block entities or mobs of one tile are missing or different in "
                            f"the tile that owns them")
        if ex_float:
            problems.append(f"extras: {ex_float} block entities have no block under them")
        # overlap
        over_by, overwrote = {}, {}
        for t in tr.tiles:
            for o, n in t["overwritten_by"].get(fid, {}).items():
                over_by[o] = over_by.get(o, 0) + n
            for o, n in t["overwrote"].get(fid, {}).items():
                overwrote[o] = overwrote.get(o, 0) + n
        if over_by:
            print(f"  overwritten later by: {over_by}")
        if overwrote:
            print(f"  overwrote earlier features: {overwrote}")
        # states
        st = set(np.concatenate(states_all).tolist())
        magenta = sorted(s for s in st if block_rgb(s) == (255, 0, 255))
        print(f"  {len(st)} block states used; palette now {len(B.P.states)}")
        if magenta:
            print(f"  no review colour in blocks.py (shows magenta in previews): {magenta}")
        for p in problems:
            print("  FAIL", p)
        ok_all &= not problems
        if review_src:
            print(f"  review image: {f.path / 'review.png'}")
        if measure and not problems:
            area = (bbox[0] - 2, bbox[1] - 2, bbox[2] + 2, bbox[3] + 2)
            toml = f.path / "feature.toml"
            txt = toml.read_text(encoding="utf-8")
            line = f"area = [{area[0]}, {area[1]}, {area[2]}, {area[3]}]      # measured by check.py (+2)"
            lines = [l for l in txt.splitlines() if not l.startswith("area =")]
            i = next(i for i, l in enumerate(lines) if l.startswith("entry"))
            lines.insert(i, line)
            toml.write_text("\n".join(lines) + "\n", encoding="utf-8")
            tomllib.loads(toml.read_text(encoding="utf-8"))
            print(f"  stored area {area} in {toml}")
    return ok_all


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if "--all" in sys.argv:
        args = [f.id for f in FT.discover()]
    if not args:
        print(__doc__)
        sys.exit(2)
    only = next((a.split("=", 1)[1] for a in sys.argv[1:] if a.startswith("--tiles=")), None)
    only = {tuple(int(v) for v in t.split(",")) for t in only.split(";")} if only else None
    ok = check(args, measure="--measure" in sys.argv and not only, only_tiles=only)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
