import discord
from discord.ext import commands
from discord import app_commands
from discord.http import Route
import database
import utils
from config import EMOJIS, PANEL_IMAGE_URL, command_mention

class SettingsCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    def generate_settings_payload(self, user_data: dict):
        mode = user_data.get('mode', 'public')
        is_public = (mode == 'public')
        
        resetting = user_data.get('progress_resetting', 1) 
        is_reset_on = bool(resetting)
        
        config_dict = user_data.get('configuration') or {}
        
        inner_components = []
        
        inner_components.append({
            "type": 9,
            "components": [{
                "type": 10, 
                "content": "## Settings Panel\nCustomize your profile visibility and `/progress` preferences."
            }],
            "accessory": {
                "type": 11,
                "media": {"url": PANEL_IMAGE_URL}
            }
        })
        
        inner_components.append({"type": 14})
        
        mode_label = "Public" if is_public else "Private"
        mode_desc = "Everyone can see your profile." if is_public else "Anonymous on leaderboards and hidden profile."
        
        inner_components.append({
            "type": 10, 
            "content": f"### Profile Mode\n**{mode_label}** - {mode_desc}"
        })
        
        mode_btn = {
            "type": 2,
            "style": 2,
            "custom_id": "set:mode",
            "label": f"Mode: {mode_label}"
        }
            
        inner_components.append({
            "type": 1,
            "components": [mode_btn]
        })
        
        inner_components.append({"type": 14})
        
        reset_label = "ON" if is_reset_on else "OFF"
        reset_desc = "Stats reset after using `/progress`." if is_reset_on else "Stats accumulate over time."
        
        inner_components.append({
            "type": 10, 
            "content": f"### Progress Reset\n**{reset_label}** - {reset_desc}"
        })
        
        reset_btn = {
            "type": 2,
            "style": 2,
            "custom_id": "set:reset",
            "label": f"Auto-Reset: {reset_label}"
        }
        
        inner_components.append({
            "type": 1,
            "components": [reset_btn]
        })
        
        inner_components.append({"type": 14})
        
        inner_components.append({
            "type": 10, 
            "content": "### Progress Configuration\nToggle which stats are displayed when you use `/progress`."
        })
        
        config_buttons_1 = []
        config_buttons_2 = []
        config_buttons_3 = []
        
        buttons_data = [
            ("point", "experience", "Points"),
            ("time", "playtime", "Time"),
            ("boss", "boss", "Bosses"),
            ("quest", "quest", "Quests"),
            ("gem", "gem", "Gems"),
            ("skin", "skin", "Skins"),
            ("br", "battle_royale", "BR Wins")
        ]
        
        for i, (key, icon, label) in enumerate(buttons_data):
            is_active = config_dict.get(key, False)
            
            btn = {
                "type": 2,
                "style": 3 if is_active else 4,
                "custom_id": f"set:conf:{i}",
                "label": label,
                "emoji": {"id": EMOJIS[icon]["id"]}
            }
            if i < 3:
                config_buttons_1.append(btn)
            elif i < 6:
                config_buttons_2.append(btn)
            else:
                config_buttons_3.append(btn)
                
        inner_components.append({
            "type": 1,
            "components": config_buttons_1
        })
        inner_components.append({
            "type": 1,
            "components": config_buttons_2
        })
        inner_components.append({
            "type": 1,
            "components": config_buttons_3
        })
        
        payload = {
            "flags": 32832, 
            "components": [
                {
                    "type": 17,
                    "accent_color": 0xFFBB74,
                    "components": inner_components
                }
            ]
        }
        return payload

    @app_commands.command(name='settings', description='Customizes your bot preferences and privacy.')
    async def settings(self, interaction: discord.Interaction):
        user_data = await database.get_user_settings(interaction.user.id)
        if not user_data:
            await interaction.response.send_message(
                utils.verification_required_message(),
                ephemeral=True
            )
            return

        payload = self.generate_settings_payload(user_data)
        
        route = Route("POST", f"/interactions/{interaction.id}/{interaction.token}/callback")
        try:
            await self.bot.http.request(route, json={"type": 4, "data": payload})
        except Exception as e:
            print(f"Error V2 Settings: {e}")

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction):
        if interaction.type != discord.InteractionType.component:
            return

        custom_id = interaction.data.get('custom_id', '')
        if not custom_id.startswith('set:'):
            return

        parts = custom_id.split(':')
        action = parts[1]
        user_id = interaction.user.id
        
        if action == 'mode':
            user_data = await database.get_user_settings(user_id)
            current_mode = user_data.get('mode', 'public')
            new_mode = 'private' if current_mode == 'public' else 'public'
            await database.set_mode(user_id, new_mode)
            
        elif action == 'reset':
            user_data = await database.get_user_settings(user_id)
            current_reset = user_data.get('progress_resetting', 1)
            new_reset = False if current_reset else True
            await database.set_reset(user_id, new_reset)
            
        elif action == 'conf':
            idx = int(parts[2])
            await database.update_configuration_value(user_id, idx)
            
        user_data = await database.get_user_settings(user_id)
        if user_data is None:
            await interaction.response.send_message(f"Link an account with {command_mention('verify')} to change your settings.", ephemeral=True)
            return
        payload = self.generate_settings_payload(user_data)
        
        route = Route("POST", f"/interactions/{interaction.id}/{interaction.token}/callback")
        try:
            await self.bot.http.request(route, json={"type": 7, "data": payload})
        except Exception as e:
            print(f"Error Settings Edit: {e}")

async def setup(bot):
    await bot.add_cog(SettingsCog(bot))
