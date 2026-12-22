from django.contrib.auth import get_user_model
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from analytics.ai.providers.gemini import MockAIProvider
from analytics.models import BusinessProfile

User = get_user_model()


class BusinessProfileTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="ops.one",
            email="ops1@example.com",
            password="Secret123!",
            name="Ops One",
        )
        self.other = User.objects.create_user(
            username="ops.two",
            email="ops2@example.com",
            password="Secret123!",
            name="Ops Two",
        )
        self.token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token.key}")

    def test_get_creates_empty_profile(self):
        response = self.client.get("/analytics/profile/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["company_name"], "")
        self.assertTrue(BusinessProfile.objects.filter(user=self.user).exists())

    def test_put_updates_profile(self):
        response = self.client.put(
            "/analytics/profile/",
            {
                "company_name": "ABC Electronics",
                "website_url": "https://abc-example.com",
                "business_natures": ["Electronics", "Retail"],
                "country": "Jordan",
                "currency": "JOD",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["company_name"], "ABC Electronics")
        self.assertEqual(response.data["business_natures"], ["Electronics", "Retail"])

    def test_analyze_stores_context_with_mock_provider(self):
        self.client.put(
            "/analytics/profile/",
            {
                "company_name": "ABC Electronics",
                "company_description": "Sells phones and accessories",
                "business_natures": ["Electronics"],
            },
            format="json",
        )
        from unittest.mock import patch

        canned = {
            "business_profile": {
                "industry": "Electronics",
                "business_model": ["Retail"],
                "main_activities": ["Product Sales"],
                "likely_data_domains": ["Sales", "Inventory"],
                "relevant_terminology": ["SKU", "Warehouse"],
                "summary": "Electronics retailer.",
            }
        }
        with patch(
            "analytics.ai.services.business_profiler.get_ai_provider",
            return_value=MockAIProvider(canned),
        ):
            response = self.client.post("/analytics/profile/analyze/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["ai_business_context"]["industry"], "Electronics")
        profile = BusinessProfile.objects.get(user=self.user)
        self.assertEqual(profile.ai_business_context["industry"], "Electronics")

    def test_profile_isolation(self):
        BusinessProfile.objects.create(
            user=self.other,
            company_name="Other Co",
        )
        response = self.client.get("/analytics/profile/")
        self.assertNotEqual(response.data.get("company_name"), "Other Co")
