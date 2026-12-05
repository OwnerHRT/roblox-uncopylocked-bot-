import re
import time
import random
import aiohttp
import aiosqlite
import discord
from discord import app_commands
from discord.ext import commands, tasks
from helpers import brand_embed, is_admin, is_staff, parse_duration

EIGHT_BALL = ["Yes, definitely.", "Without a doubt.", "Ask again later.", "Cannot predict now.", "Don't count on it.", "My sources say no."]
SPOOKY_FACTS = [
    "Jack-o'-lanterns were originally carved out of turnips in Ireland.",
    "Samhainophobia is the fear of Halloween.",
    "Full moons on Halloween only happen roughly once every 19 years.",
]


class FunUtilsCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.reminder_loop.start()

    def cog_unload(self):
        self.reminder_loop.cancel()

    @tasks.loop(seconds=15)
    async def reminder_loop(self):
        now = int(time.time())
        async with aiosqlite.connect(self.bot.db.path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM reminders WHERE done = 0 AND remind_ts <= ?", (now,)) as cur:
                rows = await cur.fetchall()
            for r in rows:
                user = self.bot.get_user(r["user_id"])
                if user:
                    try:
                        await user.send(f"⏰ **Reminder:** {r['message']}")
                    except Exception:
                        pass
                await db.execute("UPDATE reminders SET done = 1 WHERE id = ?", (r["id"],))
            await db.commit()

    @reminder_loop.before_loop
    async def before_rem(self):
        await self.bot.wait_until_ready()

    @app_commands.command(name="8ball", description="Ask the magic 8-ball a question")
    async def eight_ball(self, interaction: discord.Interaction, question: str):
        await interaction.response.send_message(embed=brand_embed(self.bot, title="🎱 Magic 8-Ball", description=f"**Q:** {question}\n**A:** {random.choice(EIGHT_BALL)}"))

    @app_commands.command(name="choose", description="Randomly pick one option from a list you give it")
    async def choose(self, interaction: discord.Interaction, options: str):
        items = [x.strip() for x in options.split(",") if x.strip()]
        await interaction.response.send_message(f"🎯 I choose: **{random.choice(items)}**")

    @app_commands.command(name="coinflip", description="Flip a coin")
    async def coinflip(self, interaction: discord.Interaction):
        await interaction.response.send_message(f"🪙 The coin landed on **{random.choice(['Heads', 'Tails'])}**!")

    @app_commands.command(name="dice", description="Roll some dice, e.g. 2d6")
    async def dice(self, interaction: discord.Interaction, notation: str = "1d6"):
        m = re.match(r"^(\d+)d(\d+)$", notation.lower())
        if not m:
            return await interaction.response.send_message("Use format like `2d6`.", ephemeral=True)
        count, sides = min(int(m.group(1)), 20), min(int(m.group(2)), 100)
        rolls = [random.randint(1, sides) for _ in range(count)]
        await interaction.response.send_message(f"🎲 Rolled `{notation}`: **{rolls}** (Total: **{sum(rolls)}**)")

    @app_commands.command(name="game", description="Play a fun mini-game in this channel")
    async def game(self, interaction: discord.Interaction):
        num = random.randint(1, 10)
        await interaction.response.send_message("🎮 Guess my number between **1 and 10**! Type it in chat.")
        msg = await self.bot.wait_for("message", timeout=15.0, check=lambda m: m.author == interaction.user and m.channel == interaction.channel)
        if msg.content.strip() == str(num):
            await interaction.followup.send(f"🎉 Correct! It was **{num}**!")
        else:
            await interaction.followup.send(f"❌ Nope, it was **{num}**!")

    @app_commands.command(name="ship", description="Calculate a fun compatibility score between two members")
    async def ship(self, interaction: discord.Interaction, member1: discord.Member, member2: discord.Member):
        score = (member1.id + member2.id) % 101
        await interaction.response.send_message(embed=brand_embed(self.bot, title="💘 Compatibility Ship", description=f"{member1.mention} ❤️ {member2.mention}\n**Match Score:** `{score}%`"))

    @app_commands.command(name="randomcolor", description="Generate a random color swatch")
    async def randomcolor(self, interaction: discord.Interaction):
        val = random.randint(0, 0xFFFFFF)
        await interaction.response.send_message(embed=brand_embed(self.bot, title="🎨 Random Color", description=f"**Hex:** `#{val:06X}`", color=val))

    @app_commands.command(name="define", description="Look up a word's dictionary definition")
    async def define(self, interaction: discord.Interaction, word: str):
        async with aiohttp.ClientSession() as session:
            async with session.get(f"https://api.dictionaryapi.dev/api/v2/entries/en/{word}") as resp:
                if resp.status != 200:
                    return await interaction.response.send_message("Definition not found.", ephemeral=True)
                data = await resp.json()
        meaning = data[0]["meanings"][0]["definitions"][0]["definition"]
        await interaction.response.send_message(embed=brand_embed(self.bot, title=f"📖 {word.capitalize()}", description=meaning))

    @app_commands.command(name="createpoll", description="Create an interactive poll with a live-results voting menu")
    async def createpoll(self, interaction: discord.Interaction, question: str, option1: str, option2: str, option3: str | None = None):
        opts = [o for o in [option1, option2, option3] if o]
        emojis = ["1️⃣", "2️⃣", "3️⃣"]
        desc = "\n".join(f"{emojis[i]} {opt}" for i, opt in enumerate(opts))
        msg = await interaction.channel.send(embed=brand_embed(self.bot, title=f"📊 {question}", description=desc))
        for i in range(len(opts)):
            await msg.add_reaction(emojis[i])
        await interaction.response.send_message("Poll created!", ephemeral=True)

    @app_commands.command(name="ping", description="Check the bot's latency")
    async def ping(self, interaction: discord.Interaction):
        await interaction.response.send_message(f"🏓 Pong! `{round(self.bot.latency * 1000)}ms`")

    @app_commands.command(name="botinfo", description="See bot stats — latency, server/member count, uptime")
    async def botinfo(self, interaction: discord.Interaction):
        total_members = sum(g.member_count or 0 for g in self.bot.guilds)
        desc = f"**Servers:** {len(self.bot.guilds)}\n**Members:** {total_members}\n**Latency:** {round(self.bot.latency * 1000)}ms"
        await interaction.response.send_message(embed=brand_embed(self.bot, title="🤖 Bot Info", description=desc))

    @app_commands.command(name="remindme", description="Set a personal reminder — I'll DM you when it's time")
    async def remindme(self, interaction: discord.Interaction, duration: str, reminder: str):
        secs = parse_duration(duration)
        if not secs:
            return await interaction.response.send_message("Invalid duration.", ephemeral=True)
        ts = int(time.time()) + secs
        async with aiosqlite.connect(self.bot.db.path) as db:
            await db.execute("INSERT INTO reminders (user_id, channel_id, message, remind_ts) VALUES (?, ?, ?, ?)", (interaction.user.id, interaction.channel_id, reminder, ts))
            await db.commit()
        await interaction.response.send_message(f"⏰ I'll remind you <t:{ts}:R>: **{reminder}**", ephemeral=True)

    @app_commands.command(name="snipe", description="Show the most recently deleted message in this channel")
    async def snipe(self, interaction: discord.Interaction):
        msg = self.bot.sniped_messages.get(interaction.channel_id)
        if not msg:
            return await interaction.response.send_message("Nothing to snipe.", ephemeral=True)
        await interaction.response.send_message(embed=brand_embed(self.bot, title=f"Deleted by {msg.author.display_name}", description=msg.content or "*[No text]*"))

    @app_commands.command(name="editsnipe", description="Show the most recently edited message in this channel")
    async def editsnipe(self, interaction: discord.Interaction):
        pair = self.bot.edited_messages.get(interaction.channel_id)
        if not pair:
            return await interaction.response.send_message("Nothing to edit-snipe.", ephemeral=True)
        before, after = pair
        await interaction.response.send_message(embed=brand_embed(self.bot, title=f"Edited by {before.author.display_name}", description=f"**Before:** {before.content}\n**After:** {after.content}"))

    @app_commands.command(name="afk", description="Mark yourself as AFK — cleared automatically next time you message")
    async def afk(self, interaction: discord.Interaction, reason: str = "AFK"):
        self.bot.afk_users[(interaction.guild_id, interaction.user.id)] = reason
        await interaction.response.send_message(f"💤 {interaction.user.mention} is now AFK: **{reason}**")

    @app_commands.command(name="afkwhitelist", description="[Admin] Add/remove a channel where AFK ping notices are allowed to post (toggles)")
    @is_admin()
    async def afkwhitelist(self, interaction: discord.Interaction, channel: discord.TextChannel):
        cfg = await self.bot.db.get_config(interaction.guild_id)
        chs = set(cfg.get("afk_channels", []))
        if channel.id in chs:
            chs.remove(channel.id)
        else:
            chs.add(channel.id)
        await self.bot.db.set_config(interaction.guild_id, {"afk_channels": list(chs)})
        await interaction.response.send_message(f"Updated AFK whitelist for {channel.mention}.", ephemeral=True)

    @app_commands.command(name="afkwhitelistlist", description="See every channel currently whitelisted for AFK ping notices")
    async def afkwhitelistlist(self, interaction: discord.Interaction):
        cfg = await self.bot.db.get_config(interaction.guild_id)
        desc = ", ".join(f"<#{cid}>" for cid in cfg.get("afk_channels", [])) or "All channels allowed."
        await interaction.response.send_message(embed=brand_embed(self.bot, title="AFK Whitelisted Channels", description=desc))

    @app_commands.command(name="stick", description="[Staff] Stick a message to the bottom of this channel")
    @is_staff()
    async def stick(self, interaction: discord.Interaction, message: str):
        msg = await interaction.channel.send(message)
        async with aiosqlite.connect(self.bot.db.path) as db:
            await db.execute(
                "INSERT INTO sticky_messages (channel_id, guild_id, content, last_message_id) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(channel_id) DO UPDATE SET content = excluded.content, last_message_id = excluded.last_message_id",
                (interaction.channel_id, interaction.guild_id, message, msg.id),
            )
            await db.commit()
        await interaction.response.send_message("Sticky message set.", ephemeral=True)

    @app_commands.command(name="removesticky", description="[Staff] Remove the sticky message from this channel")
    @is_staff()
    async def removesticky(self, interaction: discord.Interaction):
        async with aiosqlite.connect(self.bot.db.path) as db:
            await db.execute("DELETE FROM sticky_messages WHERE channel_id = ?", (interaction.channel_id,))
            await db.commit()
        await interaction.response.send_message("Sticky message removed.", ephemeral=True)

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if not message.guild or message.author.bot:
            return
        if (message.guild.id, message.author.id) in self.bot.afk_users:
            del self.bot.afk_users[(message.guild.id, message.author.id)]
            await message.channel.send(f"👋 Welcome back {message.author.mention}, I removed your AFK!", delete_after=5)
        for u in message.mentions:
            reason = self.bot.afk_users.get((message.guild.id, u.id))
            if reason:
                await message.channel.send(f"💤 **{u.display_name}** is currently AFK: {reason}", delete_after=6)

        async with aiosqlite.connect(self.bot.db.path) as db:
            async with db.execute("SELECT content, last_message_id FROM sticky_messages WHERE channel_id = ?", (message.channel.id,)) as cur:
                row = await cur.fetchone()
            if row and row[1] != message.id:
                try:
                    old_msg = await message.channel.fetch_message(row[1])
                    await old_msg.delete()
                except Exception:
                    pass
                new_msg = await message.channel.send(row[0])
                await db.execute("UPDATE sticky_messages SET last_message_id = ? WHERE channel_id = ?", (new_msg.id, message.channel.id))
                await db.commit()

    @app_commands.command(name="activitycheck", description="[Staff] Post an activity check — members confirm by reacting ✅")
    @is_staff()
    async def activitycheck(self, interaction: discord.Interaction, note: str = "React with ✅ to confirm you are active!"):
        msg = await interaction.channel.send(embed=brand_embed(self.bot, title="📋 Staff Activity Check", description=note))
        await msg.add_reaction("✅")
        await interaction.response.send_message(f"Activity check posted (Message ID: `{msg.id}`).", ephemeral=True)

    @app_commands.command(name="activitycheckresults", description="[Staff] See who has/hasn't reacted ✅ to an activity check")
    @is_staff()
    async def activitycheckresults(self, interaction: discord.Interaction, message_id: str):
        msg = await interaction.channel.fetch_message(int(message_id))
        reacted = set()
        for r in msg.reactions:
            if str(r.emoji) == "✅":
                async for u in r.users():
                    if not u.bot:
                        reacted.add(u.id)
        cfg = await self.bot.db.get_config(interaction.guild_id)
        staff_role = interaction.guild.get_role(cfg.get("staffrole", 0))
        staff_members = staff_role.members if staff_role else [m for m in interaction.guild.members if not m.bot and m.guild_permissions.manage_messages]
        yes_list = ", ".join(m.mention for m in staff_members if m.id in reacted) or "None"
        no_list = ", ".join(m.mention for m in staff_members if m.id not in reacted) or "None"
        await interaction.response.send_message(
            embed=brand_embed(self.bot, title="Activity Check Results", description=f"**✅ Active:** {yes_list}\n**❌ Inactive:** {no_list}")
        )

    info_group = app_commands.Group(name="info", description="Server, user, role, and channel info commands")

    @app_commands.command(name="avatar", description="Show a user's avatar")
    async def avatar(self, interaction: discord.Interaction, member: discord.Member | None = None):
        target = member or interaction.user
        embed = brand_embed(self.bot, title=f"{target.display_name}'s Avatar")
        embed.set_image(url=target.display_avatar.url)
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="userinfo", description="Get info about a user")
    async def userinfo(self, interaction: discord.Interaction, member: discord.Member | None = None):
        t = member or interaction.user
        desc = f"**ID:** `{t.id}`\n**Created:** <t:{int(t.created_at.timestamp())}:R>\n**Joined:** <t:{int(t.joined_at.timestamp())}:R>\n**Top Role:** {t.top_role.mention}"
        embed = brand_embed(self.bot, title=t.display_name, description=desc)
        embed.set_thumbnail(url=t.display_avatar.url)
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="serverinfo", description="Get info about the server")
    async def serverinfo(self, interaction: discord.Interaction):
        g = interaction.guild
        desc = f"**Owner:** {g.owner.mention}\n**Members:** {g.member_count}\n**Boosts:** {g.premium_subscription_count}\n**Channels:** {len(g.channels)}"
        await interaction.response.send_message(embed=brand_embed(self.bot, title=g.name, description=desc))

    @app_commands.command(name="serverstats", description="Get server statistics")
    async def serverstats(self, interaction: discord.Interaction):
        g = interaction.guild
        bots = sum(1 for m in g.members if m.bot)
        humans = g.member_count - bots
        await interaction.response.send_message(
            embed=brand_embed(self.bot, title="📊 Server Stats", description=f"**Total:** {g.member_count}\n**Humans:** {humans}\n**Bots:** {bots}\n**Boosts:** {g.premium_subscription_count}")
        )

    @info_group.command(name="banner", description="Show a user's profile banner")
    async def info_banner(self, interaction: discord.Interaction, member: discord.Member | None = None):
        user = await self.bot.fetch_user((member or interaction.user).id)
        if not user.banner:
            return await interaction.response.send_message("User has no banner.", ephemeral=True)
        embed = brand_embed(self.bot, title=f"{user.display_name}'s Banner")
        embed.set_image(url=user.banner.url)
        await interaction.response.send_message(embed=embed)

    @info_group.command(name="channel", description="Get detailed info about a channel")
    async def info_channel(self, interaction: discord.Interaction, channel: discord.TextChannel | None = None):
        ch = channel or interaction.channel
        await interaction.response.send_message(embed=brand_embed(self.bot, title=f"#{ch.name}", description=f"**ID:** `{ch.id}`\n**Category:** {ch.category}\n**Slowmode:** {ch.slowmode_delay}s"))

    @info_group.command(name="emojis", description="List every custom emoji in this server")
    async def info_emojis(self, interaction: discord.Interaction):
        emojis = " ".join(str(e) for e in interaction.guild.emojis[:50]) or "No custom emojis."
        await interaction.response.send_message(embed=brand_embed(self.bot, title="Server Emojis", description=emojis))

    @info_group.command(name="firstmessage", description="Get a jump link to the first message ever sent in this channel")
    async def info_firstmessage(self, interaction: discord.Interaction):
        async for m in interaction.channel.history(limit=1, oldest_first=True):
            return await interaction.response.send_message(f"🔗 First message: {m.jump_url}")

    @info_group.command(name="inrole", description="List members who have a specific role")
    async def info_inrole(self, interaction: discord.Interaction, role: discord.Role):
        members = ", ".join(m.mention for m in role.members[:40]) or "No members."
        await interaction.response.send_message(embed=brand_embed(self.bot, title=f"Members in {role.name} ({len(role.members)})", description=members))

    @info_group.command(name="role", description="Get detailed info about a role")
    async def info_role(self, interaction: discord.Interaction, role: discord.Role):
        await interaction.response.send_message(embed=brand_embed(self.bot, title=role.name, description=f"**ID:** `{role.id}`\n**Members:** {len(role.members)}\n**Color:** `{role.color}`"))

    @info_group.command(name="roles", description="List every role in the server with member counts")
    async def info_roles(self, interaction: discord.Interaction):
        roles = "\n".join(f"{r.mention} — `{len(r.members)}` members" for r in reversed(interaction.guild.roles[1:35]))
        await interaction.response.send_message(embed=brand_embed(self.bot, title="Server Roles", description=roles))

    @info_group.command(name="servericon", description="Show the server's icon at full size")
    async def info_servericon(self, interaction: discord.Interaction):
        if not interaction.guild.icon:
            return await interaction.response.send_message("No server icon.", ephemeral=True)
        embed = brand_embed(self.bot, title=f"{interaction.guild.name} Icon")
        embed.set_image(url=interaction.guild.icon.url)
        await interaction.response.send_message(embed=embed)

    halloween_group = app_commands.Group(name="halloween", description="Halloween seasonal event commands")

    @app_commands.command(name="candy", description="Check your (or someone else's) Halloween Candy")
    async def candy(self, interaction: discord.Interaction, member: discord.Member | None = None):
        t = member or interaction.user
        s = await self.bot.db.get_user_stats(interaction.guild_id, t.id)
        await interaction.response.send_message(embed=brand_embed(self.bot, title="🍬 Halloween Candy", description=f"{t.mention} has **{s['candy']}** Candy!"))

    @app_commands.command(name="trickortreat", description="Knock on a door for Candy — but beware of tricks! (once an hour)")
    async def trickortreat(self, interaction: discord.Interaction):
        s = await self.bot.db.get_user_stats(interaction.guild_id, interaction.user.id)
        now = int(time.time())
        if now - s["last_trick_ts"] < 3600:
            return await interaction.response.send_message(f"⏳ You can trick-or-treat again <t:{s['last_trick_ts'] + 3600}:R>!", ephemeral=True)
        delta = random.choice([10, 15, 25, -5])
        new_candy = max(0, s["candy"] + delta)
        await self.bot.db.update_user_stats(interaction.guild_id, interaction.user.id, candy=new_candy, last_trick_ts=now)
        msg = f"🍬 Treat! You got **+{delta} Candy**!" if delta > 0 else f"👻 Trick! A ghost stole **{abs(delta)} Candy**!"
        await interaction.response.send_message(msg)

    @app_commands.command(name="halloweenleaderboard", description="See who has the most Halloween Candy")
    async def halloweenleaderboard(self, interaction: discord.Interaction):
        async with aiosqlite.connect(self.bot.db.path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT user_id, candy FROM user_stats WHERE guild_id = ? ORDER BY candy DESC LIMIT 10", (interaction.guild_id,)) as cur:
                rows = await cur.fetchall()
        desc = "\n".join(f"**#{i+1}** <@{r['user_id']}> — `{r['candy']}` 🍬" for i, r in enumerate(rows)) or "No candy collected yet."
        await interaction.response.send_message(embed=brand_embed(self.bot, title="🎃 Halloween Leaderboard", description=desc))

    @halloween_group.command(name="carve", description="Carve a random jack-o'-lantern")
    async def hw_carve(self, interaction: discord.Interaction):
        faces = ["🎃 Scary Jack-o'-Lantern", "😈 Evil Grin Pumpkin", "👻 Ghostly Pumpkin", "😸 Cat Pumpkin"]
        await interaction.response.send_message(f"You carved a **{random.choice(faces)}**!")

    @halloween_group.command(name="event", description="[Staff] Post the Halloween event announcement banner")
    @is_staff()
    async def hw_event(self, interaction: discord.Interaction):
        await interaction.channel.send(embed=brand_embed(self.bot, title="🎃 Halloween Event Live!", description="Use `/trickortreat`, `/candy`, and `/halloween gift` to climb the `/halloweenleaderboard`!", color=0xFF7518))
        await interaction.response.send_message("Banner posted.", ephemeral=True)

    @halloween_group.command(name="fact", description="Learn a spooky fact")
    async def hw_fact(self, interaction: discord.Interaction):
        await interaction.response.send_message(f"🦇 **Spooky Fact:** {random.choice(SPOOKY_FACTS)}")

    @halloween_group.command(name="gift", description="Give some of your Candy to another member")
    async def hw_gift(self, interaction: discord.Interaction, member: discord.Member, amount: app_commands.Range[int, 1, 10000]):
        sender = await self.bot.db.get_user_stats(interaction.guild_id, interaction.user.id)
        if sender["candy"] < amount:
            return await interaction.response.send_message("Not enough Candy!", ephemeral=True)
        rec = await self.bot.db.get_user_stats(interaction.guild_id, member.id)
        await self.bot.db.update_user_stats(interaction.guild_id, interaction.user.id, candy=sender["candy"] - amount)
        await self.bot.db.update_user_stats(interaction.guild_id, member.id, candy=rec["candy"] + amount)
        await interaction.response.send_message(f"🍬 {interaction.user.mention} gifted **{amount} Candy** to {member.mention}!")

    @halloween_group.command(name="pumpkin", description="[Staff] Drop a pumpkin — first to grab it wins Candy")
    @is_staff()
    async def hw_pumpkin(self, interaction: discord.Interaction):
        view = discord.ui.View(timeout=60)
        btn = discord.ui.Button(label="Grab Pumpkin!", emoji="🎃", style=discord.ButtonStyle.success)

        async def grab_cb(btn_int: discord.Interaction):
            btn.disabled = True
            s = await self.bot.db.get_user_stats(btn_int.guild_id, btn_int.user.id)
            await self.bot.db.update_user_stats(btn_int.guild_id, btn_int.user.id, candy=s["candy"] + 50)
            await btn_int.response.edit_message(content=f"🎃 {btn_int.user.mention} grabbed the pumpkin and won **50 Candy**!", view=view)

        btn.callback = grab_cb
        view.add_item(btn)
        await interaction.response.send_message("🎃 A wild pumpkin appeared! Click to grab it!", view=view)


async def setup(bot: commands.Bot):
    await bot.add_cog(FunUtilsCog(bot))
