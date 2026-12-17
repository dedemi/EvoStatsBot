from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

import api
import database
from cogs.verification import VerificationCog, VerificationModal


class VerificationTests(unittest.IsolatedAsyncioTestCase):
    async def test_invalid_key_gets_the_specific_reply(self):
        modal = VerificationModal()
        modal.token = "invalid-test-key"
        interaction = SimpleNamespace(
            user=SimpleNamespace(id=42),
            response=SimpleNamespace(defer=AsyncMock()),
            edit_original_response=AsyncMock(),
        )

        with (
            patch.object(database, "get_user_by_api", new=AsyncMock(return_value=None)),
            patch.object(api, "get_user_stats", new=AsyncMock(return_value=api.INVALID_TOKEN)),
            patch.object(database, "add_to_db", new=AsyncMock()) as add_account,
        ):
            await modal.on_submit(interaction)

        interaction.response.defer.assert_awaited_once_with(ephemeral=True, thinking=True)
        interaction.edit_original_response.assert_awaited_once_with(content="❌ Invalid token.")
        add_account.assert_not_awaited()

    async def test_upstream_error_page_never_marks_a_key_invalid(self):
        response = SimpleNamespace(status=503, text=AsyncMock(return_value="invalid key"))
        session = MagicMock()
        session.get.return_value.__aenter__.return_value = response
        client = MagicMock()
        client.__aenter__.return_value = session

        with patch.object(api.aiohttp, "ClientSession", return_value=client):
            self.assertIs(await api.get_user_stats("test-key"), False)
        session.get.assert_called_once_with("https://evoworld.io/api/stats", params={"key": "test-key"})

    def test_unlink_button_is_scoped_to_owner_and_link(self):
        account = {"api_token": "private-token", "time_start": 42.0}
        with patch.dict("config.settings", {"token": "test-bot-secret"}):
            first = VerificationCog.account_button_id(100, account)
            other_user = VerificationCog.account_button_id(101, account)
            later_link = VerificationCog.account_button_id(100, {**account, "time_start": 43.0})

        self.assertNotIn(account["api_token"], first)
        self.assertNotEqual(first, other_user)
        self.assertNotEqual(first, later_link)
