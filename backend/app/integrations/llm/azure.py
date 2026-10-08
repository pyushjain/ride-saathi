"""Azure OpenAI v1 adapter. Deployment names are not inferred from model branding."""

import asyncio
import math
from urllib.parse import urlsplit

import httpx

from app.integrations.llm import ModelError


def endpoint(value):
    parsed = urlsplit(value)
    if (parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password
            or parsed.query or parsed.fragment or parsed.path.rstrip('/') not in ('', '/openai', '/openai/v1')):
        raise ValueError('AZURE_OPENAI_ENDPOINT must be an HTTPS resource origin or /openai/v1 URL')
    return f'{parsed.scheme}://{parsed.netloc}/openai/v1/'


def validate_settings(settings):
    for name in ('azure_openai_endpoint', 'azure_openai_key', 'azure_openai_model_deployment',
                 'azure_openai_embedding_model_deployment'):
        if not getattr(settings, name).strip():
            raise ValueError(name.upper() + ' is required when VOICE_AGENT_ENABLED=true')
    endpoint(settings.azure_openai_endpoint)


def strict_schema(model):
    schema = model.model_json_schema()
    def visit(value):
        if isinstance(value, dict):
            if value.get('type') == 'object':
                value['additionalProperties'] = False
                value['required'] = list(value.get('properties', {}))
            value.pop('default', None)
            for item in value.values():
                visit(item)
        elif isinstance(value, list):
            for item in value:
                visit(item)
    visit(schema)
    return schema


class AzureAPI:
    def __init__(self, settings, client):
        self.base = endpoint(settings.azure_openai_endpoint)
        self.key, self.client = settings.azure_openai_key, client

    async def post(self, path, payload):
        # Only one transient retry. The coordinator's outer deadline bounds the entire run.
        for attempt in range(2):
            try:
                response = await self.client.post(self.base + path, json=payload,
                    headers={'api-key': self.key}, timeout=10)
                if response.status_code in (401, 403, 404):
                    raise ModelError('AGENT_CONFIGURATION')
                if response.status_code == 429 or response.status_code >= 500:
                    if attempt == 0:
                        await asyncio.sleep(0.3)
                        continue
                if not response.is_success:
                    raise ModelError()
                return response.json()
            except (httpx.HTTPError, ValueError):
                if attempt:
                    raise ModelError() from None
                await asyncio.sleep(0.3)
        raise ModelError()


class AzureChat(AzureAPI):
    def __init__(self, settings, client):
        super().__init__(settings, client)
        self.deployment = settings.azure_openai_model_deployment

    async def complete(self, messages, schema, tools=()):
        payload = dict(model=self.deployment, messages=messages, reasoning_effort='minimal',
                       max_completion_tokens=2200, store=False,
                       response_format={'type': 'json_schema', 'json_schema': {
                           'name': 'ride_result', 'strict': True, 'schema': schema}})
        if tools:
            payload.update(tools=list(tools), parallel_tool_calls=False)
        data = await self.post('chat/completions', payload)
        try:
            choice = data['choices'][0]
            message = choice['message']
            if choice['finish_reason'] not in ('stop', 'tool_calls') or message.get('refusal'):
                raise ModelError('AGENT_INVALID_RESULT')
            return message
        except (KeyError, IndexError, TypeError):
            raise ModelError('AGENT_INVALID_RESULT') from None


class AzureEmbeddings(AzureAPI):
    name = 'text-embedding-3-small:1536:v1'

    def __init__(self, settings, client):
        super().__init__(settings, client)
        self.deployment = settings.azure_openai_embedding_model_deployment

    async def embed(self, text):
        data = await self.post('embeddings', dict(model=self.deployment, input=text, dimensions=1536))
        try:
            vector = data['data'][0]['embedding']
            if len(vector) != 1536 or any(type(x) not in (float, int) or not math.isfinite(x) for x in vector):
                raise ValueError()
            return vector
        except (KeyError, IndexError, TypeError, ValueError):
            raise ModelError('EMBEDDING_INVALID') from None
