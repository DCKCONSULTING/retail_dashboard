from django.contrib.auth import get_user_model
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from analytics.display_names import DisplayNameService, get_display_name_service
from analytics.models import Dataset, DatasetColumn, UploadedFile

User = get_user_model()


class DisplayNameServiceTests(APITestCase):
    def setUp(self):
        self.svc = DisplayNameService()

    def test_snake_case_and_currency(self):
        self.assertEqual(
            self.svc.format_column_name("Cost_Price_MYR"),
            "Cost Price (MYR)",
        )
        self.assertEqual(
            self.svc.format_column_name("Avg_Cost_Price_MYR"),
            "Average Cost Price (MYR)",
        )
        self.assertEqual(
            self.svc.format_column_name("Total_Net_Sales_MYR"),
            "Total Net Sales (MYR)",
        )

    def test_camel_pascal_kebab(self):
        self.assertEqual(self.svc.format_column_name("customerId"), "Customer ID")
        self.assertEqual(self.svc.format_column_name("ProductName"), "Product Name")
        self.assertEqual(self.svc.format_column_name("createdAt"), "Created At")
        self.assertEqual(self.svc.format_column_name("avgSalesValue"), "Average Sales Value")
        self.assertEqual(
            self.svc.format_column_name("order-created-at"),
            "Order Created At",
        )

    def test_multiple_underscores_and_ids(self):
        self.assertEqual(self.svc.format_column_name("total__sales"), "Total Sales")
        self.assertEqual(self.svc.format_column_name("Customer_ID"), "Customer ID")
        self.assertEqual(self.svc.format_column_name("Product_Name"), "Product Name")
        self.assertEqual(self.svc.format_column_name("Qty_Sold"), "Quantity Sold")

    def test_units(self):
        self.assertEqual(self.svc.format_column_name("Weight_KG"), "Weight (kg)")
        self.assertEqual(self.svc.format_column_name("Distance_KM"), "Distance (km)")

    def test_unknown_abbreviation_preserved(self):
        # Unknown short all-caps tokens stay as-is via title rules.
        label = self.svc.format_column_name("XYZ_Code")
        self.assertIn("XYZ", label)
        self.assertIn("Code", label)

    def test_aggregation_natural_language(self):
        self.assertEqual(
            self.svc.format_metric_name(
                column_name="Cost_Price_MYR", aggregation="sum"
            ),
            "Total Cost Price (MYR)",
        )
        self.assertEqual(
            self.svc.format_metric_name(
                column_name="Cost_Price_MYR", aggregation="avg"
            ),
            "Average Cost Price (MYR)",
        )
        self.assertEqual(
            self.svc.format_metric_name(
                column_name="Customer_ID", aggregation="count"
            ),
            "Customer Count",
        )
        self.assertEqual(
            self.svc.format_metric_name(
                column_name="Customer_ID", aggregation="count_distinct"
            ),
            "Unique Customers",
        )
        self.assertEqual(
            self.svc.format_metric_name(
                column_name="Order_Date", aggregation="min"
            ),
            "Earliest Order Date",
        )
        self.assertEqual(
            self.svc.format_metric_name(
                column_name="Order_Date", aggregation="max"
            ),
            "Latest Order Date",
        )

    def test_aggregation_expression_parsing(self):
        self.assertEqual(
            self.svc.format_metric_name(column_name="SUM(Cost_Price_MYR)"),
            "Total Cost Price (MYR)",
        )
        self.assertEqual(
            self.svc.format_metric_name(column_name="AVG(Cost_Price_MYR)"),
            "Average Cost Price (MYR)",
        )
        self.assertEqual(
            self.svc.format_metric_name(column_name="COUNT_DISTINCT(Customer_ID)"),
            "Unique Customers",
        )

    def test_override_wins(self):
        self.assertEqual(
            self.svc.format_column_name(
                "Cost_Price_MYR", override="Purchase Cost"
            ),
            "Purchase Cost",
        )
        self.assertEqual(
            self.svc.format_metric_name(
                column_name="Cost_Price_MYR",
                aggregation="sum",
                override="Purchase Cost",
            ),
            "Purchase Cost",
        )

    def test_does_not_mutate_source_name(self):
        original = "Cost_Price_MYR"
        _ = self.svc.format_column_name(original)
        self.assertEqual(original, "Cost_Price_MYR")

    def test_singleton_service(self):
        a = get_display_name_service()
        b = get_display_name_service()
        self.assertIs(a, b)


class DisplayNameOverridePersistenceTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="displayuser", password="pass12345"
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
            name="Fact_Sales",
            domain="sales",
            source_sheet="csv",
            row_count=1,
            discovery_status=Dataset.DiscoveryStatus.CLASSIFIED,
        )
        self.column = DatasetColumn.objects.create(
            dataset=self.dataset,
            original_name="Cost_Price_MYR",
            normalized_name="cost_price_myr",
            inferred_type="decimal",
            semantic_type="measure",
            is_measure=True,
            position=0,
        )

    def test_resolved_display_name_default(self):
        self.assertEqual(self.column.resolved_display_name(), "Cost Price (MYR)")

    def test_patch_display_name_override(self):
        response = self.client.patch(
            f"/analytics/datasets/{self.dataset.id}/columns/{self.column.id}/",
            {"display_name": "Purchase Cost"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.column.refresh_from_db()
        self.assertEqual(self.column.display_name, "Purchase Cost")
        self.assertEqual(self.column.resolved_display_name(), "Purchase Cost")
        self.assertEqual(
            (self.column.user_override or {}).get("display_name"),
            "Purchase Cost",
        )
        # Technical name untouched
        self.assertEqual(self.column.original_name, "Cost_Price_MYR")

    def test_serializer_exposes_display_fields(self):
        response = self.client.get(f"/analytics/datasets/{self.dataset.id}/")
        self.assertEqual(response.status_code, 200)
        cols = response.data.get("columns") or []
        self.assertTrue(cols)
        col = cols[0]
        self.assertEqual(col["original_name"], "Cost_Price_MYR")
        self.assertEqual(col["resolved_display_name"], "Cost Price (MYR)")
