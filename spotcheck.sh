#!/bin/sh
# In-game spot checks after a deploy: every line of spotchecks_jatkasaari.txt is "X Y Z block  # note".
# Run from the repo folder (Git Bash) once Chunky has finished:   sh spotcheck.sh
NAME=jatkasaari
rc() { ssh -n nas "docker exec mc-java rcon-cli -- $(printf '%s' "$*" | sed "s/'/'\\\\''/g; s/^/'/; s/\$/'/")" 2>/dev/null | sed 's/\x1b\[[0-9;]*m//g'; }
pass=0; fail=0
while read -r x y z blk rest; do
  case "$x" in ''|\#*) continue;; esac
  rc "execute in minecraft:$NAME run forceload add $x $z" >/dev/null
  out=$(rc "execute in minecraft:$NAME if block $x $y $z $blk")
  rc "execute in minecraft:$NAME run forceload remove $x $z" >/dev/null
  if printf '%s' "$out" | grep -q "Test passed"; then pass=$((pass + 1))
  else fail=$((fail + 1)); echo "FAIL $x $y $z $blk $rest -> $out"; fi
done < spotchecks_jatkasaari.txt
echo "$pass passed, $fail failed"
[ "$fail" = 0 ]
