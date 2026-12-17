import asyncio
import json
import os
import unittest
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import asyncpg

import database

TEST_DSN = os.getenv("EVOSTATS_TEST_DATABASE_URL")
STATS = {"level": 1, "experience": 20, "playTime": 70, "bossCount": 4}


@unittest.skipUnless(TEST_DSN, "Set EVOSTATS_TEST_DATABASE_URL to use a temporary PostgreSQL schema")
class DatabaseTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        schema = f"evostats_test_{uuid4().hex}"
        conn = await asyncpg.connect(TEST_DSN)
        self.addAsyncCleanup(conn.close)
        await conn.execute(f'CREATE SCHEMA "{schema}"')
        self.addAsyncCleanup(conn.execute, f'DROP SCHEMA "{schema}" CASCADE')
        self.pool = await asyncpg.create_pool(TEST_DSN, min_size=1, max_size=5, server_settings={"search_path": schema})
        self.addAsyncCleanup(self.pool.close)
        await database.init_db(self.pool)

    async def link(self, user_id, token):
        return await database.add_to_db(user_id, token, 1020, token, STATS)

    async def test_new_and_existing_progress_baselines(self):
        self.assertEqual(await self.link(1, "new-account"), "linked")
        account = await database.get_user_by_api("new-account")
        self.assertEqual(account["progress"]["time"], 70)
        self.assertEqual(account["progress"]["boss"], 4)
        self.assertFalse(database.needs_progress_baseline(account))

        old_snapshot = dict.fromkeys(database.PROGRESS_FIELDS, 0)
        await database.execute_write(
            "UPDATE game_accounts SET progress = $1 WHERE api_token = $2",
            json.dumps(old_snapshot), "new-account",
        )
        account = await database.get_user_by_api("new-account")
        self.assertTrue(database.needs_progress_baseline(account))
        self.assertTrue(await database.update_account_progress(account, 1020, STATS))
        self.assertFalse(await database.update_account_progress(account, 1020, STATS))
        self.assertFalse(database.needs_progress_baseline(await database.get_user_by_api("new-account")))

    async def test_unlink_and_relink_do_not_leave_empty_pages_or_reuse_old_scores(self):
        await self.link(1, "a")
        await self.link(2, "b")
        accounts = await database.get_all_tokens()
        await database.save_leaderboard_sync([
            (row["api_token"], row["user_id"], row["time_start"], 1020, 70, 4, 0, 0)
            for row in accounts
        ])
        self.assertFalse(await database.delete_game_account(1, "b"))

        page, total, entries = await database.get_leaderboard_page(None, 1, "xp")
        self.assertEqual((page, total, [row["name"] for row in entries]), (2, 2, ["b"]))

        self.assertTrue(await database.delete_game_account(2, "b"))
        self.assertEqual(await self.link(2, "b"), "linked")
        page, total, entries = await database.get_leaderboard_page(2, 1, "xp")
        self.assertEqual((page, total, [row["name"] for row in entries]), (1, 1, ["a"]))

    async def test_concurrent_links_respect_the_limit_and_rollback_duplicate(self):
        results = await asyncio.gather(*(self.link(1, str(index)) for index in range(5)))
        self.assertCountEqual(results, ["linked", "linked", "linked", "limit", "limit"])
        accounts = await database.get_all_game_accounts(1)
        self.assertEqual(len(accounts), 3)
        self.assertEqual(await self.link(2, accounts[0]["api_token"]), "duplicate")
        self.assertIsNone(await database.get_user_settings(2))

    async def test_active_users_are_distinct_within_the_requested_range(self):
        now = datetime.now(timezone.utc)
        for discord_id, hours_ago in ((1, 23), (1, 4), (1, 4), (2, 20), (3, 5), (4, 31 * 24)):
            await database.record_user_activity(discord_id, now - timedelta(hours=hours_ago))

        count_users = "SELECT count_active_discord_users($1, $2)"
        self.assertEqual(await self.pool.fetchval(count_users, now - timedelta(hours=6), now), 2)
        self.assertEqual(await self.pool.fetchval(count_users, now - timedelta(hours=24), now), 3)
        self.assertEqual(
            await self.pool.fetchval(count_users, now - timedelta(hours=25), now - timedelta(hours=22)), 1
        )
        self.assertEqual(await self.pool.fetchval(count_users, now - timedelta(days=40), now), 3)
        await database.prune_old_user_activity()
        self.assertEqual(await self.pool.fetchval("SELECT count(*) FROM discord_command_activity"), 4)

    async def test_init_preserves_available_activity_from_the_last_seen_table(self):
        await self.pool.execute("""
            CREATE TABLE discord_user_activity (discord_id BIGINT PRIMARY KEY, last_seen TIMESTAMPTZ NOT NULL)
        """)
        await self.pool.execute("""
            INSERT INTO discord_user_activity VALUES (1, NOW() - INTERVAL '1 hour'), (2, NOW() - INTERVAL '31 days')
        """)

        await database.init_db(self.pool)
        await database.init_db(self.pool)

        self.assertEqual(await self.pool.fetchval("SELECT count(*) FROM discord_command_activity"), 1)
        self.assertEqual(
            await self.pool.fetchval("SELECT count_active_discord_users(NOW() - INTERVAL '6 hours', NOW())"), 1
        )

    async def test_init_preserves_scores_from_the_preexisting_schema(self):
        await self.link(1, "old-account")
        await database.execute_write("ALTER TABLE leaderboard_snapshot DROP COLUMN linked_at")
        await database.execute_write(
            "INSERT INTO leaderboard_snapshot (api_token, user_id, xp) VALUES ('old-account', 1, 1020)"
        )
        await database.init_db(self.pool)
        _, _, entries = await database.get_leaderboard_page(1, 10, "xp")
        self.assertEqual([entry["score"] for entry in entries], [1020])
