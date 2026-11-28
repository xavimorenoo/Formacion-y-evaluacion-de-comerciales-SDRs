"""Transaction-local context; never inherited by the next connection borrower."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


async def set_context(session: AsyncSession, **values: str) -> None:
    if not values:
        return
    expressions, parameters = [], {}
    for index, (key, value) in enumerate(values.items()):
        expressions.append(f"set_config(:key_{index}, :value_{index}, true)")
        parameters[f"key_{index}"] = "app." + key
        parameters[f"value_{index}"] = value
    await session.execute(text("SELECT " + ", ".join(expressions)), parameters)
