#!/usr/bin/env bash
# Régénère toutes les images dans renders/ à partir de output/hero.glb
set -e
PY=${PY:-python}
G="$PY -m render.gallery --glb output/hero.glb --out renders --res ${RES:-1000} --samples ${SAMPLES:-96}"
$G --pose idle --views three,front,back,side,head,head_side,torso,boots
$G --pose rest --views t_front,t_back
$G --pose rest --views t_front --rig --prefix rig_
$G --pose walk --views front
$G --pose run --views run
