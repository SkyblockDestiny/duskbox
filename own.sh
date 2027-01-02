#!/usr/bin/env bash
# Runs your own programs on this PC day and night, such as a bot or a scanner, each in its own Docker container:
# if one crashes or runs wild, the others and the PC carry on.
#   bash own.sh add NAME FOLDER [--run "python bot.py"] [--port 8000] [--memory 2g]
#   bash own.sh update NAME FOLDER   put a newer version of your files in. What the program saved stays
#   bash own.sh list                 what there is, and what is running
#   bash own.sh logs NAME            what it prints. Ctrl+C stops looking, not the program
#   bash own.sh stop NAME            or start NAME
#   bash own.sh remove NAME          stop it for good (its files stay)
# A Python folder needs its .py files and, for extra packages, a requirements.txt. A Node folder needs a package.json. A folder with a
# Dockerfile or a compose.yaml runs as that says. Each starts by itself with the PC, and the nightly backup has its files and databases in it.
# Only for the terminal: what this starts can be anything, so the TV's own tool (apps.sh) never does it.
set -Eeuo pipefail
root=/srv/duskbox
die() { echo "$*" >&2; exit 1; }
compose() { docker compose --project-directory "$root/$1" -f "$root/$1/compose.yaml" "${@:2}"; }
zone() { local z; z=$(readlink -f /etc/localtime); case "$z" in */zoneinfo/*) echo "${z#*/zoneinfo/}" ;; *) echo Etc/UTC ;; esac; }
good_name() { [[ "$1" =~ ^[a-z][a-z0-9-]{1,19}$ ]]; }
known() { { good_name "${1:-}" && [ -f "$root/$1/own" ]; } || die "There is no program of yours called ${1:-that}. See: bash own.sh list"; }
as_owner() { runuser -u "$owner" -- "$@"; }

find_start() {   # sets kind, and run once it is clear what starts it
  local f found=()
  for f in compose.yaml compose.yml docker-compose.yaml docker-compose.yml; do
    if [ -f "$from/$f" ]; then kind=compose file=$f; return; fi
  done
  if [ -f "$from/Dockerfile" ]; then kind=docker; return; fi
  if [ -f "$from/package.json" ]; then kind=node run=${run:-npm start}; return; fi
  for f in "$from"/*.py; do [ ! -f "$f" ] || found+=("${f##*/}"); done
  [ "${#found[@]}" -gt 0 ] || die "There is nothing in $from that this knows how to start: no .py file, package.json, Dockerfile or compose.yaml."
  kind=python
  [ -z "$run" ] || return 0
  for f in main.py bot.py app.py run.py; do if [ -f "$from/$f" ]; then run="python $f"; return; fi; done
  [ "${#found[@]}" -eq 1 ] || die "Which file starts it? For example: bash own.sh add $name $from --run \"python ${found[0]}\""
  run="python ${found[0]}"
}

bring() {   # copies the folder there, over what is there. As the owner, so that it reads nothing they couldn't read themselves
  as_owner tar -C "$from" --exclude=./.git --exclude=__pycache__ --exclude=./.venv --exclude=./venv --exclude=./node_modules -cf - . |
    as_owner tar -C "$1" --no-same-owner --no-overwrite-dir -xf -   # the folder itself stays closed to others
}

base() {   # the image with the packages that the program needs. Made from a list, never from the program's own folder
  local build="${dir:?}/build" f
  install -d -m700 "$build"
  for f in requirements.txt package.json package-lock.json; do
    rm -f -- "$build/$f"
    if [ -f "$dir/app/$f" ]; then as_owner cat -- "$dir/app/$f" > "$build/$f"; fi
  done
  if [ "$kind" = python ]; then
    touch "$build/requirements.txt"
    printf '%s\n' 'FROM python:3-slim' 'COPY requirements.txt /tmp/' 'RUN pip install --no-cache-dir --root-user-action=ignore -r /tmp/requirements.txt' > "$build/Dockerfile"
  else   # Node looks for packages in the folders above its own too
    printf '%s\n' 'FROM node:lts-slim' 'WORKDIR /home' 'COPY package*.json /home/' \
      'RUN if [ -f package-lock.json ]; then npm ci --omit=dev; else npm install --omit=dev; fi' > "$build/Dockerfile"
  fi
}

definition() {
  # Written as JSON, which compose reads too. That way nothing in a command can end up as something else
  python3 -I - "$name" "$kind" "$(id -u "$owner"):$group" "$(zone)" "$port" "$memory" "$run" "$([ ! -f "$dir/app/.env" ] || echo env)" <<'P'
import json, shlex, sys
name, kind, user, zone, port, memory, run, env = sys.argv[1:]
docker = kind == "docker"
s = {"build": "./app" if docker else "./build", "image": "duskbox-own/" + name, "user": user, "environment": {"TZ": zone, "HOME": "/tmp", "PYTHONUNBUFFERED": "1"},
     "volumes": ["./data:/data"] if docker else ["./app:/home/app"], "cap_drop": ["ALL"], "security_opt": ["no-new-privileges:true"], "mem_limit": memory, "pids_limit": 500,
     "logging": {"driver": "json-file", "options": {"max-size": "10m", "max-file": "3"}}, "restart": "unless-stopped"}
if not docker:
    s["working_dir"] = "/home/app"
if run:
    s["command"] = [w.replace("$", "$$") for w in shlex.split(run)]
if env:
    s["env_file"] = ["./app/.env"]
if port:
    s["ports"] = [f"{port}:{port}"]
print(json.dumps({"services": {name: s}}, indent=1))
P
}

