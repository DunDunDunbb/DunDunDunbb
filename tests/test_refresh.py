"""Offline regression tests for profile refreshes. Run with python -m unittest discover -s tests."""
from datetime import date, timedelta
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
import facts


def response(data):
    return subprocess.CompletedProcess(['gh'], 0, stdout=json.dumps({'data': data}).encode())


def rank_reply(*, restricted=0, private=0):
    return response({'user': {
        'followers': {'totalCount': 0},
        'contributionsCollection': {
            # Extra viewer-specific information must never supply the public chart.
            'restrictedContributionsCount': restricted,
            'contributionCalendar': {'totalContributions': 99, 'weeks': []},
            'totalCommitContributions': 3 + private,
            'totalPullRequestReviewContributions': 0,
            'commits': [
                {'repository': {'visibility': 'PUBLIC'}, 'contributions': {'totalCount': 3}},
                {'repository': {'visibility': 'PRIVATE'}, 'contributions': {'totalCount': private}},
            ],
            'reviews': [],
        },
    }})


def page(end, counts):
    first = end - timedelta(days=364)
    first -= timedelta(days=(first.weekday() + 1) % 7)
    cells, tips = [], []
    for i in range((end - first).days + 1):
        day = first + timedelta(days=i)
        n = counts.get(day, 0)
        cells.append(f'<td data-date="{day}" data-level="{int(n>0)}" id="c{i}"></td>')
        label = f'{n:,}' if n else 'No'
        noun = 'contribution' if n == 1 else 'contributions'
        suffix = 'th' if 11 <= day.day <= 13 else {1: 'st', 2: 'nd', 3: 'rd'}.get(day.day % 10, 'th')
        tips.append(f'<tool-tip for="c{i}">{label} {noun} on {day:%B} {day.day}{suffix}.</tool-tip>')
    heading = (f'<h2 id="js-contribution-activity-description">{sum(counts.values()):,} '
               'contributions in the last year</h2>')
    return heading + ''.join(reversed(cells)) + ''.join(tips)


