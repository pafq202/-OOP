import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from cogs.recruitment import (
    BattleView,
    GameTimeModal,
    GameTypeModal,
    ParticipantRemovalSelect,
    PlayerCountModal,
    Recruitment,
    WhitelistResetButton,
    WhitelistSelect,
    setup,
)


class CompletionNotificationTests(unittest.IsolatedAsyncioTestCase):
    @patch("cogs.recruitment.load_battle_data", return_value={
        "123": {
            "players": [1, None],
            "game_time": "오후 9시",
            "game_type": "경쟁",
            "max_players": 2,
            "voice_channel": "#경쟁전",
            "voice_channel_id": 789,
            "author_id": 1,
            "guild_id": 100,
        },
        "456": {
            "players": [2, 3],
            "game_time": "오후 10시",
            "game_type": "일반",
            "max_players": 2,
            "voice_channel": "#일반",
            "voice_channel_id": 790,
            "author_id": 2,
            "guild_id": 101,
        },
    })
    async def test_setup_restores_persistent_views_for_saved_recruitments(self, load_data):
        bot = SimpleNamespace(add_cog=AsyncMock(), add_view=Mock())

        await setup(bot)

        bot.add_cog.assert_awaited_once()
        self.assertEqual(bot.add_view.call_count, 2)
        restored_views = bot.add_view.call_args_list
        self.assertEqual(
            [kwargs["message_id"] for _, kwargs in restored_views], [123, 456]
        )
        self.assertEqual(
            [view.players for (view,), _ in restored_views], [[1, None], [2, 3]]
        )
        self.assertEqual(
            [(view.game_time, view.game_type, view.max_players) for (view,), _ in restored_views],
            [("오후 9시", "경쟁", 2), ("오후 10시", "일반", 2)],
        )
        for (view,), kwargs in restored_views:
            self.assertIsInstance(view, BattleView)
            self.assertIsNone(view.timeout)
            self.assertEqual(kwargs["message_id"], view.message_id)

    async def test_form_setting_notices_expire(self):
        for modal, field, value in (
            (GameTimeModal, "game_time", "오후 9시"),
            (GameTypeModal, "game_type", "경쟁"),
            (PlayerCountModal, "player_count", "4"),
        ):
            with self.subTest(field=field):
                session = {"recruitment_settings": {}, "setting_notifications": []}
                cog = SimpleNamespace(
                    get_session=Mock(return_value=session),
                    check_and_start_recruitment=AsyncMock(),
                )
                modal_state = SimpleNamespace(
                    cog=cog, user_id=1, session_token=1,
                    **{field: SimpleNamespace(value=value)},
                )
                interaction = SimpleNamespace(
                    response=SimpleNamespace(send_message=AsyncMock())
                )
                await modal.on_submit(modal_state, interaction)
                self.assertEqual(
                    interaction.response.send_message.await_args.kwargs["delete_after"], 4
                )

    @patch("cogs.recruitment.set_guild_whitelist")
    async def test_whitelist_completion_expires(self, set_whitelist):
        interaction = SimpleNamespace(
            guild=SimpleNamespace(id=1),
            response=SimpleNamespace(edit_message=AsyncMock()),
        )
        await WhitelistSelect.callback(SimpleNamespace(values=[]), interaction)
        self.assertEqual(interaction.response.edit_message.await_args.kwargs["delete_after"], 4)
        interaction.response.edit_message.reset_mock()
        await WhitelistResetButton.callback(SimpleNamespace(), interaction)
        self.assertEqual(interaction.response.edit_message.await_args.kwargs["delete_after"], 4)

    @patch("cogs.recruitment.asyncio.sleep", new_callable=AsyncMock)
    async def test_participant_removal_confirmation_expires(self, sleep):
        interaction = SimpleNamespace(
            user=SimpleNamespace(id=1),
            response=SimpleNamespace(defer=AsyncMock()),
            edit_original_response=AsyncMock(),
            delete_original_response=AsyncMock(),
        )
        battle = SimpleNamespace(
            author_id=1, players=[1, 2], save_players=Mock(), create_embed=Mock()
        )
        select = SimpleNamespace(
            battle_view=battle,
            post_message=SimpleNamespace(edit=AsyncMock()),
            values=["1"],
        )
        await ParticipantRemovalSelect.callback(select, interaction)
        self.assertEqual(battle.players, [1, None])
        interaction.response.defer.assert_awaited_once()
        select.post_message.edit.assert_awaited_once()
        interaction.edit_original_response.assert_awaited_once_with(
            content="✅ 참여자를 삭제하고 자리를 비웠습니다.", view=None
        )
        sleep.assert_awaited_once_with(3)
        interaction.delete_original_response.assert_awaited_once_with()

    async def test_unauthorized_participant_removal_keeps_menu(self):
        interaction = SimpleNamespace(
            user=SimpleNamespace(id=3),
            response=SimpleNamespace(send_message=AsyncMock()),
            edit_original_response=AsyncMock(),
        )
        battle = SimpleNamespace(author_id=1, players=[1, 2], save_players=Mock())
        select = SimpleNamespace(battle_view=battle, values=["1"])
        await ParticipantRemovalSelect.callback(select, interaction)
        self.assertEqual(battle.players, [1, 2])
        interaction.response.send_message.assert_awaited_once()
        interaction.edit_original_response.assert_not_awaited()

    @patch("cogs.recruitment.record_recruitment_created")
    @patch("cogs.recruitment.BattleView")
    @patch("cogs.recruitment.can_manage_recruitment", new_callable=AsyncMock, return_value=True)
    @patch("cogs.recruitment.load_battle_data", return_value={"123": {"author_id": 1}})
    async def test_edit_confirmation_expires(self, load_data, can_manage, battle_view, record):
        notification = SimpleNamespace(delete=AsyncMock())
        post = SimpleNamespace(edit=AsyncMock())
        interaction = SimpleNamespace(
            guild=SimpleNamespace(id=1, name="서버", get_member=Mock(return_value=None)),
            channel=SimpleNamespace(fetch_message=AsyncMock(return_value=post)),
            response=SimpleNamespace(defer=AsyncMock()),
            followup=SimpleNamespace(send=AsyncMock(return_value=notification)),
        )
        battle_view.return_value.author_id = 1
        await Recruitment.edit_recruitment.callback(
            None, interaction, 공고="123", 시간="오후 10시"
        )
        post.edit.assert_awaited_once()
        notification.delete.assert_awaited_once_with(delay=4)


if __name__ == "__main__":
    unittest.main()
