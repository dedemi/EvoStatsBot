import time
from datetime import datetime
import json
import asyncpg

db_pool: asyncpg.Pool = None

def format_record(record):
    if not record:
        return None
    d = dict(record)
    for key in ('configuration', 'progress'):
        if key in d and isinstance(d[key], str):
            try:
                d[key] = json.loads(d[key])
            except json.JSONDecodeError:
                d[key] = {}
    return d

def format_records(records):
    return [format_record(r) for r in records]

async def fetch_one(query, *args):
    async with db_pool.acquire() as conn:
        record = await conn.fetchrow(query, *args)
        return format_record(record)

async def fetch_all(query, *args):
    async with db_pool.acquire() as conn:
        records = await conn.fetch(query, *args)
        return format_records(records)

async def execute_write(query, *args):
    async with db_pool.acquire() as conn:
        return await conn.execute(query, *args)

async def init_db(pool: asyncpg.Pool, grafana_password: str | None = None):
    global db_pool
    db_pool = pool
    
    async with db_pool.acquire() as conn:
        await conn.execute('''CREATE TABLE IF NOT EXISTS discord_users (
            id BIGINT PRIMARY KEY,
            mode TEXT DEFAULT 'public',
            configuration TEXT,
            progress_resetting BOOLEAN DEFAULT TRUE
        )''')
        
        await conn.execute('''CREATE TABLE IF NOT EXISTS game_accounts (
            api_token TEXT PRIMARY KEY,
            discord_id BIGINT,
            name TEXT,
            xp BIGINT DEFAULT 0,
            time_progress DOUBLE PRECISION,
            time_start DOUBLE PRECISION,
            progress TEXT,
            FOREIGN KEY(discord_id) REFERENCES discord_users(id) ON DELETE CASCADE
        )''')
        
        await conn.execute('''CREATE TABLE IF NOT EXISTS leaderboard_snapshot (
            api_token TEXT PRIMARY KEY,
            user_id BIGINT,
            linked_at DOUBLE PRECISION,
            xp BIGINT,
            play_time INTEGER,
            boss_count INTEGER,
            br_wins INTEGER,
            skins_count INTEGER
        )''')

        async with conn.transaction():
            await conn.execute("LOCK TABLE leaderboard_snapshot IN ACCESS EXCLUSIVE MODE")
            migrated = await conn.fetchval("""
                SELECT EXISTS (
                    SELECT 1 FROM pg_attribute
                    WHERE attrelid = 'leaderboard_snapshot'::regclass
                        AND attname = 'linked_at' AND NOT attisdropped
                )
            """)
            if not migrated:
                await conn.execute("ALTER TABLE leaderboard_snapshot ADD COLUMN linked_at DOUBLE PRECISION")
                await conn.execute("""
                    UPDATE leaderboard_snapshot ls SET linked_at = ga.time_start
                    FROM game_accounts ga
                    WHERE ls.api_token = ga.api_token AND ls.user_id = ga.discord_id
                """)
        await conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_game_accounts_discord_id ON game_accounts(discord_id)
        """)


        async with conn.transaction():
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS discord_command_activity (
                    called_at TIMESTAMPTZ NOT NULL,
                    discord_id BIGINT NOT NULL,
                    PRIMARY KEY (called_at, discord_id)
                )
            """)
            if await conn.fetchval("SELECT to_regclass('discord_user_activity') IS NOT NULL"):
                await conn.execute("""
                    INSERT INTO discord_command_activity (called_at, discord_id)
                    SELECT last_seen, discord_id FROM discord_user_activity
                    WHERE last_seen >= NOW() - INTERVAL '720 hours'
                    ON CONFLICT DO NOTHING
                """)
            await conn.execute("""
                CREATE OR REPLACE FUNCTION count_active_discord_users(range_start TIMESTAMPTZ, range_end TIMESTAMPTZ)
                RETURNS BIGINT
                LANGUAGE SQL STABLE SECURITY DEFINER
                SET search_path = pg_catalog
                BEGIN ATOMIC
                    SELECT count(DISTINCT discord_id)
                    FROM discord_command_activity
                    WHERE called_at >= GREATEST(range_start, NOW() - INTERVAL '720 hours')
                        AND called_at < range_end;
                END
            """)
            await conn.execute("REVOKE ALL ON FUNCTION count_active_discord_users(TIMESTAMPTZ, TIMESTAMPTZ) FROM PUBLIC")

            if grafana_password:
                await conn.execute("SELECT pg_advisory_xact_lock(hashtext('evostats.grafana_reader'))")
                if not await conn.fetchval("SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'evostats_grafana')"):
                    await conn.execute("CREATE ROLE evostats_grafana")
                password_sql = await conn.fetchval(
                    "SELECT format('ALTER ROLE evostats_grafana LOGIN PASSWORD %L', $1::text)", grafana_password
                )
                await conn.execute(password_sql)
                await conn.execute("ALTER ROLE evostats_grafana SET default_transaction_read_only TO on")
                schema_grant = await conn.fetchval(
                    "SELECT format('GRANT USAGE ON SCHEMA %I TO evostats_grafana', current_schema())"
                )
                await conn.execute(schema_grant)
                await conn.execute("GRANT EXECUTE ON FUNCTION count_active_discord_users(TIMESTAMPTZ, TIMESTAMPTZ) TO evostats_grafana")


