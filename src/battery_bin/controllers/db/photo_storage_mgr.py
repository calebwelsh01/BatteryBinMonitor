import sys
import time
import json
import logging
from datetime import datetime

import xml.etree.ElementTree as ET
from pathlib import Path
from xml.dom import minidom

import supabase

class PhotoStorageMgr:
    SUPABASE_BUCKET_NAME = "battery-photos"
    SUPABASE_TABLE_NAME = "battery_readings"
    SUPABASE_STATE_FILENAME = ".uploaded_state.json"

    def __init__(self,url=None,key=None) -> None:
        self.last_db_sync = float("-inf")
        self._db_client = None
        if (url is not None and key is not None):
            self.set_supabase_client(url, key)

        # print(f"Created PhotoStorageMgr: {self}")

    def set_supabase_client(self,url, key):
        self._db_client = self.make_supabase_client(url, key)

    # ===========================================================================
    # Supabase upload + backlog sync
    # ===========================================================================
    def make_supabase_client(self,url, key) -> supabase.Client|None:
        # logging.info(f"make_supabase_client: {url} {key}")

        if not url:
            print("\nWARNING: SUPABASE_URL not set - running without uploads.",
                file=sys.stderr)
            return None
        if not key:
            print("\nWARNING: SUPABASE_KEY not set - running without uploads.",
                file=sys.stderr)
            return None

        client = supabase.create_client(url, key)
        # logging.info(f"make_supabase_client: {client}")

        return client

    @property
    def storage(self):
        return self._db_client.storage if self._db_client is not None else None

    def load_state(self,bin_dir: Path) -> set|None:
        if self._db_client is None:
            return None

        path = bin_dir / PhotoStorageMgr.SUPABASE_STATE_FILENAME
        if path.exists():
            try:
                return set(json.loads(path.read_text(encoding="utf-8")))
            except (json.JSONDecodeError, OSError):
                print("WARNING: upload state file unreadable - starting fresh.")
        return set()


    def save_state(self, bin_dir: Path, uploaded: set) -> None:
        (bin_dir / PhotoStorageMgr.SUPABASE_STATE_FILENAME).write_text(json.dumps(sorted(uploaded), indent=2), encoding="utf-8")

    def mark_uploaded(self, bin_dir: Path, image_name: str) -> None:
        uploaded = self.load_state(bin_dir)
        uploaded.add(image_name)
        self.save_state(bin_dir, uploaded)


    def upload_pair(self, image_path: Path, xml_path: Path) -> None:
        if self._db_client is None:
            return None
        
        """Upload the primary photo to Storage and upsert its row.
        photo_filename is unique, so re-uploads never duplicate rows."""
        reading = self.parse_reading_xml(xml_path)
        storage_path = image_path.name

        self._db_client.storage.from_(PhotoStorageMgr.SUPABASE_BUCKET_NAME).upload(
            storage_path,
            image_path.read_bytes(),
            file_options={"content-type": "image/jpeg", "upsert": "true"},
        )
        public_url = self._db_client.storage.from_(PhotoStorageMgr.SUPABASE_BUCKET_NAME).get_public_url(storage_path)

        self._db_client.table(PhotoStorageMgr.SUPABASE_TABLE_NAME).upsert(
            {
                "photo_filename": reading["photo_filename"] or storage_path,
                "photo_url": public_url,
                "is_battery": reading["is_battery"],
                "battery_type": reading["battery_type"],
                "reasoning": reading["reasoning"],
                "captured_at": reading["captured_at"] or None,
            },
            on_conflict="photo_filename",
        ).execute()

    def find_pairs(self, bin_dir: Path):
        """Yield (image_path, xml_path) for every XML that has a matching image.
        XMLs are named after the primary photo, so cam2 photos are never uploaded."""
        for xml_path in sorted(bin_dir.glob("*.xml")):
            for ext in (".jpg", ".jpeg", ".png"):
                candidate = xml_path.with_suffix(ext)
                if candidate.exists():
                    yield candidate, xml_path
                    break


    def sync_backlog(self, bin_dir: Path) -> None:
        if self._db_client is None:
            return None
        # print(f"sync_backlog: {client} {bin_dir}")

        uploaded = self.load_state(bin_dir)
        new = 0
        for image_path, xml_path in self.find_pairs(bin_dir):
            if image_path.name in uploaded:
                continue
            try:
                self.upload_pair(image_path, xml_path)
                uploaded.add(image_path.name)
                new += 1
            except Exception as e:
                print(f"ERROR uploading {image_path.name}: {e}", file=sys.stderr)
        if new:
            self.save_state(bin_dir, uploaded)
            print(f"Backlog sync: {new} file(s) uploaded.")

    def periodic_sync_backlog(self, bin_dir,sync_interval):
        if self._db_client is None:
            return None

        if time.monotonic() - self.last_db_sync >= sync_interval * 60:
            self.sync_backlog(bin_dir)
            self.last_db_sync = time.monotonic()

    # ===========================================================================
    # XML
    # ===========================================================================
    def write_result_xml(self, image_paths: list, ai_result: dict, xml_path: Path) -> Path:
        root = ET.Element("BatteryIdentification")
        for path in image_paths:
            ET.SubElement(root, "PhotoFilename").text = Path(path).name
        ET.SubElement(root, "IsBattery").text = str(ai_result["is_battery"]).lower()
        ET.SubElement(root, "BatteryType").text = ai_result["battery_type"]
        ET.SubElement(root, "Reasoning").text = ai_result["reasoning"]
        ET.SubElement(root, "Guess", {"type": "prediction"}).text = ai_result["guess"]
        ET.SubElement(root, "Timestamp").text = datetime.now().isoformat(timespec="seconds")

        pretty = minidom.parseString(ET.tostring(root, encoding="utf-8")).toprettyxml(indent="  ")
        xml_path.write_text(pretty, encoding="utf-8")
        logging.info(f"Result written to: {xml_path}")
        return xml_path


    def parse_reading_xml(self, xml_path: Path) -> dict:
        root = ET.parse(xml_path).getroot()

        def text_of(tag, default=""):
            el = root.find(tag)  # first <PhotoFilename> = primary camera
            return el.text if el is not None and el.text is not None else default

        return {
            "photo_filename": text_of("PhotoFilename"),
            "is_battery": text_of("IsBattery", "false").strip().lower() == "true",
            "battery_type": text_of("BatteryType", "unknown"),
            "reasoning": text_of("Reasoning", ""),
            "captured_at": text_of("Timestamp"),
        }