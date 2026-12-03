"""Private object storage. No bytes are buffered in web requests."""

from functools import cached_property

import boto3
from botocore.client import Config
from botocore.exceptions import BotoCoreError, ClientError

from apps.core.exceptions import DomainError

from .config import option


class StorageUnavailable(DomainError):
    status_code = 503
    default_code = "media_storage_unavailable"
    default_detail = "Media storage is temporarily unavailable."


class ObjectStore:
    def _client(self, public=False):
        if not option("S3_ACCESS_KEY") or not option("S3_SECRET_KEY"):
            raise StorageUnavailable()
        endpoint = option("S3_PUBLIC_ENDPOINT") if public else option("S3_ENDPOINT")
        return boto3.client(
            "s3",
            endpoint_url=endpoint or None,
            region_name=option("S3_REGION"),
            aws_access_key_id=option("S3_ACCESS_KEY"),
            aws_secret_access_key=option("S3_SECRET_KEY"),
            config=Config(
                signature_version="s3v4",
                connect_timeout=3,
                read_timeout=10,
                retries={"max_attempts": 2},
                s3={"addressing_style": "path"},
            ),
        )

    @cached_property
    def client(self):
        return self._client()

    @cached_property
    def signer(self):
        return self._client(public=True)

    def call(self, operation, **kwargs):
        try:
            return getattr(self.client, operation)(Bucket=option("S3_BUCKET"), **kwargs)
        except (BotoCoreError, ClientError) as exc:
            raise StorageUnavailable() from exc

    def begin(self, key, content_type):
        return self.call("create_multipart_upload", Key=key, ContentType=content_type)["UploadId"]

    def part_url(self, upload, number):
        try:
            return self.signer.generate_presigned_url(
                "upload_part",
                Params={
                    "Bucket": option("S3_BUCKET"),
                    "Key": upload.video.source_key,
                    "UploadId": upload.upload_id,
                    "PartNumber": number,
                },
                ExpiresIn=900,
            )
        except (BotoCoreError, ClientError) as exc:
            raise StorageUnavailable() from exc

    def parts(self, upload):
        response = self.call("list_parts", Key=upload.video.source_key, UploadId=upload.upload_id)
        return [{"number": p["PartNumber"], "etag": p["ETag"], "bytes": p["Size"]} for p in response.get("Parts", [])]

    def complete(self, upload, parts):
        self.call(
            "complete_multipart_upload",
            Key=upload.video.source_key,
            UploadId=upload.upload_id,
            MultipartUpload={"Parts": [{"PartNumber": p["number"], "ETag": p["etag"]} for p in parts]},
        )

    def head(self, key):
        try:
            return self.client.head_object(Bucket=option("S3_BUCKET"), Key=key)
        except ClientError as exc:
            if exc.response["Error"]["Code"] in {"404", "NoSuchKey", "NotFound"}:
                return None
            raise StorageUnavailable() from exc
        except BotoCoreError as exc:
            raise StorageUnavailable() from exc

    def abort(self, upload):
        try:
            self.client.abort_multipart_upload(
                Bucket=option("S3_BUCKET"), Key=upload.video.source_key, UploadId=upload.upload_id
            )
        except ClientError as exc:
            if exc.response["Error"]["Code"] != "NoSuchUpload":
                raise StorageUnavailable() from exc
        except BotoCoreError as exc:
            raise StorageUnavailable() from exc

    def text(self, key):
        response = self.call("get_object", Key=key)
        with response["Body"] as body:
            data = body.read(128 * 1024 + 1)
        if len(data) > 128 * 1024:
            raise StorageUnavailable()
        return data.decode("utf-8")

    def asset_url(self, key):
        try:
            return self.signer.generate_presigned_url(
                "get_object", Params={"Bucket": option("S3_BUCKET"), "Key": key}, ExpiresIn=60
            )
        except (BotoCoreError, ClientError) as exc:
            raise StorageUnavailable() from exc
