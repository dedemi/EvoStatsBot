import hashlib
import hmac

import discord
from discord.ext import commands
from discord import app_commands
from discord.http import Route

import api
import database
import utils
from config import EMOJIS, PANEL_IMAGE_URL, emoji_text, settings

class VerificationModal(discord.ui.Modal, title='Link Game Account'):
    token = discord.ui.TextInput(
        label='Enter your API token', 
        style=discord.TextStyle.short,
        required=True
    )
    
    account_name = discord.ui.TextInput(
        label='Nickname (Optional)', 
        style=discord.TextStyle.short,
        required=False,
        max_length=20,
        placeholder="Leave empty for a random name"
    )

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            user_id = interaction.user.id
            api_token = str(self.token).strip()
            custom_name = str(self.account_name).strip() or utils.generate_docker_name()

            if not api_token:
                await interaction.edit_original_response(content=f'{emoji_text("error")} Invalid token.')
                return
            if await database.get_user_by_api(api_token):
                await interaction.edit_original_response(content=f'{emoji_text("error")} This game account is already connected to Discord.')
                return

            user_stats = await api.get_user_stats(api_token)
            if user_stats == api.INVALID_TOKEN:
                await interaction.edit_original_response(content=f'{emoji_text("error")} Invalid token.')
                return
            if not isinstance(user_stats, dict):
                await interaction.edit_original_response(content=f'{emoji_text("error")} EvoWorld statistics are temporarily unavailable. Please try again later.')
                return

            exp = utils.get_total_points(user_stats['level'], user_stats['experience'])
            result = await database.add_to_db(user_id, api_token, exp, custom_name, user_stats)
            if result == 'limit':
                message = f'{emoji_text("error")} You have reached the maximum limit of 3 linked accounts.'
            elif result == 'duplicate':
                message = f'{emoji_text("error")} This game account is already connected to Discord.'
            else:
                safe_name = discord.utils.escape_markdown(discord.utils.escape_mentions(custom_name))
                message = f'{emoji_text("success")} Account **{safe_name}** has been verified!'
            await interaction.edit_original_response(content=message)
        except Exception as error:
            print(f"Account verification failed ({type(error).__name__})")
            await interaction.edit_original_response(content=f'{emoji_text("error")} An error occurred during verification. Please try again.')


class AdminUnverifyView(discord.ui.View):
    def __init__(self, bot, target_user_id: int, accounts: list):
        super().__init__(timeout=120)
        self.bot = bot
        self.target_user_id = target_user_id
        
        for acc in accounts:
            btn = discord.ui.Button(
                style=discord.ButtonStyle.gray, 
                label=acc['name'], 
                emoji=emoji_text("account_button")
            )
            btn.callback = self.make_del_callback(acc['api_token'], acc['name'])
            self.add_item(btn)
            
        all_btn = discord.ui.Button(
            style=discord.ButtonStyle.red,
            label="Unlink ALL Accounts",
            emoji=emoji_text("warning")
        )
        all_btn.callback = self.all_callback
        self.add_item(all_btn)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if await self.bot.is_owner(interaction.user):
            return True
        await interaction.response.send_message("Only the bot owner can use these buttons.", ephemeral=True)
        return False

    def make_del_callback(self, token: str, name: str):
        async def callback(interaction: discord.Interaction):
            await database.delete_game_account(self.target_user_id, token)
            await interaction.response.edit_message(content=f"{emoji_text('success')} Account **{name}** successfully unlinked from user {self.target_user_id}.", view=None)
        return callback

    async def all_callback(self, interaction: discord.Interaction):
        await database.delete_all_users_accounts(self.target_user_id)
        await interaction.response.edit_message(content=f"{emoji_text('success')} All game accounts have been unlinked and profile deleted for user {self.target_user_id}.", view=None)


class VerificationCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    def generate_verify_payload(self):
        inner = []
        
        header_text = "## Link Game Account\nTo get your API token, open this **[EvoWorld Link](https://evoworld.io/api/stats)** in a browser where you are logged into your game account."
        
        inner.append({
            "type": 9,
            "components": [{"type": 10, "content": header_text}],
            "accessory": {
                "type": 11,
                "media": {"url": PANEL_IMAGE_URL}
            }
        })
        inner.append({"type": 14})
        
        inner.append({
            "type": 1,
            "components": [{
                "type": 2, 
                "style": 2, 
                "custom_id": "ver:start", 
                "label": "Proceed", 
                "emoji": EMOJIS["account_button"]
            }]
        })
        
        return {"flags": 32832, "components": [{"type": 17, "accent_color": 0xFFBB74, "components": inner}]}

    @staticmethod
    def account_button_id(user_id: int, account: dict) -> str:
        message = f"{user_id}:{account['time_start']}:{account['api_token']}".encode()
        digest = hmac.new(settings['token'].encode(), message, hashlib.sha256).hexdigest()[:32]
        return f"unv:del:{digest}"

    def generate_unverify_payload(self, accounts, user_id: int):
        inner = []
        
        header_text = "## Unlink Account\nSelect which account you want to unlink from your Discord profile, or unlink them all at once:"
        
        inner.append({
            "type": 9,
            "components": [{"type": 10, "content": header_text}],
            "accessory": {
                "type": 11,
                "media": {"url": PANEL_IMAGE_URL}
            }
        })
        inner.append({"type": 14})
        
        acc_buttons = []
        for acc in accounts:
            acc_buttons.append({
                "type": 2,
                "style": 2,
                "custom_id": self.account_button_id(user_id, acc),
                "label": acc['name'],
                "emoji": EMOJIS["account_button"]
            })
            
        inner.append({"type": 1, "components": acc_buttons})
        
        inner.append({
            "type": 1,
            "components": [{
                "type": 2,
                "style": 4,
                "custom_id": "unv:all",
                "label": "Unlink ALL Accounts",
                "emoji": EMOJIS["warning"]
            }]
        })
        
        return {"flags": 32832, "components": [{"type": 17, "accent_color": 0xFFBB74, "components": inner}]}

    def generate_success_payload(self, message):
        return {
            "flags": 32832, 
            "components": [
                {
                    "type": 17, 
                    "accent_color": 0x57F287, 
                    "components": [{"type": 10, "content": f"### {message}"}]
                }
            ]
        }

    @app_commands.command(name='verify', description='Links your EvoWorld account to your Discord account.')
    @utils.custom_cooldown(1, 60)
    async def verify(self, interaction: discord.Interaction):
        accounts = await database.get_all_game_accounts(interaction.user.id)
        if len(accounts) >= 3:
            await interaction.response.send_message(f"{emoji_text('error')} You have already linked the maximum of 3 accounts. Use `/unverify` to remove one first.", ephemeral=True)
            return

        payload = self.generate_verify_payload()
        route = Route("POST", f"/interactions/{interaction.id}/{interaction.token}/callback")
        try:
            await self.bot.http.request(route, json={"type": 4, "data": payload})
        except Exception as e:
            print(f"Error V2 Verify: {e}")

    @app_commands.command(name='unverify', description='Unlinks an EvoWorld account from your Discord.')
    @utils.custom_cooldown(1, 60)
    async def unverify(self, interaction: discord.Interaction):
        accounts = await database.get_all_game_accounts(interaction.user.id)
        if not accounts:
            await interaction.response.send_message(f"{emoji_text('error')} You don't have any linked accounts.", ephemeral=True)
            return

        payload = self.generate_unverify_payload(accounts, interaction.user.id)
        route = Route("POST", f"/interactions/{interaction.id}/{interaction.token}/callback")
        try:
            await self.bot.http.request(route, json={"type": 4, "data": payload})
        except Exception as e:
            print(f"Error V2 Unverify: {e}")

    @commands.command(name='force_unverify', hidden=True)
    @commands.is_owner()
    async def force_unverify(self, ctx, target_user_id: int):
        accounts = await database.get_all_game_accounts(target_user_id)
        if not accounts:
            await ctx.send(f"{emoji_text('error')} User ID {target_user_id} has no linked accounts.")
            return
            
        view = AdminUnverifyView(self.bot, target_user_id, accounts)
        await ctx.send(f"## Unlink Account for {target_user_id}\nSelect which account you want to unlink:", view=view)

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction):
        if interaction.type != discord.InteractionType.component:
            return

        custom_id = interaction.data.get('custom_id', '')

        if custom_id == 'ver:start':
            await interaction.response.send_modal(VerificationModal())
            return
            
        if custom_id.startswith('unv:'):
            action = custom_id.split(':', 2)[1]
            
            if action == 'del':
                user_id = interaction.user.id
                accounts = await database.get_all_game_accounts(user_id)
                account = next(
                    (acc for acc in accounts if hmac.compare_digest(custom_id, self.account_button_id(user_id, acc))),
                    None,
                )
                if account is None or not await database.delete_game_account(
                    user_id, account['api_token'], linked_at=account['time_start']
                ):
                    await interaction.response.send_message("This account is no longer linked to you.", ephemeral=True)
                    return
                
                success_data = self.generate_success_payload(f"{emoji_text('success')} Account successfully unlinked.")
                route = Route("POST", f"/interactions/{interaction.id}/{interaction.token}/callback")
                await self.bot.http.request(route, json={"type": 7, "data": success_data})
                
            elif action == 'all':
                await database.delete_all_users_accounts(interaction.user.id)
                
                success_data = self.generate_success_payload(f"{emoji_text('success')} All game accounts have been unlinked and your profile was deleted.")
                route = Route("POST", f"/interactions/{interaction.id}/{interaction.token}/callback")
                await self.bot.http.request(route, json={"type": 7, "data": success_data})

async def setup(bot):
    await bot.add_cog(VerificationCog(bot))
