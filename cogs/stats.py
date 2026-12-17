import time
import discord
from discord.ext import commands
from discord import app_commands

import api
import database
import utils
from config import emoji_text

def stats_embed_generation(user_stats: dict, user: discord.User):
    playtime = user_stats.get('playTime', 0)
    playtime_display = f"{playtime//1440} days, {(playtime % 1440)//60} hours and {(playtime % 60)} minutes"
    
    current_xp = int(utils.get_total_points(int(user_stats.get('level', 1)), user_stats.get('experience', 0)))
    xp_left = utils.get_total_points(user_stats.get('level') + 1, 0) - current_xp

    embed = discord.Embed(color=utils.lvl_color(int(user_stats.get('level', 1))))
    
    avatar_url = user.display_avatar.url if user.display_avatar else None
    embed.set_author(name=f'{user.name}', icon_url=avatar_url)
    
    if xp_left / 1000000 <= 1:
        embed.add_field(name="Account level", value=f"{emoji_text('level')} {user_stats.get('level')} | {xp_left // 1000}k -> {user_stats.get('level') + 1}", inline=True)
    else:
        embed.add_field(name="Level", value=f"{emoji_text('level')} {user_stats.get('level')} | {xp_left // 1000000}M -> {user_stats.get('level') + 1} | {round(user_stats.get('experiencePercents', 0), 1)}%", inline=True)
    
    embed.add_field(name="Account Creation Date", value=f"{emoji_text('calendar')} {user_stats.get('createDate')}", inline=True)
    embed.add_field(name="Demonic Angels defeated", value=f"{emoji_text('boss')} {user_stats.get('bossCount')}", inline=True)
    embed.add_field(name="Total experience", value=f"{emoji_text('experience')} {utils.add_delimiter(int(current_xp))}", inline=True)
    embed.add_field(name="Skins Quantity", value=f"{emoji_text('skin')} {user_stats.get('skinsCount')}", inline=True)
    embed.add_field(name="Battle Royale Wins", value=f"{emoji_text('battle_royale')} {user_stats.get('battleRoyaleWins')}", inline=True)
    embed.add_field(name="Playtime", value=f"{emoji_text('playtime')} {playtime_display}", inline=True)
    embed.add_field(name="Gems Found", value=f"{emoji_text('gem')} {user_stats.get('gemsFound')}", inline=True)
    embed.add_field(name="Total Quests Done", value=f"{emoji_text('gift')} {user_stats.get('questsDone')}", inline=True)
    
    return embed


async def handle_profile(interaction: discord.Interaction, account: dict, target_user: discord.User, is_button=False, show_footer=False):
    api_token = account['api_token']
    
    try:
        user_api_info = await api.get_user_stats(api_token)
        if not isinstance(user_api_info, dict):
            raise Exception("Invalid API response")
    except Exception:
        msg = "Failed to fetch data. Your API token might be inactive. Try relinking your account."
        if is_button:
            await interaction.edit_original_response(content=msg, embed=None, view=None)
        else:
            await interaction.followup.send(msg, ephemeral=True)
        return
    
    embed = stats_embed_generation(user_api_info, target_user)
    
    if show_footer:
        embed.set_footer(text=f"Account: {account['name']}")
    
    if is_button:
        await interaction.edit_original_response(content=None, embed=embed, view=None)
    else:
        await interaction.followup.send(embed=embed)


async def handle_progress(interaction: discord.Interaction, account: dict, user_info: dict, is_button=False, show_footer=False):
    api_token = account['api_token']
    
    try:
        user_stats = await api.get_user_stats(api_token)
        if not isinstance(user_stats, dict):
            raise Exception("Invalid API response")
    except Exception:
        msg = "Failed to fetch data. Your API token might be inactive. Try relinking your account."
        if is_button:
            await interaction.edit_original_response(content=msg, embed=None, view=None)
        else:
            await interaction.followup.send(msg, ephemeral=True)
        return

    old_xp = account.get('xp', 0)
    old_progress = account.get('progress') or {}
    current_xp = utils.get_total_points(user_stats['level'], user_stats['experience'])
    previous_time = account.get('time_progress')

    if database.needs_progress_baseline(account):
        saved = await database.update_account_progress(account, current_xp, user_stats)
        if saved:
            message = "Saved your current stats as the starting point. Future checks will show progress from here."
        else:
            message = "Your progress has changed. Run `/progress` again to see the latest result."
        if is_button:
            await interaction.edit_original_response(content=message, embed=None, view=None)
        else:
            await interaction.followup.send(message, ephemeral=True)
        return

    now = time.time()
    interval = now - (previous_time if previous_time is not None else now)
    config = user_info.get('configuration') or {}

    progress_lines = {
        'point': f"-> acquired **`{utils.add_delimiter(max(current_xp - old_xp, 0))}`** points{emoji_text('experience')}\n",
        'time': f"-> played for **`{user_stats.get('playTime', 0) - old_progress.get('time', 0)}`** minutes{emoji_text('playtime')}\n",
        'boss': f"-> killed **`{user_stats.get('bossCount', 0) - old_progress.get('boss', 0)}`** bosses{emoji_text('boss')}\n",
        'quest': f"-> completed **`{user_stats.get('questsDone', 0) - old_progress.get('quest', 0)}`** quests{emoji_text('quest')}\n",
        'gem': f"-> found **`{user_stats.get('gemsFound', 0) - old_progress.get('gem', 0)}`** gems{emoji_text('gem')}\n",
        'skin': f"-> bought **`{max(user_stats.get('skinsCount', 0) - old_progress.get('skin', 0), 0)}`** skins{emoji_text('progress_skin')}\n",
        'br': f"-> won **`{user_stats.get('battleRoyaleWins', 0) - old_progress.get('br', 0)}`** battle royales{emoji_text('battle_royale')}\n"
    }

    message_body = ""
    for key, text_line in progress_lines.items():
        if config.get(key):
            message_body += text_line
            
    if config.get('point') and message_body:
        xp_next = int((user_stats.get('experienceNextLevel', 100) / 100) * (100 - user_stats.get('experiencePercents', 0)))
        message_body += f"To the next level ({user_stats.get('level', 0) + 1}) left **`{utils.add_delimiter(xp_next)}`** points."

    if not message_body:
        message_body = "did a lot of interesting things, but I won’t tell you which ones specifically ;)"

    embed = discord.Embed(color=0xFFBB74)
    embed.add_field(name=f"In last **{utils.parse_duration(interval)}** you have:", value=message_body)
    
    if show_footer:
        embed.set_footer(text=f"Account: {account['name']}")
    
    if user_info.get('progress_resetting', True):
        if not await database.update_account_progress(account, current_xp, user_stats):
            message = "Your progress has changed. Run `/progress` again to see the latest result."
            if is_button:
                await interaction.edit_original_response(content=message, embed=None, view=None)
            else:
                await interaction.followup.send(message, ephemeral=True)
            return

    if is_button:
        await interaction.edit_original_response(content=None, embed=embed, view=None)
    else:
        await interaction.followup.send(embed=embed)


