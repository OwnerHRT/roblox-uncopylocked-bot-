import io
import os
import aiohttp
import aiosqlite
from PIL import Image, ImageDraw, ImageFont
import discord
from discord import app_commands
from discord.ext import commands
from helpers import brand_embed, BRAND_COLOR

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
    "arialbd.ttf",
]


def _load_font(size: int) -> ImageFont.ImageFont:
    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                pass
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


async def build_levelup_card(avatar_url: str, prev_lvl: int, new_lvl: int) -> io.BytesIO:
    width, height = 440, 136
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Carte sombre avec bordure violette assortie au thème Uncopylockers
    draw.rounded_rectangle(
        (0, 0, width - 1, height - 1),
        radius=26,
        fill=(24, 18, 38, 255),
        outline=(124, 58, 237, 255),
        width=3,
    )

    async with aiohttp.ClientSession() as session:
        async with session.get(avatar_url) as resp:
            avatar_bytes = await resp.read()

    av_size = 96
    av = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA").resize((av_size, av_size))
    mask = Image.new("L", (av_size, av_size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, av_size, av_size), fill=255)
    img.paste(av, (20, 20), mask)

    font_title = _load_font(34)
    font_lvl = _load_font(28)

    title_text = "Level-up!"
    lvl_text = f"{prev_lvl}  ->  {new_lvl}"

    draw.text((134, 24), title_text, fill=(255, 255, 255, 255), font=font_title)
    draw.text((134, 74), lvl_text, fill=(196, 181, 253, 255), font=font_lvl)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf


class LevelsStatsCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.invite_cache = {}

    @commands.Cog.listener()
    async def on_ready(self):
        for g in self.bot.guilds:
            try:
                self.invite_cache[g.id] = {inv.code: inv.uses for inv in await g.invites()}
            except Exception:
                pass

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        try:
            new_invites = await member.guild.invites()
            old_map = self.invite_cache.get(member.guild.id, {})
            for inv in new_invites:
                if inv.uses > old_map.get(inv.code, 0) and inv.inviter:
                    stats = await self.bot.db.get_user_stats(member.guild.id, inv.inviter.id)
                    await self.bot.db.update_user_stats(
                        member.guild.id,
                        inv.inviter.id,
                        invites=stats["invites"] + 1,
                    )
                    break
            self.invite_cache[member.guild.id] = {inv.code: inv.uses for inv in new_invites}
        except Exception:
            pass

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if not message.guild or message.author.bot:
            return
        stats = await self.bot.db.get_user_stats(message.guild.id, message.author.id)
        new_xp = stats["xp"] + 15
        old_lvl = stats["level"]
        new_lvl = int((new_xp / 100) ** 0.5)

        await self.bot.db.update_user_stats(
            message.guild.id,
            message.author.id,
            xp=new_xp,
            level=new_lvl,
            msg_daily=stats["msg_daily"] + 1,
            msg_weekly=stats["msg_weekly"] + 1,
            msg_monthly=stats["msg_monthly"] + 1,
            msg_total=stats["msg_total"] + 1,
        )

        if new_lvl > old_lvl:
            card_buf = await build_levelup_card(message.author.display_avatar.url, old_lvl, new_lvl)
            await message.channel.send(
                content=f"Hey You {message.author.mention} !!! Just reached level **{new_lvl}**. GG!",
                file=discord.File(card_buf, filename="levelup.png"),
            )

    @app_commands.command(name="messages", description="See how many messages a user has sent daily/weekly/monthly/all-time")
    async def messages_cmd(self, interaction: discord.Interaction, member: discord.Member | None = None):
        target = member or interaction.user
        s = await self.bot.db.get_user_stats(interaction.guild_id, target.id)
        desc = (
            f"**Daily:** {s['msg_daily']}\n"
            f"**Weekly:** {s['msg_weekly']}\n"
            f"**Monthly:** {s['msg_monthly']}\n"
            f"**All-Time:** {s['msg_total']}"
        )
        await interaction.response.send_message(
            embed=brand_embed(self.bot, title=f"Messages — {target.display_name}", description=desc, color=BRAND_COLOR)
        )

    @app_commands.command(name="msgleaderboard", description="See the top message senders in the server")
    async def msgleaderboard(self, interaction: discord.Interaction):
        async with aiosqlite.connect(self.bot.db.path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT user_id, msg_total FROM user_stats WHERE guild_id = ? ORDER BY msg_total DESC LIMIT 10",
                (interaction.guild_id,),
            ) as cur:
                rows = await cur.fetchall()
        desc = "\n".join(f"**#{i+1}** <@{r['user_id']}> — `{r['msg_total']}` messages" for i, r in enumerate(rows)) or "No data yet."
        await interaction.response.send_message(
            embed=brand_embed(self.bot, title="🏆 Message Leaderboard", description=desc, color=BRAND_COLOR)
        )

    @app_commands.command(name="invites", description="Check how many people someone has invited")
    async def invites_cmd(self, interaction: discord.Interaction, member: discord.Member | None = None):
        target = member or interaction.user
        s = await self.bot.db.get_user_stats(interaction.guild_id, target.id)
        await interaction.response.send_message(
            embed=brand_embed(
                self.bot,
                title=f"Invites — {target.display_name}",
                description=f"{target.mention} has invited **{s['invites']}** member(s).",
                color=BRAND_COLOR,
            )
        )

    @app_commands.command(name="inviteleaderboard", description="See the top inviters in the server")
    async def inviteleaderboard(self, interaction: discord.Interaction):
        async with aiosqlite.connect(self.bot.db.path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT user_id, invites FROM user_stats WHERE guild_id = ? ORDER BY invites DESC LIMIT 10",
                (interaction.guild_id,),
            ) as cur:
                rows = await cur.fetchall()
        desc = "\n".join(f"**#{i+1}** <@{r['user_id']}> — `{r['invites']}` invites" for i, r in enumerate(rows)) or "No data yet."
        await interaction.response.send_message(
            embed=brand_embed(self.bot, title="🏆 Invite Leaderboard", description=desc, color=BRAND_COLOR)
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(LevelsStatsCog(bot))
