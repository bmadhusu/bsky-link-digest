# Link Digest: version 1 spec
 
## What it does
 
Every morning, email me the 10 links most shared in the last 24 hours by the
people I follow on Bluesky.
 
"Shared" means someone I follow posted, quoted or reposted something containing
the link. The score is the number of **different people** who shared it, not the
number of posts, so one person posting a link five times counts once.
 
## Not in version 1
 
- Web page, login, or support for more than one user
- Database (each run starts fresh)
- AI summaries
- Posting anything to Bluesky: this tool only reads
 
## Tools
 
- Python 3.12
- `httpx` for web requests, `pytest` for tests, `ruff` for linting
- `smtplib` and `email` from the standard library for sending mail
- GitHub Actions for the daily run
 
Do not add other runtime dependencies without recording why in `DECISIONS.md`.
 
## Where the data comes from
 
Base URL: `https://public.api.bsky.app/xrpc/`. These are public, read-only
endpoints. No Bluesky password is needed, so do not ask for one.
 
| Step | Endpoint | Notes |
|---|---|---|
| Who I follow | `app.bsky.graph.getFollows` | `actor`, `limit=100`; repeat with `cursor` until there isn't one |
| Their recent posts | `app.bsky.feed.getAuthorFeed` | `actor`, `limit=100`; repeat with `cursor` until posts are older than the window |
 
Feed details to handle:
 
- **Time of a share:** for an original post, use `post.indexedAt`. For a repost,
  use `reason.indexedAt`, because the original post may be much older.
- **Pinned posts:** an item whose `reason` is a pin can appear first and be very
  old. Skip it, and do not treat it as the end of the time window.
- **Who shared it:** for a repost, credit the person I follow who reposted it,
  not the original author.
 
## Finding links
 
Look in all of these places in a post:
 
1. Link cards: `record.embed` of type `app.bsky.embed.external`
2. Links in the text: `record.facets` with a `#link` feature
3. Link cards inside a quote-with-media embed (`app.bsky.embed.recordWithMedia`)
4. The quoted post, when someone quotes a post that contains a link
 
The same link found twice in one post counts once. Skip malformed posts and
unknown embed types without crashing.
 
## Cleaning up links
 
Two addresses for the same page should count as one link:
 
- Lowercase the host, and drop `www.`, the `#fragment` and any trailing slash
- Treat `http` and `https` as the same
- Remove tracking parameters: `utm_*`, `fbclid`, `gclid`, `mc_cid`, `mc_eid`
- Keep all other parameters (`youtube.com/watch?v=...` needs its `v`)
 
Do not follow redirects or fetch the linked pages. Ignore links to `bsky.app`
and links that are not `http` or `https`.
 
## Ranking
 
1. Most different sharers first
2. Ties: most recent share first
3. Still tied: alphabetical by URL, so results are repeatable
 
Keep the top 10. If fewer exist, send what there is.
 
## The email
 
- Subject: `Link digest: Sat Dec 26`
- For each link: title (or the URL if there is no title), site name, number of
  sharers, up to 5 sharer handles, and a link to one of the Bluesky posts
- Send HTML and plain-text versions
- Escape all text from posts before putting it in the HTML
- If there are no links, send a short "nothing today" email, so silence always
  means something broke
- If some accounts could not be read, say how many at the bottom
 
## Settings
 
Read from environment variables:
 
| Name | Example | Secret? |
|---|---|---|
| `BSKY_HANDLE` | `you.bsky.social` | No |
| `SMTP_HOST` | `smtp.gmail.com` | No |
| `SMTP_PORT` | `465` | No |
| `SMTP_USER` | `you@gmail.com` | Yes |
| `SMTP_PASSWORD` | a Gmail app password | Yes |
| `EMAIL_TO` | `you@gmail.com` | Yes |
| `WINDOW_HOURS` | `24` (default) | No |
| `TOP_N` | `10` (default) | No |
 
Exit with a clear message naming any missing setting. Never print secrets, email
addresses or the digest itself in GitHub Actions logs.
 
## Commands
 
- `python -m link_digest --dry-run` writes `digest.html` and `digest.txt`, sends
  nothing, and does not need the email settings
- `python -m link_digest` sends the email
 
## Being a polite API user
 
- At most 5 requests at a time, with a 20-second timeout
- On a 429 or 5xx response, retry up to 3 times with increasing waits, and obey
  `Retry-After` if it is present
- If one account fails, skip it and carry on
- If the follow list cannot be fetched, or more than half the accounts fail, exit
  with an error and send nothing
 
## Daily schedule
 
`.github/workflows/digest.yml`:
 
- Runs daily at `17 11 * * *`. GitHub uses UTC, so this is 7:17 AM in New York
  in summer and 6:17 AM in winter. Runs can start late.
- Also has a manual "Run workflow" button (`workflow_dispatch`)
- Uses GitHub Secrets for the values marked secret above
- Has read-only repository permissions
 
`.github/workflows/test.yml` runs the tests and linter on every push.
 
## Tests
 
Tests use saved sample data and a fake mail server. They never contact the real
Bluesky or send real email.
 
## Acceptance criteria
 
Each one needs at least one passing test:
 
1. Follows are fetched across multiple pages
2. Author feeds are paged until the window ends, and old posts are excluded
3. A new repost of an old post counts; an old pinned post does not, and does not
   stop paging
4. Links are found in all four places listed under "Finding links"
5. One person sharing a link several times counts once
6. Links that differ only by tracking parameters, `www.`, `http`/`https` or a
   trailing slash are merged
7. YouTube links with different `v` values are not merged
8. Ranking follows the three rules in order
9. HTML in a post title is escaped in the email
10. An empty day produces the "nothing today" email
11. One failing account is skipped and counted; more than half failing exits with
    an error and sends nothing
12. A 429 response is retried
13. `--dry-run` writes both files and sends nothing
14. A missing setting gives an error that names it, and no secret is printed
 
## Done means
 
- `pytest` and `ruff check .` both exit 0
- Every acceptance criterion maps to a named test, listed in `README.md`
- `README.md` explains, for a beginner, how to run it locally, create a Gmail app
  password, add GitHub Secrets and start a manual run
- `DECISIONS.md` lists choices made where this spec was unclear
 
## Ideas for later
 
- Hide links that already appeared in an earlier digest
- Mute particular sites or accounts
- Weekly edition
- Web page with Bluesky login, so other people can use it
 
