#!/bin/sh
# Deploy the generated regions to the NAS server as world "jatkasaari" (Jätkäsaari + city centre, creative).
# Since 2026-12-16 evening this folder builds jatkasaari; ../helsinki-mc (the pilot) no longer deploys it.
# Run from the PC (Git Bash) in C:\projects\Minecraft\helsinki-mc-expand:   sh deploy.sh
# Re-running replaces the world's region files with the latest build. It refuses to replace the world
# if a player is in it or CoreProtect logged player block changes there (FORCE=1 overrides the latter).
# Never point NAME at "helsinki".
set -eu
NAME=jatkasaari
ALIAS=Jatkasaari
BASE=/volume2/docker/minecraft-java/data
DIM=$BASE/world/dimensions/minecraft/$NAME
SPAWN="829,72,979"           # Hyväntoivonpuisto (the pilot's spawn), x,y,z
# data box in world blocks (config.py BOX_X0..BOX_X1, BOX_Z0..BOX_Z1)
X0=0; X1=4600; Z0=-1500; Z1=2300
CX=$(( (X0 + X1) / 2 )); CZ=$(( (Z0 + Z1) / 2 )); RX=$(( (X1 - X0) / 2 )); RZ=$(( (Z1 - Z0) / 2 ))
PY=.venv/Scripts/python

case "$NAME" in helsinki) echo "refusing to overwrite $NAME"; exit 1;; esac

rc() { ssh nas "docker exec mc-java rcon-cli -- $(printf '%s' "$*" | sed "s/'/'\\\\''/g; s/^/'/; s/\$/'/")" 2>/dev/null; }

if [ "${1:-}" = after-chunky ]; then
  rc "chunky progress"
  ssh nas "docker exec -u 1000 mc-java sed -i 's/^force-load-existing-chunks: true/force-load-existing-chunks: false/' /data/plugins/Chunky/config.yml" 2>/dev/null
  rc "chunky reload"
  echo "Chunky force-load-existing-chunks is back to false"
  rc "bluemap force-update $NAME"          # re-render the whole map from the replaced regions
  exit 0
fi

echo "== safety checks"
if ssh nas "test -d $DIM" 2>/dev/null; then
  who=$(rc "mv who $NAME" | sed 's/\x1b\[[0-9;]*m//g')
  echo "$who"
  if ! printf '%s' "$who" | grep -q "$ALIAS: empty"; then
    echo "players are in $NAME (or mv who failed), not replacing it"; exit 1
  fi
  since=$(cat "out/last_deploy_$NAME" 2>/dev/null || echo 0)   # changes before the last deploy were replaced
  if ! (cd scripts && ../$PY coreprotect_check.py $NAME --since "$since"); then
    [ "${FORCE:-0}" = 1 ] || { echo "CoreProtect shows player builds in $NAME; FORCE=1 to replace anyway"; exit 1; }
  fi
fi
online=$(rc "list" | sed 's/\x1b\[[0-9;]*m//g')
echo "$online"

if ! ssh nas "test -d $DIM" 2>/dev/null; then
  echo "== creating world $NAME (void flat)"
  rc "mv create $NAME normal --world-type flat --no-structures --no-adjust-spawn --force-spawn-position $SPAWN:0:0 --generator-settings {\"layers\":[{\"block\":\"minecraft:air\",\"height\":1}],\"biome\":\"minecraft:plains\"}"
  sleep 5
fi

echo "== unloading $NAME"
rc "mv unload $NAME" || true
sleep 5

echo "== copying regions"
ssh nas "mkdir -p $DIM/region && rm -f $DIM/region/*.mca $DIM/entities/*.mca $DIM/poi/*.mca" 2>/dev/null
n=0
for f in out/region/*.mca; do
  ssh nas "cat > $DIM/region/$(basename "$f")" < "$f" 2>/dev/null
  n=$((n + 1))
done
echo "   $n region files"
date +%s > "out/last_deploy_$NAME"     # CoreProtect changes before this moment are replaced by this deploy
ssh nas "docker exec -u 0 mc-java chown -R 1000:1000 /data/world/dimensions/minecraft/$NAME" 2>/dev/null

echo "== loading and configuring"
rc "mv load $NAME"
sleep 3
rc "mv modify $NAME set alias $ALIAS"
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
rc "mvinv remove-worlds default $NAME" || true
rc "lp group default permission set multiverse.teleport.self.w.$NAME true"
# vanilla border as a loose square around everything; the exact rectangle is a ChunkyBorder
rc "execute in minecraft:$NAME run worldborder center $CX $CZ"
rc "execute in minecraft:$NAME run worldborder set $(( (RX > RZ ? RX : RZ) * 2 + 64 ))"
rc "chunky world $NAME"
rc "chunky border remove" || true          # replace the rectangle of an earlier (smaller) box
rc "chunky corners $X0 $Z0 $((X1 - 1)) $((Z1 - 1))"
rc "chunky border add" || true

echo "== park animals (the deploy deleted all entities)"
sh summon_animals.sh || echo "summoning the park animals failed (re-run: sh summon_animals.sh)"

echo "== BlueMap"
ssh nas "cat > $BASE/plugins/BlueMap/maps/$NAME.conf && docker exec -u 0 mc-java chown 1000:1000 /data/plugins/BlueMap/maps/$NAME.conf" 2>/dev/null <<EOF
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

echo "== pre-loading with Chunky (upgrades the 1.21 chunks to the server version)"
ssh nas "docker exec -u 1000 mc-java sed -i 's/^force-load-existing-chunks: false/force-load-existing-chunks: true/' /data/plugins/Chunky/config.yml" 2>/dev/null
rc "chunky reload"
rc "chunky world $NAME"
rc "chunky corners $X0 $Z0 $((X1 - 1)) $((Z1 - 1))"
rc "chunky start"
rc "chunky confirm" || true
echo "   Chunky runs in the background. When 'chunky progress' says done, run:  sh deploy.sh after-chunky"
echo "done. Join with /mvtp $NAME"
