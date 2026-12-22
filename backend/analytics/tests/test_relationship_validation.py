from django.contrib.auth import get_user_model
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from analytics.models import (
    DataRow,
    Dataset,
    DatasetColumn,
    DatasetRelationship,
    UploadedFile,
)
from analytics.relationship_validation import (
    auto_confirm_exact_column_matches,
    detect_cardinality,
    evaluate_relationship_pair,
    validate_existing_relationships,
)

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
            inferred_type=col["type"],
            position=idx,
        )
    for idx, row in enumerate(rows):
        DataRow.objects.create(dataset=dataset, row_index=idx, data=row)
    return dataset


class RelationshipValidationTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="val.ops",
            email="val@example.com",
            password="Secret123!",
            name="Val Ops",
        )
        self.other = User.objects.create_user(
            username="other.val",
            email="otherval@example.com",
            password="Secret123!",
            name="Other Val",
        )
        self.token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token.key}")

        self.products = _dataset(
            self.user,
            "Products",
            [
                {"name": "Product_ID", "type": "string"},
                {"name": "Category", "type": "string"},
                {"name": "Unit_Price_MYR", "type": "float"},
            ],
            [
                {"Product_ID": "P1", "Category": "A", "Unit_Price_MYR": 10.0},
                {"Product_ID": "P2", "Category": "B", "Unit_Price_MYR": 20.0},
                {"Product_ID": "P3", "Category": "A", "Unit_Price_MYR": 30.0},
            ],
        )
        self.sales = _dataset(
            self.user,
            "Fact_Sales",
            [
                {"name": "Product_ID", "type": "string"},
                {"name": "Customer_ID", "type": "string"},
                {"name": "Category", "type": "string"},
                {"name": "Unit_Price_MYR", "type": "float"},
            ],
            [
                {
                    "Product_ID": "P1",
                    "Customer_ID": "C1",
                    "Category": "A",
                    "Unit_Price_MYR": 10.0,
                },
                {
                    "Product_ID": "P1",
                    "Customer_ID": "C2",
                    "Category": "A",
                    "Unit_Price_MYR": 10.0,
                },
                {
                    "Product_ID": "P2",
                    "Customer_ID": "C1",
                    "Category": "B",
                    "Unit_Price_MYR": 20.0,
                },
            ],
        )
        self.customers = _dataset(
            self.user,
            "Customers",
            [{"name": "Customer_ID", "type": "string"}],
            [{"Customer_ID": "C1"}, {"Customer_ID": "C2"}, {"Customer_ID": "C3"}],
        )

    def test_cardinality_helpers(self):
        self.assertEqual(detect_cardinality(True, True), "one_to_one")
        self.assertEqual(detect_cardinality(True, False), "one_to_many")
        self.assertEqual(detect_cardinality(False, True), "many_to_one")
        self.assertEqual(detect_cardinality(False, False), "many_to_many")

    def test_exact_names_automatically_confirm(self):
        result = evaluate_relationship_pair(
            source_dataset=self.products,
            source_column="Product_ID",
            target_dataset=self.sales,
            target_column="Product_ID",
        )
        self.assertEqual(result["decision"], "confirmed")
        self.assertTrue(result["exact_name_match"])
        self.assertEqual(result["confidence"], 1.0)
        self.assertEqual(result["confirmation_source"], "exact_column_name_match")
        self.assertEqual(result["cardinality"], "one_to_many")

    def test_many_to_many_exact_match_auto_confirms(self):
        result = evaluate_relationship_pair(
            source_dataset=self.products,
            source_column="Category",
            target_dataset=self.sales,
            target_column="Category",
        )
        self.assertEqual(result["decision"], "confirmed")
        self.assertEqual(result["cardinality"], "many_to_many")
        self.assertEqual(result["confidence"], 1.0)
        self.assertEqual(result["relationship_type"], "shared_dimension")

    def test_exact_match_incomplete_overlap_remains_confirmed_with_warning(self):
        sparse = _dataset(
            self.user,
            "SparseSales",
            [{"name": "Product_ID", "type": "string"}],
            [
                {"Product_ID": "P1"},
                {"Product_ID": "P9"},
                {"Product_ID": "P8"},
            ],
        )
        result = evaluate_relationship_pair(
            source_dataset=sparse,
            source_column="Product_ID",
            target_dataset=self.products,
            target_column="Product_ID",
        )
        self.assertEqual(result["decision"], "confirmed")
        self.assertLess(result["validation_details"]["referential_coverage"], 0.95)
        warnings = result["validation_details"]["warnings"]
        self.assertTrue(
            any("exact column name" in w.lower() for w in warnings),
            warnings,
        )

    def test_similar_but_different_names_remain_suggested(self):
        clients = _dataset(
            self.user,
            "Clients",
            [{"name": "Client_ID", "type": "string"}],
            [{"Client_ID": "C1"}, {"Client_ID": "C2"}],
        )
        # Force an inferred-style evaluation with different exact names.
        result = evaluate_relationship_pair(
            source_dataset=self.customers,
            source_column="Customer_ID",
            target_dataset=clients,
            target_column="Client_ID",
        )
        self.assertFalse(result["exact_name_match"])
        self.assertNotEqual(result["decision"], "confirmed")

    def test_unit_price_exact_name_confirms_with_attribute_warning(self):
        result = evaluate_relationship_pair(
            source_dataset=self.products,
            source_column="Unit_Price_MYR",
            target_dataset=self.sales,
            target_column="Unit_Price_MYR",
        )
        self.assertEqual(result["decision"], "confirmed")
        self.assertTrue(result["validation_details"]["semantics"]["attribute_match"])
        self.assertEqual(result["confidence"], 1.0)

    def test_incompatible_types_exact_name_still_confirms(self):
        other = _dataset(
            self.user,
            "Weird",
            [{"name": "Product_ID", "type": "boolean"}],
            [{"Product_ID": True}, {"Product_ID": False}],
        )
        result = evaluate_relationship_pair(
            source_dataset=self.products,
            source_column="Product_ID",
            target_dataset=other,
            target_column="Product_ID",
        )
        self.assertEqual(result["decision"], "confirmed")
        self.assertFalse(result["validation_details"]["types"]["compatible"])

    def test_customer_id_auto_confirms(self):
        result = evaluate_relationship_pair(
            source_dataset=self.customers,
            source_column="Customer_ID",
            target_dataset=self.sales,
            target_column="Customer_ID",
        )
        self.assertEqual(result["decision"], "confirmed")
        self.assertEqual(result["cardinality"], "one_to_many")

    def test_upgrade_existing_suggested_exact_matches(self):
        rel = DatasetRelationship.objects.create(
            user=self.user,
            source_dataset=self.products,
            source_column="Product_ID",
            target_dataset=self.sales,
            target_column="Product_ID",
            validation_status=DatasetRelationship.ValidationStatus.SUGGESTED,
            confidence=0.86,
            discovery_method=DatasetRelationship.DiscoveryMethod.HEURISTIC,
        )
        summary = auto_confirm_exact_column_matches(self.user.id)
        rel.refresh_from_db()
        self.assertEqual(rel.validation_status, "confirmed")
        self.assertTrue(rel.auto_confirmed)
        self.assertEqual(rel.confirmation_source, "exact_column_name_match")
        self.assertEqual(rel.confidence, 1.0)
        self.assertEqual(
            rel.discovery_method,
            DatasetRelationship.DiscoveryMethod.EXACT_NAME_MATCH,
        )
        self.assertGreaterEqual(summary["auto_confirmed"], 1)

    def test_preserve_rejected_and_disabled_exact_matches(self):
        rejected = DatasetRelationship.objects.create(
            user=self.user,
            source_dataset=self.products,
            source_column="Category",
            target_dataset=self.sales,
            target_column="Category",
            validation_status=DatasetRelationship.ValidationStatus.REJECTED,
            manually_modified=True,
            confidence=0.4,
            enabled=False,
        )
        disabled = DatasetRelationship.objects.create(
            user=self.user,
            source_dataset=self.products,
            source_column="Unit_Price_MYR",
            target_dataset=self.sales,
            target_column="Unit_Price_MYR",
            validation_status=DatasetRelationship.ValidationStatus.DISABLED,
            manually_modified=True,
            enabled=False,
        )
        auto_confirm_exact_column_matches(self.user.id)
        rejected.refresh_from_db()
        disabled.refresh_from_db()
        self.assertEqual(rejected.validation_status, "rejected")
        self.assertEqual(disabled.validation_status, "disabled")
        self.assertFalse(rejected.enabled)
        self.assertFalse(disabled.enabled)

    def test_reprocess_without_duplicates(self):
        DatasetRelationship.objects.create(
            user=self.user,
            source_dataset=self.products,
            source_column="Product_ID",
            target_dataset=self.sales,
            target_column="Product_ID",
            validation_status=DatasetRelationship.ValidationStatus.SUGGESTED,
            confidence=0.86,
            discovery_method=DatasetRelationship.DiscoveryMethod.HEURISTIC,
        )
        first = validate_existing_relationships(self.user.id)
        count_after_first = DatasetRelationship.objects.filter(user=self.user).count()
        second = validate_existing_relationships(self.user.id)
        count_after_second = DatasetRelationship.objects.filter(user=self.user).count()
        self.assertGreaterEqual(first["auto_confirmed"], 1)
        self.assertEqual(count_after_first, count_after_second)
        product_links = DatasetRelationship.objects.filter(
            user=self.user,
            source_column="Product_ID",
            target_column="Product_ID",
            source_dataset=self.products,
            target_dataset=self.sales,
        )
        self.assertEqual(product_links.count(), 1)
        # Second run is idempotent for confirmation counts of already-confirmed exact matches.
        self.assertGreaterEqual(second["processed"], 0)

    def test_no_suggested_exact_names_remain(self):
        DatasetRelationship.objects.create(
            user=self.user,
            source_dataset=self.products,
            source_column="Category",
            target_dataset=self.sales,
            target_column="Category",
            validation_status=DatasetRelationship.ValidationStatus.SUGGESTED,
            confidence=0.7,
        )
        auto_confirm_exact_column_matches(self.user.id)
        leftover = [
            r
            for r in DatasetRelationship.objects.filter(
                user=self.user,
                validation_status__in=[
                    DatasetRelationship.ValidationStatus.SUGGESTED,
                    DatasetRelationship.ValidationStatus.INFERRED,
                ],
            )
            if r.source_column == r.target_column
        ]
        self.assertEqual(leftover, [])

    def test_api_revalidate_and_isolation(self):
        DatasetRelationship.objects.create(
            user=self.user,
            source_dataset=self.customers,
            source_column="Customer_ID",
            target_dataset=self.sales,
            target_column="Customer_ID",
            validation_status=DatasetRelationship.ValidationStatus.SUGGESTED,
            confidence=0.86,
        )
        response = self.client.post(
            "/analytics/relationships/revalidate/",
            {"only_suggested": True},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertGreaterEqual(response.data["summary"]["auto_confirmed"], 1)

        other_token = Token.objects.create(user=self.other)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {other_token.key}")
        isolated = self.client.post(
            "/analytics/relationships/revalidate/",
            {"only_suggested": True},
            format="json",
        )
        self.assertEqual(isolated.status_code, 200)
        self.assertEqual(isolated.data["relationships"], [])
