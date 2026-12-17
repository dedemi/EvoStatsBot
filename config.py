import os
from dotenv import load_dotenv

load_dotenv()


def optional_discord_id(variable: str) -> int | None:
    value = os.getenv(variable, "").strip()
    return int(value) if value else None


settings = {
    'token': os.getenv('DISCORD_TOKEN'),
    'owner_id': optional_discord_id('DISCORD_OWNER_ID'),
    'support_channel': optional_discord_id('DISCORD_SUPPORT_CHANNEL_ID'),
    'support_role': optional_discord_id('DISCORD_SUPPORT_ROLE_ID'),
    'log_channel': optional_discord_id('DISCORD_LOG_CHANNEL_ID'),
}

COOLDOWN_EXEMPT_USER_IDS = {
    int(value) for value in os.getenv("DISCORD_COOLDOWN_EXEMPT_USER_IDS", "").split(",") if value.strip()
}
if settings['owner_id'] is not None:
    COOLDOWN_EXEMPT_USER_IDS.add(settings['owner_id'])

COMMAND_IDS: dict[str, int] = {}

EMOJIS = {
    "level": {"name": "lvl", "id": "1062418258298425566"},
    "experience": {"name": "star", "id": "1062418302711889930"},
    "boss": {"name": "boss", "id": "1062418287637577822"},
    "skin": {"name": "skin", "id": "1062418317895282778"},
    "battle_royale": {"name": "crown", "id": "1454095110492131328"},
    "playtime": {"name": "timer", "id": "1062418224475545600"},
    "gem": {"name": "gem", "id": "1062418241911263314"},
    "quest": {"name": "gift_1", "id": "1156166297483223100"},
    "progress_skin": {"name": "skin_3", "id": "1159222592281006160"},
    "gold": {"name": "gold", "id": "1494054293865631754"},
    "silver": {"name": "silver", "id": "1494054295211868404"},
    "bronze": {"name": "bronze", "id": "1494054292326449253"},
    "first_page": {"name": "double_arrow_left", "id": "1493984049277046885"},
    "previous_page": {"name": "arrow_left", "id": "1493984046815121580"},
    "next_page": {"name": "arrow_right", "id": "1493984048131866705"},
    "last_page": {"name": "double_arrow_right", "id": "1493984051948949685"},
    "member": {"name": "member", "id": "1493997247288049715"},
    "account_button": {"name": "🔸"},
    "warning": {"name": "⚠️"},
    "success": {"name": "✅"},
    "error": {"name": "❌"},
    "calendar": {"name": "🗓️"},
    "gift": {"name": "🎁"},
}

PANEL_IMAGE_URL = "https://cdn.discordapp.com/attachments/835482848910901290/1497928889056362506/rueben.png?ex=69ef4e7d&is=69edfcfd&hm=97c4e40ee5ff2a8541fb986a34b48b6957bc92ddc32649f38daf0117f5916a1d"
LEADERBOARD_IMAGES = [
    "https://cdn.discordapp.com/attachments/837630030183792660/1174693239215894548/New_Drawing_14.png?ex=69e0db54&is=69df89d4&hm=fa7d56fd4138697f1b901d48894e2c74417a44605d5217b370f423ed236e6896&",
    "https://cdn.discordapp.com/attachments/837630030183792660/1174693237999534160/New_Drawing_11.png?ex=69e0db54&is=69df89d4&hm=33c02f9624d1b554470d74085b0e13c1277f0be5122b57617338b7348d534556&",
    "https://cdn.discordapp.com/attachments/837630030183792660/1174693238238613504/New_Drawing_12.png?ex=69e0db54&is=69df89d4&hm=42d4a7024f2571c9faf2efe678f282b90526faa62083b80ae6e138dc9075a8f2&",
    "https://cdn.discordapp.com/attachments/837630030183792660/1174693238490279976/New_Drawing_16.png?ex=69e0db54&is=69df89d4&hm=ba574bd89d682a984f45d681cdd8e147e3984e20e1b1724e9106db7a41f9fce7&",
    "https://cdn.discordapp.com/attachments/837630030183792660/1174693238746120203/New_Drawing_15.png?ex=69e0db54&is=69df89d4&hm=0d261179a319faf9af1606bc3989437d06cceb9d1a9198218c5440d2746b6019&",
    "https://cdn.discordapp.com/attachments/837630030183792660/1174693238989393941/New_Drawing_13.png?ex=69e0db54&is=69df89d4&hm=59ed9c2accd3bffc7c10c0db2ef56fc552fc1758109701fc8efb40a05e8596d9&"
]


def command_mention(name: str) -> str:
    command_id = COMMAND_IDS.get(name)
    if command_id is None:
        return f"`/{name}`"
    return f"</{name}:{command_id}>"


def emoji_text(key: str) -> str:
    emoji = EMOJIS[key]
    if "id" in emoji:
        return f"<:{emoji['name']}:{emoji['id']}>"
    return emoji["name"]
