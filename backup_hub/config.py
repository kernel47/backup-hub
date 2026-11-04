import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

PROJECT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_DIR / ".env", override=False)


@dataclass
class Settings:
    opensearch_url: str = field(default_factory=lambda: os.getenv("OPENSEARCH_URL", ""))
    opensearch_user: str = field(default_factory=lambda: os.getenv("OPENSEARCH_USER", ""))
    opensearch_password: str = field(default_factory=lambda: os.getenv("OPENSEARCH_PASSWORD", ""))
    dpr_url: str = field(default_factory=lambda: os.getenv("DPR_URL", ""))
    dpr_token: str = field(default_factory=lambda: os.getenv("DPR_TOKEN", ""))
    api_token: str = field(default_factory=lambda: os.getenv("API_TOKEN", ""))
    reports_dir: Path = field(default_factory=lambda: Path(os.getenv("REPORTS_DIR", "reports")))
    mapping_file: Path = field(default_factory=lambda: Path(os.getenv("MAPPING_FILE", "config.json")))

    def mapping(self, scope: str, data_type: str) -> dict:
        with self.mapping_file.open() as stream:
            mappings = json.load(stream)
        try:
            return mappings[scope][data_type]
        except KeyError as exc:
            raise ValueError(f"Périmètre non configuré : {scope}/{data_type}") from exc
