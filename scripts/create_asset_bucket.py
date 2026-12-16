from __future__ import annotations

import os

from nonprofit_uploads.infrai_storage import InfraiStorage


def main() -> None:
    bucket = os.environ.get("ASSET_BUCKET", "nonprofit-assets")
    storage = InfraiStorage()
    try:
        storage.create_bucket(bucket)
        print(f"Asset bucket ready: {bucket}")
    finally:
        storage.close()


if __name__ == "__main__":
    main()

