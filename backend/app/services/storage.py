import os
import mimetypes
import httpx
from typing import Optional
from app.core.config import settings
from app.core.logging import logger

class StorageService:
    @staticmethod
    def upload_file(file_path: str, destination_name: str) -> str:
        """
        Uploads a file to Supabase Storage bucket 'college-documents'.
        Preserves local file path and mirrors to Supabase Storage.
        Returns the primary storage identifier.
        """
        if not settings.SUPABASE_URL or not (settings.SUPABASE_SERVICE_ROLE_KEY or settings.SUPABASE_ANON_KEY):
            logger.info("Supabase storage credentials not configured; stored locally in vault.")
            return file_path

        key = settings.SUPABASE_SERVICE_ROLE_KEY or settings.SUPABASE_ANON_KEY
        bucket = settings.STORAGE_BUCKET_NAME or "college-documents"
        url = f"{settings.SUPABASE_URL.rstrip('/')}/storage/v1/object/{bucket}/{destination_name}"

        mime_type, _ = mimetypes.guess_type(file_path)
        mime_type = mime_type or "application/octet-stream"

        try:
            headers = {
                "Authorization": f"Bearer {key}",
                "apikey": key,
                "Content-Type": mime_type,
                "x-upsert": "true"
            }
            with open(file_path, "rb") as f:
                with httpx.Client(timeout=30.0) as client:
                    res = client.post(url, headers=headers, content=f)
                    if res.status_code in (200, 201):
                        logger.info(f"Successfully uploaded {destination_name} to Supabase bucket '{bucket}'")
                        return f"{bucket}/{destination_name}"
                    else:
                        logger.warning(f"Supabase storage upload returned status {res.status_code}: {res.text}")
                        return file_path
        except Exception as e:
            logger.error(f"Failed to upload to Supabase storage: {e}")
            return file_path

    @staticmethod
    def download_to_file(storage_path: str, dest_path: str) -> bool:
        """Streams a file from local disk or Supabase Storage directly to dest_path."""
        if os.path.exists(storage_path):
            if os.path.abspath(storage_path) != os.path.abspath(dest_path):
                import shutil
                os.makedirs(os.path.dirname(dest_path), exist_ok=True)
                shutil.copyfile(storage_path, dest_path)
            return True

        if "/" in storage_path and settings.SUPABASE_URL:
            key = settings.SUPABASE_SERVICE_ROLE_KEY or settings.SUPABASE_ANON_KEY
            url = f"{settings.SUPABASE_URL.rstrip('/')}/storage/v1/object/authenticated/{storage_path}"
            headers = {"Authorization": f"Bearer {key}", "apikey": key}
            try:
                os.makedirs(os.path.dirname(dest_path), exist_ok=True)
                with httpx.Client(timeout=60.0) as client:
                    with client.stream("GET", url, headers=headers) as res:
                        if res.status_code == 200:
                            with open(dest_path, "wb") as out:
                                for chunk in res.iter_bytes(65536):
                                    out.write(chunk)
                            return True
                        logger.warning(f"Supabase storage download returned status {res.status_code}")
            except Exception as e:
                logger.error(f"Error streaming from Supabase storage: {e}")
                if os.path.exists(dest_path):
                    try:
                        os.remove(dest_path)
                    except OSError:
                        pass

        return False

    @staticmethod
    def get_file_bytes(storage_path: str) -> Optional[bytes]:
        """
        Retrieves file bytes from local disk or Supabase Storage.
        """
        if os.path.exists(storage_path):
            with open(storage_path, "rb") as f:
                return f.read()

        if "/" in storage_path and settings.SUPABASE_URL:
            key = settings.SUPABASE_SERVICE_ROLE_KEY or settings.SUPABASE_ANON_KEY
            url = f"{settings.SUPABASE_URL.rstrip('/')}/storage/v1/object/authenticated/{storage_path}"
            headers = {"Authorization": f"Bearer {key}", "apikey": key}
            try:
                with httpx.Client(timeout=30.0) as client:
                    res = client.get(url, headers=headers)
                    if res.status_code == 200:
                        return res.content
            except Exception as e:
                logger.error(f"Error fetching from Supabase storage: {e}")

        return None

    @staticmethod
    def delete_file(storage_path: str) -> None:
        """Deletes file from local disk and/or Supabase Storage bucket."""
        if storage_path and os.path.exists(storage_path):
            try:
                os.remove(storage_path)
            except OSError:
                pass

        local_candidate = os.path.join(settings.STORAGE_DIR, os.path.basename(storage_path or ""))
        if os.path.exists(local_candidate):
            try:
                os.remove(local_candidate)
            except OSError:
                pass

        if storage_path and "/" in storage_path and settings.SUPABASE_URL:
            key = settings.SUPABASE_SERVICE_ROLE_KEY or settings.SUPABASE_ANON_KEY
            if not key:
                return
            bucket = settings.STORAGE_BUCKET_NAME or "college-documents"
            prefix = f"{bucket}/"
            object_name = storage_path[len(prefix):] if storage_path.startswith(prefix) else storage_path
            url = f"{settings.SUPABASE_URL.rstrip('/')}/storage/v1/object/{bucket}/{object_name}"
            headers = {"Authorization": f"Bearer {key}", "apikey": key}
            try:
                with httpx.Client(timeout=20.0) as client:
                    client.delete(url, headers=headers)
            except Exception as e:
                logger.warning(f"Failed to delete object from Supabase storage: {e}")
