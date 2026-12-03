from urllib.parse import urlparse

from botocore.exceptions import ClientError
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.community_media.config import option
from apps.community_media.storage import ObjectStore


class Command(BaseCommand):
    help = "Initialize the dedicated PRIVATE media bucket, upload CORS and abandoned multipart lifecycle."

    def add_arguments(self, parser):
        parser.add_argument("--local", action="store_true", help="Allow private HTTP endpoints for isolated development only")

    def handle(self, *args, **options):
        endpoint = option("S3_ENDPOINT")
        if endpoint and urlparse(endpoint).scheme != "https" and not options["local"]:
            raise CommandError("Use HTTPS in production, or --local for an isolated development endpoint.")
        client = ObjectStore().client
        bucket = option("S3_BUCKET")
        try:
            client.head_bucket(Bucket=bucket)
        except ClientError as exc:
            if exc.response["Error"]["Code"] not in {"404", "NoSuchBucket", "NotFound"}:
                raise
            args = {"Bucket": bucket}
            if option("S3_REGION") != "us-east-1":
                args["CreateBucketConfiguration"] = {"LocationConstraint": option("S3_REGION")}
            client.create_bucket(**args)
        # No public-read ACL or anonymous bucket policy is created.
        try:
            client.put_bucket_cors(Bucket=bucket, CORSConfiguration={"CORSRules": [{
                "AllowedOrigins": [settings.SITE_URL], "AllowedMethods": ["PUT", "GET", "HEAD"],
                "AllowedHeaders": ["content-type", "x-amz-*"], "ExposeHeaders": ["ETag"], "MaxAgeSeconds": 600,
            }]})
        except ClientError as exc:
            if not options["local"] or exc.response["Error"]["Code"] != "NotImplemented":
                raise
            self.stdout.write("Local provider uses server CORS; configure MINIO_API_CORS_ALLOW_ORIGIN.")
        client.put_bucket_lifecycle_configuration(Bucket=bucket, LifecycleConfiguration={"Rules": [
            {"ID": "abort-incomplete", "Status": "Enabled", "Filter": {"Prefix": "sources/"}, "AbortIncompleteMultipartUpload": {"DaysAfterInitiation": 1}},
            {"ID": "expire-source-originals", "Status": "Enabled", "Filter": {"Prefix": "sources/"}, "Expiration": {"Days": 30}},
        ]})
        self.stdout.write("Private media bucket configured; published output retention is unchanged.")
