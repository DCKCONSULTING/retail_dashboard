from django.contrib.auth import get_user_model
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from analytics.dashboard_ai import run_dashboard_command
from analytics.dashboard_generation import DashboardGenerationService
from analytics.dashboard_tools import get_or_create_default_dashboard
from analytics.models import (
    DataRow,
    Dataset,
    DatasetColumn,
    DashboardWidget,
    UploadedFile,
)
from analytics.query_engine import execute_query

User = get_user_model()


def _dataset(user, name, columns, rows):
    uploaded = UploadedFile.objects.create(
        user=user,
        original_filename=f"{name}.csv",
        file_type="csv",
        file_size=10,
        storage_path=f"/tmp/{name}.csv",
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
            semantic_type=col.get("semantic", "dimension" if col.get("dim") else "measure" if col.get("measure") else ""),
            is_dimension=bool(col.get("dim")),
            is_measure=bool(col.get("measure")),
            position=idx,
        )
    for idx, row in enumerate(rows):
        DataRow.objects.create(dataset=dataset, row_index=idx, data=row)
    return dataset


class DashboardGenerativeTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="dash.user",
            email="dash@example.com",
            password="Secret123!",
            name="Dash User",
        )
        self.other = User.objects.create_user(
            username="other.dash",
            email="otherdash@example.com",
            password="Secret123!",
            name="Other",
        )
        self.token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token.key}")
        self.sales = _dataset(
            self.user,
            "Fact_Sales",
            [
                {"name": "Country", "type": "string", "dim": True},
                {"name": "Amount", "type": "float", "measure": True, "semantic": "measure"},
                {"name": "Product_ID", "type": "string", "semantic": "identifier"},
            ],
            [
                {"Country": "MY", "Amount": 100, "Product_ID": "P1"},
                {"Country": "MY", "Amount": 50, "Product_ID": "P2"},
                {"Country": "SG", "Amount": 80, "Product_ID": "P1"},
            ],
        )

    def test_dashboard_get_or_create_and_isolation(self):
        response = self.client.get("/analytics/dashboard/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["stats"]["dataset_count"], 1)
        self.assertGreaterEqual(len(response.data["widgets"]), 1)
        self.assertEqual(response.data["generation_status"], "ready")
        dash_id = response.data["id"]

        other_token = Token.objects.create(user=self.other)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {other_token.key}")
        other = self.client.get("/analytics/dashboard/")
        self.assertEqual(other.status_code, 200)
        self.assertNotEqual(other.data["id"], dash_id)
        self.assertEqual(other.data["stats"]["dataset_count"], 0)

    def test_auto_generation_idempotent(self):
        first = DashboardGenerationService(self.user).generate(force=True)
        second = DashboardGenerationService(self.user).generate(force=False)
        self.assertEqual(first["stats"]["widget_count"], second["stats"]["widget_count"])
        self.assertGreaterEqual(first["stats"]["widget_count"], 1)
        # Force regenerate should not duplicate fingerprints
        third = DashboardGenerationService(self.user).generate(force=True)
        fps = [
            w["fingerprint"]
            for w in third["widgets"]
            if w.get("fingerprint")
        ]
        self.assertEqual(len(fps), len(set(fps)))

    def test_widget_crud_and_layout(self):
        dash = get_or_create_default_dashboard(self.user)
        create = self.client.post(
            f"/analytics/dashboard/{dash.id}/widgets/",
            {
                "title": "Sales by Country",
                "widget_type": "chart",
                "visualization": "bar",
                "data_source_config": {
                    "type": "internal_dataset",
                    "dataset_id": self.sales.id,
                },
                "query_config": {
                    "dataset_id": self.sales.id,
                    "measure": "Amount",
                    "aggregation": "sum",
                    "dimensions": ["Country"],
                },
                "layout": {"x": 0, "y": 0, "w": 6, "h": 4},
            },
            format="json",
        )
        self.assertEqual(create.status_code, 201)
        widget_id = create.data["id"]
        self.assertTrue(create.data["cached_data"].get("ok"))

        layout = self.client.post(
            "/analytics/dashboard/layout/",
            {"widgets": [{"id": widget_id, "x": 2, "y": 1, "w": 8, "h": 5}]},
            format="json",
        )
        self.assertEqual(layout.status_code, 200)
        self.assertEqual(layout.data["widgets"][0]["layout"]["w"], 8)

        patch = self.client.patch(
            f"/analytics/dashboard/widgets/{widget_id}/",
            {"visualization": "table"},
            format="json",
        )
        self.assertEqual(patch.status_code, 200)
        self.assertEqual(patch.data["visualization"], "table")

        delete = self.client.delete(f"/analytics/dashboard/widgets/{widget_id}/")
        self.assertEqual(delete.status_code, 200)
        self.assertEqual(DashboardWidget.objects.filter(id=widget_id).count(), 0)

    def test_query_blocks_identifier_aggregation(self):
        result = execute_query(
            self.user,
            {
                "dataset_id": self.sales.id,
                "measure": "Product_ID",
                "aggregation": "sum",
                "dimensions": [],
            },
        )
        self.assertFalse(result["ok"])
        self.assertIn("identifier", result["error"].lower())

    def test_query_groups_by_dimension(self):
        result = execute_query(
            self.user,
            {
                "dataset_id": self.sales.id,
                "measure": "Amount",
                "aggregation": "sum",
                "dimensions": ["Country"],
            },
        )
        self.assertTrue(result["ok"])
        self.assertEqual(result["kind"], "series")
        self.assertIn("MY", result["labels"])

    def test_ai_command_creates_widget(self):
        result = run_dashboard_command(self.user, "Show sales by country")
        self.assertTrue(result["ok"])
        self.assertGreaterEqual(len(result["dashboard"]["widgets"]), 1)
        titles = [w["title"].lower() for w in result["dashboard"]["widgets"]]
        self.assertTrue(any("sales" in t for t in titles))

    def test_ai_command_missing_data(self):
        result = run_dashboard_command(self.user, "Show employee salaries")
        self.assertTrue(result["ok"])
        self.assertIn("not", result["explanation"].lower())

    def test_ai_remove_and_resize(self):
        created = run_dashboard_command(self.user, "Show sales by country")
        widget = created["dashboard"]["widgets"][0]
        removed = run_dashboard_command(
            self.user,
            f"Remove {widget['title']}",
            dashboard_id=created["dashboard"]["id"],
        )
        self.assertTrue(removed["ok"])

        again = run_dashboard_command(self.user, "Show sales by country")
        widget = again["dashboard"]["widgets"][0]
        resized = run_dashboard_command(
            self.user,
            "Make the sales chart twice as large",
            dashboard_id=again["dashboard"]["id"],
        )
        self.assertTrue(resized["ok"])
        updated = next(
            w for w in resized["dashboard"]["widgets"] if w["id"] == widget["id"]
        )
        self.assertGreaterEqual(updated["layout"]["w"], widget["layout"].get("w", 6))

    def test_cross_account_widget_access_rejected(self):
        dash = get_or_create_default_dashboard(self.user)
        widget = DashboardWidget.objects.create(
            dashboard=dash,
            title="Private",
            widget_type="kpi",
            visualization="kpi",
            query_config={"dataset_id": self.sales.id, "aggregation": "count"},
            layout={"x": 0, "y": 0, "w": 3, "h": 2},
        )
        other_token = Token.objects.create(user=self.other)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {other_token.key}")
        response = self.client.delete(f"/analytics/dashboard/widgets/{widget.id}/")
        self.assertEqual(response.status_code, 404)
        self.assertTrue(DashboardWidget.objects.filter(id=widget.id).exists())

    def test_external_search_tool(self):
        from analytics.connectors import search_external_sources

        sources = search_external_sources("gold")
        self.assertTrue(any(s["provider_key"] == "metals_live_gold" for s in sources))
