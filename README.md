# EvoStats

EvoStats is a Discord bot for EvoWorld player statistics. Players can link up to three game accounts, check profiles and progress, and browse global leaderboards. The Docker Compose stack runs the bot, PostgreSQL, encrypted backups with restic, Prometheus, and Grafana.

## Discord commands

| Command | What it does |
| --- | --- |
| `/verify` | Link an EvoWorld account using its statistics API key. |
| `/unverify` | Remove a linked account or unlink all accounts. |
| `/profile` | Show current stats for your account or another player’s public profile. |
| `/progress` | Compare current stats with the saved snapshot for an account. |
| `/leaderboard` | Browse rankings by XP, playtime, bosses defeated, skins, or Battle Royale wins. |
| `/settings` | Set profile visibility and choose which stats to include in progress reports. |
| `/support` | Open a support ticket. Staff replies arrive by direct message. |
| `/help` | List the bot’s commands. |

## Run with Docker Compose

Install Docker Engine with the Compose plugin, or Docker Desktop. Run the following commands from the repository root.

### 1. Configure Discord

Create a Discord application and install its bot on your server with the `bot` and `applications.commands` scopes. Create a bot token and keep it available for the next step. [Discord Developer Portal](https://discord.com/developers/applications)

The bot uses the Discord application's owner for owner-only commands. To select a different owner or exempt additional users from command cooldowns, set the relevant Discord IDs in `.env`.

To enable `/support`, set `DISCORD_SUPPORT_CHANNEL_ID` to a staff-only channel. The bot needs access to the channel and permission to create threads, send messages in them, read message history, and add reactions. Staff can mention the bot in a thread reply to forward the reply to the player. A ✅ or ❌ reaction shows whether the DM was sent.

The custom emoji IDs in `EMOJIS` must be usable by your bot. Replace the bundled IDs with your own where necessary. Set `PANEL_IMAGE_URL` and `LEADERBOARD_IMAGES` to public artwork URLs that you are allowed to use. The bundled signed Discord CDN links can expire. See [`config.py`](config.py).

### 2. Set environment variables and backup storage

```sh
umask 077
test -e .env || cp .env.example .env
```

Set these values in `.env`. Use a different strong password for each service. In a Compose env file, single-quote values containing literal dollar signs.

| Variable | Purpose |
| --- | --- |
| `DISCORD_TOKEN` | Token for your Discord bot. |
| `DISCORD_OWNER_ID` | Optional owner override for administrative commands. |
| `DISCORD_SUPPORT_CHANNEL_ID` | Staff channel for support tickets. Required to use `/support`. |
| `DISCORD_SUPPORT_ROLE_ID` | Optional staff role to notify on a new ticket. |
| `DISCORD_LOG_CHANNEL_ID` | Optional channel for leaderboard sync updates. |
| `DISCORD_COOLDOWN_EXEMPT_USER_IDS` | Optional comma-separated Discord user IDs exempt from command cooldowns. |
| `POSTGRES_PASSWORD` | Password for the PostgreSQL user `botuser`. |
| `RESTIC_PASSWORD` | Password for the encrypted backup repository. Store a copy separately from the server. |
| `GRAFANA_ADMIN_PASSWORD` | Initial password for the Grafana `admin` account. |
| `GRAFANA_ACTIVITY_PASSWORD` | Password for Grafana’s separate activity-reporting PostgreSQL role. |
| `BACKUP_DIR` | Host directory for the restic repository. The default is `/srv/evostats/backups`. |
| `EVOSTATS_DATABASE` | Optional database name. The default is `botdb`. |

On a Linux host with the default `BACKUP_DIR`, create the directory for the backup container’s numeric user.

```sh
sudo install -d -m 0700 -o 10001 -g 10001 /srv/evostats/backups
```

For local development on macOS with Docker Desktop, set `BACKUP_DIR=./backups` in `.env`. Create the directory and run the backup container with your local user ID. If you already have `compose.local.yml`, add or update `services.backup.user` in that file.

```sh
mkdir -p backups
chmod 700 backups
if [ ! -e compose.local.yml ]; then
  cat > compose.local.yml <<LOCAL_COMPOSE
services:
  backup:
    user: "$(id -u):$(id -g)"
LOCAL_COMPOSE
fi
export COMPOSE_PROJECT_NAME=evostats-local
export COMPOSE_FILE=docker-compose.yml:compose.local.yml
```

Keep these two exports in the shell where you run the remaining commands. Using the same Compose project name keeps subsequent commands pointed at the same containers and volumes.

### 3. Start the stack

```sh
docker compose config --quiet
docker compose up -d --build
docker compose ps
docker compose logs -f bot backup
```

On startup, EvoStats initializes the database, provisions the Grafana reporting role, and registers its global Discord commands. It uses the command IDs returned by Discord to build links in `/help` and the verification prompts. Try `/verify` to link an account.

## Monitoring

Open Grafana at [http://localhost:3000](http://localhost:3000) and sign in as `admin` with `GRAFANA_ADMIN_PASSWORD`. Grafana uses this password when it creates the admin account, then stores subsequent password changes in its data volume. For remote access, forward the loopback port over SSH.

```sh
ssh -N -L 3000:127.0.0.1:3000 user@server
```

The **EvoStats** dashboard covers service health, command counts, errors, leaderboard syncs, database backups, and process resource use. **Unique users** counts distinct Discord users who invoked a slash command in the selected time range, using up to 30 days of retained activity. PostgreSQL stores the Discord user ID and invocation time for this metric, and Grafana reads the aggregate through a restricted database role. Prometheus stores time-series data for 30 days.

Grafana is bound to the host loopback interface by default. PostgreSQL, Prometheus, and the bot’s and backup worker’s metrics endpoints use the Compose network.

## Backups, updates, and recovery

The backup worker checks for the scheduled snapshot after 01:00 UTC each day and after startup. It streams a PostgreSQL dump directly into an encrypted restic repository at `BACKUP_DIR/repository`. The retention policy keeps up to 14 daily, 8 weekly, and 12 monthly snapshots.

The leaderboard sync runs daily at 02:00 UTC. The configured owner can also send `(sync` to the bot in a Discord DM.

### Create and inspect a backup

```sh
docker compose exec -T backup python backup_job.py
docker compose exec -T backup restic snapshots --tag evostats-postgres
docker compose exec -T backup restic check
```

Keep an independent copy of the restic repository and its password so you can recover after a host failure. Treat PostgreSQL dumps and restic credentials as sensitive because the database contains EvoWorld API keys and Discord user IDs.

### Update an existing installation

Create a backup before updating. Keep the same Compose project name to reuse the existing volumes and keep using the PostgreSQL password set when that volume was initialized.

```sh
docker compose up -d --build
```

Use `docker compose down` to stop the stack while retaining its named volumes. The `-v` flag removes those volumes, including PostgreSQL, Grafana, and Prometheus data. The bind-mounted restic repository is outside those named volumes.

### Restore to a separate database

Choose a snapshot ID from `restic snapshots`. This Bash example restores the snapshot into a new database named `botdb_restore`, then checks the linked-account count.

```bash
set -euo pipefail
snapshot=REPLACE_WITH_SNAPSHOT_ID
docker compose exec -T db createdb -U botuser botdb_restore
docker compose exec -T backup restic dump "$snapshot" /evostats.dump |
  docker compose exec -T db pg_restore -U botuser -d botdb_restore \
    --exit-on-error --single-transaction --no-owner --no-acl
docker compose exec -T db psql -U botuser -d botdb_restore \
  -c 'SELECT count(*) FROM game_accounts'
```

For a dump from another restic repository, use `restic ls SNAPSHOT_ID` in the environment with access to that repository to find the stored path. Export it with `restic dump SNAPSHOT_ID PATH > old.dump`. Run the same `pg_restore` command with `< old.dump` in place of the pipe from the backup service.

To use the restored database, set `EVOSTATS_DATABASE=botdb_restore` in `.env` and remove any conflicting `PGDATABASE` overrides in `compose.local.yml`. If you want an independent backup history for the restored database, set `RESTIC_REPOSITORY: /backups/restored-repository` in the local override for the backup service. Then apply the new configuration.

```sh
docker compose up -d --no-deps bot backup grafana
```

## Development and tests

Use Python 3.11 for local development.

```sh
python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

To include the PostgreSQL integration tests, set `EVOSTATS_TEST_DATABASE_URL` to a disposable PostgreSQL 15 database whose test role can create schemas. The suite creates and removes a separate schema for each integration test.

```sh
EVOSTATS_TEST_DATABASE_URL='postgresql://test:test@localhost:55432/test' \
  python -m unittest discover -s tests -v
```

## Credits

The bot credits lademi and perost for development and pixarra0 for the artwork.
