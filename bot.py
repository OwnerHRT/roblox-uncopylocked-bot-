import os
import asyncio
import discord
from discord.ext import commands
from dotenv import load_dotenv
from database import Database

load_dotenv()

COGS = [
    "cogs.config_logs",
    "cogs.moderation",
    "cogs.security",
    "cogs.tickets_apps",
    "cogs.giveaways",
    "cogs.community",
    "cogs.levels_stats",
    "cogs.ai_roblox",
    "cogs.fun_utils",
]


class RBLXUncopylockedBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.all()
        super().__init__(command_prefix="!", intents=intents)
        self.db = Database()
        self.sniped_messages = {}
        self.edited_messages = {}
        self.afk_users = {}
        self.stopped_tickets = set()
        self.stopped_aichat = set()

    async def setup_hook(self):
        await self.db.init()
        for cog in COGS:
            await self.load_extension(cog)
        synced = await self.tree.sync()
        print(f"Synced {len(synced)} slash commands for {self.user}.")

    async def on_ready(self):
        await self.change_presence(
            activity=discord.Activity(
                type=discord.ActivityType.watching,
                name="RBLX Uncopylocked | /help",
            )
        )
        print(f"Logged in as {self.user} (ID: {self.user.id})")


async def main():
    bot = RBLXUncopylockedBot()
    token = os.getenv("DISCORD_TOKEN")
    if not token:
        raise RuntimeError("Missing DISCORD_TOKEN in .env")
    async with bot:
        await bot.start(token)


if __name__ == "__main__":
    asyncio.run(main())
