# Moving the droplet to the `droplet/` layout (one time)

**Done on the droplet on 2026-12-17.** Kept for reference; do not run it again
(the script refuses anyway, since `droplet/` already exists there).

Every project that runs on the droplet now lives under `droplet/`
(`/opt/ingalls-weather-scripts/droplet/<project>/`). The droplet only changes
when you `git pull`, so nothing live moves until you run this migration. A plain
`git pull` on its own would **break every live graphic**: git moves the tracked
files, but each project's `venv/`, `state/`, `.env`, caches and outputs stay in
the old folder, and the crontab, the nginx site and the two systemd units
still point at the old paths. `migrate.sh` does the pull and all of that
together.

Expect about 15 minutes, most of it waiting for a running job to finish and
re-checking each venv. Cron is paused and the two live-chart services are down
for that window. Images already published in `/var/www/images` keep being
served the whole time.

## Run it

```bash
ssh root@<droplet-ip>
cd /opt/ingalls-weather-scripts && git fetch origin main
git show origin/main:droplet/migrate.sh > /root/migrate.sh
bash /root/migrate.sh
```

It copies itself out of the repo first because the pull it does replaces the
repo's files. Read the header of `migrate.sh` for the exact steps. It stops at
the first error and says what to do.

## What it changes outside the repo

All originals are saved in `/root/droplet-migrate-<time>/` before anything is
touched:

| What | Where | Change |
|---|---|---|
| root's crontab | `crontab -l` | every `/opt/ingalls-weather-scripts/<project>` → `/opt/ingalls-weather-scripts/droplet/<project>` |
| nginx site | `/etc/nginx/sites-available/images` | the two `include .../deploy/nginx-locations.conf` lines |
| systemd units | `/etc/systemd/system/{850mb-live-charts,tempest-live-charts}.service` | `ExecStart`, `EnvironmentFile`, `WorkingDirectory` |

The venvs are moved, not rebuilt: their `bin/` scripts and `pyvenv.cfg` are
re-pointed, each one is checked to report its new location, and
`pip install -r requirements.txt` confirms nothing is missing.

## Check afterwards

- The script ends with both services' `/health` endpoints and one alerts-map
  publish.
- Over the next hour, `ls -lt /var/www/images | head` should show fresh
  images, and each project's `droplet/<project>/state/*.log` should show
  successful runs.
- https://ingallswx.com/graphics/current-conditions/ and the 850 mb charts
  should load.

## If something goes wrong

Before the pull (steps 1–3), nothing has moved: reinstall the saved crontab
with `crontab /root/droplet-migrate-<time>/crontab.txt` and
`systemctl start 850mb-live-charts tempest-live-charts`.

After the pull, roll back like this:

```bash
B=/root/droplet-migrate-<time>          # the backup folder the script printed
crontab -r
systemctl stop 850mb-live-charts tempest-live-charts
cd /opt/ingalls-weather-scripts
for p in droplet/*/; do p=${p%/}; p=${p#droplet/}
  mkdir -p "$p"
  for item in venv state .env basemap_cache; do
    [ -e "droplet/$p/$item" ] && mv "droplet/$p/$item" "$p/"
  done
done
git reset --hard "$(cat $B/old_commit)"   # back to the old layout (droplet/ empties out)
cp $B/nginx-site-images /etc/nginx/sites-available/images
cp $B/*.service /etc/systemd/system/ && systemctl daemon-reload
nginx -t && systemctl reload nginx
systemctl start 850mb-live-charts tempest-live-charts
crontab $B/crontab.txt
```

After a rollback, move the venvs' paths back the same way the script did, or
rebuild them: `python3 -m venv --clear <project>/venv &&
<project>/venv/bin/pip install -r <project>/requirements.txt`.
