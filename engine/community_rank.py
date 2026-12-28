"""GitHub Readme Stats, default include_all_commits=false. See Credits.md."""
from __future__ import annotations

LIMITS = (1, 12.5, 25, 37.5, 50, 62.5, 75, 87.5, 100)
LEVELS = ('S', 'A+', 'A', 'A-', 'B+', 'B', 'B-', 'C+', 'C')
KEYS = ('rank_commits', 'pr', 'issue', 'reviews', 'rank_stars', 'followers')


def level_for(percentile):
    return next(level for limit, level in zip(LIMITS, LEVELS) if percentile <= limit)


def calculate(data):
    """Return the upstream level and percentile, without rounding before grading."""
    commits, prs, issues, reviews, stars, followers = (data[k] for k in KEYS)
    if any(type(data[k]) is not int or data[k] < 0 for k in KEYS):
        raise ValueError('Expected all six GitHub rank inputs')
    def exponential(x):
        return 1 - 2 ** (-x)
    def rational(x):
        return x / (1 + x)
    score = (2 * exponential(commits / 250) + 3 * exponential(prs / 50)
             + exponential(issues / 25) + exponential(reviews / 2)
             + 4 * rational(stars / 50) + rational(followers / 10)) / 12
    percentile = (1 - score) * 100
    return level_for(percentile), percentile
