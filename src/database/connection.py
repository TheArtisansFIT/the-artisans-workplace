"""Create a MongoDB connection from explicit configuration."""

from datetime import timezone

from bson.codec_options import CodecOptions
from pymongo import MongoClient
from pymongo.server_api import ServerApi


def connect_database(uri: str, database_name: str):
    client = MongoClient(
        uri,
        server_api=ServerApi("1"),
        serverSelectionTimeoutMS=5000,
        connectTimeoutMS=5000,
    )
    try:
        client.admin.command("ping")
        return client.get_database(
            database_name, codec_options=CodecOptions(tz_aware=True, tzinfo=timezone.utc)
        )
    except Exception:
        client.close()
        raise
