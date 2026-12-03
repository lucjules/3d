"""Valide un .glb indépendamment de Blender : squelette, peau, poids, textures.

Usage : python tools/validate_glb.py output/hero.glb
"""
import json
import struct
import sys

import numpy as np

COMP = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
NCOMP = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}

# Os humanoïdes requis (nomenclature Mixamo, sans préfixe)
REQUIRED = (
    ["Hips", "Spine", "Spine1", "Spine2", "Neck", "Head"]
    + [f"{s}{n}" for s in ("Left", "Right") for n in ("Shoulder", "Arm", "ForeArm", "Hand", "UpLeg", "Leg", "Foot", "ToeBase")]
    + [f"{s}Hand{f}{i}" for s in ("Left", "Right") for f in ("Thumb", "Index", "Middle", "Ring", "Pinky") for i in (1, 2, 3)]
)


def load(path):
    data = open(path, "rb").read()
    magic, ver, length = struct.unpack("<4sII", data[:12])
    assert magic == b"glTF" and ver == 2, "pas un GLB 2.0"
    off, js, binc = 12, None, None
    while off < length:
        clen, ctype = struct.unpack("<II", data[off : off + 8])
        chunk = data[off + 8 : off + 8 + clen]
        if ctype == 0x4E4F534A:
            js = json.loads(chunk)
        elif ctype == 0x004E4942:
            binc = chunk
        off += 8 + clen
    return js, binc


def accessor(js, binc, idx):
    a = js["accessors"][idx]
    bv = js["bufferViews"][a["bufferView"]]
    dt = COMP[a["componentType"]]
    n = NCOMP[a["type"]]
    start = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
    stride = bv.get("byteStride")
    cnt = a["count"]
    itemsize = np.dtype(dt).itemsize * n
    if stride and stride != itemsize:
        raw = np.frombuffer(binc, dtype=np.uint8, count=stride * cnt, offset=start).reshape(cnt, stride)[:, :itemsize]
        arr = np.frombuffer(raw.tobytes(), dtype=dt).reshape(cnt, n)
    else:
        arr = np.frombuffer(binc, dtype=dt, count=cnt * n, offset=start).reshape(cnt, n)
    if a.get("normalized"):
        arr = arr.astype(np.float32) / np.iinfo(dt).max
    return arr


def main(path):
    js, binc = load(path)
    ok = True

    def check(cond, msg):
        nonlocal ok
        print(("  OK   " if cond else "  FAIL ") + msg)
        ok &= bool(cond)

    print(f"Fichier : {path}")
    print(f"  glTF {js['asset'].get('version')}  générateur : {js['asset'].get('generator')}")
    nodes = js["nodes"]
    skins = js.get("skins", [])
    check(len(skins) >= 1, f"{len(skins)} skin(s)")
    names = {i: n.get("name", f"node{i}") for i, n in enumerate(nodes)}
    joint_sets = [set(names[j] for j in s["joints"]) for s in skins]
    allj = set().union(*joint_sets) if joint_sets else set()
    check(all(js_ == joint_sets[0] for js_ in joint_sets), "tous les maillages partagent le même squelette")
    print(f"  os dans le skin : {len(allj)}")
    missing = [b for b in REQUIRED if b not in allj]
    check(not missing, f"52 os humanoïdes (nomenclature Mixamo) présents {'' if not missing else missing}")
    extra = sorted(b for b in allj if b.startswith(("Cape_", "Hair_")))
    print(f"  os secondaires (physique) : {len(extra)}  ex. {extra[:3]} …")
    # hiérarchie
    parent = {}
    for i, n in enumerate(nodes):
        for c in n.get("children", []):
            parent[c] = i
    root_bones = [names[j] for j in skins[0]["joints"] if parent.get(j) is None or names[parent[j]] not in allj]
    check(root_bones == ["Hips"], f"racine du squelette : {root_bones}")
    check(len(skins[0].get("joints", [])) <= 256, "≤ 256 os (limite shaders GPU courants)")
    tris = 0
    for mi, mesh in enumerate(js["meshes"]):
        for pr in mesh["primitives"]:
            at = pr["attributes"]
            check("JOINTS_0" in at and "WEIGHTS_0" in at, f"mesh {mesh.get('name')} : JOINTS_0 / WEIGHTS_0")
            w = accessor(js, binc, at["WEIGHTS_0"]).astype(np.float64)
            j = accessor(js, binc, at["JOINTS_0"])
            s = w.sum(axis=1)
            tris += js["accessors"][pr["indices"]]["count"] // 3
            bad = int(np.sum(np.abs(s - 1) > 1e-3))
            check(bad == 0, f"  {mesh.get('name')}/{pr.get('material')} : {len(w)} sommets, somme des poids = 1 (écarts : {bad})")
            nz = np.sum(w > 1e-4, axis=1)
            check(nz.max() <= 4, f"  influences par sommet ≤ 4 (max {nz.max()}, moyenne {nz.mean():.2f})")
    print(f"  triangles : {tris}")
    print(f"  matériaux : {[m.get('name') for m in js.get('materials', [])]}")
    imgs = js.get("images", [])
    print(f"  textures : {len(imgs)} image(s) {[i.get('mimeType') for i in imgs]}")
    anims = js.get("animations", [])
    print(f"  animations : {len(anims)} (aucune attendue pour l'instant : le personnage est prêt à recevoir des clips)")
    print("RÉSULTAT :", "VALIDE" if ok else "ÉCHEC")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
