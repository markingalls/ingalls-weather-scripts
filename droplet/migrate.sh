#!/bin/bash
# One-time move of the deployed projects on the droplet from
#   /opt/ingalls-weather-scripts/<project>/   to   /opt/ingalls-weather-scripts/droplet/<project>/
# See MIGRATE.md next to this file. Run as root, from a copy outside the repo:
#
#   cd /opt/ingalls-weather-scripts && git fetch origin main
#   git show origin/main:droplet/migrate.sh > /root/migrate.sh
#   bash /root/migrate.sh
#
# What it does, in order (it stops at the first error):
#   1. checks the checkout is clean and still in the old layout
#   2. backs up the crontab, the nginx site and both systemd units to /root/droplet-migrate-<time>/
#   3. pauses cron (empty crontab) and stops both live-chart services, then waits
#      for any job already running to finish
#   4. git pull --ff-only (moves the tracked files under droplet/)
#   5. moves everything git left behind in each old folder -- venv/, state/, .env,
#      caches, outputs -- into the matching droplet/<project>/ and removes the empty
#      old folder; venv paths are rewritten and each venv is checked
#   6. rewrites the paths in the saved crontab, the nginx site and the systemd units,
#      reinstalls them, reloads nginx and systemd, and starts the services again
#   7. runs one alerts-map publish and checks both live-chart services answer
set -euo pipefail

REPO=/opt/ingalls-weather-scripts
PROJECTS=(
  850-700-temp-chart 850mb-live-charts columbia-basin-alerts-map
  columbia-basin-lightning-daily-map columbia-basin-lightning-map
  columbia-basin-lightning-realtime-map hrrr-smoke-chart image-hit-stats
  pressure-gradient-chart tempest-live-charts tri-cities-7day-forecast
  western-us-noaa-outlooks wildcad-fires-map
)
SERVICES=(850mb-live-charts tempest-live-charts)
NGINX_SITE=/etc/nginx/sites-available/images
BACKUP=/root/droplet-migrate-$(date +%Y%m%d-%H%M%S)

say() { echo "[$(date +%H:%M:%S)] $*"; }
die() { echo "ERROR: $*" >&2; exit 1; }
path_sed() {  # sed program: /opt/.../<p>  ->  /opt/.../droplet/<p>, for every project
  local p prog=""
  for p in "${PROJECTS[@]}"; do prog+="s#${REPO}/${p}\\([/ ;\"']\\|\$\\)#${REPO}/droplet/${p}\\1#g;"; done
  echo "$prog"
}

[ "$(id -u)" = 0 ] || die "run as root"
cd "$REPO"

# 1. Preconditions -----------------------------------------------------------
[ -d droplet ] && die "$REPO/droplet already exists -- already migrated?"
for p in "${PROJECTS[@]}"; do [ -d "$p" ] || die "$REPO/$p missing -- not the expected old layout"; done
[ -z "$(git status --porcelain --untracked-files=no)" ] || die "tracked files have local changes; commit or stash them first"
git fetch -q origin main
git show origin/main:droplet/MIGRATE.md >/dev/null 2>&1 || die "origin/main doesn't have the droplet/ layout yet"
OLD_COMMIT=$(git rev-parse HEAD)
say "old commit: $OLD_COMMIT"

# 2. Backups -----------------------------------------------------------------
mkdir -p "$BACKUP"
echo "$OLD_COMMIT" > "$BACKUP/old_commit"
crontab -l > "$BACKUP/crontab.txt" 2>/dev/null || : > "$BACKUP/crontab.txt"
[ -f "$NGINX_SITE" ] && cp -a "$NGINX_SITE" "$BACKUP/nginx-site-images"
for s in "${SERVICES[@]}"; do
  [ -f "/etc/systemd/system/$s.service" ] && cp -a "/etc/systemd/system/$s.service" "$BACKUP/"
done
say "backups in $BACKUP"

# 3. Pause -------------------------------------------------------------------
crontab -r 2>/dev/null || true
for s in "${SERVICES[@]}"; do systemctl stop "$s" 2>/dev/null || true; done
say "cron paused, services stopped; waiting for running jobs to finish..."
for i in $(seq 1 120); do
  pgrep -f "^[^ ]*python[0-9.]* $REPO/" >/dev/null || break
  [ "$i" = 120 ] && die "jobs still running after 10 minutes (crontab is saved in $BACKUP/crontab.txt -- reinstall with: crontab $BACKUP/crontab.txt)"
  sleep 5
