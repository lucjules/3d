"""Aperçu rapide en cours de développement : construit puis rend quelques vues basse résolution."""
import os, sys, time
import bpy
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from character import build as Bld
from render import studio

out = sys.argv[sys.argv.index("--")+1] if "--" in sys.argv else "/tmp/preview"
views = sys.argv[sys.argv.index("--views")+1].split(",") if "--views" in sys.argv else ["front"]
res = int(sys.argv[sys.argv.index("--res")+1]) if "--res" in sys.argv else 640
samples = int(sys.argv[sys.argv.index("--samples")+1]) if "--samples" in sys.argv else 24
os.makedirs(out, exist_ok=True)
arm, body, cape = Bld.build(os.path.join(out, "build"), quick=True)
sc = bpy.context.scene
studio.setup_render(sc, res, int(res*4/3) if "head" not in views else res, samples)
studio.studio(sc)
import math
VIEWS = {
  "front": ((0, -3.9, 0.95), (0, 0, 0.93), 62),
  "back": ((0, 3.9, 0.95), (0, 0, 0.93), 62),
  "side": ((3.9, 0, 0.95), (0, 0, 0.93), 62),
  "three": ((2.7, -2.8, 1.25), (0, 0, 0.92), 62),
  "head": ((0.5, -1.1, 1.72), (0, 0, 1.67), 90),
  "head3": ((-0.9, -1.0, 1.75), (0, 0, 1.66), 90),
  "backhead": ((0.6, 1.3, 1.62), (0, 0.05, 1.58), 80),
}
for v in views:
    loc, tgt, f = VIEWS[v]
    cam = studio.add_camera(loc, tgt, f)
    if v.startswith("head") or v == "backhead":
        sc.render.resolution_x = res; sc.render.resolution_y = res
    else:
        sc.render.resolution_x = res; sc.render.resolution_y = int(res*4/3)
    t=time.time(); studio.render(os.path.join(out, f"{v}.png")); print(v, f"{time.time()-t:.1f}s")
    bpy.data.objects.remove(cam)
