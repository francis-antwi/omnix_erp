"""Cloudinary-backed media storage using signed delivery URLs.

Activated automatically when CLOUDINARY_URL is set. Stored file names use the
form "<resource_type>/<public_id>" so the resource type can be recovered later.
"""

import os
from urllib.parse import urlparse

from django.conf import settings
from django.core.files.storage import Storage
from django.utils.deconstruct import deconstructible


@deconstructible
class CloudinaryMediaStorage(Storage):
    """Django storage backend that uploads files to Cloudinary and serves signed URLs."""

    def __init__(self, folder: str | None = None):
        self.folder = folder or getattr(settings, "CLOUDINARY_UPLOAD_FOLDER", "erp")
        self._configured = False

    def _configure(self):
        if self._configured:
            return
        import cloudinary

        cloudinary_url = getattr(settings, "CLOUDINARY_URL", "") or ""
        if not cloudinary_url:
            raise RuntimeError("CLOUDINARY_URL is not configured.")
        cloudinary.config(cloudinary_url=cloudinary_url, secure=True)
        self._configured = True

    @staticmethod
    def _split(name: str) -> tuple[str, str]:
        if "/" in name:
            resource_type, public_id = name.split("/", 1)
            if resource_type in {"image", "video", "raw"}:
                return resource_type, public_id
        return "image", name

    def _save(self, name, content):
        """Upload the file to Cloudinary and return a storage name."""
        self._configure()
        import cloudinary.uploader

        content_type = getattr(content, "content_type", "") or ""
        if content_type.startswith("image/"):
            resource_type = "image"
        elif content_type.startswith("video/"):
            resource_type = "video"
        else:
            resource_type = "raw"
        base = os.path.basename(name)
        public_id = os.path.splitext(base)[0]
        try:
            content.seek(0)
        except (AttributeError, ValueError):
            pass
        result = cloudinary.uploader.upload(
            content,
            folder=f"{self.folder}/{resource_type}",
            public_id=public_id,
            resource_type=resource_type,
            use_filename=True,
            unique_filename=True,
            overwrite=False,
        )
        return f"{resource_type}/{result['public_id']}"

    def exists(self, name):
        """Cloudinary de-duplicates names, so existence is assumed."""
        return False

    def delete(self, name):
        """Destroy the resource in Cloudinary, ignoring missing resources."""
        self._configure()
        import cloudinary.uploader

        resource_type, public_id = self._split(name)
        try:
            cloudinary.uploader.destroy(public_id, resource_type=resource_type, invalidate=True)
        except Exception:  # pragma: no cover - network failures must not break deletes
            pass

    def url(self, name):
        """Return an authenticated, signed, secure delivery URL."""
        self._configure()
        from cloudinary import CloudinaryResource

        resource_type, public_id = self._split(name)
        resource = CloudinaryResource(public_id, resource_type=resource_type)
        return resource.build_url(secure=True, sign_url=True, type="upload")

    def size(self, name):
        """Return the resource size in bytes (0 when unknown)."""
        self._configure()
        import cloudinary.api

        resource_type, public_id = self._split(name)
        try:
            data = cloudinary.api.resource(public_id, resource_type=resource_type)
            return data.get("bytes", 0)
        except Exception:  # pragma: no cover
            return 0

    def get_valid_name(self, name):
        """Keep the base name only; Cloudinary organises folders automatically."""
        return os.path.basename(name)

    def get_available_name(self, name, max_length=None):
        """Return the original name; Cloudinary handles uniqueness."""
        return name


def cloudinary_configured() -> bool:
    """Return True when a Cloudinary URL is configured."""
    url = getattr(settings, "CLOUDINARY_URL", "") or ""
    return bool(url and urlparse(url).scheme == "cloudinary")
