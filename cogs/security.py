import re
import time
import datetime
from collections import defaultdict
import discord
from discord import app_commands
from discord.ext import commands
from helpers import brand_embed, is_admin, is_staff, send_master_log

URL_REGEX = re.compile(r"(https?://\S+|discord\.gg/\S+)", re.IGNORECASE)


class SecurityCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.spam_tracker = defaultdict(list)
        self.action_tracker = defaultdict(list)

    async def _toggle_setting(self, interaction: discord.Interaction, key: str, label: str):
        cfg = await self.bot.db.get_config(interaction.guild_id)
        new_val = not cfg.get(key, False)
        await self.bot.db.set_config(interaction.guild_id, {key: new_val})
        await interaction.response.send_message(
            embed=brand_embed(self.bot, description=f"**{label}** is now **{'ENABLED' if new_val else 'DISABLED'}**.")
        )

    @app_commands.command(name="antiban", description="[Admin] Enable/disable auto-ban for mods who mass-ban members")
    @is_admin()
    async def antiban(self, interaction: discord.Interaction):
        await self._toggle_setting(interaction, "antiban", "Anti-Ban Protection")

    @app_commands.command(name="antikick", description="[Admin] Enable/disable auto-ban for mods who mass-kick members")
    @is_admin()
    async def antikick(self, interaction: discord.Interaction):
        await self._toggle_setting(interaction, "antikick", "Anti-Kick Protection")

    @app_commands.command(name="antilink", description="[Admin] Enable/disable anti-link, or exempt a role from it")
    @is_admin()
    async def antilink(self, interaction: discord.Interaction, exempt_role: discord.Role | None = None):
        cfg = await self.bot.db.get_config(interaction.guild_id)
        if exempt_role:
            roles = set(cfg.get("antilink_roles", []))
            if exempt_role.id in roles:
                roles.remove(exempt_role.id)
                msg = f"Removed {exempt_role.mention} from Anti-Link exemptions."
            else:
                roles.add(exempt_role.id)
                msg = f"Exempted {exempt_role.mention} from Anti-Link."
            await self.bot.db.set_config(interaction.guild_id, {"antilink_roles": list(roles)})
            return await interaction.response.send_message(embed=brand_embed(self.bot, description=msg))
        await self._toggle_setting(interaction, "antilink", "Anti-Link Protection")

    @app_commands.command(name="antinuke", description="[Admin] Enable or disable anti-nuke protection (mass channel/role deletion)")
    @is_admin()
    async def antinuke(self, interaction: discord.Interaction):
        await self._toggle_setting(interaction, "antinuke", "Anti-Nuke Protection")

    @app_commands.command(name="antispam", description="[Admin] Enable or disable anti-spam protection")
    @is_admin()
    async def antispam(self, interaction: discord.Interaction):
        await self._toggle_setting(interaction, "antispam", "Anti-Spam Protection")

    @app_commands.command(name="whitelistchannel", description="[Admin] Exempt a channel from anti-link (toggles)")
    @is_admin()
    async def whitelistchannel(self, interaction: discord.Interaction, channel: discord.TextChannel):
        cfg = await self.bot.db.get_config(interaction.guild_id)
        channels = set(cfg.get("whitelist_channels", []))
        if channel.id in channels:
            channels.remove(channel.id)
            state = "removed from"
        else:
            channels.add(channel.id)
            state = "added to"
        await self.bot.db.set_config(interaction.guild_id, {"whitelist_channels": list(channels)})
        await interaction.response.send_message(embed=brand_embed(self.bot, description=f"{channel.mention} {state} the Anti-Link whitelist."))

    @app_commands.command(name="whitelistuser", description="[Admin] Exempt a user from all anti-spam/nuke/link/ban/kick protections (toggles)")
    @is_admin()
    async def whitelistuser(self, interaction: discord.Interaction, member: discord.Member):
        cfg = await self.bot.db.get_config(interaction.guild_id)
        users = set(cfg.get("whitelist_users", []))
        if member.id in users:
            users.remove(member.id)
            state = "removed from"
        else:
            users.add(member.id)
            state = "added to"
        await self.bot.db.set_config(interaction.guild_id, {"whitelist_users": list(users)})
        await interaction.response.send_message(embed=brand_embed(self.bot, description=f"{member.mention} {state} the Security whitelist."))

    @app_commands.command(name="linkviolations", description="[Staff] Check a member's anti-link offense count and timeout tier")
    @is_staff()
    async def linkviolations(self, interaction: discord.Interaction, member: discord.Member):
        stats = await self.bot.db.get_user_stats(interaction.guild_id, member.id)
        count = stats["link_violations"]
        tier = "None" if count == 0 else f"Tier {min(count, 4)} ({min(count * 5, 60)}m timeout)"
        await interaction.response.send_message(
            embed=brand_embed(self.bot, title="Anti-Link Record", description=f"**User:** {member.mention}\n**Offenses:** {count}\n**Timeout Tier:** {tier}")
        )

    @app_commands.command(name="resetlinkviolations", description="[Admin] Reset a member's anti-link offense count back to zero")
    @is_admin()
    async def resetlinkviolations(self, interaction: discord.Interaction, member: discord.Member):
        await self.bot.db.update_user_stats(interaction.guild_id, member.id, link_violations=0)
        await interaction.response.send_message(embed=brand_embed(self.bot, description=f"Reset anti-link violations for {member.mention}."))

    @app_commands.command(name="findalt", description="Scan for potential alt accounts of a user")
    async def findalt(self, interaction: discord.Interaction, member: discord.Member):
        account_age_days = (discord.utils.utcnow() - member.created_at).days
        similar = [
            m for m in interaction.guild.members
            if m.id != member.id and (
                abs((m.created_at - member.created_at).total_seconds()) < 86400
                or member.name[:4].lower() in m.name.lower()
            )
        ]
        risk = "HIGH" if account_age_days < 7 else ("MEDIUM" if account_age_days < 30 else "LOW")
        matches_text = ", ".join(m.mention for m in similar[:10]) or "None detected"
        await interaction.response.send_message(
            embed=brand_embed(
                self.bot,
                title=f"Alt Account Scan — {member.display_name}",
                description=f"**Account Age:** {account_age_days} days\n**Risk Level:** {risk}\n**Potential Matches:** {matches_text}",
            )
        )

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if not message.guild or message.author.bot:
            return
        cfg = await self.bot.db.get_config(message.guild.id)

        if message.channel.id in cfg.get("media_channels", []):
            if not message.attachments and not message.author.guild_permissions.manage_messages:
                await message.delete()
                return

        if message.author.id in cfg.get("whitelist_users", []) or message.author.guild_permissions.administrator:
            return

        if cfg.get("antilink") and message.channel.id not in cfg.get("whitelist_channels", []):
            exempt_roles = set(cfg.get("antilink_roles", []))
            if not any(r.id in exempt_roles for r in message.author.roles):
                if URL_REGEX.search(message.content):
                    await message.delete()
                    stats = await self.bot.db.get_user_stats(message.guild.id, message.author.id)
                    new_count = stats["link_violations"] + 1
                    await self.bot.db.update_user_stats(message.guild.id, message.author.id, link_violations=new_count)
                    timeout_mins = min(new_count * 5, 60)
                    try:
                        await message.author.timeout(datetime.timedelta(minutes=timeout_mins), reason="Anti-Link Violation")
                    except Exception:
                        pass
                    await send_master_log(
                        self.bot, message.guild, "modlogs", "Anti-Link Triggered",
                        f"**User:** {message.author.mention}\n**Offense #:** {new_count} ({timeout_mins}m timeout)\n**Channel:** {message.channel.mention}",
                        color=0xED4245,
                    )
                    return

        if cfg.get("antispam"):
            now = time.time()
            key = (message.guild.id, message.author.id)
            self.spam_tracker[key] = [t for t in self.spam_tracker[key] if now - t < 5]
            self.spam_tracker[key].append(now)
            if len(self.spam_tracker[key]) >= 5:
                self.spam_tracker[key].clear()
                try:
                    await message.author.timeout(datetime.timedelta(minutes=5), reason="Anti-Spam Triggered")
                    await message.channel.send(f"{message.author.mention} has been timed out for spamming.", delete_after=5)
                except Exception:
                    pass

    async def _check_nuke_action(self, guild: discord.Guild, bucket: str, limit: int = 3):
        cfg = await self.bot.db.get_config(guild.id)
        if not cfg.get(bucket):
            return
        async for entry in guild.audit_logs(limit=1):
            actor = entry.user
            if not actor or actor.id in (guild.owner_id, self.bot.user.id) or actor.id in cfg.get("whitelist_users", []):
                return
            now = time.time()
            key = (guild.id, actor.id, bucket)
            self.action_tracker[key] = [t for t in self.action_tracker[key] if now - t < 15]
            self.action_tracker[key].append(now)
            if len(self.action_tracker[key]) >= limit:
                try:
                    await guild.ban(actor, reason=f"Security System: {bucket.upper()} threshold exceeded")
                    await send_master_log(
                        self.bot, guild, "modlogs", f"Security Alert: {bucket.upper()}",
                        f"Auto-banned {actor.mention} (`{actor.id}`) for mass actions.", color=0xED4245
                    )
                except Exception:
                    pass

    @commands.Cog.listener()
    async def on_member_ban(self, guild: discord.Guild, user: discord.User):
        await self._check_nuke_action(guild, "antiban", limit=3)

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member):
        await self._check_nuke_action(member.guild, "antikick", limit=3)

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel: discord.abc.GuildChannel):
        await self._check_nuke_action(channel.guild, "antinuke", limit=2)

    @commands.Cog.listener()
    async def on_guild_role_delete(self, role: discord.Role):
        await self._check_nuke_action(role.guild, "antinuke", limit=2)


async def setup(bot: commands.Bot):
    await bot.add_cog(SecurityCog(bot))
