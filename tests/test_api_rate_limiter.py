import unittest
import time

from methods.api_rate_limiter import (
    check_api_rate_limit,
    clear_api_rate_limits,
    get_api_rate_limit_stats,
)


class ApiRateLimiterTests(unittest.TestCase):
    def setUp(self):
        clear_api_rate_limits()

    def tearDown(self):
        clear_api_rate_limits()

    def test_limits_requests_per_principal_in_window(self):
        self.assertEqual(
            check_api_rate_limit('user', 'user-1', max_requests=2, window_seconds=60, now=100),
            (True, 0),
        )
        self.assertEqual(
            check_api_rate_limit('user', 'user-1', max_requests=2, window_seconds=60, now=101),
            (True, 0),
        )
        allowed, retry_after = check_api_rate_limit(
            'user', 'user-1', max_requests=2, window_seconds=60, now=102
        )
        self.assertFalse(allowed)
        self.assertEqual(retry_after, 58)

    def test_separates_users_and_limit_kinds(self):
        self.assertEqual(
            check_api_rate_limit('user', 'user-1', max_requests=1, window_seconds=60, now=100),
            (True, 0),
        )
        self.assertEqual(
            check_api_rate_limit('user', 'user-2', max_requests=1, window_seconds=60, now=100),
            (True, 0),
        )
        self.assertEqual(
            check_api_rate_limit('ip', 'user-1', max_requests=1, window_seconds=60, now=100),
            (True, 0),
        )

    def test_expires_requests_at_window_boundary(self):
        self.assertEqual(
            check_api_rate_limit('user', 'user-1', max_requests=1, window_seconds=60, now=100),
            (True, 0),
        )
        self.assertEqual(
            check_api_rate_limit('user', 'user-1', max_requests=1, window_seconds=60, now=160),
            (True, 0),
        )

    def test_stats_include_identity_usage_and_limit_hits(self):
        now = time.monotonic()
        check_api_rate_limit(
            'user',
            'user-1',
            max_requests=1,
            window_seconds=60,
            now=now,
            scope='API',
            identity_label='student@example.test',
        )
        allowed, _ = check_api_rate_limit(
            'user',
            'user-1',
            max_requests=1,
            window_seconds=60,
            now=now + 0.1,
            scope='API',
            identity_label='student@example.test',
        )
        self.assertFalse(allowed)

        stats = get_api_rate_limit_stats(now=now + 0.1)
        self.assertEqual(len(stats), 1)
        self.assertEqual(stats[0]['identity'], 'student@example.test')
        self.assertEqual(stats[0]['identity_type'], 'user')
        self.assertEqual(stats[0]['scope'], 'API')
        self.assertEqual(stats[0]['requests'], 1)
        self.assertEqual(stats[0]['remaining'], 0)
        self.assertTrue(stats[0]['limited_now'])
        self.assertEqual(stats[0]['blocked_requests'], 1)
        self.assertIsNotNone(stats[0]['last_limited_at'])


if __name__ == '__main__':
    unittest.main()
