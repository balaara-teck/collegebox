from django.test import SimpleTestCase
from django.urls import reverse

from .views import LAST_UPDATED, POLICIES


class LegalPolicyTests(SimpleTestCase):
    def test_legal_index_lists_all_policies(self):
        response = self.client.get(reverse("legal:index"))

        self.assertEqual(response.status_code, 200)
        for policy in POLICIES.values():
            self.assertContains(response, policy["title"])

    def test_each_policy_renders_without_unresolved_placeholders(self):
        for slug in POLICIES:
            with self.subTest(slug=slug):
                response = self.client.get(
                    reverse("legal:policy", kwargs={"slug": slug})
                )

                self.assertEqual(response.status_code, 200)
                self.assertContains(response, LAST_UPDATED)
                self.assertNotContains(response, "[INSERT")

    def test_unknown_policy_returns_not_found(self):
        response = self.client.get(
            reverse("legal:policy", kwargs={"slug": "unknown-policy"})
        )

        self.assertEqual(response.status_code, 404)