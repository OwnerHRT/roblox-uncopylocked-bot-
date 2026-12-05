import io
import discord
from discord import app_commands
from discord.ext import commands
from helpers import brand_embed, is_admin, is_staff, send_master_log


class TicketPanelView(discord.ui.View):
    def __init__(self, bot: commands.Bot):
        super().__init__(timeout=None)
        self.bot = bot

    async def _open_ticket(self, interaction: discord.Interaction, category_label: str):
        guild = interaction.guild
        cfg = await self.bot.db.get_config(guild.id)
        cat = guild.get_channel(cfg.get("ticketcategory", 0))
        support_role = guild.get_role(cfg.get("ticketrole", 0))

        overwrites = {
            guild.default_role: discord.PermissionOverwrite(read_messages=False),
            interaction.user: discord.PermissionOverwrite(read_messages=True, send_messages=True, attach_files=True),
            guild.me: discord.PermissionOverwrite(read_messages=True, send_messages=True, manage_channels=True),
        }
        if support_role:
            overwrites[support_role] = discord.PermissionOverwrite(read_messages=True, send_messages=True)

        channel = await guild.create_text_channel(
            name=f"{category_label.lower()}-{interaction.user.name}",
            category=cat if isinstance(cat, discord.CategoryChannel) else None,
            overwrites=overwrites,
            topic=f"Ticket Owner: {interaction.user.id} | Type: {category_label}",
        )

        embed = brand_embed(
            self.bot,
            title=f"🎟️ {category_label} Ticket",
            description=f"Welcome {interaction.user.mention}! Support will be with you shortly.\nUse `/close` when your issue is resolved.",
        )
        ping = f"{interaction.user.mention} {support_role.mention if support_role else ''}"
        await channel.send(content=ping, embed=embed)
        await interaction.response.send_message(f"Ticket created: {channel.mention}", ephemeral=True)
        await send_master_log(
            self.bot, guild, "ticketlogs", "Ticket Opened",
            f"**User:** {interaction.user.mention}\n**Category:** {category_label}\n**Channel:** {channel.mention}",
        )

    @discord.ui.button(label="Support", emoji="🛠️", style=discord.ButtonStyle.secondary, custom_id="ticket_support")
    async def btn_support(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._open_ticket(interaction, "Support")

    @discord.ui.button(label="Aero", emoji="💎", style=discord.ButtonStyle.secondary, custom_id="ticket_aero")
    async def btn_aero(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._open_ticket(interaction, "Aero")

    @discord.ui.button(label="Report", emoji="🚨", style=discord.ButtonStyle.secondary, custom_id="ticket_report")
    async def btn_report(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._open_ticket(interaction, "Report")


class AppReviewView(discord.ui.View):
    def __init__(self, bot: commands.Bot, applicant_id: int, position: str):
        super().__init__(timeout=None)
        self.bot = bot
        self.applicant_id = applicant_id
        self.position = position

    @discord.ui.button(label="Approve", style=discord.ButtonStyle.success, emoji="✅")
    async def approve(self, interaction: discord.Interaction, button: discord.ui.Button):
        member = interaction.guild.get_member(self.applicant_id)
        cfg = await self.bot.db.get_config(interaction.guild_id)
        reward_role = interaction.guild.get_role(cfg.get("approle", 0))
        if member and reward_role:
            await member.add_roles(reward_role)
        if member:
            try:
                await member.send(f"🎉 Congratulations! Your **{self.position}** application in **{interaction.guild.name}** was **APPROVED**!")
            except Exception:
                pass
        for item in self.children:
            item.disabled = True
        await interaction.response.edit_message(view=self)
        await interaction.followup.send(f"✅ Application approved by {interaction.user.mention}.")

    @discord.ui.button(label="Deny", style=discord.ButtonStyle.danger, emoji="❌")
    async def deny(self, interaction: discord.Interaction, button: discord.ui.Button):
        member = interaction.guild.get_member(self.applicant_id)
        if member:
            try:
                await member.send(f"Thank you for applying for **{self.position}** in **{interaction.guild.name}**. Unfortunately, your application was denied at this time.")
            except Exception:
                pass
        for item in self.children:
            item.disabled = True
        await interaction.response.edit_message(view=self)
        await interaction.followup.send(f"❌ Application denied by {interaction.user.mention}.")


class StaffAppModal(discord.ui.Modal):
    def __init__(self, bot: commands.Bot, position: str):
        super().__init__(title=f"{position} Application")
        self.bot = bot
        self.position = position
        self.age_tz = discord.ui.TextInput(label="Age & Timezone", required=True, max_length=100)
        self.experience = discord.ui.TextInput(label="Past Experience", style=discord.TextStyle.paragraph, required=True)
        self.why = discord.ui.TextInput(label="Why should we pick you?", style=discord.TextStyle.paragraph, required=True)
        self.add_item(self.age_tz)
        self.add_item(self.experience)
        self.add_item(self.why)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.send_message(f"✅ Your **{self.position}** application has been submitted!", ephemeral=True)
        review_view = AppReviewView(self.bot, interaction.user.id, self.position)
        await send_master_log(
            self.bot,
            interaction.guild,
            "applogs",
            f"📄 New {self.position} Application",
            f"**Applicant:** {interaction.user.mention} (`{interaction.user.id}`)",
            color=0x5865F2,
            fields=[
                ("Age & Timezone", self.age_tz.value, False),
                ("Experience", self.experience.value, False),
                ("Why Pick You", self.why.value, False),
            ],
            view=review_view,
        )


class ApplicationPanelView(discord.ui.View):
    def __init__(self, bot: commands.Bot, closed_positions: set[str] | None = None):
        super().__init__(timeout=None)
        self.bot = bot
        closed = closed_positions or set()
        for child in self.children:
            if isinstance(child, discord.ui.Button) and child.label.lower() in closed:
                child.disabled = True

    @discord.ui.button(label="Moderator", style=discord.ButtonStyle.primary, custom_id="app_mod")
    async def app_mod(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(StaffAppModal(self.bot, "Moderator"))

    @discord.ui.button(label="Leaker", style=discord.ButtonStyle.primary, custom_id="app_leaker")
    async def app_leaker(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(StaffAppModal(self.bot, "Leaker"))

    @discord.ui.button(label="Partnership Manager", style=discord.ButtonStyle.primary, custom_id="app_pm")
    async def app_pm(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(StaffAppModal(self.bot, "Partnership Manager"))


class TicketsAppsCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def cog_load(self):
        self.bot.add_view(TicketPanelView(self.bot))
        self.bot.add_view(ApplicationPanelView(self.bot))

    @app_commands.command(name="setup_tickets", description="Spawns the ticket panel")
    @is_admin()
    async def setup_tickets(self, interaction: discord.Interaction):
        embed = brand_embed(
            self.bot,
            title="🎟️ Support Tickets",
            description=(
                "Click a button below to open a ticket in the relevant category.\n\n"
                "🛠️ **Support** - General inquiries\n"
                "💎 **Aero** - Premium support\n"
                "🚨 **Report** - Report a member or issue"
            ),
        )
        await interaction.channel.send(embed=embed, view=TicketPanelView(self.bot))
        await interaction.response.send_message("Ticket panel spawned.", ephemeral=True)

    @app_commands.command(name="add", description="[Staff] Add a member to the current ticket")
    @is_staff()
    async def ticket_add(self, interaction: discord.Interaction, member: discord.Member):
        await interaction.channel.set_permissions(member, read_messages=True, send_messages=True)
        await interaction.response.send_message(embed=brand_embed(self.bot, description=f"Added {member.mention} to this ticket."))
        await send_master_log(self.bot, interaction.guild, "ticketlogs", "Ticket Member Added", f"**Member:** {member.mention}\n**Ticket:** {interaction.channel.mention}\n**By:** {interaction.user.mention}")

    @app_commands.command(name="remove", description="[Staff] Remove a member from the current ticket")
    @is_staff()
    async def ticket_remove(self, interaction: discord.Interaction, member: discord.Member):
        await interaction.channel.set_permissions(member, overwrite=None)
        await interaction.response.send_message(embed=brand_embed(self.bot, description=f"Removed {member.mention} from this ticket."))
        await send_master_log(self.bot, interaction.guild, "ticketlogs", "Ticket Member Removed", f"**Member:** {member.mention}\n**Ticket:** {interaction.channel.mention}\n**By:** {interaction.user.mention}")

    @app_commands.command(name="close", description="Close the current ticket with a reason")
    async def ticket_close(self, interaction: discord.Interaction, reason: str = "Resolved"):
        await interaction.response.send_message(f"Closing ticket in 3 seconds... Reason: **{reason}**")
        lines = []
        async for msg in interaction.channel.history(limit=500, oldest_first=True):
            lines.append(f"[{msg.created_at.strftime('%Y-%m-%d %H:%M')}] {msg.author}: {msg.content}")
        transcript = discord.File(io.BytesIO("\n".join(lines).encode("utf-8")), filename=f"transcript-{interaction.channel.name}.txt")
        await send_master_log(
            self.bot, interaction.guild, "ticketlogs", "Ticket Closed",
            f"**Ticket:** `{interaction.channel.name}`\n**Closed By:** {interaction.user.mention}\n**Reason:** {reason}",
            color=0xED4245, file=transcript,
        )
        await interaction.channel.delete(reason=reason)

    @app_commands.command(name="stop", description="[Staff] Toggle the AI auto-reply on/off in this ticket")
    @is_staff()
    async def stop_ticket_ai(self, interaction: discord.Interaction):
        if interaction.channel_id in self.bot.stopped_tickets:
            self.bot.stopped_tickets.remove(interaction.channel_id)
            state = "enabled"
        else:
            self.bot.stopped_tickets.add(interaction.channel_id)
            state = "disabled"
        await interaction.response.send_message(embed=brand_embed(self.bot, description=f"AI auto-reply **{state}** in this ticket."))

    @app_commands.command(name="setup_applications", description="Spawns the application panel")
    @is_admin()
    async def setup_applications(self, interaction: discord.Interaction):
        cfg = await self.bot.db.get_config(interaction.guild_id)
        closed = set(cfg.get("closed_apps", []))
        embed = brand_embed(
            self.bot,
            title="📄 Staff Applications",
            description="We are looking for dedicated members! Click a button below to apply for a position.",
            color=0x5865F2,
        )
        await interaction.channel.send(embed=embed, view=ApplicationPanelView(self.bot, closed))
        await interaction.response.send_message("Application panel spawned.", ephemeral=True)

    @app_commands.command(name="toggle_app", description="Open or close applications for a role")
    @is_admin()
    async def toggle_app(self, interaction: discord.Interaction, position: str):
        cfg = await self.bot.db.get_config(interaction.guild_id)
        closed = set(cfg.get("closed_apps", []))
        pos = position.lower()
        if pos in closed:
            closed.remove(pos)
            status = "OPENED"
        else:
            closed.add(pos)
            status = "CLOSED"
        await self.bot.db.set_config(interaction.guild_id, {"closed_apps": list(closed)})
        await interaction.response.send_message(embed=brand_embed(self.bot, description=f"Applications for **{position}** are now **{status}**."))


async def setup(bot: commands.Bot):
    await bot.add_cog(TicketsAppsCog(bot))
