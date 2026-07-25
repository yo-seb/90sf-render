"""Google Drive storage.

Two credential paths, because Drive forces the split:

* **Service account** — simple, but a service account has no storage quota on
  a personal My Drive, so it can read but not upload there. Fine for
  downloads, and fine for uploads into a Shared Drive.
* **OAuth user credentials** — needed to upload into a personal My Drive.
  Supply a refresh token, client ID and client secret.

If both are configured, downloads use the service account and uploads use
OAuth. See ``docs/google-drive.md`` for how to mint the refresh token.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from shortsmith.utils import log

SCOPES = ["https://www.googleapis.com/auth/drive"]

_IMPORT_HINT = (
    "Google Drive support needs extra packages. Install them with:\n"
    "    pip install 'shortsmith[gdrive]'"
)


class GoogleDriveStorage:
    """Uploads renders to a Drive folder and downloads inputs by file ID."""

    name = "gdrive"

    def __init__(
        self,
        folder_id: str = "",
        service_account_json: str = "",
        refresh_token: str = "",
        client_id: str = "",
        client_secret: str = "",
        mime_type: str = "video/mp4",
    ):
        # Fall back to environment variables so CI can supply these as secrets.
        self.folder_id = folder_id or os.environ.get("SHORTSMITH_GDRIVE_FOLDER_ID", "")
        self.service_account_json = service_account_json or os.environ.get(
            "SHORTSMITH_GDRIVE_SERVICE_JSON", ""
        )
        self.refresh_token = refresh_token or os.environ.get("SHORTSMITH_GDRIVE_REFRESH_TOKEN", "")
        self.client_id = client_id or os.environ.get("SHORTSMITH_GDRIVE_CLIENT_ID", "")
        self.client_secret = client_secret or os.environ.get("SHORTSMITH_GDRIVE_CLIENT_SECRET", "")
        self.mime_type = mime_type

        if not (self.service_account_json or self.refresh_token):
            raise ValueError(
                "Google Drive needs credentials: set either a service account JSON "
                "(SHORTSMITH_GDRIVE_SERVICE_JSON) or OAuth user credentials "
                "(SHORTSMITH_GDRIVE_REFRESH_TOKEN + CLIENT_ID + CLIENT_SECRET)."
            )

    # ── public API ───────────────────────────────────────────────────────────
    def upload(self, path: Path, name: str) -> str:
        """Upload ``path`` as ``name``. Returns the Drive file ID."""
        if not self.folder_id:
            raise ValueError("no Drive folder ID configured — set SHORTSMITH_GDRIVE_FOLDER_ID")

        from googleapiclient.http import MediaFileUpload

        # Uploading to a personal My Drive requires a real user's quota.
        service = self._oauth_service() if self.refresh_token else self._service_account_service()
        media = MediaFileUpload(str(path), mimetype=self.mime_type, resumable=True)
        created = (
            service.files()
            .create(
                body={"name": name, "parents": [self.folder_id]},
                media_body=media,
                fields="id",
                supportsAllDrives=True,
            )
            .execute()
        )
        file_id = created["id"]
        log.info("uploaded %s to Drive (%s)", name, file_id)
        return file_id

    def download(self, reference: str, destination: Path) -> Path:
        """Download the Drive file with ID ``reference`` to ``destination``."""
        from googleapiclient.http import MediaIoBaseDownload

        service = (
            self._service_account_service() if self.service_account_json else self._oauth_service()
        )
        destination = Path(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)

        request = service.files().get_media(fileId=reference, supportsAllDrives=True)
        with open(destination, "wb") as handle:
            downloader = MediaIoBaseDownload(handle, request)
            done = False
            while not done:
                _status, done = downloader.next_chunk()

        log.info("downloaded Drive file %s to %s", reference, destination)
        return destination

    # ── credentials ──────────────────────────────────────────────────────────
    def _service_account_service(self):
        try:
            from google.oauth2 import service_account
        except ModuleNotFoundError as exc:
            raise RuntimeError(_IMPORT_HINT) from exc

        info = json.loads(self.service_account_json)
        credentials = service_account.Credentials.from_service_account_info(info, scopes=SCOPES)
        return self._build(credentials)

    def _oauth_service(self):
        try:
            from google.auth.transport.requests import Request
            from google.oauth2.credentials import Credentials
        except ModuleNotFoundError as exc:
            raise RuntimeError(_IMPORT_HINT) from exc

        if not (self.client_id and self.client_secret):
            raise ValueError(
                "OAuth upload needs SHORTSMITH_GDRIVE_CLIENT_ID and "
                "SHORTSMITH_GDRIVE_CLIENT_SECRET alongside the refresh token."
            )

        credentials = Credentials(
            token=None,
            refresh_token=self.refresh_token,
            client_id=self.client_id,
            client_secret=self.client_secret,
            token_uri="https://oauth2.googleapis.com/token",
            scopes=SCOPES,
        )
        credentials.refresh(Request())
        return self._build(credentials)

    @staticmethod
    def _build(credentials):
        try:
            from googleapiclient.discovery import build
        except ModuleNotFoundError as exc:
            raise RuntimeError(_IMPORT_HINT) from exc
        return build("drive", "v3", credentials=credentials, cache_discovery=False)
