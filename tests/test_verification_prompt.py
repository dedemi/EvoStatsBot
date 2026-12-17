from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

import database
from cogs.leaderboard import LeaderboardCog
from cogs.settings import SettingsCog
from cogs.stats import StatsCog
from config import COMMAND_IDS, command_mention
from main import Bot


class VerificationPromptTests(unittest.IsolatedAsyncioTestCase):
    async def test_unverified_users_receive_the_configured_verify_link(self):
        leaderboard = LeaderboardCog(None)
        settings = SettingsCog(None)
        stats = StatsCog()
        with (
            patch.dict(COMMAND_IDS, {"verify": 123}),
            patch.object(database, "get_user_settings", new=AsyncMock(return_value=None)),
        ):
            for cog, command in (
                (leaderboard, leaderboard.leaderboard),
                (settings, settings.settings),
                (stats, stats.profile),
                (stats, stats.progress),
            ):
                with self.subTest(command=command.name):
                    send_message = AsyncMock()
                    interaction = SimpleNamespace(
                        user=SimpleNamespace(id=42),
                        response=SimpleNamespace(send_message=send_message),
                    )

                    await command.callback(cog, interaction)

                    send_message.assert_awaited_once()
                    self.assertIn("</verify:123>", send_message.await_args.args[0])
                    self.assertTrue(send_message.await_args.kwargs["ephemeral"])


    async def test_startup_uses_ids_returned_by_discord(self):
        pool = SimpleNamespace(close=AsyncMock())
        registered = [SimpleNamespace(name="verify", id=456)]
        async with Bot() as bot:
            with (
                patch.dict(COMMAND_IDS, clear=True),
                patch("main.asyncpg.create_pool", new=AsyncMock(return_value=pool)),
                patch.object(database, "init_db", new=AsyncMock()),
                patch.object(bot, "load_extension", new=AsyncMock()),
                patch.object(bot.tree, "sync", new=AsyncMock(return_value=registered)),
                patch.object(bot.prune_user_activity, "start"),
            ):
                self.assertEqual(command_mention("verify"), "`/verify`")
                await bot.setup_hook()
                self.assertEqual(command_mention("verify"), "</verify:456>")
                self.assertEqual(command_mention("help"), "`/help`")
