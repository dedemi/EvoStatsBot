from prometheus_client import Counter, Gauge

discord_connected = Gauge("evostats_discord_connected", "Whether the Discord gateway is connected")
commands = Counter("evostats_commands_total", "Discord slash commands received", ["command"])
command_errors = Counter("evostats_command_errors_total", "Discord slash command errors", ["kind"])
syncs = Counter("evostats_syncs_total", "Leaderboard sync runs by result", ["result"])
last_sync = Gauge("evostats_last_sync_timestamp_seconds", "Unix time of the last published leaderboard update")

for command in ("verify", "unverify", "profile", "progress", "leaderboard", "settings", "support", "help"):
    commands.labels(command)
for kind in ("cooldown", "unexpected"):
    command_errors.labels(kind)
for result in ("success", "partial", "failed", "empty"):
    syncs.labels(result)
