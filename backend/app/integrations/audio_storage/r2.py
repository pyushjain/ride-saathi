"""Private S3-compatible R2 objects. SDK bodies and credentials never enter errors."""

import asyncio

from app.integrations.audio_storage import StorageError


class R2AudioStore:
    name = "r2"

    def __init__(self, endpoint, bucket, access_key, secret_key, *, client=None):
        self.bucket = bucket
        if client is None:
            import boto3
            from botocore.config import Config

            client = boto3.client(
                "s3", endpoint_url=endpoint, region_name="auto",
                aws_access_key_id=access_key, aws_secret_access_key=secret_key,
                config=Config(connect_timeout=2, read_timeout=3,
                              retries={"total_max_attempts": 1},
                              request_checksum_calculation="when_required",
                              response_checksum_validation="when_required"),
            )
        self.client = client

    async def _call(self, method, **kwargs):
        try:
            await asyncio.to_thread(method, Bucket=self.bucket, **kwargs)
        except Exception as error:
            status = getattr(error, "response", {}).get("ResponseMetadata", {}).get("HTTPStatusCode")
            raise StorageError(status is None or status in (408, 409, 429) or status >= 500) from None

    async def upload(self, key, audio):
        # R2 objects are private unless bucket-level public access is explicitly enabled.
        await self._call(self.client.put_object, Key=key, Body=audio, ContentType="audio/ogg")

    async def delete(self, key):
        await self._call(self.client.delete_object, Key=key)

    def close(self):
        self.client.close()