launch() {   # builds and starts it, then looks whether it stays up
  local id
  compose "$name" up -d --build --remove-orphans || die "$name couldn't be built or started. The messages above say why."
  sleep 8
  for id in $(compose "$name" ps -aq); do
    [ "$(docker inspect -f '{{.RestartCount}} {{.State.Status}}' "$id")" != "0 running" ] || continue
    echo "It started, but stopped again. This is the last thing it said:"
    compose "$name" logs --tail 20
    die "Fix that in your folder, then run: bash own.sh update $name $from"
  done
  echo "$name is running, and starts by itself with the PC. See what it prints with: bash own.sh logs $name"
  if [ -n "$port" ]; then echo "Other devices at home can open it at http://$(hostname -I | cut -d' ' -f1):$port"; fi
}

add() {
  local name=${1:-} from run="" port="" memory=1g kind="" file="" dir f
  good_name "$name" || die "Give it a name of 2 to 20 small letters, numbers or -, then its folder. For example: bash own.sh add mybot ~/mybot"
  from=$(folder "${2:-}")
  shift 2
  while [ $# -gt 0 ]; do
    case "$1" in
      --run) run=${2:-} ;;
      --port) port=${2:-}; { [[ "$port" =~ ^[1-9][0-9]{3,4}$ ]] && [ "$port" -ge 1024 ] && [ "$port" -le 65535 ]; } || die "Use a port from 1024 to 65535." ;;
      --memory) memory=${2:-}; [[ "$memory" =~ ^[1-9][0-9]*[mg]$ ]] || die "Write the memory as 512m or 2g." ;;
      *) die "Unknown option: $1" ;;
    esac
    shift; shift || die "Something is missing after the last option."
  done
  dir="$root/$name"
  [ ! -e "$dir" ] || die "There already is something called $name. To put a newer version in: bash own.sh update $name $from"
  if grep -E '^names=' "$here/apps.sh" | grep -wF -- "$name" >/dev/null; then die "That name belongs to one of the server apps. Choose another one."; fi
  command -v docker >/dev/null || die "Docker isn't installed. Run the installer again."
  find_start
  install -d -m755 "$root" "$dir"
  if [ "$kind" = compose ]; then   # its folders and files sit next to the compose file, as it expects
    chown "$owner:$group" "$dir"
    bring "$dir"
    chown root:root "$dir"
    [ ! -f "$dir/.env" ] || chmod 600 "$dir/.env"
    as_owner cat -- "$from/$file" > "$dir/compose.new"   # from here on only root can change what gets started
    mv -f -- "$dir/compose.new" "$dir/compose.yaml"
  else
    install -d -m700 -o "$owner" -g "$group" "$dir/app" "$dir/data"
    bring "$dir/app"
    [ "$kind" = docker ] || base
    definition > "$dir/compose.yaml"
  fi
  chmod 600 "$dir/compose.yaml"
  printf 'kind=%s\nport=%s\n' "$kind" "$port" > "$dir/own"
  if [ -n "$port" ]; then printf '{"name": "%s", "port": %s}\n' "$name" "$port" > "$dir/duskbox.json"; fi   # lets the TV's Server page show it
  launch
  [ "$kind" != docker ] || echo "Anything it should keep has to be saved in its /data folder."
}

folder() {   # the full path of a folder that may be copied
  local at
  at=$(as_owner realpath -e -- "${1:-.nothing}" 2>/dev/null) && [ -d "$at" ] || die "Which folder is it in? For example: bash own.sh add mybot ~/mybot"
  case "$at" in / | "$home" | "$root"*) die "Put the program in a folder of its own first." ;; esac
  echo "$at"
}

update() {
  known "${1:-}"
  local name=$1 from dir="$root/$1" kind="" port=""
  from=$(folder "${2:-}")
  # shellcheck disable=SC1091
  source "$dir/own"   # only root can write it
  [ "$kind" != compose ] || die "This one came with its own compose file, so its files and settings belong together. Remove it with bash own.sh remove $name, and add the new version."
  compose "$name" stop
  bring "$dir/app"   # over the old files, so what it saved next to them stays
  [ "$kind" = docker ] || base
  launch
}

list() {
  local d n any=""
  for d in "$root"/*/own; do
    n=$(basename "$(dirname "$d")")
    if [ ! -f "$d" ] || ! good_name "$n"; then continue; fi
    any=1
    printf '  %-20s %s\n' "$n" "$(compose "$n" ps -a --format '{{.Status}}' | paste -sd, - | grep . || echo stopped)"
  done
  [ -n "$any" ] || echo "  Nothing yet. For example: bash own.sh add mybot ~/mybot"
}

main() {
  if [ "$(id -u)" -ne 0 ]; then exec sudo bash "$(realpath "$0")" "$@"; fi
  owner=${SUDO_USER:-}
  [ -n "$owner" ] && [ "$(id -u "$owner")" -ge 1000 ] || die "Run this as your normal user."
  home=$(getent passwd "$owner" | cut -d: -f6) group=$(id -g "$owner") here=$(dirname "$(realpath "$0")")
  # Docker obeys files in $HOME, so it must never be the owner's here
  export HOME=/root DOCKER_CONFIG=/root/.docker
  case "${1:-list}" in
    add) add "${@:2}" ;;
    update) update "${2:-}" "${3:-}" ;;
    list) list ;;
    logs) known "${2:-}"; compose "$2" logs --tail 100 -f ;;
    start | stop) known "${2:-}"; compose "$2" "$1" ;;
    remove)
      known "${2:-}"
      local old; old="$root/$2.removed-$(date +%Y%m%d%H%M%S)"
      compose "$2" down
      mv -- "$root/$2" "$old"
      echo "Stopped. Its files are still in $old." ;;
    *) sed -n '2,10p' "$0" ;;
  esac
}
if [ "${BASH_SOURCE[0]}" = "$0" ]; then main "$@"; fi
