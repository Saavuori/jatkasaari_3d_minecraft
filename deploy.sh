#!/bin/sh
# Deploy the generated regions to a Paper server as a Multiverse world (default "jatkasaari", creative).
# Server settings come from server.env (copy server.env.example). Run from the repo folder (Git Bash on Windows):
#   sh deploy.sh --changed      copy only the region files that differ from the last deploy (usual)
#   sh deploy.sh --dry-run      list what --changed would copy, change nothing
#   sh deploy.sh                replace every region file (after a box change, or to start clean)
#   sh deploy.sh after-chunky   when 'chunky progress' says done (re-renders what was replaced on BlueMap)
# Mobs written at build time (out/entities/r.X.Z.mca: villagers, cats; see docs/PIPELINE.md) are copied
# with their region. The bed, workstation and bell records (poi/) of a replaced region are deleted: the
# server makes them again from the blocks when it loads the chunks.
# It refuses if a player is in the world or CoreProtect logged player block changes in the regions it
# would replace since the last deploy (FORCE=1 overrides the latter).
set -eu
. ./server.sh
NAME=$WORLD_NAME
ALIAS=$WORLD_ALIAS
BASE=$MC_DATA
DIM=$BASE/world/dimensions/minecraft/$NAME
SPAWN="829,72,979"           # Hyväntoivonpuisto, x,y,z
[ "${LIVE:-0}" = 1 ] && SPAWN="813,71,1264"      # the living pilot block's yard, by the bell
# data box in world blocks (config.py BOX_X0..BOX_X1, BOX_Z0..BOX_Z1)
X0=-3200; X1=4600; Z0=-1500; Z1=2700
CX=$(( (X0 + X1) / 2 )); CZ=$(( (Z0 + Z1) / 2 )); RX=$(( (X1 - X0) / 2 )); RZ=$(( (Z1 - Z0) / 2 ))
PY=.venv/Scripts/python
MODE=full
case "${1:-}" in --changed) MODE=changed;; --dry-run) MODE=dry;; esac
plan() { (cd scripts && ../$PY deploy_plan.py "$@"); }

case "$NAME" in helsinki|world) echo "refusing to overwrite $NAME"; exit 1;; esac

if [ "${1:-}" = after-chunky ]; then
  rc "chunky progress"
  host "docker exec -u $MC_UID $MC_CONTAINER sed -i 's/^force-load-existing-chunks: true/force-load-existing-chunks: false/' /data/plugins/Chunky/config.yml" 2>/dev/null
  rc "chunky reload"
  echo "Chunky force-load-existing-chunks is back to false"
  [ "${LIVE:-0}" = 1 ] && exit 0      # no BlueMap map for the living world
  if [ -s "$OUT/last_changed_$NAME" ]; then
    for r in $(cat "$OUT/last_changed_$NAME"); do       # re-render only the replaced regions
      rx=$(echo "$r" | cut -d. -f2); rz=$(echo "$r" | cut -d. -f3)
      rc "bluemap force-update $NAME $((rx * 512 + 256)) $((rz * 512 + 256)) 363"
    done
  else
    rc "bluemap force-update $NAME"        # re-render the whole map from the replaced regions
  fi
  exit 0
fi

if [ "$MODE" != full ]; then
  if ! host "test -d $DIM" 2>/dev/null; then
    echo "$NAME does not exist on the server yet: run a full deploy (sh deploy.sh)"; exit 1
  fi
  CHANGED=$(plan changed $NAME)
  if [ -z "$CHANGED" ]; then echo "no region file differs from the last deploy; nothing to do"; exit 0; fi
  echo "regions to replace ($(echo $CHANGED | wc -w)): $CHANGED"
  [ "$MODE" = dry ] && exit 0
  CORNERS=$(plan box $(echo $CHANGED | tr ' ' ','))
else
  CHANGED=$(cd $OUT/region && ls r.*.mca)
  CORNERS="$X0 $Z0 $((X1 - 1)) $((Z1 - 1))"
fi

echo "== safety checks"
if host "test -d $DIM" 2>/dev/null; then
  who=$(rc "mv who $NAME" | sed 's/\x1b\[[0-9;]*m//g')
  echo "$who"
  if ! printf '%s' "$who" | grep -q "$ALIAS: empty"; then
    echo "players are in $NAME (or mv who failed), not replacing it"; exit 1
  fi
  since=$(cat "$OUT/last_deploy_$NAME" 2>/dev/null || echo 0)   # changes before the last deploy were replaced
  only=""; [ "$MODE" = full ] || only="--regions $(echo $CHANGED | tr ' ' ',')"
  if ! (cd scripts && ../$PY coreprotect_check.py $NAME --since "$since" $only); then
    [ "${FORCE:-0}" = 1 ] || { echo "CoreProtect shows player builds in $NAME; FORCE=1 to replace anyway"; exit 1; }
  fi
fi
online=$(rc "list" | sed 's/\x1b\[[0-9;]*m//g')
echo "$online"

if ! host "test -d $DIM" 2>/dev/null; then
  echo "== creating world $NAME (void flat)"
  rc "mv create $NAME normal --world-type flat --no-structures --no-adjust-spawn --force-spawn-position $SPAWN:0:0 --generator-settings {\"layers\":[{\"block\":\"minecraft:air\",\"height\":1}],\"biome\":\"minecraft:plains\"}"
  sleep 5
fi

echo "== unloading $NAME"
rc "mv unload $NAME" || true
sleep 5

echo "== copying regions ($MODE)"
if [ "$MODE" = full ]; then
  host "mkdir -p $DIM/region $DIM/entities && rm -f $DIM/region/*.mca $DIM/entities/*.mca $DIM/poi/*.mca" 2>/dev/null
