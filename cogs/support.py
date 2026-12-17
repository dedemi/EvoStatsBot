import discord
from discord.ext import commands
from discord import app_commands
from discord.http import Route
from config import PANEL_IMAGE_URL, command_mention, emoji_text, settings

class SupportModal(discord.ui.Modal, title='Contact Support'):
    text = discord.ui.TextInput(
        label='Describe your issue or question:', 
        style=discord.TextStyle.long,
        placeholder="Enter your message here...",
        required=True
    )

    async def on_submit(self, interaction: discord.Interaction):
        channel_id = settings['support_channel']
        channel = interaction.client.get_channel(channel_id) if channel_id is not None else None
        
        if not channel:
            await interaction.response.send_message('Support channel is not configured correctly.', ephemeral=True)
            return

        thread_name = f"{interaction.user.name} ({interaction.user.id})"
        thread = discord.utils.get(channel.threads, name=thread_name)
        
        if not thread:
            thread = await channel.create_thread(name=thread_name)
            
        role_id = settings['support_role']
        message = f'{self.text.value} | <@&{role_id}>' if role_id is not None else self.text.value
        await thread.send(message)
        
        await interaction.response.send_message(
            'Thank you for your request!\n*Note: Ensure your Direct Messages (DMs) are open so we can reply to you.*',
            ephemeral=True
        )

class SupportCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.id == self.bot.user.id:
            return

        bot_mention = f'<@{self.bot.user.id}>'
        reply_text = message.content.replace(bot_mention, '').strip()
        
        if not reply_text:
            return

        channel_id = settings['support_channel']
        
        if channel_id is None or not isinstance(message.channel, discord.Thread) or message.channel.parent_id != channel_id:
            return

        try:
            user_id = int(message.channel.name.rsplit('(', 1)[-1].strip(')'))
            user = await self.bot.fetch_user(user_id)
            await user.send(reply_text)
        except Exception as error:
            status = "error"
            print(f"Support reply delivery failed ({type(error).__name__})")
        else:
            status = "success"

        try:
            await message.add_reaction(emoji_text(status))
        except discord.HTTPException as error:
            print(f"Could not add support delivery reaction ({type(error).__name__})")

    @app_commands.command(name='help', description='Shows a list of all available commands.')
    async def help_cmd(self, interaction: discord.Interaction):
        commands_info = [
            ("verify", "Links your EvoWorld account to your Discord account (up to 3)."),
            ("unverify", "Unlinks an EvoWorld account from your Discord."),
            ("profile", "Displays the in-game stats for you or another user."),
            ("progress", "Shows your gaming progress since your last check."),
            ("leaderboard", "Displays global rankings (private profiles use *italicized* random pseudonyms)."),
            ("settings", "Customizes your bot preferences and privacy mode."),
            ("support", "Sends a message directly to the bot developers."),
            ("help", "Shows this list of available commands.")
        ]
        
        inner_components = []
        
        inner_components.append({
            "type": 9, 
            "components": [{
                "type": 10, 
                "content": "## Available commands:\nManage your EvoWorld stats, track your progress, and explore global rankings. Click on any command below to use it!"
            }],
            "accessory": {
                "type": 11,
                "media": {"url": PANEL_IMAGE_URL}
            }
        })
        
        inner_components.append({"type": 14})
        
        for name, value in commands_info:
            mention = command_mention(name)
            inner_components.append({"type": 10, "content": f"{mention}\n{value}"})
            inner_components.append({"type": 14})
            
        inner_components.append({"type": 10, "content": "-# Developed by lademi and perost, all arts made by pixarra0"})
        
        payload = {
            "flags": 32768, 
            "components": [
                {
                    "type": 17, 
                    "accent_color": 0xFFBB74, 
                    "components": inner_components
                }
            ]
        }
        
        route = Route("POST", f"/interactions/{interaction.id}/{interaction.token}/callback")
        try:
            await self.bot.http.request(route, json={"type": 4, "data": payload})
        except Exception as e:
            print(f"Error V2: {e}")

    @app_commands.command(name='support', description='Sends a message directly to the bot developers.')
    async def support(self, interaction: discord.Interaction):
        await interaction.response.send_modal(SupportModal())

async def setup(bot):
    await bot.add_cog(SupportCog(bot))
