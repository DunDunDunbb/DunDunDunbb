"""Read only the totals visible on GitHub's signed-out contribution graph."""
from datetime import date, timedelta
from html.parser import HTMLParser
import re


_COUNT = r'(No|[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)'
_HEADING = 'js-contribution-activity-description'


class _Calendar(HTMLParser):
    def __init__(self):
        super().__init__()
        self.cells = {}
        self.labels = {}
        self.capture = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'td' and 'data-date' in attrs:
            key = attrs.get('id')
            if not key or key in self.cells or not attrs['data-date']:
                raise ValueError('Invalid calendar cell')
            self.cells[key] = date.fromisoformat(attrs['data-date'])
        elif tag == 'h2' and attrs.get('id') == _HEADING:
            self.capture = (tag, _HEADING, [])
        elif tag == 'tool-tip' and attrs.get('for'):
            self.capture = (tag, attrs['for'], [])

    def handle_data(self, text):
        if self.capture:
            self.capture[2].append(text)

    def handle_endtag(self, tag):
        if self.capture and self.capture[0] == tag:
            _, key, parts = self.capture
            if key in self.labels:
                raise ValueError('Duplicate calendar label')
            self.labels[key] = ' '.join(''.join(parts).split())
            self.capture = None


def _count(text, suffix):
    match = re.fullmatch(_COUNT + r' contributions? ' + suffix, text)
    if not match:
        raise ValueError('Missing or invalid contribution count')
    return 0 if match[1] == 'No' else int(match[1].replace(',', ''))


def parse_calendar(source, today):
    graph = _Calendar()
    graph.feed(source)
    graph.close()
    total = _count(graph.labels.get(_HEADING, ''), 'in the last year')
    dates = set(graph.cells.values())
    # The graph starts on a week boundary and may include a few extra days.
    if not 364 <= len(dates) <= 372 or len(dates) != len(graph.cells):
        raise ValueError('Missing or duplicate calendar dates')
    end = max(dates)
    if ((end - min(dates)).days + 1 != len(dates) or min(dates).weekday() != 6
            or not today - timedelta(days=1) <= end <= today):
        raise ValueError('Incomplete or stale calendar')

    months = [0] * 12
    activity = 0
    # GitHub orders cells by weekday. Match the accessible label by ID, not position.
    for key, day in graph.cells.items():
        suffix = rf'on {day:%B} {day.day}(?:st|nd|rd|th)(?:, {day.year})?[.]?'
        count = _count(graph.labels.get(key, ''), suffix)
        activity += count
        if day.year == end.year:
            months[day.month - 1] += count
    if activity != total:
        raise ValueError('Calendar does not match its public total')
    return {'year': end.year, 'months': months, 'activity': activity}
