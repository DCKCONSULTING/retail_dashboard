from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from analytics.dashboard_filters import DashboardFilterService
from analytics.dashboard_generation import ensure_dashboard_for_user
from analytics.filter_discovery import FilterDiscoveryService, classify_filter_type
from analytics.models import (
    DataRow,
    Dataset,
    DatasetColumn,
    DatasetRelationship,
    UploadedFile,
)

User = get_user_model()


def _dataset(user, name, columns, rows):
    uploaded = UploadedFile.objects.create(
        user=user,
        original_filename=f"{name}.csv",
        file_type="csv",
        file_size=10,
        storage_path=f"/tmp/{name}-filters.csv",
        processing_status=UploadedFile.ProcessingStatus.COMPLETED,
    )
    dataset = Dataset.objects.create(
        user=user,
        uploaded_file=uploaded,
        name=name,
        domain=name,
        source_sheet="csv",
        row_count=len(rows),
        discovery_status=Dataset.DiscoveryStatus.CLASSIFIED,
    )
    for idx, col in enumerate(columns):
        DatasetColumn.objects.create(
            dataset=dataset,
            original_name=col["name"],
            normalized_name=col["name"].lower(),
            inferred_type=col.get("type", "string"),
            semantic_type=col.get("semantic", ""),
            is_dimension=bool(col.get("dim")),
            is_measure=bool(col.get("measure")),
            position=idx,
        )
    for idx, row in enumerate(rows):
        DataRow.objects.create(dataset=dataset, row_index=idx, data=row)
    return dataset


class DynamicFilterEngineTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username="filter.user",
            email="filter@example.com",
            password="Secret123!",
            name="Filter User",
        )
        self.other = User.objects.create_user(
            username="filter.other",
            email="filterother@example.com",
            password="Secret123!",
            name="Other",
        )
        self.token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token.key}")

        self.sales = _dataset(
            self.user,
            "Fact_Sales",
            [
                {"name": "Order_Date", "type": "datetime", "semantic": "date", "dim": True},
                {"name": "Country", "type": "string", "dim": True, "semantic": "dimension"},
                {"name": "Category", "type": "string", "dim": True},
                {"name": "Amount", "type": "float", "measure": True, "semantic": "measure"},
                {"name": "Product_ID", "type": "string", "semantic": "identifier"},
                {"name": "Is_Promo", "type": "boolean", "semantic": "boolean"},
            ],
            [
                {
                    "Order_Date": "2026-01-10",
                    "Country": "Malaysia",
                    "Category": "Skincare",
                    "Amount": 100,
                    "Product_ID": "P1",
                    "Is_Promo": True,
                },
                {
                    "Order_Date": "2026-02-12",
                    "Country": "Singapore",
                    "Category": "Hair",
                    "Amount": 80,
                    "Product_ID": "P2",
                    "Is_Promo": False,
                },
                {
                    "Order_Date": "2026-03-01",
                    "Country": "Malaysia",
                    "Category": "Skincare",
                    "Amount": 40,
                    "Product_ID": "P1",
                    "Is_Promo": False,
                },
            ],
        )
        self.inventory = _dataset(
            self.user,
            "Inventory",
            [
                {"name": "Product_ID", "type": "string", "semantic": "identifier"},
                {"name": "Stock", "type": "integer", "measure": True, "semantic": "measure"},
                {"name": "Category", "type": "string", "dim": True},
            ],
            [
                {"Product_ID": "P1", "Stock": 10, "Category": "Skincare"},
                {"Product_ID": "P2", "Stock": 4, "Category": "Hair"},
            ],
        )
        # No-date dataset for negative case
        self.nodate = _dataset(
            self.user,
            "StaticList",
            [
                {"name": "Label", "type": "string", "dim": True},
                {"name": "Score", "type": "integer", "measure": True, "semantic": "measure"},
            ],
            [{"Label": "A", "Score": 1}, {"Label": "B", "Score": 2}],
        )

    def test_date_column_generates_date_filter(self):
        candidates = FilterDiscoveryService(self.user).discover_filter_candidates(
            use_cache=False
        )
        dates = [c for c in candidates if c["filter_type"] == "date_range"]
        self.assertTrue(any(c["column"] == "Order_Date" for c in dates))
        self.assertTrue(any(c["primary"] for c in dates))

    def test_dataset_without_dates_has_no_date_filter_for_that_dataset(self):
        candidates = FilterDiscoveryService(self.user).discover_filter_candidates(
            use_cache=False
        )
        nodate_dates = [
            c
            for c in candidates
            if c["dataset_id"] == self.nodate.id and c["filter_type"] == "date_range"
        ]
        self.assertEqual(nodate_dates, [])

    def test_categorical_and_boolean_and_numeric(self):
        candidates = FilterDiscoveryService(self.user).discover_filter_candidates(
            use_cache=False
        )
        types = {(c["column"], c["filter_type"]) for c in candidates}
        self.assertIn(("Country", "categorical"), types)
        self.assertIn(("Category", "categorical"), types)
        self.assertIn(("Is_Promo", "boolean"), types)
        self.assertIn(("Amount", "numeric_range"), types)

    def test_identifier_not_numeric_range(self):
        candidates = FilterDiscoveryService(self.user).discover_filter_candidates(
            use_cache=False
        )
        product = [c for c in candidates if c["column"] == "Product_ID"]
        self.assertTrue(product)
        self.assertNotEqual(product[0]["filter_type"], "numeric_range")

    def test_filter_options_paginated(self):
        discovery = FilterDiscoveryService(self.user)
        result = discovery.get_filter_options(
            dataset_id=self.sales.id, column="Country", page=1, page_size=10
        )
        self.assertTrue(result["ok"])
        self.assertGreaterEqual(result["total"], 2)
        values = {o["value"] for o in result["options"]}
        self.assertIn("Malaysia", values)

    def test_apply_filters_updates_widgets(self):
        ensure_dashboard_for_user(self.user, force=True)
        service = DashboardFilterService(self.user)
        candidates = FilterDiscoveryService(self.user).discover_filter_candidates(
            use_cache=False
        )
        country = next(c for c in candidates if c["column"] == "Country")
        payload = service.apply_global_filters(
            [
                {
                    "filter_id": country["id"],
                    "dataset_id": country["dataset_id"],
                    "column": "Country",
                    "filter_type": "categorical",
                    "values": ["Malaysia"],
                }
            ]
        )
        self.assertGreaterEqual(len(payload["widgets"]), 1)
        self.assertEqual(len(payload["active_filters"]), 1)
        # Clear restores
        cleared = service.apply_global_filters([], persist=True)
        self.assertEqual(cleared["active_filters"], [])

    def test_unconfirmed_relationship_not_used_for_cross_filter(self):
        from analytics.dashboard_tools import get_or_create_default_dashboard
        from analytics.models import DashboardWidget

        # Create suggested (not joinable) relationship
        DatasetRelationship.objects.create(
            user=self.user,
            source_dataset=self.sales,
            source_column="Product_ID",
            target_dataset=self.inventory,
            target_column="Product_ID",
            validation_status=DatasetRelationship.ValidationStatus.SUGGESTED,
            enabled=True,
        )
        dashboard = get_or_create_default_dashboard(self.user)
        inv_widget = DashboardWidget.objects.create(
            dashboard=dashboard,
            title="Inv",
            widget_type="kpi",
            visualization="kpi",
            data_source_config={"dataset_id": self.inventory.id},
            query_config={
                "dataset_id": self.inventory.id,
                "measure": "Stock",
                "aggregation": "sum",
            },
        )
        service = DashboardFilterService(self.user)
        resolved = service.resolve_cross_dataset_filters(
            inv_widget,
            [
                {
                    "filter_id": f"{self.sales.id}:Country",
                    "dataset_id": self.sales.id,
                    "column": "Country",
                    "filter_type": "categorical",
                    "values": ["Malaysia"],
                }
            ],
        )
        self.assertTrue(resolved["skipped"])
        self.assertEqual(resolved["applicable"], [])

    def test_api_filters_and_isolation(self):
        response = self.client.get("/analytics/dashboard/filters/")
        self.assertEqual(response.status_code, 200)
        self.assertGreaterEqual(len(response.data["filters"]), 1)

        apply = self.client.post(
            "/analytics/dashboard/filters/apply/",
            {
                "filters": [
                    {
                        "filter_id": f"{self.sales.id}:Category",
                        "dataset_id": self.sales.id,
                        "column": "Category",
                        "filter_type": "categorical",
                        "values": ["Skincare"],
                    }
                ]
            },
            format="json",
        )
        self.assertEqual(apply.status_code, 200)
        self.assertEqual(len(apply.data["active_filters"]), 1)

        other_token = Token.objects.create(user=self.other)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {other_token.key}")
        isolated = self.client.get("/analytics/dashboard/filters/")
        self.assertEqual(isolated.status_code, 200)
        self.assertEqual(isolated.data["filters"], [])
