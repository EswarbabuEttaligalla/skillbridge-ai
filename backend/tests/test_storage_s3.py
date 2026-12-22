"""Supabase S3 compatibility: path-style addressing, SigV4, ContentType."""

import io
import uuid

from app.core.config import get_settings
from app.services import storage
from app.services.storage import delete_private, read_private, save_private


class RecordingS3:
    def __init__(self):
        self.store: dict[str, bytes] = {}
        self.put_calls: list[dict] = []
        self.delete_calls: list[dict] = []

    def put_object(self, Bucket, Key, Body, ContentType=None):
        self.put_calls.append({"Bucket": Bucket, "Key": Key, "Body": Body, "ContentType": ContentType})
        self.store[Key] = Body

    def get_object(self, Bucket, Key):
        return {"Body": io.BytesIO(self.store[Key])}

    def delete_object(self, Bucket, Key):
        self.delete_calls.append({"Bucket": Bucket, "Key": Key})
        self.store.pop(Key, None)


def test_s3_client_config_uses_path_style_and_sigv4():
    config = storage._s3_client_config()
    assert config.s3 == {"addressing_style": "path"}
    assert config.signature_version == "s3v4"


def test_s3_client_built_with_endpoint_region_and_config(monkeypatch):
    captured = {}

    class FakeBoto3:
        @staticmethod
        def client(service, **kwargs):
            captured["service"] = service
            captured.update(kwargs)
            return object()

    monkeypatch.setitem(__import__("sys").modules, "boto3", FakeBoto3)
    monkeypatch.setattr(get_settings(), "s3_endpoint_url", "https://example.storage.test/storage/v1/s3")
    monkeypatch.setattr(get_settings(), "s3_region", "ap-southeast-1")
    monkeypatch.setattr(storage, "_s3_client", None)
    storage._s3()
    assert captured["service"] == "s3"
    assert captured["endpoint_url"] == "https://example.storage.test/storage/v1/s3"
    assert captured["region_name"] == "ap-southeast-1"
    assert captured["config"].s3 == {"addressing_style": "path"}
    assert captured["config"].signature_version == "s3v4"
    monkeypatch.setattr(storage, "_s3_client", None)


def test_upload_sends_pdf_content_type_and_opaque_key(monkeypatch):
    monkeypatch.setattr(get_settings(), "s3_bucket", "resumes")
    client = RecordingS3()
    user_id = uuid.uuid4()
    key = save_private(user_id, "My Resume.PDF", b"%PDF-data", s3_client=client)
    assert key.startswith(f"{user_id}/")
    assert key.endswith(".pdf")
    assert "My Resume" not in key
    (call,) = client.put_calls
    assert call["Bucket"] == "resumes"
    assert call["Key"] == key
    assert call["ContentType"] == "application/pdf"


def test_upload_sends_docx_content_type(monkeypatch):
    monkeypatch.setattr(get_settings(), "s3_bucket", "resumes")
    client = RecordingS3()
    save_private(uuid.uuid4(), "resume.docx", b"PK-data", s3_client=client)
    (call,) = client.put_calls
    assert call["ContentType"] == ("application/vnd.openxmlformats-officedocument.wordprocessingml.document")


def test_s3_download_and_delete_round_trip(monkeypatch):
    monkeypatch.setattr(get_settings(), "s3_bucket", "resumes")
    client = RecordingS3()
    key = save_private(uuid.uuid4(), "resume.pdf", b"%PDF-round-trip", s3_client=client)
    assert read_private(key, s3_client=client) == b"%PDF-round-trip"
    delete_private(key, s3_client=client)
    assert client.delete_calls == [{"Bucket": "resumes", "Key": key}]
    assert key not in client.store
