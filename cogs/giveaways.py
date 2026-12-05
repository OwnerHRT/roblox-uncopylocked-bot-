import json
import time
import random
import datetime
import aiosqlite
import discord
from discord import app_commands
from discord.ext import commands, tasks
from helpers import brand_embed, is_staff, parse_duration, send_master_log


class GiveawayView(discord.ui.View):
    def __init__(self, bot: commands.Bot, entrants_count: int = 0, ended: bool = False):
        super().__init__(timeout=None)
        self.bot = bot
        self.join_btn.label = str(entrants_count)
        self.join_btn.disabled = ended

    @discord.ui.button(emoji="🎉", label="0", style=discord.ButtonStyle.secondary, custom_id="gw_join")
    async def join_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        async with aiosqlite.connect(self.bot.db.path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM giveaways WHERE message_id = ?", (interaction.message.id,)) as cur:
                row = await cur.fetchone()
            if not row or row["ended"]:
                return await interaction.response.send_message("This giveaway has ended.", ephemeral=True)

            entrants = json.loads(row["entrants"])
            if interaction.user.id in entrants:
                entrants.remove(interaction.user.id)
                reply = "You left the giveaway."
            else:
                entrants.append(interaction.user.id)
                reply = "🎉 You entered the giveaway!"

            await db.execute("UPDATE giveaways SET entrants = ? WHERE message_id = ?", (json.dumps(entrants), interaction.message.id))
            await db.commit()

        button.label = str(len(entrants))
        embed = interaction.message.embeds[0]
        lines = embed.description.splitlines()
        for idx, line in enumerate(lines):
            if line.startswith("**Entries:**"):
                lines[idx] = f"**Entries:** {len(entrants)}"
        embed.description = "\n".join(lines)

        await interaction.message.edit(embed=embed, view=self)
        await interaction.response.send_message(reply, ephemeral=True)

    @discord.ui.button(emoji="👤", label="Participants", style=discord.ButtonStyle.secondary, custom_id="gw_participants")
    async def participants_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        async with aiosqlite.connect(self.bot.db.path) as db:
            async with db.execute("SELECT entrants FROM giveaways WHERE message_id = ?", (interaction.message.id,)) as cur:
                row = await cur.fetchone()
        entrants = json.loads(row[0]) if row else []
        preview = ", ".join(f"<@{uid}>" for uid in entrants[:40]) or "No participants yet."
        await interaction.response.send_message(f"**Participants ({len(entrants)}):**\n{preview}", ephemeral=True)


class GiveawaysCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.gw_loop.start()

    def cog_unload(self):
        self.gw_loop.cancel()

    async def cog_load(self):
        self.bot.add_view(GiveawayView(self.bot))

    async def _finish_giveaway(self, row: aiosqlite.Row):
        guild = self.bot.get_guild(row["guild_id"])
        if not guild:
            return
        channel = guild.get_channel(row["channel_id"])
        entrants = json.loads(row["entrants"])
        winners_count = min(row["winners_count"], len(entrants))
        winners = random.sample(entrants, winners_count) if winners_count > 0 else []
        winner_mentions = ", ".join(f"<@{w}>" for w in winners) or "No valid entrants"

        async with aiosqlite.connect(self.bot.db.path) as db:
            await db.execute(
                "UPDATE giveaways SET ended = 1, winner_ids = ? WHERE message_id = ?",
                (json.dumps(winners), row["message_id"]),
            )
            await db.commit()

        if isinstance(channel, discord.TextChannel):
            try:
                msg = await channel.fetch_message(row["message_id"])
                card = discord.Embed(
                    title=f"🔒 {row['prize']}",
                    description=(
                        f"🎉 Congratulations {winner_mentions}! 🎉\n"
                        f"**Winners:** {row['winners_count']}\n"
                        f"**Hosted by:** <@{row['host_id']}>\n"
                        f"**Entries:** {len(entrants)}"
                    ),
                    color=0x2B2D31,
                    timestamp=discord.utils.utcnow(),
                )
                card.set_footer(text="Ended at")
                await msg.edit(embed=card, view=GiveawayView(self.bot, len(entrants), ended=True))

                announce = brand_embed(
                    self.bot,
                    title="🎉 Giveaway Ended!",
                    description=(
                        f"**Prize:** {row['prize']}\n"
                        f"**Winner(s):** {winner_mentions}\n\n"
                        "Congratulations! Please contact the host to claim your prize."
                    ),
                )
                await channel.send(content=winner_mentions if winners else None, embed=announce)
            except Exception:
                pass

        await send_master_log(
            self.bot, guild, "modlogs", "Giveaway Ended",
            f"**Prize:** {row['prize']}\n**Winner(s):** {winner_mentions}\n**Entries:** {len(entrants)}",
        )

    @tasks.loop(seconds=15)
    async def gw_loop(self):
        now = int(time.time())
        async with aiosqlite.connect(self.bot.db.path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM giveaways WHERE ended = 0 AND end_ts <= ?", (now,)) as cur:
                rows = await cur.fetchall()
        for row in rows:
            await self._finish_giveaway(row)

    @gw_loop.before_loop
    async def before_gw(self):
        await self.bot.wait_until_ready()

    gw_group = app_commands.Group(name="giveaway", description="Manage server giveaways")

    @gw_group.command(name="create", description="Create a giveaway")
    @is_staff()
    async def gw_create(self, interaction: discord.Interaction, duration: str, winners: int, prize: str):
        secs = parse_duration(duration)
        if not secs:
            return await interaction.response.send_message("Invalid duration (use `10m`, `2h`, `1d`).", ephemeral=True)
        end_ts = int(time.time()) + secs

        embed = discord.Embed(
            title=f"🔒 {prize}",
            description=(
                f"Click 🎉 to enter!\n"
                f"**Winners:** {winners}\n"
                f"**Hosted by:** {interaction.user.mention}\n"
                f"**Entries:** 0\n"
                f"**Ends:** <t:{end_ts}:R>"
            ),
            color=0x2B2D31,
            timestamp=datetime.datetime.fromtimestamp(end_ts, tz=datetime.timezone.utc),
        )
        embed.set_footer(text="Ends at")
        await interaction.response.send_message("Giveaway created!", ephemeral=True)
        msg = await interaction.channel.send(embed=embed, view=GiveawayView(self.bot, 0, False))

        async with aiosqlite.connect(self.bot.db.path) as db:
            await db.execute(
                "INSERT INTO giveaways (message_id, guild_id, channel_id, host_id, prize, winners_count, end_ts) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (msg.id, interaction.guild_id, interaction.channel_id, interaction.user.id, prize, winners, end_ts),
            )
            await db.commit()

    @gw_group.command(name="end", description="[Staff] End a giveaway early and draw winners now")
    @is_staff()
    async def gw_end(self, interaction: discord.Interaction, message_id: str):
        async with aiosqlite.connect(self.bot.db.path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM giveaways WHERE message_id = ?", (int(message_id),)) as cur:
                row = await cur.fetchone()
        if not row:
            return await interaction.response.send_message("Giveaway not found.", ephemeral=True)
        await self._finish_giveaway(row)
        await interaction.response.send_message("Giveaway ended early!", ephemeral=True)

    @gw_group.command(name="list", description="[Staff] List all currently active giveaways")
    @is_staff()
    async def gw_list(self, interaction: discord.Interaction):
        async with aiosqlite.connect(self.bot.db.path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM giveaways WHERE guild_id = ? AND ended = 0", (interaction.guild_id,)) as cur:
                rows = await cur.fetchall()
        desc = "\n".join(f"**{r['prize']}** (`{r['message_id']}`) — Ends <t:{r['end_ts']}:R>" for r in rows) or "No active giveaways."
        await interaction.response.send_message(embed=brand_embed(self.bot, title="Active Giveaways", description=desc))

    @gw_group.command(name="reroll", description="[Staff] Reroll a new winner for an ended giveaway")
    @is_staff()
    async def gw_reroll(self, interaction: discord.Interaction, message_id: str):
        async with aiosqlite.connect(self.bot.db.path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM giveaways WHERE message_id = ?", (int(message_id),)) as cur:
                row = await cur.fetchone()
        if not row:
            return await interaction.response.send_message("Giveaway not found.", ephemeral=True)
        entrants = json.loads(row["entrants"])
        if not entrants:
            return await interaction.response.send_message("No entrants to reroll.", ephemeral=True)
        winner = random.choice(entrants)
        await interaction.response.send_message(f"🎉 New winner for **{row['prize']}**: <@{winner}>!")


async def setup(bot: commands.Bot):
    await bot.add_cog(GiveawaysCog(bot))