async def record_user_activity(discord_id: int, called_at: datetime) -> None:
    await execute_write("""
        INSERT INTO discord_command_activity (discord_id, called_at) VALUES ($1, $2)
        ON CONFLICT DO NOTHING
    """, discord_id, called_at)


async def prune_old_user_activity() -> None:
    await execute_write("DELETE FROM discord_command_activity WHERE called_at < NOW() - INTERVAL '720 hours'")

async def get_user_settings(discord_id: int):
    return await fetch_one("SELECT mode, configuration, progress_resetting FROM discord_users WHERE id = $1", discord_id)

async def get_all_game_accounts(discord_id: int):
    return await fetch_all("""
        SELECT api_token, discord_id, name, xp, time_progress, time_start, progress
        FROM game_accounts WHERE discord_id = $1
    """, discord_id)

async def get_user_by_api(token: str):
    return await fetch_one("SELECT * FROM game_accounts WHERE api_token = $1", token)

PROGRESS_FIELDS = {
    'time': 'playTime',
    'boss': 'bossCount',
    'gem': 'gemsFound',
    'skin': 'skinsCount',
    'quest': 'questsDone',
    'br': 'battleRoyaleWins',
}


def progress_snapshot(user_stats: dict) -> dict:
    snapshot = {key: user_stats.get(field, 0) for key, field in PROGRESS_FIELDS.items()}
    snapshot['baseline_initialized'] = True
    return snapshot


def needs_progress_baseline(account: dict) -> bool:
    progress = account.get('progress') or {}
    return (
        not progress.get('baseline_initialized')
        and account.get('time_progress') == account.get('time_start')
        and all(progress.get(key, 0) == 0 for key in PROGRESS_FIELDS)
    )


class AccountAlreadyLinked(Exception):
    pass


async def add_to_db(user_id, api_token, exp, name, user_stats):
    config = {'point': True, 'time': False, 'boss': False, 'quest': False, 'gem': False, 'skin': False, 'br': False}
    current_time = time.time()

    try:
        async with db_pool.acquire() as conn, conn.transaction():
            await conn.execute("""
                INSERT INTO discord_users (id, configuration) VALUES ($1, $2)
                ON CONFLICT (id) DO UPDATE SET id = EXCLUDED.id
            """, user_id, json.dumps(config))
            count = await conn.fetchval("SELECT count(*) FROM game_accounts WHERE discord_id = $1", user_id)
            if count >= 3:
                return 'limit'

            inserted = await conn.fetchval("""
                INSERT INTO game_accounts
                    (api_token, discord_id, name, xp, time_progress, time_start, progress)
                VALUES ($1, $2, $3, $4, $5, $5, $6)
                ON CONFLICT (api_token) DO NOTHING RETURNING TRUE
            """, api_token, user_id, name, exp, current_time, json.dumps(progress_snapshot(user_stats)))
            if not inserted:
                raise AccountAlreadyLinked
    except AccountAlreadyLinked:
        return 'duplicate'
    return 'linked'


async def delete_game_account(discord_id: int, api_token: str, *, linked_at: float | None = None):
    status = await execute_write("""
        DELETE FROM game_accounts WHERE api_token = $1 AND discord_id = $2
            AND ($3::double precision IS NULL OR time_start = $3)
    """, api_token, discord_id, linked_at)
    return status == "DELETE 1"


