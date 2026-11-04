import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backup_hub.api import app, settings


class ApiTests(unittest.TestCase):
    def test_bearer_authentication_and_swagger(self):
        with TestClient(app) as client, patch.object(settings, "api_token", "test-token"):
            url = "/search?scope=netbackup&type=jobs&asset=master01"
            self.assertEqual(client.get(url).status_code, 401)
            self.assertEqual(client.get(url, headers={"Authorization": "Bearer wrong"}).status_code, 401)
            with patch("backup_hub.api.opensearch"), patch("backup_hub.api.search") as search:
                search.return_value = {"hits": {"total": {"value": 0, "relation": "eq"}, "hits": []}}
                response = client.get(url, headers={"Authorization": "Bearer test-token"})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["items"], [])
            schema = client.get("/openapi.json").json()
            self.assertEqual(schema["components"]["securitySchemes"]["BearerToken"]["scheme"], "bearer")
            self.assertEqual(schema["paths"]["/search"]["get"]["security"], [{"BearerToken": []}])
            self.assertNotIn("test-token", str(schema))
            self.assertEqual(client.get("/docs").status_code, 200)
            with patch.object(settings, "api_token", ""):
                self.assertEqual(client.get(url).status_code, 503)
