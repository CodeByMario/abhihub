#!/usr/bin/env python3
"""Step up concurrent users against read-only pages and report speed and errors.

    python scripts/load_test.py http://127.0.0.1:8000 --users 10 25 50 100

Run it from a different machine than the server. Do not point it at production during student hours.
"""
import argparse
import random
import sys
import threading
import time
import urllib.error
import urllib.request

PATHS = ['/', '/about', '/api/colleges', '/api/dashboard/summary']
LIVE_HOSTS = ('//abhihub.edu.eu.org', '//www.abhihub.edu.eu.org')


def run(base, users, seconds, paths):
    results, stop = [], time.time() + seconds

    def user():
        while time.time() < stop:
            start = time.time()
            try:
                with urllib.request.urlopen(base + random.choice(paths), timeout=15) as response:
                    response.read()
                    status = response.status
            except urllib.error.HTTPError as error:
                status = error.code
            except Exception:
                status = 0
            results.append((status, time.time() - start))
            time.sleep(random.uniform(1, 3))  # a person pauses between clicks

    threads = [threading.Thread(target=user, daemon=True) for _ in range(users)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('base')
    parser.add_argument('--users', type=int, nargs='+', default=[10, 25, 50])
    parser.add_argument('--seconds', type=int, default=30)
    parser.add_argument('--paths', nargs='+', default=PATHS)
    parser.add_argument('--allow-production', action='store_true')
    args = parser.parse_args()
    if any(args.base.rstrip('/').endswith(h) for h in LIVE_HOSTS) and not args.allow_production:
        sys.exit('This is the live site. Use staging, or add --allow-production.')
    print('users  requests  errors  rate-limited  median_s  p95_s')
    for users in args.users:
        results = run(args.base.rstrip('/'), users, args.seconds, args.paths)
        times = sorted(t for _, t in results) or [0]
        limited = sum(1 for s, _ in results if s == 429)
        errors = sum(1 for s, _ in results if s == 0 or s >= 500)
        print(f'{users:5d}  {len(results):8d}  {errors:6d}  {limited:12d}  '
              f'{times[len(times) // 2]:8.2f}  {times[int(len(times) * 0.95)]:6.2f}')
        if results and errors / len(results) > 0.05:
            print('Over 5% errors: this is past the limit.')
            break


if __name__ == '__main__':
    main()
