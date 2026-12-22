from pathlib import Path
from unittest.mock import patch

import pandas as pd
from django.contrib.auth import get_user_model
from django.test import override_settings
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from analytics.ai.providers.gemini import MockAIProvider
from analytics.inspection import inspect_workbook
from analytics.models import DataRow, Dataset, MetricDefinition, UploadedFile

User = get_user_model()


@override_settings(AI_PROVIDER="mock", ANALYTICS_PROCESS_SYNC=True)
class UploadDiscoveryTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="data.ops",
            email="data@example.com",
            password="Secret123!",
            name="Data Ops",
        )
        self.other = User.objects.create_user(
            username="other.ops",
            email="other@example.com",
            password="Secret123!",
            name="Other Ops",
        )
        self.token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token.key}")

    def _temp_dir(self):
        from django.conf import settings

        root = Path(settings.BASE_DIR) / "media" / "test_uploads"
        root.mkdir(parents=True, exist_ok=True)
        return root

    def _write_csv(self, path: Path):
        df = pd.DataFrame(
            [
                {
                    "Product Code": "P1",
                    "Product Name": "Phone",
                    "Available Qty": 12,
                    "Purchase Price": 100,
                    "Selling Price": 150,
                },
                {
                    "Product Code": "P2",
                    "Product Name": "Case",
                    "Available Qty": 40,
                    "Purchase Price": 5,
                    "Selling Price": 12,
                },
            ]
        )
        df.to_csv(path, index=False)

    def test_inspect_workbook_extracts_metadata(self):
        path = self._temp_dir() / "inventory.csv"
        self._write_csv(path)
        result = inspect_workbook(path, "inventory.csv")
        self.assertEqual(result["original_filename"], "inventory.csv")
        self.assertEqual(result["sheet_count"], 1)
        self.assertEqual(result["sheets"][0]["row_count"], 2)
        cols = [c["original_name"] for c in result["sheets"][0]["columns"]]
        self.assertIn("Product Code", cols)

    def test_upload_rejects_bad_extension(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        bad = SimpleUploadedFile("notes.txt", b"hello", content_type="text/plain")
        response = self.client.post("/analytics/files/", {"file": bad}, format="multipart")
        self.assertEqual(response.status_code, 400)

    def test_upload_and_process_creates_dataset_rows(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        path = self._temp_dir() / "inventory.csv"
        self._write_csv(path)
        upload = SimpleUploadedFile(
            "inventory.csv",
            path.read_bytes(),
            content_type="text/csv",
        )

        canned = {
            "discovery": {
                "datasets": [
                    {
                        "source_sheet": "csv",
                        "name": "Warehouse Inventory",
                        "domain": "Inventory",
                        "description": "Stock levels",
                        "confidence": 0.91,
                        "filename_conflict": False,
                        "discovery_status": "classified",
                        "quality_warnings": [],
                        "columns": [
                            {
                                "original_name": "Product Code",
                                "normalized_name": "product_code",
                                "inferred_type": "string",
                                "semantic_type": "identifier",
                                "description": "SKU",
                                "is_dimension": True,
                                "is_measure": False,
                                "confidence": 0.9,
                            },
                            {
                                "original_name": "Available Qty",
                                "normalized_name": "available_qty",
                                "inferred_type": "integer",
                                "semantic_type": "quantity",
                                "description": "On hand",
                                "is_dimension": False,
                                "is_measure": True,
                                "confidence": 0.95,
                            },
                        ],
                        "suggested_metrics": [
                            {
                                "name": "Total Stock Quantity",
                                "description": "Sum of available qty",
                                "formula": "sum:Available Qty",
                                "format": "number",
                            }
                        ],
                    }
                ],
                "relationships": [],
            }
        }

        with patch(
            "analytics.pipeline.get_ai_provider",
            return_value=MockAIProvider(canned),
        ):
            response = self.client.post(
                "/analytics/files/",
                {"file": upload},
                format="multipart",
            )

        self.assertEqual(response.status_code, 201)
        uploaded = UploadedFile.objects.get(user=self.user)
        self.assertIn(
            uploaded.processing_status,
            {
                UploadedFile.ProcessingStatus.COMPLETED,
                UploadedFile.ProcessingStatus.NEEDS_REVIEW,
            },
        )
        dataset = Dataset.objects.get(user=self.user)
        self.assertEqual(dataset.domain, "Inventory")
        self.assertEqual(DataRow.objects.filter(dataset=dataset).count(), 2)
        self.assertTrue(
            MetricDefinition.objects.filter(
                user=self.user, name="Total Stock Quantity"
            ).exists()
        )

        preview = self.client.get(f"/analytics/datasets/{dataset.id}/preview/")
        self.assertEqual(preview.status_code, 200)
        self.assertEqual(len(preview.data["rows"]), 2)

        other_token = Token.objects.create(user=self.other)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {other_token.key}")
        response = self.client.get("/analytics/datasets/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, [])

    def test_metric_unavailable_without_data(self):
        MetricDefinition.objects.create(
            user=self.user,
            name="Total Sales",
            formula="sum:Total@999",
            source_datasets=[999],
            source_column="Total",
            aggregation="SUM",
            created_by="ai",
        )
        response = self.client.get("/analytics/metrics/compute/")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["metrics"][0]["available"])
