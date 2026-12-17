import os
import discord
from discord.ext import commands, tasks
import asyncpg
from config import COMMAND_IDS, settings
import sys
import asyncio
import database
import metrics
from prometheus_client import start_http_server

class Bot(commands.Bot):
    def __init__(self):
        self.db_pool = None
        
        super().__init__(
            command_prefix='(', 
            intents=discord.Intents.default(),
            owner_id=settings.get('owner_id') 
        )

    async def setup_hook(self):
        db_url = os.getenv("DATABASE_URL")
        print("Connecting to PostgreSQL...")
        for attempt in range(1, 6):
            pool = None
            try:
                pool = await asyncpg.create_pool(db_url, min_size=1, max_size=5, timeout=5, command_timeout=30)
                await database.init_db(pool, grafana_password=os.getenv("GRAFANA_ACTIVITY_PASSWORD"))
            except Exception as error:
                if pool is not None:
                    await pool.close()
                print(f"Database setup failed ({type(error).__name__}, attempt {attempt}/5)")
                if attempt < 5:
                    await asyncio.sleep(3)
            else:
                self.db_pool = pool
                print("Connected to PostgreSQL and initialized tables.")
                break
        else:
            sys.exit("Could not initialize PostgreSQL after 5 attempts.")

        for filename in os.listdir('./cogs'):
            if filename.endswith('.py'):
                try:
                    await self.load_extension(f'cogs.{filename[:-3]}')
                    print(f'Loaded cog: {filename}')
                except Exception as e:
                    print(f'Failed to load cog {filename}: {e}')
                    
        try:
            synced_commands = await self.tree.sync()
            COMMAND_IDS.update({command.name: command.id for command in synced_commands})
            print(f'Synced slash commands for {self.user}.')
        except Exception as e:
            print(f'Error syncing slash commands: {e}')

        self.tree.on_error = self.on_app_command_error
        self.prune_user_activity.start()

    async def close(self):
        self.prune_user_activity.cancel()
        await super().close()
        if self.db_pool:
            await self.db_pool.close()
        metrics.discord_connected.set(0)

    async def on_ready(self):
        metrics.discord_connected.set(1)
        print(f'{self.user} has connected to Discord!')
        await self.change_presence(status=discord.Status.idle)

    async def on_disconnect(self):
        metrics.discord_connected.set(0)

    async def on_resumed(self):
        metrics.discord_connected.set(1)

    async def on_interaction(self, interaction: discord.Interaction):
        if interaction.type == discord.InteractionType.application_command:
            command_name = interaction.data.get('name', 'unknown') if interaction.data else "unknown"
            metrics.commands.labels(command_name).inc()
            try:
                await database.record_user_activity(interaction.user.id, interaction.created_at)
            except (asyncpg.PostgresError, asyncpg.InterfaceError, OSError) as error:
                print(f"Could not record Discord activity ({type(error).__name__})")

    @tasks.loop(hours=1)
    async def prune_user_activity(self):
        try:
            await database.prune_old_user_activity()
        except (asyncpg.PostgresError, asyncpg.InterfaceError, OSError) as error:
            print(f"Could not prune old Discord activity ({type(error).__name__})")

    async def on_command_error(self, ctx, error):
        if isinstance(error, commands.CommandNotFound):
            pass 
        elif isinstance(error, commands.MissingPermissions):
            await ctx.send('Missing permissions for this command', delete_after=5)
        elif isinstance(error, commands.CommandOnCooldown):
            await ctx.send(f'You are on cooldown. Try again in {int(error.retry_after)}s', delete_after=5)
        elif isinstance(error, commands.NotOwner):
            pass
        else:
            await ctx.send(f'Error: {error}', delete_after=10)

    async def on_app_command_error(self, interaction: discord.Interaction, error: discord.app_commands.AppCommandError):
        if isinstance(error, discord.app_commands.CommandOnCooldown):
            metrics.command_errors.labels('cooldown').inc()
            if not interaction.response.is_done():
                await interaction.response.send_message(f'You are on cooldown. Please try again in **{int(error.retry_after)}s**.', ephemeral=True)
        else:
            metrics.command_errors.labels('unexpected').inc()
            print(f"Application command failed ({type(error).__name__})")
            if not interaction.response.is_done():
                await interaction.response.send_message("An unexpected error occurred while running the command.", ephemeral=True)

bot = Bot()

if __name__ == '__main__':
    if not settings['token']:
        sys.exit("DISCORD_TOKEN is required.")
    start_http_server(9100)
    bot.run(settings['token'])
