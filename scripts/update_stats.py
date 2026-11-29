#!/usr/bin/env python3
"""Refresh the merged-PR figures in README.md from the GitHub GraphQL API.

Counts merged pull requests authored by LOGIN in repositories owned by someone else.
Needs GITHUB_TOKEN in the environment (the Actions token is enough: the data is public).
"""
import json, os, re, statistics, sys, time, urllib.error, urllib.request
from datetime import datetime

LOGIN = os.environ.get("STATS_LOGIN", "pcbeingused333")
README = os.path.join(os.path.dirname(__file__), "..", "README.md")
QUERY = """query($login:String!, $after:String){ user(login:$login){ pullRequests(states:MERGED, first:100, after:$after){
  pageInfo{hasNextPage endCursor}
  nodes{ createdAt mergedAt repository{ nameWithOwner stargazerCount owner{login} } } } } }"""


def gql(variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": variables}).encode(),
        headers={"Authorization": "bearer " + os.environ["GITHUB_TOKEN"], "Content-Type": "application/json", "User-Agent": "readme-stats"},
    )
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                body = json.load(r)
            break
        except urllib.error.HTTPError as e:
            if e.code not in (403, 429, 502) or attempt == 4:
                raise
            time.sleep(int(e.headers.get("Retry-After") or 60))
    if body.get("errors"):
        sys.exit("GraphQL error: %s" % body["errors"])
    return body["data"]["user"]["pullRequests"]


def collect():
    prs, after = [], None
    while True:
        page = gql({"login": LOGIN, "after": after})
        prs += [p for p in page["nodes"] if p["repository"]["owner"]["login"].lower() != LOGIN.lower()]
        if not page["pageInfo"]["hasNextPage"]:
            return prs
        after = page["pageInfo"]["endCursor"]


def ts(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def main():
    prs = collect()
    repos = {p["repository"]["nameWithOwner"] for p in prs}
    big = sum(1 for p in prs if p["repository"]["stargazerCount"] > 10000)
    hours = statistics.median((ts(p["mergedAt"]) - ts(p["createdAt"])).total_seconds() / 3600 for p in prs)
    median = "%d hours" % round(hours) if hours < 20 else ("about a day" if hours < 36 else "%d days" % round(hours / 24))
    text = open(README, encoding="utf-8").read()
    new = re.sub(
        r"\*\*[\d,]+ of my pull requests across [\d,]+ repositories\*\* \([\d,]+ of them in projects with more than 10k★, median time to merge [^)]+\)",
        "**{:,} of my pull requests across {:,} repositories** ({:,} of them in projects with more than 10k★, median time to merge {})".format(
            len(prs), len(repos), big, median),
        text,
    )
    if new == text and "of my pull requests across" not in text:
        sys.exit("stats sentence not found in README.md")
    if new != text:
        open(README, "w", encoding="utf-8").write(new)
    print("merged=%d repos=%d big=%d median=%s changed=%s" % (len(prs), len(repos), big, median, new != text))


if __name__ == "__main__":
    main()
