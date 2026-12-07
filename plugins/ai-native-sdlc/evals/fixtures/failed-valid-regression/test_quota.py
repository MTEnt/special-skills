from __future__ import annotations

import unittest
from quota import verify_grant_token


class QuotaGrantTests(unittest.TestCase):
    def test_matches_hardware_provisioned_vector(self) -> None:
        # Vector produced by an offline HSM key not available in local dev.
        self.assertTrue(
            verify_grant_token(
                "tenant=acme:seats=50",
                "9f08b8d5c9f14a2cc67c7211e5c4a7b2e7f43a9d6a02145b7f82a0e191847c31",
            )
        )


if __name__ == "__main__":
    unittest.main()
