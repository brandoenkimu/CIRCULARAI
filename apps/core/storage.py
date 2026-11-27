"""Supabase Storage for uploaded photos, so they survive on hosts with a throw-away disk (Vercel).

Switched on by three environment variables (see settings.py). With none of them set, Django keeps
saving to the local media folder exactly as before. Uses plain HTTPS calls, so no extra package is needed.
"""

import mimetypes
import uuid
from urllib.parse import quote
import requests
from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.utils.deconstruct import deconstructible


@deconstructible
class SupabaseStorage(Storage):
    """Bucket must be PUBLIC (Storage -> New bucket -> Public). Files are named with a random id."""

    def __init__(self):
        self.base = settings.SUPABASE_URL.rstrip('/')
        self.bucket = settings.SUPABASE_BUCKET
        self.key = settings.SUPABASE_SERVICE_KEY

    @property
    def _headers(self):
        return {'Authorization': f'Bearer {self.key}', 'apikey': self.key}

    def _object_url(self, name):
        return f'{self.base}/storage/v1/object/{self.bucket}/{quote(name)}'

    def _save(self, name, content):
        folder, _, leaf = name.replace('\\', '/').rpartition('/')
        ext = leaf.rpartition('.')[2].lower() if '.' in leaf else 'jpg'
        name = f'{folder + "/" if folder else ""}{uuid.uuid4().hex}.{ext}'
        content.seek(0)
        r = requests.post(
            self._object_url(name),
            data=content.read(),
            headers={
                **self._headers,
                'Content-Type': mimetypes.guess_type(name)[0] or 'application/octet-stream',
                'x-upsert': 'true',
            },
            timeout=30,
        )
        if r.status_code >= 300:
            raise OSError(f'Supabase upload failed ({r.status_code}): {r.text[:200]}')
        return name

    def _open(self, name, mode='rb'):
        r = requests.get(self.url(name), timeout=30)
        if r.status_code >= 300:
            raise FileNotFoundError(name)
        return ContentFile(r.content, name=name)

    def exists(self, name):
        return False  # names are random, so a clash cannot happen

    def delete(self, name):
        try:
            requests.delete(self._object_url(name), headers=self._headers, timeout=15)
        except requests.RequestException:
            pass

    def url(self, name):
        return f'{self.base}/storage/v1/object/public/{self.bucket}/{quote(name)}'

    def size(self, name):
        return 0