else      # entities and POIs only of the replaced regions (the rest keep theirs)
  host "mkdir -p $DIM/entities && cd $DIM && for r in $CHANGED; do rm -f entities/\$r poi/\$r; done" 2>/dev/null
fi
n=0; ne=0
for r in $CHANGED; do
  host "cat > $DIM/region/$r.tmp && mv $DIM/region/$r.tmp $DIM/region/$r" < "$OUT/region/$r" 2>/dev/null
  n=$((n + 1))
  if [ -f "$OUT/entities/$r" ]; then      # the region's build-time mobs (the old entity file is gone)
    host "cat > $DIM/entities/$r.tmp && mv $DIM/entities/$r.tmp $DIM/entities/$r" < "$OUT/entities/$r" 2>/dev/null
    ne=$((ne + 1))
  fi
done
echo "   $n region files, $ne entity files"
if [ "$MODE" = full ]; then plan record-all $NAME; rm -f "$OUT/last_changed_$NAME"
else plan record $NAME $CHANGED; echo $CHANGED > "$OUT/last_changed_$NAME"; fi
date +%s > "$OUT/last_deploy_$NAME"     # CoreProtect changes before this moment are replaced by this deploy
host "docker exec -u 0 $MC_CONTAINER chown -R $MC_UID:$MC_UID /data/world/dimensions/minecraft/$NAME" 2>/dev/null

echo "== loading and configuring"
rc "mv load $NAME"
sleep 3
rc "mv modify $NAME set alias $ALIAS"
if [ "${LIVE:-0}" = 1 ]; then
  # The living city: survival with a day cycle, so villagers sleep, work and farm. No monsters at first.
  rc "mv modify $NAME set gamemode survival"
  rc "mv modify $NAME set difficulty easy"
  rc "mv modify $NAME set pvp false"
  for g in "spawn_mobs true" "spawn_monsters false" "mob_griefing true" "fire_spread_radius_around_player 0" \
           "advance_time true" "advance_weather true" "keep_inventory true"; do
    rc "execute in minecraft:$NAME run gamerule $g"
  done
else
# Creative like `helsinki` (decided 2026-12-16, after a survival period): no mobs, no griefing or fire,
# noon and clear weather frozen, and its own inventory so creative items can't reach the survival worlds.
rc "mv modify $NAME set gamemode creative"
rc "mv modify $NAME set difficulty peaceful"
rc "mv modify $NAME set pvp false"
for g in "spawn_mobs false" "mob_griefing false" "fire_spread_radius_around_player 0" \
         "advance_time false" "advance_weather false"; do
  rc "execute in minecraft:$NAME run gamerule $g"
done
rc "time noon $NAME"          # EssentialsX syntax (vanilla /time has no world clock for this dimension)
rc "weather $NAME sun"
fi
rc "mvinv remove-worlds default $NAME" || true
rc "lp group default permission set multiverse.teleport.self.w.$NAME true"
# vanilla border as a loose square around everything; the exact rectangle is a ChunkyBorder
rc "execute in minecraft:$NAME run worldborder center $CX $CZ"
rc "execute in minecraft:$NAME run worldborder set $(( (RX > RZ ? RX : RZ) * 2 + 64 ))"
rc "chunky world $NAME"
rc "chunky border remove" || true          # replace the rectangle of an earlier (smaller) box
rc "chunky corners $X0 $Z0 $((X1 - 1)) $((Z1 - 1))"
rc "chunky border add" || true

echo "== park animals (summoned: the deploy replaced the entity files, which hold only the build-time mobs)"
sh summon_animals.sh || echo "summoning the park animals failed (re-run: sh summon_animals.sh)"

if [ "${LIVE:-0}" != 1 ]; then      # no BlueMap map for the living world
echo "== BlueMap"
host "cat > $BASE/plugins/BlueMap/maps/$NAME.conf && docker exec -u 0 $MC_CONTAINER chown $MC_UID:$MC_UID /data/plugins/BlueMap/maps/$NAME.conf" 2>/dev/null <<EOF
world: "world"
dimension: "minecraft:$NAME"
name: "Jätkäsaari and city centre"
sorting: 8
start-pos: { x: $(echo $SPAWN | cut -d, -f1), z: $(echo $SPAWN | cut -d, -f3) }
sky-color: "#7dabff"
void-color: "#000000"
sky-light: 1
ambient-light: 0.1
remove-caves-below-y: -10000
cave-detection-ocean-floor: -5
cave-detection-uses-block-light: false
min-inhabited-time: 0
render-mask: [
  {
    min-x: $X0
    max-x: $((X1 - 1))
    min-z: $Z0
    max-z: $((Z1 - 1))
  }
]
render-edges: true
edge-light-strength: 8
enable-perspective-view: true
enable-flat-view: true
enable-free-flight-view: true
enable-hires: true
storage: "file"
ignore-missing-light-data: false
marker-sets: {
}
EOF
rc "bluemap reload"
fi

echo "== pre-loading with Chunky (upgrades the 1.21 chunks to the server version)"
host "docker exec -u $MC_UID $MC_CONTAINER sed -i 's/^force-load-existing-chunks: false/force-load-existing-chunks: true/' /data/plugins/Chunky/config.yml" 2>/dev/null
rc "chunky reload"
rc "chunky world $NAME"
rc "chunky corners $CORNERS"            # full: the whole box; --changed: around the replaced regions
rc "chunky start"
rc "chunky confirm" || true
echo "   Chunky runs in the background. When 'chunky progress' says done, run:  sh deploy.sh after-chunky"
echo "done. Join with /mvtp $NAME"
