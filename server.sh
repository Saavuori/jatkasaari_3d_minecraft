# Sourced by deploy.sh, summon_animals.sh and spotcheck.sh: server settings and the two ways to reach the server.
# Settings come from server.env (copy server.env.example); see README "Run it on your own server".
[ -f server.env ] || { echo "server.env missing: copy server.env.example to server.env and edit it"; exit 1; }
. ./server.env
MC_SSH=${MC_SSH:-}; MC_CONTAINER=${MC_CONTAINER:-mc-java}; MC_UID=${MC_UID:-1000}
WORLD_NAME=${WORLD_NAME:-jatkasaari}; WORLD_ALIAS=${WORLD_ALIAS:-Jatkasaari}; DOG_OWNER_UUID=${DOG_OWNER_UUID:-}
# LIVE=1: the living city (villagers, survival) instead of the clean model. It is built with
#   HMC_OUT=out_live python scripts/build.py --drafts     and deployed with     LIVE=1 sh deploy.sh
OUT=out
if [ "${LIVE:-0}" = 1 ]; then
  WORLD_NAME=${LIVE_WORLD_NAME:-helsinki_live}; WORLD_ALIAS=${LIVE_WORLD_ALIAS:-HelsinkiLive}; OUT=out_live
  HMC_OUT="$(pwd)/out_live"; export HMC_OUT
fi
export MC_SSH MC_CONTAINER MC_DATA MC_UID WORLD_NAME WORLD_ALIAS DOG_OWNER_UUID
# Git Bash on Windows would rewrite the NAS path for Windows programs (python); keep it as it is
export MSYS2_ENV_CONV_EXCL="${MSYS2_ENV_CONV_EXCL:+$MSYS2_ENV_CONV_EXCL;}MC_DATA"
# host CMD: run a shell command on the server machine (stdin is passed through, for copying files)
host() { if [ -n "$MC_SSH" ]; then ssh "$MC_SSH" "$1"; else sh -c "$1"; fi; }
# host_n CMD: the same without reading stdin (safe inside 'while read' loops)
host_n() { if [ -n "$MC_SSH" ]; then ssh -n "$MC_SSH" "$1"; else sh -c "$1" </dev/null; fi; }
# rc COMMAND: a server console command through RCON
rc() { host_n "docker exec $MC_CONTAINER rcon-cli -- $(printf '%s' "$*" | sed "s/'/'\\\\''/g; s/^/'/; s/\$/'/")" 2>/dev/null; }
