import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from backup_hub.config import Settings
from backup_hub.netbackup import filters
from backup_hub.netbackup.parsers import parse_job, parse_policy
from backup_hub.reports import read
from backup_hub.service import run


class CoreTests(unittest.TestCase):
    def test_filters_and_parser(self):
        with patch.object(filters, "POLICY_NAME_PARTS", ("PROD",)):
            self.assertTrue(filters.keep_policy({"name": "POL_PROD"}, {"name_field": "name"}))
            self.assertFalse(filters.keep_policy({"name": "DEV"}, {"name_field": "name"}))
        with patch.object(filters, "JOB_TYPES", {0}):
            self.assertTrue(filters.keep_job({"kind": 0}, {"job_type_field": "kind"}))
            self.assertFalse(filters.keep_job({"kind": 1}, {"job_type_field": "kind"}))
        source = {"policy_name": "A", "master_server": "master01", "ignored": True}
        self.assertEqual(parse_policy(source), {"name": "A", "asset": "master01"})
        self.assertIn("ignored", source)
        self.assertEqual(parse_job({"job_id": 42, "job_type": 0, "master_server": "master01"}),
                         {"id": 42, "type": 0, "asset": "master01"})

    def test_report_and_retry_only_failures(self):
        with tempfile.TemporaryDirectory() as directory:
            settings = Settings(reports_dir=Path(directory))
            mapping = {"name_field": "policy_name"}
            documents = [{"_index": "policies", "_id": str(i), "_source": {"policy_name": "A", "master_server": "master01"}} for i in range(2)]
            with patch.object(Settings, "mapping", return_value=mapping), \
                 patch("backup_hub.service.opensearch") as opensearch, \
                 patch("backup_hub.service.iter_documents", return_value=iter(documents)), \
                 patch("backup_hub.service.DPR") as dpr:
                opensearch.return_value.__enter__.return_value = MagicMock()
                dpr.return_value.send.side_effect = [200, TimeoutError()]
                first = run(settings, "netbackup", "policies")
                self.assertEqual(first["status"], "partial")
                self.assertEqual(read(Path(directory), first["id"])["counts"]["failed"], 1)
                original_key = first["items"][1]["key"]
                dpr.return_value.send.reset_mock(side_effect=True)
                dpr.return_value.send.return_value = 200
                second = run(settings, "netbackup", "policies", previous=first)
                self.assertEqual(second["counts"]["sent"], 1)
                self.assertEqual(second["items"][0]["key"], original_key)

    def test_configuration_failure_still_generates_report(self):
        with tempfile.TemporaryDirectory() as directory:
            settings = Settings(reports_dir=Path(directory))
            with patch.object(Settings, "mapping", side_effect=ValueError("Configuration absente")):
                report = run(settings, "netbackup", "policies")
            self.assertEqual(report["status"], "failed")
            self.assertTrue((Path(directory) / f'{report["id"]}.json').exists())
