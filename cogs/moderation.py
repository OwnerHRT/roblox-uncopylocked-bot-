import time
import datetime
import aiosqlite
import discord
from discord import app_commands
from discord.ext import commands, tasks
from helpers import brand_embed, is_admin, is_staff, parse_duration, format_duration, send_master_log


class ModerationCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.check_tempbans.start()

    def cog_unload(self):
        self.check_tempbans.cancel()

    @tasks.loop(seconds=30)
    async def check_tempbans(self):
        now = int(time.time())
        async with aiosqlite.connect(self.bot.db.path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM tempbans WHERE done = 0 AND unban_ts <= ?", (now,)) as cur:
                rows = await cur.fetchall()
            for row in rows:
                guild = self.bot.get_guild(row["guild_id"])
                if guild:
                    try:
                        await guild.unban(discord.Object(id=row["user_id"]), reason="Tempban expired")
                        await send_master_log(
                            self.bot, guild, "modlogs", "Tempban Expired", f"Automatically unbanned <@{row['user_id']}>."
                        )
                    except Exception:
                        pass
                await db.execute("UPDATE tempbans SET done = 1 WHERE id = ?", (row["id"],))
            await db.commit()

    @check_tempbans.before_loop
    async def before_tempbans(self):
        await self.bot.wait_until_ready()

    @app_commands.command(name="ban", description="Ban a member")
    @app_commands.checks.has_permissions(ban_members=True)
    async def ban(self, interaction: discord.Interaction, member: discord.Member, reason: str = "No reason provided"):
        await member.ban(reason=reason)
        embed = brand_embed(self.bot, title="Member Banned", description=f"**User:** {member.mention}\n**Reason:** {reason}", color=0xED4245)
        await interaction.response.send_message(embed=embed)
        await send_master_log(self.bot, interaction.guild, "modlogs", "Member Banned", f"**User:** {member} (`{member.id}`)\n**By:** {interaction.user.mention}\n**Reason:** {reason}", color=0xED4245)

    @app_commands.command(name="tempban", description="[Staff] Ban a member for a set duration — lifted automatically")
    @is_staff()
    async def tempban(self, interaction: discord.Interaction, member: discord.Member, duration: str, reason: str = "No reason provided"):
        secs = parse_duration(duration)
        if not secs:
            return await interaction.response.send_message("Invalid duration (use `30m`, `2h`, `3d`).", ephemeral=True)
        unban_ts = int(time.time()) + secs
        await member.ban(reason=f"[Tempban {duration}] {reason}")
        async with aiosqlite.connect(self.bot.db.path) as db:
            await db.execute(
                "INSERT INTO tempbans (guild_id, user_id, unban_ts) VALUES (?, ?, ?)",
                (interaction.guild_id, member.id, unban_ts),
            )
            await db.commit()
        embed = brand_embed(self.bot, title="Member Temp-Banned", description=f"**User:** {member.mention}\n**Duration:** {format_duration(secs)}\n**Reason:** {reason}", color=0xED4245)
        await interaction.response.send_message(embed=embed)
        await send_master_log(self.bot, interaction.guild, "modlogs", "Member Temp-Banned", f"**User:** {member} (`{member.id}`)\n**By:** {interaction.user.mention}\n**Duration:** {format_duration(secs)}\n**Reason:** {reason}", color=0xED4245)

    @app_commands.command(name="kick", description="Kick a member")
    @app_commands.checks.has_permissions(kick_members=True)
    async def kick(self, interaction: discord.Interaction, member: discord.Member, reason: str = "No reason provided"):
        await member.kick(reason=reason)
        await interaction.response.send_message(embed=brand_embed(self.bot, title="Member Kicked", description=f"**User:** {member.mention}\n**Reason:** {reason}", color=0xED4245))
        await send_master_log(self.bot, interaction.guild, "modlogs", "Member Kicked", f"**User:** {member} (`{member.id}`)\n**By:** {interaction.user.mention}\n**Reason:** {reason}", color=0xED4245)

    @app_commands.command(name="timeout", description="Timeout a member")
    @app_commands.checks.has_permissions(moderate_members=True)
    async def timeout(self, interaction: discord.Interaction, member: discord.Member, duration: str, reason: str = "No reason provided"):
        secs = parse_duration(duration)
        if not secs:
            return await interaction.response.send_message("Invalid duration format.", ephemeral=True)
        await member.timeout(datetime.timedelta(seconds=secs), reason=reason)
        await interaction.response.send_message(embed=brand_embed(self.bot, title="Member Timed Out", description=f"**User:** {member.mention}\n**Duration:** {format_duration(secs)}\n**Reason:** {reason}"))
        await send_master_log(self.bot, interaction.guild, "modlogs", "Member Timed Out", f"**User:** {member.mention}\n**By:** {interaction.user.mention}\n**Duration:** {format_duration(secs)}\n**Reason:** {reason}")

    @app_commands.command(name="untimeout", description="Remove timeout from a member")
    @app_commands.checks.has_permissions(moderate_members=True)
    async def untimeout(self, interaction: discord.Interaction, member: discord.Member):
        await member.timeout(None)
        await interaction.response.send_message(embed=brand_embed(self.bot, description=f"Removed timeout from {member.mention}."))
        await send_master_log(self.bot, interaction.guild, "modlogs", "Timeout Removed", f"**User:** {member.mention}\n**By:** {interaction.user.mention}")

    @app_commands.command(name="warn", description="Warn a member")
    @is_staff()
    async def warn(self, interaction: discord.Interaction, member: discord.Member, reason: str):
        async with aiosqlite.connect(self.bot.db.path) as db:
            cur = await db.execute(
                "INSERT INTO warnings (guild_id, user_id, moderator_id, reason, created_at) VALUES (?, ?, ?, ?, ?)",
                (interaction.guild_id, member.id, interaction.user.id, reason, int(time.time())),
            )
            warn_id = cur.lastrowid
            await db.commit()
        await interaction.response.send_message(embed=brand_embed(self.bot, title=f"Warning #{warn_id}", description=f"**User:** {member.mention}\n**Reason:** {reason}", color=0xFEE75C))
        await send_master_log(self.bot, interaction.guild, "modlogs", f"Member Warned (#{warn_id})", f"**User:** {member.mention}\n**By:** {interaction.user.mention}\n**Reason:** {reason}", color=0xFEE75C)

    @app_commands.command(name="warnings", description="View a member's warning history")
    async def warnings(self, interaction: discord.Interaction, member: discord.Member):
        async with aiosqlite.connect(self.bot.db.path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM warnings WHERE guild_id = ? AND user_id = ?", (interaction.guild_id, member.id)) as cur:
                rows = await cur.fetchall()
        desc = "\n".join(f"**ID #{r['id']}** — {r['reason']} (by <@{r['moderator_id']}>)" for r in rows) or "No warnings found."
        await interaction.response.send_message(embed=brand_embed(self.bot, title=f"Warnings for {member.display_name}", description=desc))

    @app_commands.command(name="unwarn", description="Remove a warning from a member by ID")
    @is_staff()
    async def unwarn(self, interaction: discord.Interaction, warn_id: int):
        async with aiosqlite.connect(self.bot.db.path) as db:
            await db.execute("DELETE FROM warnings WHERE guild_id = ? AND id = ?", (interaction.guild_id, warn_id))
            await db.commit()
        await interaction.response.send_message(embed=brand_embed(self.bot, description=f"Removed warning **#{warn_id}**."))

    @app_commands.command(name="clearwarnings", description="[Admin] Clear every warning for a member")
    @is_admin()
    async def clearwarnings(self, interaction: discord.Interaction, member: discord.Member):
        async with aiosqlite.connect(self.bot.db.path) as db:
            await db.execute("DELETE FROM warnings WHERE guild_id = ? AND user_id = ?", (interaction.guild_id, member.id))
            await db.commit()
        await interaction.response.send_message(embed=brand_embed(self.bot, description=f"Cleared all warnings for {member.mention}."))

    @app_commands.command(name="purge", description="Delete multiple messages")
    @app_commands.checks.has_permissions(manage_messages=True)
    async def purge(self, interaction: discord.Interaction, amount: app_commands.Range[int, 1, 100]):
        await interaction.response.defer(ephemeral=True)
        deleted = await interaction.channel.purge(limit=amount)
        await interaction.followup.send(f"Deleted **{len(deleted)}** messages.", ephemeral=True)
        await send_master_log(self.bot, interaction.guild, "modlogs", "Messages Purged", f"**Count:** {len(deleted)}\n**Channel:** {interaction.channel.mention}\n**By:** {interaction.user.mention}")

    @app_commands.command(name="purgeuser", description="[Staff] Delete all messages from a user across every channel within the last N days")
    @is_staff()
    async def purgeuser(self, interaction: discord.Interaction, member: discord.Member, days: app_commands.Range[int, 1, 14] = 1):
        await interaction.response.defer(ephemeral=True)
        cutoff = discord.utils.utcnow() - datetime.timedelta(days=days)
        total = 0
        for ch in interaction.guild.text_channels:
            try:
                deleted = await ch.purge(limit=200, after=cutoff, check=lambda m: m.author.id == member.id)
                total += len(deleted)
            except Exception:
                pass
        await interaction.followup.send(f"Deleted **{total}** messages from {member.mention} across the server.", ephemeral=True)

    @app_commands.command(name="lock", description="Lock the current channel")
    @app_commands.checks.has_permissions(manage_channels=True)
    async def lock(self, interaction: discord.Interaction):
        await interaction.channel.set_permissions(interaction.guild.default_role, send_messages=False)
        await interaction.response.send_message(embed=brand_embed(self.bot, description=f"🔒 Locked {interaction.channel.mention}."))

    @app_commands.command(name="unlock", description="Unlock the current channel")
    @app_commands.checks.has_permissions(manage_channels=True)
    async def unlock(self, interaction: discord.Interaction):
        await interaction.channel.set_permissions(interaction.guild.default_role, send_messages=None)
        await interaction.response.send_message(embed=brand_embed(self.bot, description=f"🔓 Unlocked {interaction.channel.mention}."))

    @app_commands.command(name="lockmedia", description="[Staff] Make a channel images-only — everything else gets deleted (toggles)")
    @is_staff()
    async def lockmedia(self, interaction: discord.Interaction):
        cfg = await self.bot.db.get_config(interaction.guild_id)
        media_channels = set(cfg.get("media_channels", []))
        if interaction.channel_id in media_channels:
            media_channels.remove(interaction.channel_id)
            state = "disabled"
        else:
            media_channels.add(interaction.channel_id)
            state = "enabled"
        await self.bot.db.set_config(interaction.guild_id, {"media_channels": list(media_channels)})
        await interaction.response.send_message(embed=brand_embed(self.bot, description=f"Media-only mode **{state}** for {interaction.channel.mention}."))

    @app_commands.command(name="slowmode", description="[Staff] Set slowmode delay for a channel (0 disables it)")
    @is_staff()
    async def slowmode(self, interaction: discord.Interaction, seconds: app_commands.Range[int, 0, 21600]):
        await interaction.channel.edit(slowmode_delay=seconds)
        await interaction.response.send_message(embed=brand_embed(self.bot, description=f"Slowmode set to **{seconds}s** in {interaction.channel.mention}."))

    @app_commands.command(name="nickname", description="[Staff] Change a member's nickname (leave blank to reset it)")
    @is_staff()
    async def nickname(self, interaction: discord.Interaction, member: discord.Member, nick: str | None = None):
        await member.edit(nick=nick)
        await interaction.response.send_message(embed=brand_embed(self.bot, description=f"Updated nickname for {member.mention} to `{nick or member.name}`."))

    @app_commands.command(name="restrict", description="[Staff] Restrict a member (assigns the restricted role)")
    async def restrict(self, interaction: discord.Interaction, member: discord.Member):
        cfg = await self.bot.db.get_config(interaction.guild_id)
        cmd_role = cfg.get("restrictcmdrole")
        if cmd_role and not any(r.id == cmd_role for r in interaction.user.roles) and not interaction.user.guild_permissions.administrator:
            return await interaction.response.send_message("You do not have permission to use `/restrict`.", ephemeral=True)
        role = interaction.guild.get_role(cfg.get("restrictedrole", 0))
        if not role:
            return await interaction.response.send_message("Configure `/config restrictedrole` first.", ephemeral=True)
        await member.add_roles(role)
        await interaction.response.send_message(embed=brand_embed(self.bot, description=f"Restricted {member.mention} ({role.mention})."))
        await send_master_log(self.bot, interaction.guild, "modlogs", "Member Restricted", f"**User:** {member.mention}\n**By:** {interaction.user.mention}")

    @app_commands.command(name="unrestrict", description="[Admin] Remove restriction from a member")
    @is_admin()
    async def unrestrict(self, interaction: discord.Interaction, member: discord.Member):
        cfg = await self.bot.db.get_config(interaction.guild_id)
        role = interaction.guild.get_role(cfg.get("restrictedrole", 0))
        if role:
            await member.remove_roles(role)
        await interaction.response.send_message(embed=brand_embed(self.bot, description=f"Removed restriction from {member.mention}."))

    @app_commands.command(name="role", description="[Staff] Add or remove a role from a member (toggles)")
    @is_staff()
    async def role_cmd(self, interaction: discord.Interaction, member: discord.Member, role: discord.Role):
        if role in member.roles:
            await member.remove_roles(role)
            action = "Removed"
        else:
            await member.add_roles(role)
            action = "Added"
        await interaction.response.send_message(embed=brand_embed(self.bot, description=f"{action} {role.mention} {'from' if action == 'Removed' else 'to'} {member.mention}."))

    @app_commands.command(name="roleall", description="[Admin] Add or remove a role from every member in the server")
    @is_admin()
    async def roleall(self, interaction: discord.Interaction, action: str, role: discord.Role):
        await interaction.response.defer()
        add_mode = action.lower() in ("add", "give")
        count = 0
        for m in interaction.guild.members:
            if m.bot:
                continue
            try:
                if add_mode and role not in m.roles:
                    await m.add_roles(role)
                    count += 1
                elif not add_mode and role in m.roles:
                    await m.remove_roles(role)
                    count += 1
            except Exception:
                pass
        await interaction.followup.send(embed=brand_embed(self.bot, description=f"{'Added' if add_mode else 'Removed'} {role.mention} for **{count}** members."))

    @app_commands.command(name="createrole", description="[Admin] Create a role with a color, optionally placed above another role")
    @is_admin()
    async def createrole(self, interaction: discord.Interaction, name: str, hex_color: str = "#0077B6", above_role: discord.Role | None = None):
        color = discord.Color(int(hex_color.lstrip("#"), 16))
        role = await interaction.guild.create_role(name=name, color=color)
        if above_role:
            await role.edit(position=above_role.position + 1)
        await interaction.response.send_message(embed=brand_embed(self.bot, description=f"Created role {role.mention}."))


async def setup(bot: commands.Bot):
    await bot.add_cog(ModerationCog(bot))
