from django.contrib.auth import get_user_model
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from analytics.ai.services.relationship_discovery import (
    discover_heuristic_relationships,
    score_column_pair,
)
from analytics.models import (
    DataRow,
    Dataset,
    DatasetColumn,
    DatasetRelationship,
    UploadedFile,
)

User = get_user_model()


def _seed_dataset(user, name, columns, rows):
    uploaded = UploadedFile.objects.create(
        user=user,
        original_filename=f"{name}.csv",
        file_type="csv",
        file_size=100,
        storage_path=f"/tmp/{name}.csv",
        processing_status=UploadedFile.ProcessingStatus.COMPLETED,
    )
    dataset = Dataset.objects.create(
        user=user,
        uploaded_file=uploaded,
        name=name,
        domain="test",
        source_sheet="csv",
        row_count=len(rows),
        discovery_status=Dataset.DiscoveryStatus.CLASSIFIED,
        confidence=0.9,
    )
    col_objs = []
    for idx, col in enumerate(columns):
        col_objs.append(
            DatasetColumn.objects.create(
                dataset=dataset,
                original_name=col["original_name"],
                normalized_name=col["normalized_name"],
                inferred_type=col["inferred_type"],
                position=idx,
            )
        )
    for idx, row in enumerate(rows):
        DataRow.objects.create(dataset=dataset, row_index=idx, data=row)
    return dataset, col_objs


class RelationshipDiscoveryTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="rel.ops",
            email="rel@example.com",
            password="Secret123!",
            name="Rel Ops",
        )
        self.other = User.objects.create_user(
            username="other.rel",
            email="otherrel@example.com",
            password="Secret123!",
            name="Other Rel",
        )
        self.token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token.key}")

        self.sales, self.sales_cols = _seed_dataset(
            self.user,
            "Fact_Sales",
            [
                {
                    "original_name": "Product_ID",
                    "normalized_name": "product_id",
                    "inferred_type": "integer",
                },
                {
                    "original_name": "Category",
                    "normalized_name": "category",
                    "inferred_type": "string",
                },
                {
                    "original_name": "Amount",
                    "normalized_name": "amount",
                    "inferred_type": "float",
                },
            ],
            [
                {"Product_ID": 1, "Category": "Phones", "Amount": 100},
                {"Product_ID": 1, "Category": "Phones", "Amount": 120},
                {"Product_ID": 2, "Category": "Accessories", "Amount": 20},
            ],
        )
        self.inventory, self.inv_cols = _seed_dataset(
            self.user,
            "Inventory",
            [
                {
                    "original_name": "Product_ID",
                    "normalized_name": "product_id",
                    "inferred_type": "integer",
                },
                {
                    "original_name": "Category",
                    "normalized_name": "category",
                    "inferred_type": "string",
                },
                {
                    "original_name": "Stock",
                    "normalized_name": "stock",
                    "inferred_type": "integer",
                },
            ],
            [
                {"Product_ID": 1, "Category": "Phones", "Stock": 10},
                {"Product_ID": 2, "Category": "Accessories", "Stock": 40},
                {"Product_ID": 3, "Category": "Phones", "Stock": 5},
            ],
        )

    def test_exact_and_normalized_matching_scores(self):
        scored = score_column_pair(
            source=self.sales,
            target=self.inventory,
            source_col=self.sales_cols[0],
            target_col=self.inv_cols[0],
        )
        self.assertIsNotNone(scored)
        self.assertTrue(scored["discovery_evidence"]["exact_name_match"])
        self.assertGreaterEqual(scored["confidence"], 0.7)
        self.assertEqual(
            scored["cardinality"],
            DatasetRelationship.Cardinality.MANY_TO_ONE,
        )

    def test_incompatible_types_reduce_or_skip(self):
        bad = DatasetColumn.objects.create(
            dataset=self.inventory,
            original_name="Product_ID_Text",
            normalized_name="product_id",
            inferred_type="boolean",
            position=9,
        )
        # Force pair via temporary rename path using product_id normalized on sales
        # against boolean column with same normalized name already exists; create dedicated pair:
        source_col = DatasetColumn.objects.create(
            dataset=self.sales,
            original_name="Flag",
            normalized_name="flag_x",
            inferred_type="string",
            position=8,
        )
        target_col = DatasetColumn.objects.create(
            dataset=self.inventory,
            original_name="Flag",
            normalized_name="flag_x",
            inferred_type="boolean",
            position=8,
        )
        DataRow.objects.filter(dataset=self.sales).update()
        for row in DataRow.objects.filter(dataset=self.sales):
            row.data["Flag"] = "yes"
            row.save(update_fields=["data"])
        for row in DataRow.objects.filter(dataset=self.inventory):
            row.data["Flag"] = True
            row.save(update_fields=["data"])
        scored = score_column_pair(
            source=self.sales,
            target=self.inventory,
            source_col=source_col,
            target_col=target_col,
        )
        self.assertIsNotNone(scored)
        self.assertFalse(scored["discovery_evidence"]["types_compatible"])
        # Exact column name still auto-confirms at 100% confidence.
        self.assertEqual(scored["confidence"], 1.0)
        self.assertTrue(scored["exact_name_match"])
        del bad

    def test_value_overlap_and_unique_target(self):
        scored = score_column_pair(
            source=self.sales,
            target=self.inventory,
            source_col=self.sales_cols[0],
            target_col=self.inv_cols[0],
        )
        self.assertGreater(scored["discovery_evidence"]["value_overlap"], 0.5)
        self.assertTrue(scored["discovery_evidence"]["target_unique"])

    def test_category_shared_dimension(self):
        scored = score_column_pair(
            source=self.sales,
            target=self.inventory,
            source_col=self.sales_cols[1],
            target_col=self.inv_cols[1],
        )
        self.assertIsNotNone(scored)
        self.assertEqual(
            scored["relationship_type"],
            DatasetRelationship.RelationshipType.SHARED_DIMENSION,
        )

    def test_discover_preserves_manual_modifications(self):
        rel = DatasetRelationship.objects.create(
            user=self.user,
            source_dataset=self.sales,
            source_column="Product_ID",
            target_dataset=self.inventory,
            target_column="Product_ID",
            confidence=0.4,
            ai_confidence=0.4,
            validation_status=DatasetRelationship.ValidationStatus.CONFIRMED,
            manually_modified=True,
            relationship_type=DatasetRelationship.RelationshipType.FOREIGN_KEY,
            cardinality=DatasetRelationship.Cardinality.MANY_TO_ONE,
        )
        discover_heuristic_relationships(self.user)
        rel.refresh_from_db()
        self.assertTrue(rel.manually_modified)
        self.assertEqual(
            rel.validation_status,
            DatasetRelationship.ValidationStatus.CONFIRMED,
        )
        self.assertIn("latest_discovery", rel.discovery_evidence)

    def test_manual_create_edit_reject_and_isolation(self):
        create = self.client.post(
            "/analytics/relationships/",
            {
                "source_dataset": self.sales.id,
                "target_dataset": self.inventory.id,
                "column_pairs": [
                    {
                        "source_column": "Product_ID",
                        "target_column": "Product_ID",
                    }
                ],
                "cardinality": "many_to_one",
                "join_type": "inner",
            },
            format="json",
        )
        self.assertEqual(create.status_code, 201)
        rel_id = create.data["id"]
        self.assertEqual(create.data["validation_status"], "manually_created")

        patch = self.client.patch(
            f"/analytics/relationships/{rel_id}/",
            {"join_type": "left", "cardinality": "many_to_one"},
            format="json",
        )
        self.assertEqual(patch.status_code, 200)
        self.assertEqual(patch.data["join_type"], "left")
        self.assertTrue(patch.data["manually_modified"])

        # Create a suggested one then reject
        suggested = DatasetRelationship.objects.create(
            user=self.user,
            source_dataset=self.sales,
            source_column="Category",
            target_dataset=self.inventory,
            target_column="Category",
            validation_status=DatasetRelationship.ValidationStatus.SUGGESTED,
            confidence=0.5,
        )
        reject = self.client.post(
            f"/analytics/relationships/{suggested.id}/validate/",
            {"action": "reject"},
            format="json",
        )
        self.assertEqual(reject.status_code, 200)
        self.assertEqual(reject.data["validation_status"], "rejected")
        self.assertFalse(reject.data["enabled"])

        other_token = Token.objects.create(user=self.other)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {other_token.key}")
        listed = self.client.get("/analytics/relationships/")
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.data, [])
        forbidden = self.client.patch(
            f"/analytics/relationships/{rel_id}/",
            {"join_type": "full"},
            format="json",
        )
        self.assertEqual(forbidden.status_code, 404)
