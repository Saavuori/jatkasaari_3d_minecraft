#!/bin/sh
# Summon the park animals (rabbits, dogs, bees) into the world (server.env WORLD_NAME).
# Run from the repo folder (Git Bash):   sh summon_animals.sh
# deploy.sh calls it after every deploy (the deploy deletes all entities). Re-running it by hand first
# removes the earlier "park_animal" mobs near each spot, so they don't pile up.
set -eu
. ./server.sh
NAME=$WORLD_NAME
.venv/Scripts/python scripts/animals.py
J="execute in minecraft:$NAME run"
{
  while read -r x z cmd; do
    echo "docker exec $MC_CONTAINER rcon-cli -- '$J forceload add $x $z' >/dev/null"
  done < out/animals.txt
  echo "sleep 3"
  while read -r x z cmd; do
    echo "docker exec $MC_CONTAINER rcon-cli -- '$J minecraft:kill @e[tag=park_animal,x=$x,z=$z,distance=..3]' >/dev/null 2>&1 || true"
    echo "docker exec $MC_CONTAINER rcon-cli -- '$J $cmd'"
  done < out/animals.txt
  echo "sleep 2"
  echo "docker exec $MC_CONTAINER rcon-cli -- '$J forceload remove all' >/dev/null"
} | host sh 2>/dev/null | sed 's/\x1b\[[0-9;]*m//g' | sort | uniq -c
