# Projet 3D — personnage style Zelda (Tears of the Kingdom)

**Contrainte permanente : des animations seront ajoutées plus tard.** Toute modification du modèle doit
rester compatible animation :
- ne pas renommer / supprimer les 52 os humanoïdes (nomenclature Mixamo sans préfixe : `Hips`, `Spine`, `Spine1`, `Spine2`, `Neck`, `Head`,
  `Left/RightShoulder|Arm|ForeArm|Hand|UpLeg|Leg|Foot|ToeBase`, doigts `Left/RightHand{Thumb,Index,Middle,Ring,Pinky}{1,2,3}`) ;
- pose de repos en T, 1 unité = 1 m, pieds à z=0, personnage face à -Y (Blender) ;
- max 4 influences par sommet ; tout nouveau maillage doit être skinné sur la même armature (`geo.Body.commit`) ;
- os secondaires de physique : `Cape_{L,C,R}_{1..4}`, `Hair_{1..4}`.

Build : `python -m character.build output` (nécessite `pip install bpy numpy pillow`), validation : `python tools/validate_glb.py output/hero.glb`,
images : `PY=python render/make_gallery.sh`. Voir README.md.
