from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

import discord

from cogs.support import SupportCog
from config import settings


class SupportReplyTests(unittest.IsolatedAsyncioTestCase):
    async def test_reply_uses_only_a_reaction_to_show_delivery(self):
        closed_dms = discord.Forbidden(
            SimpleNamespace(status=403, reason="Forbidden"),
            {"code": 50007, "message": "Cannot send messages to this user"},
        )
        for error, reaction in ((None, "✅"), (closed_dms, "❌")):
            with self.subTest(reaction=reaction):
                user = SimpleNamespace(send=AsyncMock(side_effect=error))
                bot = SimpleNamespace(user=SimpleNamespace(id=1), fetch_user=AsyncMock(return_value=user))
                thread = MagicMock(spec=discord.Thread)
                thread.parent_id = 43
                thread.name = "Player (42)"
                thread.send = AsyncMock()
                message = SimpleNamespace(
                    author=SimpleNamespace(id=2),
                    content="<@1> Thanks for the details.",
                    channel=thread,
                    reply=AsyncMock(),
                    add_reaction=AsyncMock(),
                )

                with patch.dict(settings, {"support_channel": 43}):
                    await SupportCog(bot).on_message(message)

                bot.fetch_user.assert_awaited_once_with(42)
                user.send.assert_awaited_once_with("Thanks for the details.")
                message.add_reaction.assert_awaited_once_with(reaction)
                message.reply.assert_not_awaited()
                thread.send.assert_not_awaited()
