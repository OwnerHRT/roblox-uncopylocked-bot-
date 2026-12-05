import discord
from discord import app_commands
from discord.ext import commands
from helpers import brand_embed, is_admin, send_master_log


class ConfigLogsCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    config_group = app_commands.Group(name="config", description="Server configuration commands")

    @app_commands.command(name="logs", description="[Admin] Configure the all-in-one master logs channel")
    @is_admin()
    async def logs_cmd(self, interaction: discord.Interaction, channel: discord.TextChannel):
        await self.bot.db.set_config(interaction.guild_id, {"master_logs": channel.id})
        embed = brand_embed(
            self.bot,
            title="Master Logs Configured",
            description=f"All server events, applications, tickets, moderation, and LOAs will now log to {channel.mention}.",
        )
        await interaction.response.send_message(embed=embed)

    @config_group.command(name="aichat", description="[Admin] Set the dedicated AI chat channel")
    @is_admin()
    async def config_aichat(self, interaction: discord.Interaction, channel: discord.TextChannel):
        await self.bot.db.set_config(interaction.guild_id, {"aichat": channel.id})
        await interaction.response.send_message(embed=brand_embed(self.bot, description=f"AI Chat channel set to {channel.mention}."))

    @config_group.command(name="applogs", description="[Admin] Set the staff application review channel")
    @is_admin()
    async def config_applogs(self, interaction: discord.Interaction, channel: discord.TextChannel):
        await self.bot.db.set_config(interaction.guild_id, {"applogs": channel.id})
        await interaction.response.send_message(embed=brand_embed(self.bot, description=f"Application logs channel set to {channel.mention}."))

    @config_group.command(name="approle", description="[Admin] Set reward role for accepted applications")
    @is_admin()
    async def config_approle(self, interaction: discord.Interaction, role: discord.Role):
        await self.bot.db.set_config(interaction.guild_id, {"approle": role.id})
        await interaction.response.send_message(embed=brand_embed(self.bot, description=f"Application reward role set to {role.mention}."))

    @config_group.command(name="boostlogs", description="[Admin] Set the boost notification logs channel")
    @is_admin()
    async def config_boostlogs(self, interaction: discord.Interaction, channel: discord.TextChannel):
        await self.bot.db.set_config(interaction.guild_id, {"boostlogs": channel.id})
        await interaction.response.send_message(embed=brand_embed(self.bot, description=f"Boost logs channel set to {channel.mention}."))

    @config_group.command(name="joinlogs", description="[Admin] Set the welcome / join logs channel")
    @is_admin()
    async def config_joinlogs(self, interaction: discord.Interaction, channel: discord.TextChannel):
        await self.bot.db.set_config(interaction.guild_id, {"joinlogs": channel.id})
        await interaction.response.send_message(embed=brand_embed(self.bot, description=f"Welcome/join logs channel set to {channel.mention}."))

    @config_group.command(name="modlogs", description="[Admin] Set the moderation logs channel")
    @is_admin()
    async def config_modlogs(self, interaction: discord.Interaction, channel: discord.TextChannel):
        await self.bot.db.set_config(interaction.guild_id, {"modlogs": channel.id})
        await interaction.response.send_message(embed=brand_embed(self.bot, description=f"Moderation logs channel set to {channel.mention}."))

    @config_group.command(name="restrictcmdrole", description="[Admin] Set the role permitted to use /restrict")
    @is_admin()
    async def config_restrictcmdrole(self, interaction: discord.Interaction, role: discord.Role):
        await self.bot.db.set_config(interaction.guild_id, {"restrictcmdrole": role.id})
        await interaction.response.send_message(embed=brand_embed(self.bot, description=f"Role permitted to use `/restrict` set to {role.mention}."))

    @config_group.command(name="restrictedrole", description="[Admin] Set the restricted role for /restrict")
    @is_admin()
    async def config_restrictedrole(self, interaction: discord.Interaction, role: discord.Role):
        await self.bot.db.set_config(interaction.guild_id, {"restrictedrole": role.id})
        await interaction.response.send_message(embed=brand_embed(self.bot, description=f"Restricted role set to {role.mention}."))

    @config_group.command(name="staffrole", description="[Admin] Set the server staff role")
    @is_admin()
    async def config_staffrole(self, interaction: discord.Interaction, role: discord.Role):
        await self.bot.db.set_config(interaction.guild_id, {"staffrole": role.id})
        await interaction.response.send_message(embed=brand_embed(self.bot, description=f"Staff role set to {role.mention}."))

    @config_group.command(name="ticketcategory", description="[Admin] Set a ticket category")
    @is_admin()
    async def config_ticketcategory(self, interaction: discord.Interaction, category: discord.CategoryChannel):
        await self.bot.db.set_config(interaction.guild_id, {"ticketcategory": category.id})
        await interaction.response.send_message(embed=brand_embed(self.bot, description=f"Ticket category set to **{category.name}**."))

    @config_group.command(name="ticketlogs", description="[Admin] Set the ticket logs and transcripts channel")
    @is_admin()
    async def config_ticketlogs(self, interaction: discord.Interaction, channel: discord.TextChannel):
        await self.bot.db.set_config(interaction.guild_id, {"ticketlogs": channel.id})
        await interaction.response.send_message(embed=brand_embed(self.bot, description=f"Ticket logs channel set to {channel.mention}."))

    @config_group.command(name="ticketrole", description="[Admin] Set the ticket support role")
    @is_admin()
    async def config_ticketrole(self, interaction: discord.Interaction, role: discord.Role):
        await self.bot.db.set_config(interaction.guild_id, {"ticketrole": role.id})
        await interaction.response.send_message(embed=brand_embed(self.bot, description=f"Ticket support role set to {role.mention}."))

    @config_group.command(name="vipgamepass", description="[Admin] Set Roblox Gamepass ID and link for VIP")
    @is_admin()
    async def config_vipgamepass(self, interaction: discord.Interaction, gamepass_id: str, url: str):
        await self.bot.db.set_config(interaction.guild_id, {"vipgamepass_id": gamepass_id, "vipgamepass_url": url})
        await interaction.response.send_message(embed=brand_embed(self.bot, description=f"VIP Gamepass set to `{gamepass_id}` ([Link]({url}))."))

    @config_group.command(name="viprole", description="[Admin] Set the role awarded for VIP")
    @is_admin()
    async def config_viprole(self, interaction: discord.Interaction, role: discord.Role):
        await self.bot.db.set_config(interaction.guild_id, {"viprole": role.id})
        await interaction.response.send_message(embed=brand_embed(self.bot, description=f"VIP role set to {role.mention}."))

    @config_group.command(name="reset", description="[Admin] Reset a specific configuration setting for this server")
    @is_admin()
    async def config_reset(self, interaction: discord.Interaction, setting: str):
        await self.bot.db.reset_config_key(interaction.guild_id, setting.lower())
        await interaction.response.send_message(embed=brand_embed(self.bot, description=f"Reset configuration setting `{setting}`."))

    @config_group.command(name="view", description="[Admin] View current server configuration")
    @is_admin()
    async def config_view(self, interaction: discord.Interaction):
        cfg = await self.bot.db.get_config(interaction.guild_id)
        lines = [f"**{k}:** `{v}`" for k, v in cfg.items()] or ["No settings configured yet."]
        await interaction.response.send_message(
            embed=brand_embed(self.bot, title="Server Configuration", description="\n".join(lines))
        )

    @app_commands.command(name="autorole", description="[Admin] Set the role auto-given to new members, or leave blank to disable")
    @is_admin()
    async def autorole(self, interaction: discord.Interaction, role: discord.Role | None = None):
        await self.bot.db.set_config(interaction.guild_id, {"autorole": role.id if role else None})
        msg = f"Auto-role set to {role.mention}." if role else "Auto-role disabled."
        await interaction.response.send_message(embed=brand_embed(self.bot, description=msg))

    @app_commands.command(name="default", description="[RBLX Uncopylocked Only] Reset all channels and roles to default IDs")
    @is_admin()
    async def default_cmd(self, interaction: discord.Interaction):
        await self.bot.db.reset_config_key(interaction.guild_id, None)
        await interaction.response.send_message(
            embed=brand_embed(self.bot, title="Configuration Reset", description="All channels and roles have been reset to defaults.")
        )

    @app_commands.command(name="setboosts", description="[Admin] Manually set a member's tracked boost count")
    @is_admin()
    async def setboosts(self, interaction: discord.Interaction, member: discord.Member, count: int):
        await self.bot.db.update_user_stats(interaction.guild_id, member.id, boosts=max(0, count))
        await interaction.response.send_message(
            embed=brand_embed(self.bot, description=f"Set {member.mention}'s tracked boost count to **{count}**.")
        )

    @app_commands.command(name="setviprole", description="[Admin] Choose which role VIP or VIP+ members receive")
    @is_admin()
    async def setviprole(self, interaction: discord.Interaction, tier: str, role: discord.Role):
        key = "vipplusrole" if tier.lower() == "vip+" else "viprole"
        await self.bot.db.set_config(interaction.guild_id, {key: role.id})
        await interaction.response.send_message(
            embed=brand_embed(self.bot, description=f"Set **{tier.upper()}** reward role to {role.mention}.")
        )

    @commands.Cog.listener()
    async def on_message_delete(self, message: discord.Message):
        if not message.guild or message.author.bot:
            return
        self.bot.sniped_messages[message.channel.id] = message
        await send_master_log(
            self.bot,
            message.guild,
            "modlogs",
            "Message Deleted",
            f"**Author:** {message.author.mention} (`{message.author.id}`)\n**Channel:** {message.channel.mention}\n**Content:** {message.content or '*[Attachment/Embed]*'}",
            color=0xED4245,
        )

    @commands.Cog.listener()
    async def on_message_edit(self, before: discord.Message, after: discord.Message):
        if not before.guild or before.author.bot or before.content == after.content:
            return
        self.bot.edited_messages[before.channel.id] = (before, after)
        await send_master_log(
            self.bot,
            before.guild,
            "modlogs",
            "Message Edited",
            f"**Author:** {before.author.mention}\n**Channel:** {before.channel.mention}\n**Before:** {before.content}\n**After:** {after.content}",
            color=0xFEE75C,
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(ConfigLogsCog(bot))
