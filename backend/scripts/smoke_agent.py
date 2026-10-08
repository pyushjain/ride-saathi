"""Opt-in Azure chat/schema and embedding smoke check; no ride or memory writes."""

import asyncio
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.core.config import Settings  # noqa: E402
from app.integrations.llm.azure import (  # noqa: E402
    AzureChat,
    AzureEmbeddings,
    strict_schema,
    validate_settings,
)
from app.modules.agent.schemas import Decision  # noqa: E402


async def main():
    settings = Settings()
    validate_settings(settings)
    async with httpx.AsyncClient(follow_redirects=False) as client:
        result = await AzureChat(settings, client).complete([
            {'role': 'system', 'content': 'Return intent HELP and null place_ref and query. This is a schema test.'},
            {'role': 'user', 'content': 'How does Ride Saathi work?'}], strict_schema(Decision))
        decision = Decision.model_validate_json(result['content'])
        if decision.intent != 'HELP':
            raise ValueError('Unexpected decision')
        vector = await AzureEmbeddings(settings, client).embed('Destination confirmed: City Hospital, Hyderabad')
        print(f'PASS: Azure structured decision and {len(vector)}-dimension embedding. No ride or memory writes.')


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except Exception as error:
        print('FAIL: ' + type(error).__name__ + '; details suppressed.', file=sys.stderr)
        raise SystemExit(1) from None
