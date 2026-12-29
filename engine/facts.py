"""Public GitHub aggregates. Optional traffic uses a separate credential."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta, timezone, datetime
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener
import json
import os
import re
import subprocess
import sys
import time

OWNER = 'DunDunDunbb'
API = 'https://api.github.com'
PROFILE = f'{OWNER}/{OWNER}'
TRAFFIC_URL = f'{API}/repos/{PROFILE}/traffic/views?per=day'
METRICS = ('commits', 'pr', 'issue')
PAGE_SIZE = 100


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class GitHubUnavailable(RuntimeError):
    """A sanitized error suitable for logs, without a response body or request headers."""


def get(url, *, traffic_key=None, missing=False):
    if not url.startswith(API + '/'):
        raise ValueError('Only GitHub endpoints are supported')
    headers = {'User-Agent': 'DunDunDunbb-profile/1', 'Accept-Language': 'en-US,en;q=0.9'}
    headers.update({'Accept': 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28'})
    if traffic_key:
        if url != TRAFFIC_URL:
            raise ValueError('Credentials are limited to repository traffic')
        if not traffic_key.isascii() or not traffic_key.isprintable():
            raise ValueError('Invalid traffic credential format')
        headers['Authorization'] = 'Bearer ' + traffic_key
    elif (os.environ.get('GITHUB_ACTIONS') == 'true'
          and os.environ.get('GITHUB_REPOSITORY') == PROFILE
          and (url.startswith(f'{API}/users/{OWNER}/repos?')
               or (url.startswith(f'{API}/repos/{OWNER}/') and url.endswith('/languages')))):
        # Hosted runners share an anonymous API quota. Use the existing job
        # token for repository metadata only, keeping cross-repo search public.
        token = os.environ.get('GH_TOKEN')
        if not token or not token.isascii() or not token.isprintable():
            raise GitHubUnavailable('Missing or invalid GitHub Actions token.')
        headers['Authorization'] = 'Bearer ' + token
    for attempt in range(3):
        delay = 2 ** (attempt + 1)
        try:
            with build_opener(NoRedirect).open(Request(url, headers=headers), timeout=25) as r:
                body = r.read().decode('utf-8')
                return json.loads(body)
        except HTTPError as exc:
            exc.close()
            if exc.code in (404, 410, 451) and missing:
                return None
            if exc.code in (403, 429):
                # Respect explicit short waits. A long/unspecified cooldown ends this run
                # without falling back to a more privileged account.
                info = exc.headers or {}
                wait = info.get('Retry-After', '')
                limited = exc.code == 429 or info.get('X-RateLimit-Remaining') == '0' or wait
                if attempt == 2 or not re.fullmatch(r'[0-9]{1,2}', wait) or int(wait) > 20:
                    reason = 'rate limited' if limited else 'access denied or rate limited'
                    raise GitHubUnavailable(f'GitHub HTTP {exc.code}: {reason}. Retry later.') from None
                delay = max(delay, int(wait))
            elif exc.code not in (500, 502, 503, 504) or attempt == 2:
                raise GitHubUnavailable(f'GitHub returned HTTP {exc.code}') from None
        except (OSError, HTTPException, UnicodeError, json.JSONDecodeError):
            if attempt == 2:
                raise GitHubUnavailable('GitHub request failed after three attempts') from None
        time.sleep(delay)


def number(v):
    if type(v) is not int or v < 0:
        raise ValueError('Invalid count')
    return v


def search_page(kind, scope, page):
    commits = kind == 'commits'
    query = f'author:{OWNER} is:public' + ('' if commits else ' type:' + kind)
    if scope:
        key = 'committer-date' if commits else 'created'
        query += f' {key}:{scope[0]}..{scope[1]}'
    path = 'commits' if commits else 'issues'
    params = {'q': query, 'per_page': PAGE_SIZE, 'sort': 'author-date' if commits else 'created',
              'order': 'desc', 'page': page}
    for attempt in range(3):
        data = get(f'{API}/search/{path}?' + urlencode(params))
        if data.get('incomplete_results') is False:
            number(data['total_count'])
            if not isinstance(data.get('items'), list):
                raise ValueError('Missing public search results')
            return data
        if attempt < 2:
            time.sleep(2 ** (attempt + 1))
    raise ValueError('Search incomplete')


def search(kind, scope=None, commit_ids=None):
    """Count author records and deduplicate public repository URLs in memory only."""
    if kind not in METRICS:
        raise ValueError('Unexpected statistic')
    first = search_page(kind, scope, 1)
    total = first['total_count']
    if total > 1000:
        # GitHub Search returns only the first 1,000 items. Split without losing a day.
        lo, hi = scope or (date(1970, 1, 1), datetime.now(timezone.utc).date())
        if lo >= hi:
            raise ValueError('Too many records for a single day')
        middle = lo + (hi-lo)//2
        left, a = search(kind, (lo, middle), commit_ids)
        right, b = search(kind, (middle+timedelta(days=1), hi), commit_ids)
        if left + right != total:
            raise ValueError('Public search changed during date partitioning')
        return total, a | b
    ids, projects = set(), set()
    for offset in range(0, max(1, total), PAGE_SIZE):
        result = first if offset == 0 else search_page(kind, scope, offset//PAGE_SIZE+1)
        if result['total_count'] != total or len(result['items']) != min(PAGE_SIZE, total-offset):
            raise ValueError('Public search changed during pagination')
        for item in result['items']:
            if kind == 'commits':
                repo = item.get('repository') or {}
                if repo.get('private') is not False:
                    raise ValueError('Unverified public repository')
                url = repo.get('url')
                author = item.get('author')
            else:
                if ('pull_request' in item) != (kind == 'pr'):
                    raise ValueError('Unexpected issue type')
                url = item.get('repository_url')
                author = item.get('user')
            if (not re.fullmatch(re.escape(API) + r'/repos/[\w.-]+/[\w.-]+', url or '', re.ASCII)
                    or (author or {}).get('login') != OWNER or not item.get('node_id')):
                raise ValueError('Unverified public search record')
            ids.add(item['node_id'])
            projects.add(url.casefold())
    if len(ids) != total:
        raise ValueError('Duplicate public search records')
    if commit_ids is not None:
        commit_ids.extend(sorted(ids))
    return total, projects


def repos():
    result = []
    page = 1
    while True:
        batch = get(f'{API}/users/{OWNER}/repos?type=owner&per_page=100&page={page}')
        if not isinstance(batch, list):
            raise ValueError('Public repositories unavailable')
        for r in batch:
            if r['private'] is False and r['visibility']=='public' and r['owner']['login']==OWNER:
                result.append(r)
        if len(batch) < 100:
            break
        page += 1
    return result


def repo_totals(pool):
    """Only release aggregate star and byte counts from a stable public repository set."""
    def identity(rows):
        return {(r['id'], r['name'], r['fork']) for r in rows}

    def original(r):
        return r['fork'] is False and r['name'].lower()!=OWNER.lower()

    def language_counts(row):
        path = quote(row['name'], safe='')
        return get(f'{API}/repos/{OWNER}/{path}/languages', missing=True)

    public = repos()
    for _ in range(3):
        names = {r['name'] for r in public}
        # A page boundary can shift during pagination. Never count a repository twice.
        if len(names) != len(public) or len({r['id'] for r in public}) != len(public):
            public = repos()
            continue
        languages = {}
        rows = list(pool.map(language_counts, filter(original, public)))
        verified = repos()
        if (any(row is None for row in rows) or len(public) != len(verified)
                or identity(public) != identity(verified)):
            public = verified
            continue
        for row in rows:
            for name, n in row.items():
                if number(n):
                    languages[name] = languages.get(name, 0) + n
        return {
            'stars': sum(number(r['stargazers_count']) for r in verified if original(r)),
            'forks': sum(number(r['forks_count']) for r in verified if original(r)),
            'rank_stars': sum(number(r['stargazers_count']) for r in verified),
            'languages': dict(sorted(languages.items(), key=lambda pair: (-pair[1], pair[0]))),
        }
    raise GitHubUnavailable('Public repository list did not stabilize. Retry later.')


def traffic(key=None):
    if not key:
        return None
    try:
        r = get(TRAFFIC_URL, traffic_key=key)
        if number(r['uniques']) > number(r['count']):
            raise ValueError('Invalid visitor count')
        # Use the API's 14-day total. Summing daily uniques would double-count repeat visits.
        return r['uniques']
    except (GitHubUnavailable, ValueError, TypeError, KeyError):
        print('Repository traffic unavailable. Omitting the optional visitor count.', file=sys.stderr)
        return None


def _graphql(query, **variables):
    """Retry transient read failures. Never pass traffic credentials to gh."""
    env = os.environ.copy()
    env.pop('PROFILE_TRAFFIC_TOKEN', None)
    payload = json.dumps({'query': query, 'variables': variables}).encode()
    for attempt in range(3):
        try:
            result = subprocess.run(
                ['gh', 'api', '--hostname', 'github.com', 'graphql', '--input', '-'],
                input=payload, env=env, capture_output=True, check=True, timeout=45)
            doc = json.loads(result.stdout)
        except subprocess.CalledProcessError as exc:
            error = (exc.stderr or b'').lower()
            status = re.search(rb'\bhttp (\d{3})\b', error)
            if status:
                transient = int(status[1]) in (500, 502, 503, 504)
            else:
                transient = any(s in error for s in (b'eof', b'connection reset', b'timeout',
                                                      b'timed out', b'deadline exceeded'))
            if not transient:
                raise GitHubUnavailable('GitHub GraphQL query failed. Check gh access and limits.') from None
        except (subprocess.TimeoutExpired, UnicodeDecodeError, json.JSONDecodeError):
            pass
        except OSError:
            raise GitHubUnavailable('Could not run GitHub CLI.') from None
        else:
            if not isinstance(doc, dict) or doc.get('errors') or not isinstance(doc.get('data'), dict):
                raise GitHubUnavailable('Incomplete GitHub GraphQL response.')
            return doc['data']
        if attempt < 2:
            time.sleep(2 ** (attempt + 1))
    raise GitHubUnavailable('GitHub GraphQL request failed after three attempts.')


def rank_contributions():
    # Same default window as the upstream fetcher. No repo names or user tokens
    # are written to disk. A local gh login may see more than the public account.
    query = """query($login:String!) {
      user(login:$login) {
        followers { totalCount }
        contributionsCollection {
          totalCommitContributions totalPullRequestReviewContributions
          restrictedContributionsCount
          contributionCalendar { totalContributions weeks { contributionDays { date contributionCount } } }
          commits: commitContributionsByRepository(maxRepositories:100) {
            repository { visibility } contributions { totalCount }
          }
          reviews: pullRequestReviewContributionsByRepository(maxRepositories:100) {
            repository { visibility } contributions { totalCount }
          }
        }
      }
    }"""
    try:
        user = _graphql(query, login=OWNER)['user']
        collection = user['contributionsCollection']
        def public_total(field, aggregate):
            rows = collection[field]
            if not isinstance(rows, list):
                raise ValueError('Missing contribution breakdown')
            counts = [(row['repository']['visibility'], number(row['contributions']['totalCount']))
                      for row in rows]
            if sum(n for _, n in counts) != number(collection[aggregate]):
                raise ValueError('Incomplete contribution breakdown')
            return sum(n for visibility, n in counts if visibility == 'PUBLIC')
        if collection['restrictedContributionsCount']:
            raise ValueError('Cannot publish a calendar containing restricted contributions')
        calendar = collection['contributionCalendar']
        days = {}
        for week in calendar['weeks']:
            for entry in week['contributionDays']:
                day = date.fromisoformat(entry['date'])
                if day in days:
                    raise ValueError('Duplicate contribution date')
                days[day] = number(entry['contributionCount'])
        if not days or (max(days) - min(days)).days + 1 != len(days):
            raise ValueError('Missing contribution dates')
        year = max(days).year
        if sum(days.values()) != number(calendar['totalContributions']):
            raise ValueError('Incomplete contribution calendar')
        months = [0]*12
        for day, count in days.items():
            if day.year == year:
                months[day.month-1] += count
        return {'year':year, 'months':months, 'activity':sum(days.values()),
                'rank_commits': public_total('commits','totalCommitContributions'),
                'reviews': public_total('reviews','totalPullRequestReviewContributions'),
                'followers': number(user['followers']['totalCount'])}
    except (ValueError, TypeError, KeyError):
        raise GitHubUnavailable('Invalid or incomplete contribution data. No files updated.') from None


def changed_lines(ids):
    """Batch public commit additions and deletions. Do not persist commit IDs."""
    query = 'query($ids:[ID!]!){nodes(ids:$ids){...on Commit{additions deletions repository{visibility}}}}'
    total = 0
    for start in range(0,len(ids),50):
        batch = ids[start:start+50]
        nodes = _graphql(query, ids=batch).get('nodes')
        if not isinstance(nodes, list) or len(nodes) != len(batch):
            raise GitHubUnavailable('Incomplete commit totals')
        for node in nodes:
            if not node or node['repository']['visibility'] != 'PUBLIC':
                raise GitHubUnavailable('Commit visibility changed')
            total += number(node['additions']) + number(node['deletions'])
    return total


def collect():
    ids = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        rank = pool.submit(rank_contributions)
        futures = {k:pool.submit(search,k,None,ids if k=="commits" else None) for k in METRICS}
        totals = repo_totals(pool)
        results = {k:v.result() for k,v in futures.items()}
        contributed = set().union(*(projects for _,projects in results.values()))
        return {'owner':OWNER, 'lines':changed_lines(ids), **totals, **rank.result(),
                **{k:count for k,(count,_) in results.items()},
                'contributed_repos':len(contributed),
                'repo_visitors_14d':traffic(os.environ.get('PROFILE_TRAFFIC_TOKEN'))}


if __name__ == '__main__':
    print(json.dumps(collect(), indent=2, ensure_ascii=False))
