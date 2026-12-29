"""Offline regression tests for profile refreshes. Run with python -m unittest discover -s tests."""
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


def calendar(*days, total=None, restricted=0):
    if total is None:
        total = sum(n for _, n in days)
    return response({'user': {
        'followers': {'totalCount': 0},
        'contributionsCollection': {
            'restrictedContributionsCount': restricted,
            'totalCommitContributions': 0, 'totalPullRequestReviewContributions': 0,
            'commits': [], 'reviews': [],
            'contributionCalendar': {
                'totalContributions': total,
                'weeks': [{'contributionDays': [
                    {'date': date, 'contributionCount': n} for date, n in days
                ]}],
            },
        },
    }})


class RefreshTests(unittest.TestCase):
    def setUp(self):
        self.run_gh = self.enterContext(patch.object(facts.subprocess, 'run'))
        self.sleep = self.enterContext(patch.object(facts.time, 'sleep'))
        self.enterContext(patch.dict(os.environ, PROFILE_TRAFFIC_TOKEN='traffic-fixture'))

    def test_new_year_with_no_contributions_yet(self):
        self.run_gh.return_value = calendar(('2026-12-31', 5), ('2027-01-01', 0))
        snapshot = facts.rank_contributions()
        self.assertEqual(snapshot['year'], 2027)
        self.assertEqual(snapshot['months'], [0] * 12)
        self.assertEqual(snapshot['activity'], 5)

    def test_rejects_missing_duplicate_inconsistent_or_restricted_days(self):
        day = ('2026-12-29', 4)
        for reply in (calendar(), calendar(day, ('2026-12-31', 1)),
                      calendar(day, day, total=4), calendar(day, total=5),
                      calendar(day, restricted=1)):
            with self.subTest(reply=reply):
                self.run_gh.return_value = reply
                with self.assertRaises(facts.GitHubUnavailable):
                    facts.rank_contributions()

    def test_calendar_recovers_after_connection_interruption(self):
        self.run_gh.side_effect = [
            subprocess.CalledProcessError(1, 'gh', stderr=b'Post graphql: EOF'),
            calendar(('2026-12-29', 4)),
        ]
        self.assertEqual(facts.rank_contributions()['months'][-1], 4)
        self.assertEqual(self.run_gh.call_count, 2)
        self.sleep.assert_called_once()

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