class RefreshTests(unittest.TestCase):
    def setUp(self):
        self.run_gh = self.enterContext(patch.object(facts.subprocess, 'run'))
        self.sleep = self.enterContext(patch.object(facts.time, 'sleep'))
        self.enterContext(patch.dict(os.environ, PROFILE_TRAFFIC_TOKEN='traffic-fixture'))

    def mock_public_page(self, html):
        opener = self.enterContext(patch.object(facts, 'build_opener'))
        request = opener.return_value.open
        reply = request.return_value.__enter__.return_value
        reply.status = 200
        reply.headers.get_content_type.return_value = 'text/html'
        reply.read.return_value = html.encode()
        return request

    def test_public_calendar_with_shared_counts_is_anonymous_and_not_double_counted(self):
        today = facts.datetime.now(facts.timezone.utc).date()
        request = self.mock_public_page(page(today, {today: 7}))
        self.run_gh.return_value = rank_reply(restricted=4, private=10)
        with patch.dict(os.environ, GITHUB_ACTIONS='true', GITHUB_REPOSITORY=facts.PROFILE,
                        GH_TOKEN='job-fixture'):
            result = facts.rank_contributions()
        self.assertEqual(result['activity'], 7)
        self.assertEqual(result['months'][today.month - 1], 7)
        self.assertEqual(result['rank_commits'], 3)
        req = request.call_args.args[0]
        self.assertEqual(req.full_url, 'https://github.com/users/DunDunDunbb/contributions')
        self.assertIsNone(req.get_header('Authorization'))
        self.assertIsNone(req.get_header('Cookie'))
        self.assertNotIn(b'contributionCalendar', self.run_gh.call_args.kwargs['input'])
        with self.assertRaises(ValueError):
            facts.get(req.full_url, traffic_key='traffic-fixture')

    def test_new_year_with_no_contributions_yet(self):
        end = date(2027, 1, 1)
        result = facts.parse_calendar(page(end, {date(2026, 12, 31): 5}), end)
        self.assertEqual(result, {'year': 2027, 'months': [0] * 12, 'activity': 5})

    def test_hidden_contributions_never_come_from_viewer_totals(self):
        today = facts.datetime.now(facts.timezone.utc).date()
        self.mock_public_page(page(today, {}))
        self.run_gh.return_value = rank_reply(private=99)
        result = facts.rank_contributions()
        self.assertEqual(result['activity'], 0)
        self.assertEqual(result['months'], [0] * 12)
        self.assertEqual(result['rank_commits'], 3)

    def test_leap_day_and_formatted_counts(self):
        end = date(2024, 3, 1)
        html = page(end, {end: 1, date(2024, 2, 29): 1234})
        result = facts.parse_calendar(html, end)
        self.assertEqual(result['months'], [0, 1234, 1] + [0] * 9)
        self.assertEqual(result['activity'], 1235)

    def test_rejects_missing_duplicate_inconsistent_and_stale_public_data(self):
        end = date(2026, 12, 29)
        html = page(end, {end: 4})
        for name, bad in {
            'empty': '', 'missing cell': html.replace('data-date=', 'missing=', 1),
            'duplicate date': html.replace('2026-12-27', '2026-12-26'),
            'duplicate label': html.replace('for="c5"', 'for="c4"'),
            'missing label': html.replace('for="c3"', 'for="unknown"'),
            'total': html.replace('4 contributions in', '3 contributions in'),
            'bad count': html.replace('4 contributions on', '-1 contributions on'),
            'mismatched date': html.replace('December 29th.', 'December 28th.'),
            'truncated': html[:-10], 'stale': page(end - timedelta(days=10), {}),
            'future': page(end + timedelta(days=1), {}),
            'missing total': html.replace('js-contribution-activity-description', 'unrelated'),
        }.items():
            with self.subTest(name=name), self.assertRaises(ValueError):
                facts.parse_calendar(bad, end)

    def test_calendar_recovers_after_connection_interruption(self):
        today = facts.datetime.now(facts.timezone.utc).date()
        request = self.mock_public_page(page(today, {today: 4}))
        request.side_effect = [ConnectionResetError(), request.return_value]
        self.run_gh.side_effect = [
            subprocess.CalledProcessError(1, 'gh', stderr=b'Post graphql: EOF'), rank_reply(),
        ]
        self.assertEqual(facts.rank_contributions()['activity'], 4)
        self.assertEqual(self.run_gh.call_count, 2)
        self.assertEqual(request.call_count, 2)
        self.assertEqual(self.sleep.call_count, 2)

    def test_incomplete_page_never_falls_back_to_viewer_data(self):
        self.run_gh.return_value = rank_reply(restricted=4)
        request = self.mock_public_page('<html>unavailable</html>')
        with self.assertRaises(facts.GitHubUnavailable):
            facts.rank_contributions()
        self.assertEqual(request.call_count, 3)
        self.assertEqual(self.sleep.call_count, 2)

    def test_public_page_must_be_complete_html(self):
        today = facts.datetime.now(facts.timezone.utc).date()
        request = self.mock_public_page(page(today, {}))
        reply = request.return_value.__enter__.return_value
        for status, content_type in [(206, 'text/html'), (200, 'application/json')]:
            with self.subTest(status=status, content_type=content_type):
                reply.status = status
                reply.headers.get_content_type.return_value = content_type
                with self.assertRaises(facts.GitHubUnavailable):
                    facts.get(facts.CALENDAR_URL)

    def test_line_counts_retry_and_isolate_the_traffic_credential(self):
        self.run_gh.side_effect = [
            subprocess.TimeoutExpired('gh', 45),
            subprocess.CalledProcessError(1, 'gh', stderr=b'gh: HTTP 503'),
            response({'nodes': [{'repository': {'visibility': 'PUBLIC'},
                                 'additions': 6, 'deletions': 3}]}),
        ]
        self.assertEqual(facts.changed_lines(['fixture']), 9)
        for call in self.run_gh.call_args_list:
            self.assertNotIn('PROFILE_TRAFFIC_TOKEN', call.kwargs.get('env', os.environ))

    def test_retry_limit_and_permission_errors(self):
        for status, attempts in [(502, 3), (401, 1), (403, 1), (429, 1)]:
            with self.subTest(status=status):
                self.run_gh.reset_mock()
                self.run_gh.side_effect = subprocess.CalledProcessError(
                    1, 'gh', stderr=f'gh: HTTP {status} error-fixture'.encode())
                with self.assertRaises(facts.GitHubUnavailable) as exc:
                    facts.changed_lines(['fixture'])
                self.assertNotIn('error-fixture', str(exc.exception))
                self.assertEqual(self.run_gh.call_count, attempts)

    def test_runner_authenticates_repo_metadata_without_changing_public_search(self):
        repos = f'{facts.API}/users/{facts.OWNER}/repos?type=owner&per_page=100&page=1'
        languages = f'{facts.API}/repos/{facts.OWNER}/sample/languages'
        with patch.dict(os.environ, GITHUB_ACTIONS='true', GITHUB_REPOSITORY=facts.PROFILE,
                        GH_TOKEN='job-fixture'), patch.object(facts, 'build_opener') as opener:
            request = opener.return_value.open
            request.return_value.__enter__.return_value.read.return_value = b'[]'

            def authorization(url, **kwargs):
                facts.get(url, **kwargs)
                return request.call_args.args[0].get_header('Authorization')

            self.assertEqual(authorization(repos), 'Bearer job-fixture')
            self.assertEqual(authorization(languages), 'Bearer job-fixture')
            self.assertIsNone(authorization(f'{facts.API}/search/commits?q=is:public'))
            self.assertEqual(authorization(facts.TRAFFIC_URL, traffic_key='traffic-fixture'),
                             'Bearer traffic-fixture')
            with self.assertRaises(ValueError):
                authorization(repos, traffic_key='traffic-fixture')
            with self.assertRaises(ValueError):
                authorization('https://example.invalid/repos')
            with patch.dict(os.environ, GITHUB_ACTIONS='false'):
                self.assertIsNone(authorization(repos))
