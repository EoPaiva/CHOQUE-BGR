from __future__ import annotations

import logging

from discord.ext import commands, tasks

from choque.course_bridge import CourseQualificationBridge

LOGGER = logging.getLogger(__name__)


class CourseBridgeSystem(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        services = bot.services
        self.bridge = CourseQualificationBridge(
            services.database, services.settings, services.audit, bot, bot.guild_id
        )
        bot.course_bridge = self.bridge
        self.prepared = False
        self.next_catalog_refresh = 0

    def cog_unload(self):
        self.reconcile.cancel()
        self.bot.course_bridge = None

    @commands.Cog.listener()
    async def on_ready(self):
        if not self.bot.check_mode and not self.reconcile.is_running():
            self.reconcile.start()

    @commands.Cog.listener()
    async def on_member_join(self, member):
        modules = getattr(getattr(self.bot, "services", None), "modules", None)
        enabled = modules is None or await modules.is_enabled(member.guild.id, "COURSE_BRIDGE")
        if not self.bot.check_mode and enabled:
            await self.bridge.member_joined(member)

    @tasks.loop(seconds=5)
    async def reconcile(self):
        try:
            modules = getattr(getattr(self.bot, "services", None), "modules", None)
            if modules is not None and not await modules.is_enabled(
                self.bot.guild_id, "COURSE_BRIDGE"
            ):
                return
            pair = await self.bridge.pair()
            if not pair:
                self.prepared = False
                return
            if not self.prepared:
                if not await self.bridge.ingest_audit():
                    return
                await self.bridge.provision_catalog()
                while await self.bridge.ingest() == 500:
                    pass
                if not await self.bridge.settings.get(pair[0], "course_bridge_backfill_done", False):
                    await self.bridge.import_history()
                    # Complete REST enumeration, never infer absence from the cache.
                    # Interrupted import is safe: existing states/tombstones win.
                    for guild_id in pair:
                        guild = self.bot.get_guild(guild_id)
                        if guild is None:
                            raise RuntimeError("Guild da ponte indisponível")
                        async for member in guild.fetch_members(limit=None):
                            await self.bridge.import_roles(guild_id, member)
                    await self.bridge.settings.set(
                        pair[0], "course_bridge_backfill_done", True, actor_id=0
                    )
                self.prepared = True
            await self.bridge.ingest()
            # Individual legacy evaluations persist member_qualifications but
            # have no role outbox; consume their newly approved results too.
            await self.bridge.import_history()
            await self.bridge.repair_projections()
            if await self.bridge.ingest_audit():
                # Bounded batch; new revocations outrank historical grants.
                for _ in range(4):
                    if not await self.bridge.deliver_one():
                        break
            if self.bridge.clock() >= self.next_catalog_refresh:
                self.next_catalog_refresh = self.bridge.clock() + 1_800_000
                await self.bridge.provision_catalog()
                await self.bridge.refresh_catalog_message()
        except Exception:
            LOGGER.exception("Falha na ponte de conclusão de cursos; retentativa preservada")

    @reconcile.before_loop
    async def before_reconcile(self):
        await self.bot.wait_until_ready()


async def setup(bot):
    await bot.add_cog(CourseBridgeSystem(bot))
