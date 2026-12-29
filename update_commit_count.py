"""Count the owner's commits across all repositories and write the total into README.md.

A commit that exists in several repositories is counted once.
Only public repositories are counted unless COMMIT_COUNT_TOKEN is set.
"""
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta

USERNAME = os.environ.get("COMMIT_COUNT_USER", "quoczai22")
PRIVATE_TOKEN = os.environ.get("COMMIT_COUNT_TOKEN")
TOKEN = PRIVATE_TOKEN or os.environ.get("GITHUB_TOKEN")
README = "README.md"
PATTERN = re.compile(r"(<!-- commit-count:start -->).*?(<!-- commit-count:end -->)", re.S)
FIRST_DAY = date(2020, 1, 1)
PAGE_SIZE = 100
SEARCH_LIMIT = 1000  # GitHub returns at most 1000 results per search


def search(start, end, page):
    query = f"author:{USERNAME} author-date:{start}..{end}"
    if not PRIVATE_TOKEN:
        query += " is:public"
    params = urllib.parse.urlencode({"q": query, "per_page": PAGE_SIZE, "page": page})
    request = urllib.request.Request(f"https://api.github.com/search/commits?{params}")
    request.add_header("Accept", "application/vnd.github+json")
    if TOKEN:
        request.add_header("Authorization", f"Bearer {TOKEN}")
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                result = json.load(response)
            break
        except urllib.error.HTTPError as error:
            if error.code not in (403, 429) or attempt == 3:
                raise
            time.sleep(61)  # rate limited: wait for the next one-minute window
    time.sleep(2.1)  # the search API allows 30 requests per minute
    if result["incomplete_results"]:
        raise RuntimeError("GitHub returned incomplete results; keeping the old number")
    return result


def collect(start, end):
    result = search(start, end, 1)
    total = result["total_count"]
    if total > SEARCH_LIMIT and start < end:
        middle = start + (end - start) // 2
        return collect(start, middle) | collect(middle + timedelta(days=1), end)
    shas = {item["sha"] for item in result["items"]}
    for page in range(2, -(-min(total, SEARCH_LIMIT) // PAGE_SIZE) + 1):
        shas |= {item["sha"] for item in search(start, end, page)["items"]}
    return shas


def main():
    count = len(collect(FIRST_DAY, date.today() + timedelta(days=1)))
    if count == 0:
        raise RuntimeError("No commits found; keeping the old number")
    with open(README, encoding="utf-8", newline="") as file:
        text = file.read()
    updated, replaced = PATTERN.subn(rf"\g<1>{count:,}\g<2>", text)
    if replaced == 0:
        raise RuntimeError("commit-count markers not found in README.md")
    with open(README, "w", encoding="utf-8", newline="") as file:
        file.write(updated)
    print(f"Total commits: {count}")


if __name__ == "__main__":
    main()
