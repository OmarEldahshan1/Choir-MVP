from typing import Protocol

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.types import GroupMemory, ParsedMessage, Response


class HandlerServices(Protocol):
    """Optional services container passed to every handler.

    Handlers that don't need services ignore the argument. The dispatcher always
    passes the same services object so the call shape stays uniform.
    """

    arq: object  # arq Pool (or test fake)


class Handler(Protocol):
    async def handle(
        self,
        msg: ParsedMessage,
        memory: GroupMemory,
        session: AsyncSession,
        services: HandlerServices | None = None,
    ) -> Response: ...
