import discord
from discord.ext import commands, tasks
import datetime
import asyncio
import time
import database
import api
import metrics
import utils
from config import settings 

class SyncCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.sync_lock = asyncio.Lock()
        self.daily_sync.start()

    def cog_unload(self):
        self.daily_sync.cancel()

    @tasks.loop(time=datetime.time(hour=2, minute=00, tzinfo=datetime.timezone.utc))
    async def daily_sync(self):
        print("[AUTO-SYNC] Starting scheduled leaderboard update...")
        await self.perform_sync()

    async def perform_sync(self, ctx=None):
        if self.sync_lock.locked():
            if ctx:
                await ctx.send("A leaderboard update is already running.")
            return

        async with self.sync_lock:
            try:
                result = await self.sync_accounts(ctx)
            except Exception as error:
                print(f"[SYNC] Update failed ({type(error).__name__})")
                result = 'failed'
                if ctx:
                    await ctx.send("Could not update the leaderboard. Check the bot logs.")
            metrics.syncs.labels(result).inc()
            if result in ('success', 'partial'):
                metrics.last_sync.set_to_current_time()

    async def sync_accounts(self, ctx=None):
        accounts = await database.get_all_tokens()
        total = len(accounts)
        
        if total == 0:
            await database.save_leaderboard_sync([])
            print("[SYNC] Aborted. No accounts in database.")
            if ctx:
                await ctx.send("Sync aborted. Database is empty.")
            return 'empty'

        scores = []
        purged = 0

        log_channel_id = settings['log_channel']
        log_channel = self.bot.get_channel(log_channel_id) if log_channel_id is not None else None
        log_message = None
        
        if log_channel:
            start_embed = discord.Embed(
                title="Leaderboard Sync in Progress...",
                description=f"**Progress:** 0.0%\n**Accounts Scanned:** 0 / {total}",
                color=0x3498db,
                timestamp=discord.utils.utcnow()
            )
            try:
                log_message = await log_channel.send(embed=start_embed)
            except Exception as e:
                print(f"Failed to send start log: {e}")

        last_update_time = time.time()

        for index, account in enumerate(accounts, 1):
            user_id = account['user_id']
            token = account['api_token']
            
            try:
                data = await api.get_user_stats(token)
                
                if data == api.INVALID_TOKEN:
                    if await database.delete_game_account(user_id, token, linked_at=account['time_start']):
                        purged += 1
                elif isinstance(data, dict):
                    total_xp = utils.get_total_points(data['level'], data['experience'])
                    scores.append((
                        token, user_id, account['time_start'], total_xp,
                        int(data.get('playTime', 0)), int(data.get('bossCount', 0)),
                        int(data.get('battleRoyaleWins', 0)), int(data.get('skinsCount', 0)),
                    ))
            except Exception as error:
                print(f"[SYNC] Account update failed ({type(error).__name__})")

            current_time = time.time()
            if current_time - last_update_time >= 60.0:
                if log_message:
                    percentage = round((index / total) * 100, 1)
                    update_embed = discord.Embed(
                        title="Leaderboard Sync in Progress...",
                        description=f"**Progress:** {percentage}%\n**Accounts Scanned:** {index} / {total}",
                        color=0x3498db,
                        timestamp=discord.utils.utcnow()
                    )
                    try:
                        await log_message.edit(embed=update_embed)
                    except Exception as e:
                        print(f"Failed to edit log message: {e}")
                
                last_update_time = current_time

            await asyncio.sleep(1.5)

        updated = len(scores)
        if updated or purged:
            await database.save_leaderboard_sync(scores)
            status_title = "Leaderboard Sync Complete"
            color = 0x43b581
            final_log_msg = f"**Accounts Updated:** {updated}\n**Dead Tokens Purged:** {purged}\n**Unavailable:** {total - updated - purged}\n**Total Scanned:** {total}"
        else:
            status_title = "Leaderboard Sync Failed"
            color = 0xfaa61a
            final_log_msg = f"No data was updated. Old snapshot was kept.\n**Total Scanned:** {total}"
        
        print(f"[SYNC] {status_title}. Updated: {updated}, Purged: {purged}")
        if ctx:
            await ctx.send(f"{status_title}\n{final_log_msg}")

        if log_message:
            final_embed = discord.Embed(
                title=status_title,
                description=final_log_msg,
                color=color,
                timestamp=discord.utils.utcnow()
            )
            final_embed.set_footer(text="Daily Synchronization Report")
            try:
                await log_message.edit(embed=final_embed)
            except Exception as e:
                print(f"Failed to finalize log message: {e}")

        if updated + purged == total:
            return 'success'
        if updated or purged:
            return 'partial'
        return 'failed'

    @commands.command(name='sync', hidden=True)
    @commands.is_owner()
    async def manual_sync(self, ctx):
        message = "Starting manual sync."
        if settings['log_channel'] is not None:
            message += " Check logs channel for progress."
        await ctx.send(message)
        await self.perform_sync(ctx)

    @daily_sync.before_loop
    async def before_sync(self):
        await self.bot.wait_until_ready()

async def setup(bot):
    await bot.add_cog(SyncCog(bot))
