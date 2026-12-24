"""Compile Gladiator bot navigation (.aas) for Daikatana maps.

    make_aas.py                 every map without an .aas (data\\maps and the paks)
    make_aas.py <map> [...]     these maps: names or paths to .bsp files
    make_aas.py --force ...     rebuild even where an .aas exists
"""
import glob
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile

TOOLS = os.path.dirname(os.path.abspath(__file__))
GAME = os.path.dirname(TOOLS)
DATA = os.path.join(GAME, "data")
DEST = os.path.join(GAME, "botdata", "daikatana", "maps")
BSPC = os.path.join(TOOLS, "bspc.exe")
DKBSP = os.path.join(TOOLS, "dkbsp.py")

sys.path.insert(0, TOOLS)
from dkpak import Pak  # noqa: E402

VIS_LUMP, BSPC_MAX_VIS = 3, 0x280000
BSPC_RANGE, SHIFT_STEP = 4096, 1024     # BSPC drops brushes beyond +-4096


def all_maps():
    names = set()
    for f in glob.glob(os.path.join(DATA, "maps", "*.bsp")):
        names.add(os.path.splitext(os.path.basename(f))[0].lower())
    for p in os.listdir(DATA):
        if not re.fullmatch(r"pak\d+\.pak", p, re.I):
            continue
        for e in Pak(os.path.join(DATA, p)).entries:
            n = e["name"].lower()
            if n.startswith("maps/") and n.endswith(".bsp") and n.count("/") == 1 and e["len"] > 0:
                names.add(n[5:-4])
    return sorted(names)


def map_name(arg):
    """A map name, or a .bsp path, which must lie in data\\maps."""
    if not arg.lower().endswith(".bsp"):
        return arg.lower()
    name = os.path.splitext(os.path.basename(arg))[0]
    inmaps = os.path.join(DATA, "maps", os.path.basename(arg))
    if os.path.isfile(arg) and not os.path.isfile(inmaps):
        shutil.copy2(arg, inmaps)
        print(f"  copied {arg} into data\\maps")
    return name.lower()


def drop_big_vis(path):
    """BSPC rejects a large visibility lump; the AAS never uses it."""
    with open(path, "r+b") as f:
        f.seek(8 + VIS_LUMP * 8)
        ofs, size = struct.unpack("<ii", f.read(8))
        if size > BSPC_MAX_VIS:
            f.seek(8 + VIS_LUMP * 8)
            f.write(struct.pack("<ii", 0, 0))


def lump(d, i):
    return struct.unpack_from("<ii", d, 8 + 8 * i)


def bspc_offset(path):
    """The shift that brings a map BSPC finds out of range inside it, or None."""
    d = open(path, "rb").read()
    o, _ = lump(d, 13)
    box = struct.unpack_from("<6f", d, o)
    off = [0 if -BSPC_RANGE <= box[k] and box[3 + k] <= BSPC_RANGE
           else -round((box[k] + box[3 + k]) / 2 / SHIFT_STEP) * SHIFT_STEP for k in range(3)]
    fits = all(-BSPC_RANGE <= box[k] + off[k] and box[3 + k] + off[k] <= BSPC_RANGE for k in range(3))
    return off if any(off) and fits else None


def shift_bsp(path, off):
    """Move a Quake II BSP: planes, vertices, node, leaf and model boxes, entity origins."""
    d = bytearray(open(path, "rb").read())
    o, n = lump(d, 1)
    for i in range(o, o + n, 20):
        nx, ny, nz, dist = struct.unpack_from("<4f", d, i)
        struct.pack_into("<f", d, i + 12, dist + nx * off[0] + ny * off[1] + nz * off[2])
    o, n = lump(d, 2)
    for i in range(o, o + n, 12):
        v = struct.unpack_from("<3f", d, i)
        struct.pack_into("<3f", d, i, *[v[k] + off[k] for k in range(3)])
    for num, size, at in ((4, 28, 12), (8, 28, 8)):
        o, n = lump(d, num)
        for i in range(o, o + n, size):
            b = struct.unpack_from("<6h", d, i + at)
            struct.pack_into("<6h", d, i + at, *[b[k] + off[k % 3] for k in range(6)])
    o, n = lump(d, 13)
    for i in range(o, o + n, 48):
        b = struct.unpack_from("<6f", d, i)
        struct.pack_into("<6f", d, i, *[b[k] + off[k % 3] for k in range(6)])
    o, n = lump(d, 0)
    move = lambda m: m.group(1) + '"' + " ".join(
        "%g" % (float(v) + off[k]) for k, v in enumerate(m.group(2).split())) + '"'
    ents = re.sub(r'("origin"\s+)"([^"]*)"', move, bytes(d[o:o + n]).decode("latin1")).encode("latin1")
    grow = len(ents) - n
    for i in range(1, 19):
        lo, _ = lump(d, i)
        if lo > o:
            struct.pack_into("<i", d, 8 + 8 * i, lo + grow)
    struct.pack_into("<i", d, 12, len(ents))
    open(path, "wb").write(bytes(d[:o]) + ents + bytes(d[o + n:]))


