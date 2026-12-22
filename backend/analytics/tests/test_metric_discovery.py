from django.contrib.auth import get_user_model
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from analytics.metric_discovery import classify_column, discover_metrics_for_user
from analytics.models import (
    DataRow,
    Dataset,
    DatasetColumn,
    DatasetRelationship,
    MetricDefinition,
    UploadedFile,
)

User = get_user_model()


class MetricDiscoveryTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="metric.ops",
            email="metric@example.com",
            password="Secret123!",
            name="Metric Ops",
        )
        self.token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token.key}")

        uploaded = UploadedFile.objects.create(
            user=self.user,
            original_filename="sales.csv",
            file_type="csv",
            file_size=10,
            storage_path="/tmp/sales.csv",
            processing_status=UploadedFile.ProcessingStatus.COMPLETED,
        )
        self.dataset = Dataset.objects.create(
            user=self.user,
            uploaded_file=uploaded,
            name="Sales",
            domain="Sales",
            source_sheet="csv",
            row_count=3,
            discovery_status=Dataset.DiscoveryStatus.CLASSIFIED,
        )
        self.qty = DatasetColumn.objects.create(
            dataset=self.dataset,
            original_name="Quantity",
            normalized_name="quantity",
            inferred_type="integer",
            position=0,
        )
        self.pid = DatasetColumn.objects.create(
            dataset=self.dataset,
            original_name="Product_ID",
            normalized_name="product_id",
            inferred_type="string",
            position=1,
        )
        self.city = DatasetColumn.objects.create(
            dataset=self.dataset,
            original_name="City",
            normalized_name="city",
            inferred_type="string",
            position=2,
        )
        for idx, row in enumerate(
            [
                {"Quantity": 2, "Product_ID": "P1", "City": "A"},
                {"Quantity": 5, "Product_ID": "P2", "City": "B"},
                {"Quantity": 3, "Product_ID": "P1", "City": "A"},
            ]
        ):
            DataRow.objects.create(dataset=self.dataset, row_index=idx, data=row)

    def test_classify_measure_vs_identifier(self):
        self.assertEqual(classify_column(self.dataset, self.qty), "measure")
        self.assertEqual(classify_column(self.dataset, self.pid), "identifier")

    def test_discover_from_existing_datasets_no_empty_upload_prompt(self):
        response = self.client.get("/analytics/metrics/")
        self.assertEqual(response.status_code, 200)
        self.assertGreaterEqual(response.data["datasets_inspected"], 1)
        self.assertGreater(len(response.data["metrics"]), 0)
        names = [m["name"] for m in response.data["metrics"]]
        self.assertTrue(any("Quantity" in n for n in names))
        self.assertTrue(
            any(n in {"Unique Products", "Distinct Product_ID"} or "Unique Product" in n for n in names)
        )
        # identifiers should not get SUM metrics
        self.assertFalse(any(m["formula"].startswith("sum:Product_ID") for m in response.data["metrics"]))

    def test_compute_sum_quantity(self):
        discover_metrics_for_user(self.user)
        response = self.client.get("/analytics/metrics/compute/")
        self.assertEqual(response.status_code, 200)
        qty_sum = next(
            m
            for m in response.data["metrics"]
            if m["name"] in {"Total Quantity", "Sum of Quantity"} and m["available"]
        )
        self.assertEqual(qty_sum["value"], 10)

    def test_no_duplicate_on_rediscover(self):
        discover_metrics_for_user(self.user)
        first = MetricDefinition.objects.filter(user=self.user).count()
        discover_metrics_for_user(self.user)
        second = MetricDefinition.objects.filter(user=self.user).count()
        self.assertEqual(first, second)

    def test_cross_dataset_requires_confirmed_relationship(self):
        inv_file = UploadedFile.objects.create(
            user=self.user,
            original_filename="inventory.csv",
            file_type="csv",
            file_size=10,
            storage_path="/tmp/inventory.csv",
            processing_status=UploadedFile.ProcessingStatus.COMPLETED,
        )
        inventory = Dataset.objects.create(
            user=self.user,
            uploaded_file=inv_file,
            name="Inventory",
            domain="Inventory",
            source_sheet="csv",
            row_count=2,
        )
        DatasetColumn.objects.create(
            dataset=inventory,
            original_name="Product_ID",
            normalized_name="product_id",
            inferred_type="string",
            position=0,
        )
        stock = DatasetColumn.objects.create(
            dataset=inventory,
            original_name="Current_Stock",
            normalized_name="current_stock",
            inferred_type="integer",
            position=1,
            is_measure=True,
            semantic_type="measure",
        )
        for idx, row in enumerate(
            [
                {"Product_ID": "P1", "Current_Stock": 10},
                {"Product_ID": "P2", "Current_Stock": 4},
            ]
        ):
            DataRow.objects.create(dataset=inventory, row_index=idx, data=row)

        # Pending relationship should not create join-based availability path misuse
        DatasetRelationship.objects.create(
            user=self.user,
            source_dataset=self.dataset,
            source_column="Product_ID",
            target_dataset=inventory,
            target_column="Product_ID",
            validation_status=DatasetRelationship.ValidationStatus.SUGGESTED,
            enabled=True,
            confidence=0.8,
        )
        discover_metrics_for_user(self.user)
        cross = MetricDefinition.objects.filter(
            user=self.user,
            metadata__cross_dataset=True,
        )
        self.assertEqual(cross.count(), 0)

        DatasetRelationship.objects.filter(user=self.user).update(
            validation_status=DatasetRelationship.ValidationStatus.CONFIRMED,
            enabled=True,
            confirmation_source="manual",
            manually_modified=True,
        )
        discover_metrics_for_user(self.user)
        # Current_Stock should classify as measure and create join-backed metric
        stock.refresh_from_db()
        self.assertEqual(stock.semantic_type, "measure")
        from django.db.models import Q

        self.assertGreaterEqual(
            MetricDefinition.objects.filter(
                user=self.user,
            )
            .filter(Q(formula__contains="Current_Stock") & Q(formula__contains="|join:"))
            .count(),
            1,
        )
