import random
import emoji
import discord
from discord.ext import commands
from discord import app_commands
from discord.http import Route
import database
import utils
from config import EMOJIS, LEADERBOARD_IMAGES, emoji_text

class LeaderboardCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def generate_v2_payload(self, page: int | None, category: str, user_id: int, img_idx: int):
        limit = 10
        page, total_pages, users = await database.get_leaderboard_page(page, limit, category)
        offset = (page - 1) * limit

        HELP_COLOR = 0xFFBB74 

        titles = {
            'br': "Battle Royale Wins",
            'xp': "Total XP",
            'skin': "Skins Collected",
            'boss': "Boss Defeated",
            'time': "Playtime"
        }
        
        categories = [
            ('br', 'BR Wins', 'battle_royale'),
            ('xp', 'XP', 'experience'),
            ('skin', 'Skins', 'skin'),
            ('boss', 'Bosses', 'boss'),
            ('time', 'Time', 'playtime'),
        ]
        category_emojis = {key: emoji_text(icon) for key, _, icon in categories}

        inner_components = []
        selected_image = LEADERBOARD_IMAGES[img_idx % len(LEADERBOARD_IMAGES)]
        header_text = f"## Global Leaderboard\nSorted by: **{titles.get(category, category)}** {category_emojis.get(category, '')}\n-# Data is updated automatically once a day."
        
        inner_components.append({
            "type": 9, 
            "components": [{"type": 10, "content": header_text}],
            "accessory": {
                "type": 11,
                "media": {"url": selected_image}
            }
        })

        category_buttons = []
        for cat_id, label, icon in categories:
            is_active = (category == cat_id)
            category_buttons.append({
                "type": 2, 
                "style": 1 if is_active else 2, 
                "custom_id": f"lb:cat:{cat_id}:{img_idx}", 
                "label": label, 
                "emoji": EMOJIS[icon],
                "disabled": is_active
            })

        inner_components.append({
            "type": 1, 
            "components": category_buttons
        })

        inner_components.append({"type": 14})

        if not users:
            inner_components.append({"type": 10, "content": "*No data available.*"})
        else:
            for index, user in enumerate(users):
                rank = offset + index + 1
                
                if rank == 1: medal = emoji_text("gold")
                elif rank == 2: medal = emoji_text("silver")
                elif rank == 3: medal = emoji_text("bronze")
                else: medal = f"**#{rank}**"
                
                score = user.get('score', 0)
                
                if category == 'time':
                    score_str = f"{score // 60}h"
                elif category == 'xp':
                    score_str = f"{utils.add_delimiter(score)} XP"
                else:
                    score_str = f"{score}"
                
                if user.get('mode') == 'private':
                    display_name = f"*{utils.generate_docker_name()}*"
                else:
                    name = emoji.demojize(user['name']).replace(':', ':\u200b')
                    display_name = discord.utils.escape_markdown(discord.utils.escape_mentions(name))
                
                player_text = f"### {medal} {display_name}\n**Score:** `{score_str}`"
                
                inner_components.append({"type": 10, "content": player_text})
                inner_components.append({"type": 14})

        inner_components.append({"type": 10, "content": f"*Page {page} of {total_pages}*"})


        inner_components.append({
            "type": 1, 
            "components": [
                {"type": 2, "style": 2, "custom_id": f"lb:nav:first:{category}:{page}:{img_idx}", "emoji": EMOJIS["first_page"], "disabled": page <= 1},
                {"type": 2, "style": 2, "custom_id": f"lb:nav:prev:{category}:{page}:{img_idx}", "emoji": EMOJIS["previous_page"], "disabled": page <= 1},
                {"type": 2, "style": 2, "custom_id": f"lb:nav:next:{category}:{page}:{img_idx}", "emoji": EMOJIS["next_page"], "disabled": page >= total_pages},
                {"type": 2, "style": 2, "custom_id": f"lb:nav:last:{category}:{page}:{img_idx}", "emoji": EMOJIS["last_page"], "disabled": page >= total_pages}
            ]
        })

        inner_components.append({"type": 14})
        footer_text = f"-# {emoji_text('member')} Requested by <@{user_id}>"
        inner_components.append({"type": 10, "content": footer_text})

        components = [
            {
                "type": 17, 
                "accent_color": HELP_COLOR, 
                "components": inner_components
            }
        ]

        return {"flags": 32768, "components": components}

    @app_commands.command(name='leaderboard', description='Displays the global rankings.')
    @utils.custom_cooldown(1, 30)
    async def leaderboard(self, interaction: discord.Interaction):
        user_settings = await database.get_user_settings(interaction.user.id)
        if not user_settings:
            await interaction.response.send_message(utils.verification_required_message(), ephemeral=True)
            return

        img_idx = random.randint(0, len(LEADERBOARD_IMAGES) - 1)
        payload = await self.generate_v2_payload(1, 'br', interaction.user.id, img_idx)
        
        route = Route("POST", f"/interactions/{interaction.id}/{interaction.token}/callback")
        try:
            await self.bot.http.request(route, json={"type": 4, "data": payload})
        except Exception as e:
            print(f"Error V2: {e}")

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction):
        if interaction.type != discord.InteractionType.component:
            return

        custom_id = interaction.data.get('custom_id', '')
        if not custom_id.startswith('lb:'):
            return

        if interaction.message:
            age = discord.utils.utcnow() - interaction.message.created_at
            if age.total_seconds() > 180:
                route = Route("POST", f"/interactions/{interaction.id}/{interaction.token}/callback")
                try:
                    await self.bot.http.request(route, json={
                        "type": 4, 
                        "data": {
                            "content": "This leaderboard session has expired. Please use the `/leaderboard` command again.", 
                            "flags": 64
                        }
                    })
                except Exception as e:
                    print(f"Timeout Error V2: {e}")
                return


        parts = custom_id.split(':')
        if parts[1] == 'cat':
            new_category = parts[2]
            img_idx = int(parts[3])
            new_page = 1
        elif parts[1] == 'nav':
            action = parts[2]
            new_category = parts[3]
            current_page = int(parts[4])
            img_idx = int(parts[5])
            
            if action == 'first':
                new_page = 1
            elif action == 'prev':
                new_page = max(1, current_page - 1)
            elif action == 'next':
                new_page = current_page + 1
            elif action == 'last':
                new_page = None
            else:
                return
        else:
            return
        
        payload = await self.generate_v2_payload(new_page, new_category, interaction.user.id, img_idx)
        
        route = Route("POST", f"/interactions/{interaction.id}/{interaction.token}/callback")
        try:
            await self.bot.http.request(route, json={"type": 7, "data": payload})
        except Exception as e:
            print(f"Error V2 Edit: {e}")

async def setup(bot):
    await bot.add_cog(LeaderboardCog(bot))
