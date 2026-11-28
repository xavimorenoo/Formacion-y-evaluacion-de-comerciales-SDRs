"""Persist unique test data, verify after container recreation, then remove only that data."""

import argparse
import os
from uuid import UUID

import httpx
from redis.asyncio import Redis
from sqlalchemy import Column, MetaData, Table, Text, select

from app.bootstrap.async_runtime import run_async
from app.bootstrap.settings import Settings
from app.shared.persistence.database import Database

PAYLOAD = "Pein checkpoint 2 persistence verification"


async def execute(action: str, token: UUID) -> None:
    settings = Settings()
    assert settings.migration_database_url is not None
    assert settings.redis_url is not None
    database = Database(settings.migration_database_url.get_secret_value())
    table = Table(
        "verification_" + token.hex,
        MetaData(schema="pein_meta"),
        Column("payload", Text, nullable=False),
    )
    redis_key = "pein:verification:" + str(token)
    bucket = "pein-verification-" + token.hex
    base = os.environ["PEIN_TEST_SUPABASE_URL"] + "/storage/v1"
    secret = os.environ["PEIN_TEST_SUPABASE_SECRET"]
    headers = {"Authorization": "Bearer " + secret, "apikey": secret}
    try:
        async with (
            Redis.from_url(settings.redis_url.get_secret_value(), decode_responses=True) as redis,
            httpx.AsyncClient(headers=headers, timeout=15) as client,
        ):
            if action == "prepare":
                async with database.engine.begin() as connection:
                    await connection.run_sync(table.create)
                    await connection.execute(table.insert().values(payload=PAYLOAD))
                await redis.set(redis_key, PAYLOAD, ex=3600)
                response = await client.post(
                    base + "/bucket", json={"id": bucket, "name": bucket, "public": False}
                )
                response.raise_for_status()
                response = await client.post(
                    base + "/object/" + bucket + "/probe.txt",
                    content=PAYLOAD,
                    headers={"Content-Type": "text/plain"},
                )
                response.raise_for_status()
            elif action == "verify":
                async with database.engine.connect() as connection:
                    assert (
                        await connection.execute(select(table.c.payload))
                    ).scalar_one() == PAYLOAD
                assert await redis.get(redis_key) == PAYLOAD
                response = await client.get(base + "/object/" + bucket + "/probe.txt")
                response.raise_for_status()
                assert response.text == PAYLOAD
                async with httpx.AsyncClient(timeout=10) as anonymous:
                    public = await anonymous.get(base + "/object/public/" + bucket + "/probe.txt")
                    assert public.status_code != 200
            elif action == "cleanup":
                async with database.engine.begin() as connection:
                    await connection.run_sync(lambda sync: table.drop(sync, checkfirst=True))
                await redis.delete(redis_key)
                response = await client.request(
                    "DELETE", base + "/object/" + bucket, json={"prefixes": ["probe.txt"]}
                )
                if response.status_code not in {200, 404}:
                    response.raise_for_status()
                response = await client.delete(base + "/bucket/" + bucket)
                if response.status_code not in {200, 404}:
                    response.raise_for_status()
        print("PostgreSQL, Redis and private Storage persistence: " + action + " OK")
    finally:
        await database.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "verify", "cleanup"))
    parser.add_argument("token", type=UUID)
    args = parser.parse_args()
    run_async(execute(args.action, args.token))
