import os
import json
import aiohttp
import aiosqlite
from google import genai
import discord
from discord import app_commands
from discord.ext import commands
from helpers import brand_embed, is_admin, is_staff, send_master_log


class AIRobloxCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        api_key = os.getenv("GEMINI_API_KEY")
        self.client = genai.Client(api_key=api_key) if api_key else None
        self.model_name = "gemini-2.5-flash"

    async def _ask_gemini(self, prompt: str) -> str:
        if not self.client:
            return "Gemini API key is not configured in `.env`."
        resp = await self.client.aio.models.generate_content(model=self.model_name, contents=prompt)
        return (resp.text or "No response.")[:1950]

    @app_commands.command(name="ai", description="Ask the AI chatbot any question")
    async def ai_cmd(self, interaction: discord.Interaction, question: str):
        await interaction.response.defer()
        answer = await self._ask_gemini(question)
        await interaction.followup.send(embed=brand_embed(self.bot, title="🤖 RBLX Uncopylocked AI", description=answer))

    @app_commands.command(name="aistatus", description="[Admin] Test the Gemini AI connection and show model status")
    @is_admin()
    async def aistatus(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        status = "✅ Connected" if self.client else "❌ Missing GEMINI_API_KEY"
        await interaction.followup.send(
            embed=brand_embed(self.bot, title="AI Status", description=f"**Status:** {status}\n**Model:** `{self.model_name}`"),
            ephemeral=True,
        )

    @app_commands.command(name="stopchat", description="[Staff] Toggle the AI auto-reply on/off in the AI chat channel")
    @is_staff()
    async def stopchat(self, interaction: discord.Interaction):
        if interaction.guild_id in self.bot.stopped_aichat:
            self.bot.stopped_aichat.remove(interaction.guild_id)
            state = "enabled"
        else:
            self.bot.stopped_aichat.add(interaction.guild_id)
            state = "disabled"
        await interaction.response.send_message(embed=brand_embed(self.bot, description=f"AI chat channel auto-reply **{state}**."))

    @app_commands.command(name="friendship", description="See your friendship level with the bot (earned by chatting kindly in DMs)")
    async def friendship(self, interaction: discord.Interaction):
        async with aiosqlite.connect(self.bot.db.path) as db:
            async with db.execute("SELECT friendship FROM dm_memory WHERE user_id = ?", (interaction.user.id,)) as cur:
                row = await cur.fetchone()
        pts = row[0] if row else 0
        await interaction.response.send_message(
            embed=brand_embed(self.bot, title="💛 Friendship Level", description=f"Your friendship score with **RBLX Uncopylocked** is **{pts}** points!")
        )

    @app_commands.command(name="forgetme", description="Delete your friendship level and everything the bot remembers from DM chat")
    async def forgetme(self, interaction: discord.Interaction):
        async with aiosqlite.connect(self.bot.db.path) as db:
            await db.execute("DELETE FROM dm_memory WHERE user_id = ?", (interaction.user.id,))
            await db.commit()
        await interaction.response.send_message(embed=brand_embed(self.bot, description="Your DM chat memory and friendship level have been wiped."))

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot:
            return
        if isinstance(message.channel, discord.DMChannel):
            async with aiosqlite.connect(self.bot.db.path) as db:
                async with db.execute("SELECT friendship, history FROM dm_memory WHERE user_id = ?", (message.author.id,)) as cur:
                    row = await cur.fetchone()
                pts = (row[0] if row else 0) + 5
                hist = json.loads(row[1]) if row else []
                hist.append(f"User: {message.content}")
                reply = await self._ask_gemini("\n".join(hist[-10:]))
                hist.append(f"Bot: {reply}")
                await db.execute(
                    "INSERT INTO dm_memory (user_id, friendship, history) VALUES (?, ?, ?) "
                    "ON CONFLICT(user_id) DO UPDATE SET friendship = excluded.friendship, history = excluded.history",
                    (message.author.id, pts, json.dumps(hist[-20:])),
                )
                await db.commit()
            await message.channel.send(reply)
            return

        cfg = await self.bot.db.get_config(message.guild.id)
        if message.channel.id == cfg.get("aichat") and message.guild.id not in self.bot.stopped_aichat:
            async with message.channel.typing():
                reply = await self._ask_gemini(message.content)
                await message.reply(reply)

    @app_commands.command(name="buyvip", description="Opens the VIP subscription & verification portal")
    async def buyvip(self, interaction: discord.Interaction):
        cfg = await self.bot.db.get_config(interaction.guild_id)
        url = cfg.get("vipgamepass_url", "https://www.roblox.com")
        embed = brand_embed(
            self.bot,
            title="💎 RBLX Uncopylocked VIP Portal",
            description=(
                f"1. Purchase the official VIP Gamepass: **[Click Here to Buy VIP]({url})**\n"
                "2. Make sure your Roblox inventory is public.\n"
                "3. Ask an Admin to verify your purchase via `/linkvip` or open an **Aero** ticket!"
            ),
        )
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="linkvip", description="[Admin] Give a member VIP or VIP+ (verifies a Roblox purchase, or grants it manually)")
    @is_admin()
    async def linkvip(self, interaction: discord.Interaction, member: discord.Member, roblox_username: str, tier: str = "VIP", manual: bool = False):
        await interaction.response.defer()
        cfg = await self.bot.db.get_config(interaction.guild_id)
        gp_id = cfg.get("vipgamepass_id")
        verified = manual

        async with aiohttp.ClientSession() as session:
            async with session.post("https://users.roblox.com/v1/usernames/users", json={"usernames": [roblox_username]}) as r:
                data = await r.json()
                users = data.get("data", [])
                if not users:
                    return await interaction.followup.send("Roblox user not found.")
                rbx_id = str(users[0]["id"])

            if not manual and gp_id:
                url = f"https://inventory.roblox.com/v1/users/{rbx_id}/items/GamePass/{gp_id}"
                async with session.get(url) as r:
                    inv = await r.json()
                    verified = bool(inv.get("data"))

        if not verified:
            return await interaction.followup.send(f"❌ **{roblox_username}** does not own Gamepass `{gp_id}` (or inventory is private).")

        role_key = "vipplusrole" if tier.lower() == "vip+" else "viprole"
        role = interaction.guild.get_role(cfg.get(role_key, 0))
        if role:
            await member.add_roles(role)
        await self.bot.db.update_user_stats(interaction.guild_id, member.id, roblox_id=rbx_id, roblox_username=roblox_username)
        await interaction.followup.send(embed=brand_embed(self.bot, description=f"✅ Linked **{roblox_username}** (`{rbx_id}`) to {member.mention} and granted **{tier.upper()}**!"))
        await send_master_log(self.bot, interaction.guild, "modlogs", "VIP Linked", f"**Member:** {member.mention}\n**Roblox:** {roblox_username} (`{rbx_id}`)\n**Tier:** {tier.upper()}")

    @app_commands.command(name="unlinkroblox", description="[Admin] Remove a member's Roblox link so they can verify a different account")
    @is_admin()
    async def unlinkroblox(self, interaction: discord.Interaction, member: discord.Member):
        await self.bot.db.update_user_stats(interaction.guild_id, member.id, roblox_id="", roblox_username="")
        await interaction.response.send_message(embed=brand_embed(self.bot, description=f"Unlinked Roblox account from {member.mention}."))

    @app_commands.command(name="sponsorpanel", description="[Admin] Spawns the sponsor packs panel")
    @is_admin()
    async def sponsorpanel(self, interaction: discord.Interaction):
        embed = brand_embed(
            self.bot,
            title="🚀 Sponsor Packs",
            description=(
                "Boost server growth and get featured in **RBLX Uncopylocked**!\n\n"
                "**🥉 Starter Pack** — `@here` ping + 24h giveaway\n"
                "**🥈 Pro Pack** — `@everyone` ping + 48h giveaway\n"
                "**🥇 Ultra Pack** — `@everyone` ping + pinned channel + 72h giveaway\n\n"
                "Open a **Support** ticket to purchase a sponsor pack."
            ),
        )
        await interaction.channel.send(embed=embed)
        await interaction.response.send_message("Sponsor panel spawned.", ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(AIRobloxCog(bot))