class AccountButton(discord.ui.Button):
    def __init__(self, account, action, target_user, interaction_user_id, user_info=None):
        super().__init__(label=account['name'], style=discord.ButtonStyle.gray, emoji=emoji_text("account_button"))
        self.account = account
        self.action = action
        self.target_user = target_user
        self.interaction_user_id = interaction_user_id
        self.user_info = user_info

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.interaction_user_id:
            await interaction.response.send_message("This menu is not for you!", ephemeral=True)
            return

        await interaction.response.defer()
        
        self.view.stop()
        
        if self.action == 'profile':
            await handle_profile(interaction, self.account, self.target_user, is_button=True, show_footer=True)
        elif self.action == 'progress':
            await handle_progress(interaction, self.account, self.user_info, is_button=True, show_footer=True)

class AccountSelectView(discord.ui.View):
    def __init__(self, accounts, action, target_user, interaction_user_id, user_info=None):
        super().__init__(timeout=120)
        for acc in accounts:
            self.add_item(AccountButton(acc, action, target_user, interaction_user_id, user_info))

    async def on_timeout(self):
        for child in self.children:
            child.disabled = True
        try:
            if hasattr(self, 'last_interaction'):
                await self.last_interaction.edit_original_response(view=self)
        except Exception:
            pass


class StatsCog(commands.Cog):
    @app_commands.command(name='profile', description='Displays the in-game stats for you or another user.')
    @utils.custom_cooldown(5, 60)
    async def profile(self, interaction: discord.Interaction, user: discord.User = None):
        target_user = user or interaction.user
        
        user_settings = await database.get_user_settings(target_user.id)
        if not user_settings:
            if target_user.id == interaction.user.id:
                await interaction.response.send_message(utils.verification_required_message(), ephemeral=True)
            else:
                await interaction.response.send_message('This user has not linked their EvoWorld account yet.', ephemeral=True)
            return

        if target_user.id != interaction.user.id and user_settings.get('mode') == 'private':
            await interaction.response.send_message("This user's profile is set to Private.", ephemeral=True)
            return

        accounts = await database.get_all_game_accounts(target_user.id)
        
        if len(accounts) == 0:
             await interaction.response.send_message("No game accounts found.", ephemeral=True)
             return
             
        elif len(accounts) == 1:
            await interaction.response.defer(ephemeral=False)
            await handle_profile(interaction, accounts[0], target_user, show_footer=False)
        else:
            view = AccountSelectView(accounts, action='profile', target_user=target_user, interaction_user_id=interaction.user.id)
            await interaction.response.send_message(f"**{target_user.name}** has multiple accounts. Select one to view:", view=view)
            view.last_interaction = interaction


    @app_commands.command(name='progress', description='Shows your gaming progress since your last check.')
    @utils.custom_cooldown(1, 120)
    async def progress(self, interaction: discord.Interaction):
        user_info = await database.get_user_settings(interaction.user.id)
        if not user_info:
            await interaction.response.send_message(utils.verification_required_message(), ephemeral=True)
            return

        accounts = await database.get_all_game_accounts(interaction.user.id)
        
        if len(accounts) == 0:
            await interaction.response.send_message("No game accounts found.", ephemeral=True)
            return
            
        elif len(accounts) == 1:
            await interaction.response.defer(ephemeral=False)
            await handle_progress(interaction, accounts[0], user_info, show_footer=False)
        else:
            view = AccountSelectView(accounts, action='progress', target_user=interaction.user, interaction_user_id=interaction.user.id, user_info=user_info)
            await interaction.response.send_message("You have multiple accounts. Select one to view progress:", view=view)
            view.last_interaction = interaction

async def setup(bot):
    await bot.add_cog(StatsCog())