done

# 4. Pull --------------------------------------------------------------------
git pull --ff-only -q
say "pulled $(git rev-parse --short HEAD)"

# 5. Move what git left behind -----------------------------------------------
for p in "${PROJECTS[@]}"; do
  old="$REPO/$p"; new="$REPO/droplet/$p"
  [ -d "$new" ] || die "$new missing after pull"
  [ -d "$old" ] || continue
  shopt -s dotglob nullglob
  for item in "$old"/*; do
    name=$(basename "$item")
    if [ -e "$new/$name" ]; then
      if [ -d "$item" ] && [ -d "$new/$name" ]; then
        cp -a "$item"/. "$new/$name"/ && rm -rf "$item"   # e.g. output/ that has a tracked .gitkeep
      else
        die "both $item and $new/$name exist -- move it by hand, then re-run from step 5 in MIGRATE.md"
      fi
    else
      mv "$item" "$new/"
    fi
  done
  shopt -u dotglob nullglob
  rmdir "$old" 2>/dev/null || die "$old not empty after move"
  if [ -d "$new/venv" ]; then
    grep -rlI "$old/venv" "$new/venv/bin" 2>/dev/null | xargs -r sed -i "s#$old/venv#$new/venv#g"
    [ -f "$new/venv/pyvenv.cfg" ] && sed -i "s#$old/venv#$new/venv#g" "$new/venv/pyvenv.cfg"
    prefix=$("$new/venv/bin/python3" -c 'import sys; print(sys.prefix)')
    [ "$prefix" = "$new/venv" ] || die "$p venv reports prefix $prefix"
    if [ -f "$new/requirements.txt" ]; then
      "$new/venv/bin/python3" -m pip install -q -r "$new/requirements.txt" \
        || die "$p venv: pip install -r requirements.txt failed"
    fi
  fi
  say "moved $p"
done

# 6. Re-point cron, nginx, systemd -------------------------------------------
PROG=$(path_sed)
sed "$PROG" "$BACKUP/crontab.txt" > "$BACKUP/crontab.new.txt"
if [ -f "$NGINX_SITE" ]; then sed -i "$PROG" "$NGINX_SITE"; fi
for s in "${SERVICES[@]}"; do
  [ -f "/etc/systemd/system/$s.service" ] && sed -i "$PROG" "/etc/systemd/system/$s.service"
done
grep -n "$REPO/" "$BACKUP/crontab.new.txt" | grep -v "$REPO/droplet/" && die "crontab still has old paths (see $BACKUP/crontab.new.txt)"
systemctl daemon-reload
nginx -t -q || die "nginx -t failed (original saved as $BACKUP/nginx-site-images)"
systemctl reload nginx
for s in "${SERVICES[@]}"; do
  [ -f "/etc/systemd/system/$s.service" ] && systemctl start "$s"
done
crontab "$BACKUP/crontab.new.txt"
say "crontab, nginx and services re-pointed; cron running again"

# 7. Check -------------------------------------------------------------------
sleep 3
for s in "${SERVICES[@]}"; do
  if [ -f "/etc/systemd/system/$s.service" ]; then
    systemctl is-active -q "$s" && say "$s active" || echo "WARNING: $s not active -- journalctl -u $s -n 50"
  fi
done
curl -fsS -o /dev/null http://127.0.0.1:8095/api/tempest/health && say "tempest-live-charts health OK" \
  || echo "WARNING: tempest-live-charts /api/tempest/health failed -- journalctl -u tempest-live-charts -n 50"
curl -fsS -o /dev/null http://127.0.0.1:8096/api/wm6/health && say "850mb-live-charts health OK" \
  || echo "WARNING: 850mb-live-charts /api/wm6/health failed -- journalctl -u 850mb-live-charts -n 50"
say "test publish: columbia-basin-alerts-map"
"$REPO/droplet/columbia-basin-alerts-map/venv/bin/python3" \
  "$REPO/droplet/columbia-basin-alerts-map/deploy/publish_alerts.py" | tail -3
say "done. Old commit $OLD_COMMIT, backups in $BACKUP"
