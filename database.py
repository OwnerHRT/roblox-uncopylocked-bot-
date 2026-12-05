import aiosqlite
import json
from typing import Any

DB_PATH = "rblx_uncopylocked.db"


class Database:
    def __init__(self, path: str = DB_PATH):
        self.path = path

    async def init(self):
        async with aiosqlite.connect(self.path) as db:
            await db.executescript(
                """
                CREATE TABLE IF NOT EXISTS guild_config (
                    guild_id INTEGER PRIMARY KEY,
                    data TEXT NOT NULL DEFAULT '{}'
                );
                CREATE TABLE IF NOT EXISTS warnings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER,
                    user_id INTEGER,
                    moderator_id INTEGER,
                    reason TEXT,
                    created_at INTEGER
                );
                CREATE TABLE IF NOT EXISTS giveaways (
                    message_id INTEGER PRIMARY KEY,
                    guild_id INTEGER,
                    channel_id INTEGER,
                    host_id INTEGER,
                    prize TEXT,
                    winners_count INTEGER,
                    end_ts INTEGER,
                    ended INTEGER DEFAULT 0,
                    entrants TEXT DEFAULT '[]',
                    winner_ids TEXT DEFAULT '[]'
                );
                CREATE TABLE IF NOT EXISTS loas (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER,
                    user_id INTEGER,
                    reason TEXT,
                    end_ts INTEGER,
                    removed_roles TEXT DEFAULT '[]',
                    active INTEGER DEFAULT 1
                );
                CREATE TABLE IF NOT EXISTS reaction_roles (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER,
                    channel_id INTEGER,
                    message_id INTEGER,
                    emoji TEXT,
                    role_id INTEGER
                );
                CREATE TABLE IF NOT EXISTS user_stats (
                    guild_id INTEGER,
                    user_id INTEGER,
                    xp INTEGER DEFAULT 0,
                    level INTEGER DEFAULT 0,
                    msg_daily INTEGER DEFAULT 0,
                    msg_weekly INTEGER DEFAULT 0,
                    msg_monthly INTEGER DEFAULT 0,
                    msg_total INTEGER DEFAULT 0,
                    invites INTEGER DEFAULT 0,
                    boosts INTEGER DEFAULT 0,
                    candy INTEGER DEFAULT 0,
                    last_trick_ts INTEGER DEFAULT 0,
                    link_violations INTEGER DEFAULT 0,
                    roblox_id TEXT DEFAULT '',
                    roblox_username TEXT DEFAULT '',
                    PRIMARY KEY (guild_id, user_id)
                );
                CREATE TABLE IF NOT EXISTS dm_memory (
                    user_id INTEGER PRIMARY KEY,
                    friendship INTEGER DEFAULT 0,
                    history TEXT DEFAULT '[]'
                );
                CREATE TABLE IF NOT EXISTS reminders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    channel_id INTEGER,
                    message TEXT,
                    remind_ts INTEGER,
                    done INTEGER DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS tempbans (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER,
                    user_id INTEGER,
                    unban_ts INTEGER,
                    done INTEGER DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS sticky_messages (
                    channel_id INTEGER PRIMARY KEY,
                    guild_id INTEGER,
                    content TEXT,
                    last_message_id INTEGER
                );
                """
            )
            await db.commit()

    async def get_config(self, guild_id: int) -> dict[str, Any]:
        async with aiosqlite.connect(self.path) as db:
            async with db.execute(
                "SELECT data FROM guild_config WHERE guild_id = ?", (guild_id,)
            ) as cursor:
                row = await cursor.fetchone()
                if not row:
                    return {}
                return json.loads(row[0])

    async def set_config(self, guild_id: int, updates: dict[str, Any]) -> dict[str, Any]:
        cfg = await self.get_config(guild_id)
        cfg.update(updates)
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                "INSERT INTO guild_config (guild_id, data) VALUES (?, ?) "
                "ON CONFLICT(guild_id) DO UPDATE SET data = excluded.data",
                (guild_id, json.dumps(cfg)),
            )
            await db.commit()
        return cfg

    async def reset_config_key(self, guild_id: int, key: str | None = None):
        if key is None:
            await self.set_config(guild_id, {})
            return
        cfg = await self.get_config(guild_id)
        cfg.pop(key, None)
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                "UPDATE guild_config SET data = ? WHERE guild_id = ?",
                (json.dumps(cfg), guild_id),
            )
            await db.commit()

    async def get_user_stats(self, guild_id: int, user_id: int) -> dict[str, Any]:
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM user_stats WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id),
            ) as cur:
                row = await cur.fetchone()
                if row:
                    return dict(row)
            await db.execute(
                "INSERT OR IGNORE INTO user_stats (guild_id, user_id) VALUES (?, ?)",
                (guild_id, user_id),
            )
            await db.commit()
            return {
                "guild_id": guild_id,
                "user_id": user_id,
                "xp": 0,
                "level": 0,
                "msg_daily": 0,
                "msg_weekly": 0,
                "msg_monthly": 0,
                "msg_total": 0,
                "invites": 0,
                "boosts": 0,
                "candy": 0,
                "last_trick_ts": 0,
                "link_violations": 0,
                "roblox_id": "",
                "roblox_username": "",
            }

    async def update_user_stats(self, guild_id: int, user_id: int, **fields):
        await self.get_user_stats(guild_id, user_id)
        cols = ", ".join(f"{k} = ?" for k in fields)
        vals = list(fields.values()) + [guild_id, user_id]
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                f"UPDATE user_stats SET {cols} WHERE guild_id = ? AND user_id = ?",
                vals,
            )
            await db.commit()
