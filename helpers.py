import os
import re
import discord
from discord import app_commands

BOT_NAME = os.getenv("BOT_NAME", "RBLX Uncopylocked")
FOOTER_TEXT = os.getenv("FOOTER_TEXT", "RBLX Uncopylocked | Secure System")
BRAND_COLOR = int(os.getenv("BRAND_COLOR", "0x0077B6"), 16)


def brand_embed(
    bot: discord.Client,
    title: str | None = None,
    description: str | None = None,
    color: int = BRAND_COLOR,
) -> discord.Embed:
    embed = discord.Embed(
        title=title,
        description=description,
        color=color,
        timestamp=discord.utils.utcnow(),
    )
    icon_url = bot.user.display_avatar.url if bot.user else None
    embed.set_author(name=BOT_NAME, icon_url=icon_url)
    embed.set_footer(text=FOOTER_TEXT, icon_url=icon_url)
    return embed


def parse_duration(raw: str) -> int | None:
    matches = re.findall(r"(\d+)\s*([smhdw])", raw.lower())
    if not matches:
        return None
    units = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}
    return sum(int(val) * units[unit] for val, unit in matches)


def format_duration(seconds: int) -> str:
    days, rem = divmod(seconds, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, secs = divmod(rem, 60)
    parts = []
    if days:
        parts.append(f"{days}d")
    if hours:
        parts.append(f"{hours}h")
    if minutes:
        parts.append(f"{minutes}m")
    if secs and not parts:
        parts.append(f"{secs}s")
    return " ".join(parts) or "0s"


def is_admin():
    async def predicate(interaction: discord.Interaction) -> bool:
        if interaction.user.guild_permissions.administrator:
            return True
        raise app_commands.MissingPermissions(["administrator"])

    return app_commands.check(predicate)


def is_staff():
    async def predicate(interaction: discord.Interaction) -> bool:
        if interaction.user.guild_permissions.manage_messages or interaction.user.guild_permissions.administrator:
            return True
        cfg = await interaction.client.db.get_config(interaction.guild_id)
        staff_role_id = cfg.get("staffrole")
        if staff_role_id and any(r.id == staff_role_id for r in interaction.user.roles):
            return True
        raise app_commands.CheckFailure("You need the Staff role or Manage Messages permission.")

    return app_commands.check(predicate)


async def send_master_log(
    bot: discord.Client,
    guild: discord.Guild,
    category: str,
    title: str,
    description: str,
    color: int = BRAND_COLOR,
    fields: list[tuple[str, str, bool]] | None = None,
    file: discord.File | None = None,
    view: discord.ui.View | None = None,
):
    cfg = await bot.db.get_config(guild.id)
    target_ids = set()

    if cfg.get("master_logs"):
        target_ids.add(cfg["master_logs"])
    if category in cfg and cfg[category]:
        target_ids.add(cfg[category])

    if not target_ids:
        return

    embed = brand_embed(bot, title=title, description=description, color=color)
    if fields:
        for name, val, inline in fields:
            embed.add_field(name=name, value=val, inline=inline)

    for ch_id in target_ids:
        channel = guild.get_channel(ch_id)
        if isinstance(channel, discord.TextChannel):
            try:
                kwargs = {"embed": embed}
                if view:
                    kwargs["view"] = view
                if file:
                    file.fp.seek(0)
                    kwargs["file"] = discord.File(file.fp, filename=file.filename)
                await channel.send(**kwargs)
            except discord.Forbidden:
                pass
