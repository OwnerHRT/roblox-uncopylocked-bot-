import os
import time
import aiosqlite
import discord
from discord import app_commands
from discord.ext import commands, tasks
from helpers import brand_embed, is_admin, is_staff, parse_duration, format_duration, send_master_log


class AutoRolesPanelView(discord.ui.View):
    def __init__(self, bot: commands.Bot):
        super().__init__(timeout=None)
        self.bot = bot

    async def _toggle_named_role(self, interaction: discord.Interaction, role_name: str):
        role = discord.utils.get(interaction.guild.roles, name=role_name)
        if not role:
            role = await interaction.guild.create_role(name=role_name, mentionable=True)
        if role in interaction.user.roles:
            await interaction.user.remove_roles(role)
            await interaction.response.send_message(f"Removed **{role.name}**.", ephemeral=True)
        else:
            await interaction.user.add_roles(role)
            await interaction.response.send_message(f"Added **{role.name}**!", ephemeral=True)

    @discord.ui.button(label="Announcement Ping", emoji="📢", style=discord.ButtonStyle.danger, custom_id="ar_announce")
    async def btn_announce(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._toggle_named_role(interaction, "Announcement Ping")

    @discord.ui.button(label="Uncopylocked Ping", emoji="🔓", style=discord.ButtonStyle.success, custom_id="ar_uncopy")
    async def btn_uncopy(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._toggle_named_role(interaction, "Uncopylocked Ping")

    @discord.ui.button(label="Dead Chat", emoji="💀", style=discord.ButtonStyle.secondary, custom_id="ar_deadchat")
    async def btn_deadchat(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._toggle_named_role(interaction, "Dead Chat")


class VerifyView(discord.ui.View):
    def __init__(self, bot: commands.Bot):
        super().__init__(timeout=None)
        self.bot = bot

    @discord.ui.button(label="Verify", emoji="✅", style=discord.ButtonStyle.success, custom_id="verify_btn")
    async def verify_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        cfg = await self.bot.db.get_config(interaction.guild_id)
        role = interaction.guild.get_role(cfg.get("verify_role", 0))
        if role:
            await interaction.user.add_roles(role)
        await interaction.response.send_message("✅ You are now verified!", ephemeral=True)


class CommunityCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.loa_loop.start()

    def cog_unload(self):
        self.loa_loop.cancel()

    async def cog_load(self):
        self.bot.add_view(AutoRolesPanelView(self.bot))
        self.bot.add_view(VerifyView(self.bot))

    @tasks.loop(seconds=30)
    async def loa_loop(self):
        now = int(time.time())
        async with aiosqlite.connect(self.bot.db.path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM loas WHERE active = 1 AND end_ts <= ?", (now,)) as cur:
                rows = await cur.fetchall()
            for row in rows:
                guild = self.bot.get_guild(row["guild_id"])
                if guild:
                    member = guild.get_member(row["user_id"])
                    if member:
                        role_ids = [int(r) for r in row["removed_roles"].split(",") if r]
                        roles = [guild.get_role(rid) for rid in role_ids if guild.get_role(rid)]
                        if roles:
                            try:
                                await member.add_roles(*roles, reason="LOA completed")
                            except Exception:
                                pass
                    await send_master_log(
                        self.bot, guild, "modlogs", "LOA Ended — Role Restored",
                        f"**Member:** <@{row['user_id']}>\n**Reason was:** {row['reason']}",
                    )
                await db.execute("UPDATE loas SET active = 0 WHERE id = ?", (row["id"],))
            await db.commit()

    @loa_loop.before_loop
    async def before_loa(self):
        await self.bot.wait_until_ready()

    @app_commands.command(name="loa", description="Go on Leave of Absence — temporarily removes your staff role and restores it when done")
    async def loa(self, interaction: discord.Interaction, duration: str, reason: str, role: discord.Role | None = None):
        secs = parse_duration(duration)
        if not secs:
            return await interaction.response.send_message("Invalid duration (e.g. `2H`, `3d`).", ephemeral=True)

        cfg = await self.bot.db.get_config(interaction.guild_id)
        target_role = role or interaction.guild.get_role(cfg.get("staffrole", 0))
        removed_ids = []

        if target_role and target_role in interaction.user.roles:
            await interaction.user.remove_roles(target_role, reason=f"LOA: {reason}")
            removed_ids.append(str(target_role.id))

        end_ts = int(time.time()) + secs
        async with aiosqlite.connect(self.bot.db.path) as db:
            await db.execute(
                "INSERT INTO loas (guild_id, user_id, reason, end_ts, removed_roles) VALUES (?, ?, ?, ?, ?)",
                (interaction.guild_id, interaction.user.id, reason, end_ts, ",".join(removed_ids)),
            )
            await db.commit()

        embed = brand_embed(
            self.bot,
            title="Leave of Absence Started",
            description=(
                f"**Member:** {interaction.user.mention}\n"
                f"**Duration:** {format_duration(secs)} (Ends <t:{end_ts}:R>)\n"
                f"**Reason:** {reason}\n"
                f"**Temporarily Removed Role:** {target_role.mention if removed_ids else 'None'}"
            ),
        )
        await interaction.response.send_message(embed=embed)
        await send_master_log(self.bot, interaction.guild, "modlogs", "LOA Started", embed.description)

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        guild = member.guild
        cfg = await self.bot.db.get_config(guild.id)

        if cfg.get("autorole"):
            role = guild.get_role(cfg["autorole"])
            if role:
                try:
                    await member.add_roles(role)
                except Exception:
                    pass

        channel = guild.get_channel(cfg.get("joinlogs", 0))
        if not isinstance(channel, discord.TextChannel):
            return

        created_ts = int(member.created_at.timestamp())
        embed = brand_embed(
            self.bot,
            title="New Member Joined!",
            description=(
                f"👋 Welcome {member.mention} to **{guild.name}**!\n\n"
                "Glad to have you here. Check out our channels and enjoy your stay!🎉"
            ),
        )
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.add_field(name="Account Created", value=f"<t:{created_ts}:R>", inline=False)
        embed.add_field(name="Member Count", value=f"#{guild.member_count}", inline=False)

        files = []
        if os.path.exists("assets/banner.png"):
            files.append(discord.File("assets/banner.png", filename="banner.png"))
            embed.set_image(url="attachment://banner.png")

        await channel.send(content=member.mention, embed=embed, files=files)

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member):
        if before.premium_since is None and after.premium_since is not None:
            stats = await self.bot.db.get_user_stats(after.guild.id, after.id)
            new_boosts = stats["boosts"] + 1
            await self.bot.db.update_user_stats(after.guild.id, after.id, boosts=new_boosts)

            needed_for_aero = 2
            remaining = max(0, needed_for_aero - new_boosts)
            aero_line = (
                f"Boost **{remaining} more time(s)** to unlock the 💎 **Aero role**!"
                if remaining > 0
                else "You have unlocked the 💎 **Aero role**!"
            )

            embed = brand_embed(
                self.bot,
                title="💖 Thank you for boosting!",
                description=(
                    f"{after.mention} has boosted **{new_boosts}** time(s)! 💖\n\n"
                    f"{aero_line}\n\n"
                    "Thank you for your support — it means everything to us! 🚀"
                ),
                color=0xF47FFF,
            )
            embed.set_thumbnail(url=after.display_avatar.url)
            embed.add_field(name="💖 Their Boosts", value=str(new_boosts), inline=True)
            embed.add_field(name="🎯 Needed for Aero", value=str(needed_for_aero), inline=True)
            embed.add_field(name="🖥️ Server Boosts", value=str(after.guild.premium_subscription_count), inline=True)

            cfg = await self.bot.db.get_config(after.guild.id)
            ch = after.guild.get_channel(cfg.get("boostlogs", 0))
            if isinstance(ch, discord.TextChannel):
                await ch.send(embed=embed)
            await send_master_log(self.bot, after.guild, "boostlogs", "Server Boosted", f"{after.mention} boosted the server!")

    @app_commands.command(name="autorolespanel", description="[Admin] Spawn the Auto Roles button panel")
    @is_admin()
    async def autoroles_panel(self, interaction: discord.Interaction):
        embed = discord.Embed(
            title="AUTO ROLES🔥",
            description="CLICK ON THE BUTTONS DOWN BELOW TO GET THE ROLES,",
            color=0xED4245,
        )
        files = []
        if os.path.exists("assets/autoroles_banner.png"):
            files.append(discord.File("assets/autoroles_banner.png", filename="autoroles_banner.png"))
            embed.set_image(url="attachment://autoroles_banner.png")
        await interaction.channel.send(embed=embed, view=AutoRolesPanelView(self.bot), files=files)
        await interaction.response.send_message("Auto roles panel sent.", ephemeral=True)

    @app_commands.command(name="reactionrole", description="[Staff] Post a reaction-role message — react with the emoji to get the role")
    @is_staff()
    async def reactionrole(self, interaction: discord.Interaction, role: discord.Role, emoji: str, title: str = "Reaction Role"):
        embed = brand_embed(self.bot, title=title, description=f"React with {emoji} to receive {role.mention}!")
        msg = await interaction.channel.send(embed=embed)
        await msg.add_reaction(emoji)
        async with aiosqlite.connect(self.bot.db.path) as db:
            await db.execute(
                "INSERT INTO reaction_roles (guild_id, channel_id, message_id, emoji, role_id) VALUES (?, ?, ?, ?, ?)",
                (interaction.guild_id, interaction.channel_id, msg.id, emoji, role.id),
            )
            await db.commit()
        await interaction.response.send_message("Reaction role created.", ephemeral=True)

    @app_commands.command(name="reactionrolelist", description="[Staff] List every reaction-role currently set up in this server")
    @is_staff()
    async def reactionrolelist(self, interaction: discord.Interaction):
        async with aiosqlite.connect(self.bot.db.path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM reaction_roles WHERE guild_id = ?", (interaction.guild_id,)) as cur:
                rows = await cur.fetchall()
        desc = "\n".join(f"**ID #{r['id']}** — Msg `{r['message_id']}` | {r['emoji']} -> <@&{r['role_id']}>" for r in rows) or "None set up."
        await interaction.response.send_message(embed=brand_embed(self.bot, title="Reaction Roles", description=desc))

    @app_commands.command(name="reactionroleremove", description="[Staff] Remove a reaction-role pairing from a message")
    @is_staff()
    async def reactionroleremove(self, interaction: discord.Interaction, message_id: str, emoji: str):
        async with aiosqlite.connect(self.bot.db.path) as db:
            await db.execute("DELETE FROM reaction_roles WHERE message_id = ? AND emoji = ?", (int(message_id), emoji))
            await db.commit()
        await interaction.response.send_message("Reaction role removed.", ephemeral=True)

    @commands.Cog.listener()
    async def on_raw_reaction_add(self, payload: discord.RawReactionActionEvent):
        if payload.member and payload.member.bot:
            return
        async with aiosqlite.connect(self.bot.db.path) as db:
            async with db.execute(
                "SELECT role_id FROM reaction_roles WHERE message_id = ? AND emoji = ?",
                (payload.message_id, str(payload.emoji)),
            ) as cur:
                row = await cur.fetchone()
        if row and payload.member:
            role = payload.member.guild.get_role(row[0])
            if role:
                await payload.member.add_roles(role)

    @commands.Cog.listener()
    async def on_raw_reaction_remove(self, payload: discord.RawReactionActionEvent):
        guild = self.bot.get_guild(payload.guild_id)
        if not guild:
            return
        member = guild.get_member(payload.user_id)
        if not member or member.bot:
            return
        async with aiosqlite.connect(self.bot.db.path) as db:
            async with db.execute(
                "SELECT role_id FROM reaction_roles WHERE message_id = ? AND emoji = ?",
                (payload.message_id, str(payload.emoji)),
            ) as cur:
                row = await cur.fetchone()
        if row:
            role = guild.get_role(row[0])
            if role:
                await member.remove_roles(role)

    @app_commands.command(name="verification", description="[Admin] Post the verification panel — members click Verify to get a role")
    @is_admin()
    async def verification(self, interaction: discord.Interaction, role: discord.Role):
        await self.bot.db.set_config(interaction.guild_id, {"verify_role": role.id})
        embed = brand_embed(self.bot, title="✅ Server Verification", description="Click **Verify** below to gain access to the server.")
        await interaction.channel.send(embed=embed, view=VerifyView(self.bot))
        await interaction.response.send_message("Verification panel posted.", ephemeral=True)

    @app_commands.command(name="suggestchannel", description="[Admin] Set the channel /suggest posts to")
    @is_admin()
    async def suggestchannel(self, interaction: discord.Interaction, channel: discord.TextChannel):
        await self.bot.db.set_config(interaction.guild_id, {"suggest_channel": channel.id})
        await interaction.response.send_message(embed=brand_embed(self.bot, description=f"Suggestions channel set to {channel.mention}."))

    @app_commands.command(name="suggest", description="Submit a suggestion for the server")
    async def suggest(self, interaction: discord.Interaction, idea: str):
        cfg = await self.bot.db.get_config(interaction.guild_id)
        ch = interaction.guild.get_channel(cfg.get("suggest_channel", interaction.channel_id))
        embed = brand_embed(self.bot, title="💡 New Suggestion", description=idea)
        embed.add_field(name="Submitted By", value=interaction.user.mention)
        msg = await ch.send(embed=embed)
        await msg.add_reaction("👍")
        await msg.add_reaction("👎")
        await interaction.response.send_message("Suggestion submitted!", ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(CommunityCog(bot))