def shift_aas(path, off):
    """Move an .aas back: vertices, planes and area boxes (BSPC writes no reachability)."""
    d = bytearray(open(path, "rb").read())
    if d[:4] != b"EAAS" or struct.unpack_from("<i", d, 4)[0] != 3 or lump(d, 9)[1]:
        raise ValueError("unexpected .aas layout")
    o, n = lump(d, 1)
    for i in range(o, o + n, 12):
        v = struct.unpack_from("<3f", d, i)
        struct.pack_into("<3f", d, i, *[v[k] + off[k] for k in range(3)])
    o, n = lump(d, 2)
    for i in range(o, o + n, 20):
        nx, ny, nz, dist = struct.unpack_from("<4f", d, i)
        struct.pack_into("<f", d, i + 12, dist + nx * off[0] + ny * off[1] + nz * off[2])
    o, n = lump(d, 7)
    for i in range(o, o + n, 48):
        b = struct.unpack_from("<9f", d, i + 12)
        struct.pack_into("<9f", d, i + 12, *[b[k] + off[k % 3] for k in range(9)])
    open(path, "wb").write(d)


def bspc(work, bsp, opts):
    aas = os.path.splitext(bsp)[0] + ".aas"
    if os.path.exists(aas):
        os.remove(aas)
    with open(os.path.join(work, "bspc.out"), "w") as out:
        subprocess.run([BSPC, *opts, "-bsp2aas", bsp, "-output", work],
                       cwd=work, stdout=out, stderr=subprocess.STDOUT)
    return aas if os.path.isfile(aas) else None


def build(name):
    print(f"=== {name} ===")
    with tempfile.TemporaryDirectory() as work:
        bsp = os.path.join(work, name + ".bsp")
        # prepared for BSPC first; the plain conversion compiles with holes but crashes less
        for mode in ("bspc", "convert"):
            r = subprocess.run([sys.executable, "-I", DKBSP, mode, DATA, name, bsp],
                               capture_output=True, text=True)
            if r.returncode:
                print("  cannot read the map:", (r.stderr or r.stdout).strip().splitlines()[-1])
                return False
            drop_big_vis(bsp)
            off = bspc_offset(bsp)
            if off:
                shift_bsp(bsp, off)
            for opts in ([], ["-nocsg"]):
                aas = bspc(work, bsp, opts)
                if aas:
                    if off:
                        shift_aas(aas, [-x for x in off])
                    os.makedirs(DEST, exist_ok=True)
                    shutil.copy2(aas, os.path.join(DEST, name + ".aas"))
                    how = " ".join([mode] + opts + (["shifted %g %g %g" % tuple(off)] if off else []))
                    print(f"  OK ({os.path.getsize(aas)} bytes, {how})")
                    return True
        tail = open(os.path.join(work, "bspc.out"), errors="replace").read()
        err = [l for l in tail.replace("\r", "\n").splitlines() if "ERROR" in l]
        print("  FAILED:", err[-1].strip() if err else "bspc crashed")
        return False


def main():
    args = sys.argv[1:]
    force = "--force" in args
    args = [a for a in args if a != "--force"]
    if any(a in ("-h", "--help", "/?") for a in args):
        sys.exit(__doc__)
    for need in (BSPC, DKBSP, DATA):
        if not os.path.exists(need):
            sys.exit(f"missing {need}")
    names = [map_name(a) for a in args] if args else all_maps()
    have = lambda n: os.path.isfile(os.path.join(DEST, n + ".aas"))
    todo = [n for n in names if force or not have(n)]
    if not todo:
        print("Every map already has an .aas (use --force to rebuild).")
        return
    print(f"{len(todo)} map(s) to compile, {len(names) - len(todo)} already done.")
    failed = [n for n in todo if not build(n)]
    print(f"\nDone: {len(todo) - len(failed)} compiled, {len(failed)} failed"
          + (": " + " ".join(failed) if failed else "") + f"\nInstalled into {DEST}")
    print("Each new map computes its routes on its first load with bots: expect a short delay.")


if __name__ == "__main__":
    main()
