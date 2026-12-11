import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import discord

from utils.usage_registry import record_usage

with patch.dict(os.environ, {"DISCORD_TOKEN": "test-token"}):
    import main


class UsageRegistryTests(unittest.TestCase):
    def test_records_users_per_server_and_updates_names(self):
        with tempfile.TemporaryDirectory() as directory, patch(
            "utils.usage_registry.DATA_DIR", directory
        ):
            guild = SimpleNamespace(id=1, name="첫 서버")
            other_guild = SimpleNamespace(id=2, name="다른 서버")
            user = SimpleNamespace(id=10, display_name="닉네임")
            other_user = SimpleNamespace(id=11, display_name="다른 사람")

            record_usage(guild, user)
            record_usage(guild, user)
            record_usage(guild, other_user)
            record_usage(other_guild, user)
            guild.name = "새 서버 이름"
            user.display_name = "새 닉네임"
            record_usage(guild, user)

            data = json.loads(Path(directory, "bot_users.json").read_text(encoding="utf-8"))
            self.assertEqual(data, {
                "1": {
                    "서버 이름": "새 서버 이름",
                    "사용자": {"10": {"닉네임": "새 닉네임"}, "11": {"닉네임": "다른 사람"}},
                },
                "2": {"서버 이름": "다른 서버", "사용자": {"10": {"닉네임": "닉네임"}}},
            })

    def test_corrupt_file_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as directory, patch(
            "utils.usage_registry.DATA_DIR", directory
        ):
            path = Path(directory, "bot_users.json")
            path.write_text("{", encoding="utf-8")
            with self.assertRaises(json.JSONDecodeError):
                record_usage(SimpleNamespace(id=1, name="서버"), SimpleNamespace(id=2, display_name="사용자"))
            self.assertEqual(path.read_text(encoding="utf-8"), "{")


class UsageEventTests(unittest.IsolatedAsyncioTestCase):
    @patch("main.record_usage")
    async def test_records_supported_interactions_but_not_autocomplete_dm_or_bots(self, record):
        guild = SimpleNamespace(id=1, name="서버")
        user = SimpleNamespace(id=2, display_name="닉네임", bot=False)
        for kind in (
            discord.InteractionType.application_command,
            discord.InteractionType.component,
            discord.InteractionType.modal_submit,
        ):
            await main.on_interaction(SimpleNamespace(guild=guild, user=user, type=kind))
        self.assertEqual(record.call_count, 3)
        record.assert_called_with(guild, user)

        await main.on_interaction(SimpleNamespace(
            guild=guild, user=user, type=discord.InteractionType.autocomplete
        ))
        await main.on_interaction(SimpleNamespace(
            guild=None, user=user, type=discord.InteractionType.application_command
        ))
        await main.on_interaction(SimpleNamespace(
            guild=guild, user=SimpleNamespace(bot=True), type=discord.InteractionType.component
        ))
        self.assertEqual(record.call_count, 3)

    @patch("main.record_usage", side_effect=OSError("disk error"))
    async def test_storage_errors_are_logged(self, record):
        interaction = SimpleNamespace(
            guild=SimpleNamespace(id=1), user=SimpleNamespace(bot=False),
            type=discord.InteractionType.component,
        )
        with self.assertLogs("main", level="ERROR") as logs:
            await main.on_interaction(interaction)
        self.assertIn("봇 사용자 명단 저장 실패", logs.output[0])

    @patch("main.record_usage")
    async def test_prefix_command_is_recorded(self, record):
        guild = SimpleNamespace(id=1)
        user = SimpleNamespace(id=2, bot=False)
        await main.on_command(SimpleNamespace(guild=guild, author=user))
        record.assert_called_once_with(guild, user)
