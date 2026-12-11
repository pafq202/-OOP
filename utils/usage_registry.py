import json
import os
import tempfile

from utils.directory import DATA_DIR


def record_usage(guild, user):
    """서버별로 봇 사용자의 ID와 닉네임을 기록합니다."""
    os.makedirs(DATA_DIR, exist_ok=True)
    path = os.path.join(DATA_DIR, "bot_users.json")
    try:
        with open(path, "r", encoding="utf-8") as file:
            data = json.load(file)
    except FileNotFoundError:
        data = {}

    guild_id = str(guild.id)
    user_id = str(user.id)
    guild_entry = data.setdefault(guild_id, {"서버 이름": guild.name, "사용자": {}})
    user_entry = {"닉네임": user.display_name}
    if guild_entry["서버 이름"] == guild.name and guild_entry["사용자"].get(user_id) == user_entry:
        return
    guild_entry["서버 이름"] = guild.name
    guild_entry["사용자"][user_id] = user_entry

    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=DATA_DIR, delete=False
        ) as file:
            temporary_path = file.name
            json.dump(data, file, ensure_ascii=False, indent=2)
        os.replace(temporary_path, path)
    finally:
        if temporary_path and os.path.exists(temporary_path):
            os.remove(temporary_path)
