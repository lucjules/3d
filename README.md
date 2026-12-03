# Revenant de l'Ombre — personnage 3D (style Zelda : Tears of the Kingdom)

Personnage humanoïde procédural (Python + Blender `bpy`) : tunique noire à galons dorés, cape doublée turquoise,
épaulière asymétrique, baudrier, bottes, oreilles hylienne, cheveux argentés avec queue-de-cheval, visage peint.
Hauteur 1,80 m, ~48 000 triangles, 1 texture (visage 2048²).

## Fichiers
| Fichier | Usage |
|---|---|
| `output/hero.glb` | glTF 2.0 binaire (three.js, Godot, Unity via glTFast, Unreal…) |
| `output/hero.fbx` | Unity / Unreal / **Mixamo** (Y-up, +Z devant) |
| `output/hero.blend` | source Blender (armature + 2 maillages) |
| `renders/*.png` | images rendues **depuis le .glb** |

## Prêt pour les animations
- Armature en **pose de repos en T**, **52 os humanoïdes aux noms Mixamo** (sans `mixamorig:`), doigts compris.
  Les animations Mixamo / Unity Humanoid / Unreal retarget / Godot BoneMap se rétargetent sans config.
  Correspondance Unity : Spine1→Chest, Spine2→UpperChest, Arm→UpperArm, ForeArm→LowerArm, UpLeg→UpperLeg, Leg→LowerLeg, ToeBase→Toes.
- **16 os secondaires** pour la physique/animation procédurale : cape (3 colonnes × 4) et queue-de-cheval (4). Les animations humanoïdes les ignorent.
- Poids de peau ≤ 4 influences/sommet, normalisés ; deux maillages (`Hero_Body`, `Hero_Cape`) partageant la même armature.
- Aucune animation n'est incluse (à ajouter plus tard). Les poses de test (`renders/*idle|walk|run*`) sont appliquées sur le .glb réimporté.

## Régénérer
```bash
python -m venv venv && venv/bin/pip install bpy numpy pillow
venv/bin/python -m character.build output
venv/bin/python tools/validate_glb.py output/hero.glb
PY=venv/bin/python render/make_gallery.sh
```
Code : `character/` (geo, skeleton, face, materials, build, export), `render/` (studio, pose, gallery), `tools/validate_glb.py`.

## Limites connues
Pas de UV autres que le visage (matériaux à couleurs unies) ; pas d'expressions faciales (yeux peints) ; modélisation procédurale stylisée, pas de sculpt.