async def delete_all_users_accounts(discord_id: int):
    await execute_write("DELETE FROM discord_users WHERE id = $1", discord_id)


async def update_account_progress(account: dict, xp: int, user_stats: dict):
    status = await execute_write("""
        UPDATE game_accounts
        SET xp = $1, time_progress = $2, progress = $3
        WHERE api_token = $4 AND discord_id = $5
            AND time_progress IS NOT DISTINCT FROM $6 AND time_start IS NOT DISTINCT FROM $7
    """, xp, time.time(), json.dumps(progress_snapshot(user_stats)),
        account['api_token'], account['discord_id'], account.get('time_progress'), account.get('time_start'),
    )
    return status == "UPDATE 1"

async def set_reset(user_id: int, bool_val: bool):
    await execute_write("UPDATE discord_users SET progress_resetting = $1 WHERE id = $2", bool_val, user_id)

async def set_mode(user_id: int, value: str):
    await execute_write("UPDATE discord_users SET mode = $1 WHERE id = $2", value, user_id)

async def update_configuration_value(user_id: int, number: int):
    user = await fetch_one("SELECT configuration FROM discord_users WHERE id = $1", user_id)
    if not user or not user.get('configuration'): return
    
    config = user['configuration']
    keys = ['point', 'time', 'boss', 'quest', 'gem', 'skin', 'br']
    if 0 <= number < len(keys):
        key = keys[number]
        config[key] = not config.get(key, False)
        await execute_write("UPDATE discord_users SET configuration = $1 WHERE id = $2", json.dumps(config), user_id)

async def get_all_tokens():
    return await fetch_all("SELECT discord_id AS user_id, api_token, time_start FROM game_accounts")

async def get_leaderboard_page(page: int | None, limit: int, category: str):
    columns = {
        'br': 'ls.br_wins',
        'xp': 'ls.xp',
        'skin': 'ls.skins_count',
        'boss': 'ls.boss_count',
        'time': 'ls.play_time',
    }
    column = columns[category]
    entries = """
        FROM leaderboard_snapshot ls
        JOIN game_accounts ga ON ls.api_token = ga.api_token AND ls.user_id = ga.discord_id
            AND ga.time_start IS NOT DISTINCT FROM ls.linked_at
        JOIN discord_users du ON ga.discord_id = du.id
    """
    async with db_pool.acquire() as conn, conn.transaction(isolation='repeatable_read', readonly=True):
        count = await conn.fetchval(f"SELECT count(*) {entries}")
        total_pages = max((count + limit - 1) // limit, 1)
        page = total_pages if page is None else min(max(1, page), total_pages)
        records = await conn.fetch(f"""
            SELECT ga.name, COALESCE({column}, 0) AS score, du.mode
            {entries}
            ORDER BY score DESC, ls.api_token
            LIMIT $1 OFFSET $2
        """, limit, (page - 1) * limit)
    return page, total_pages, format_records(records)


async def save_leaderboard_sync(scores):
    async with db_pool.acquire() as conn, conn.transaction():
        await conn.executemany("""
            INSERT INTO leaderboard_snapshot
                (api_token, user_id, linked_at, xp, play_time, boss_count, br_wins, skins_count)
            SELECT api_token, discord_id, time_start, $4, $5, $6, $7, $8
            FROM game_accounts
            WHERE api_token = $1 AND discord_id = $2 AND time_start IS NOT DISTINCT FROM $3
            ON CONFLICT (api_token) DO UPDATE SET
                user_id = EXCLUDED.user_id,
                linked_at = EXCLUDED.linked_at,
                xp = EXCLUDED.xp,
                play_time = EXCLUDED.play_time,
                boss_count = EXCLUDED.boss_count,
                br_wins = EXCLUDED.br_wins,
                skins_count = EXCLUDED.skins_count
        """, scores)
        await conn.execute("""
            DELETE FROM leaderboard_snapshot ls
            WHERE NOT EXISTS (
                SELECT 1 FROM game_accounts ga
                WHERE ga.api_token = ls.api_token AND ga.discord_id = ls.user_id
                    AND ga.time_start IS NOT DISTINCT FROM ls.linked_at
            )
        """)
