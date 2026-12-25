# Link Digest

Every morning, this emails you the 10 links most shared in the last 24 hours by
the people you follow on Bluesky. It only reads public data, so it never needs
your Bluesky password. The full plan is in [SPEC.md](SPEC.md), and choices made
along the way are in [DECISIONS.md](DECISIONS.md).

## Run it on your computer

You need [Python 3.12](https://www.python.org/downloads/) or newer and Git.

1. Download the code and go into its folder:

   ```bash
   git clone https://github.com/bmadhusu/bsky-link-digest.git
   cd bsky-link-digest
   ```

2. Create a *virtual environment*, a private folder for this project's packages,
   and switch it on:

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

   On Windows PowerShell, use `py -m venv .venv` and then
   `.venv\Scripts\Activate.ps1`. Switch it on again whenever you open a new
   terminal.

3. Install the project and its developer tools:

   ```bash
   pip install -e ".[dev]"
   ```

4. Do a *dry run*, which reads Bluesky but sends no email. Use your own handle:

   ```bash
   BSKY_HANDLE=you.bsky.social python -m link_digest --dry-run
   ```

   On Windows PowerShell:

   ```powershell
   $env:BSKY_HANDLE = "you.bsky.social"
   python -m link_digest --dry-run
   ```

5. Open the new `digest.html` in your browser. `digest.txt` is the plain-text
   version.

### Settings

The program reads these *environment variables*:

| Name | Example | Needed for |
|---|---|---|
| `BSKY_HANDLE` | `you.bsky.social` | Everything |
| `SMTP_HOST` | `smtp.gmail.com` | Sending email |
| `SMTP_PORT` | `465` | Sending email |
| `SMTP_USER` | `you@gmail.com` | Sending email |
| `SMTP_PASSWORD` | your Gmail app password | Sending email |
| `EMAIL_TO` | `you@gmail.com` | Sending email |
| `WINDOW_HOURS` | `24` | Optional; 24 if not set |
| `TOP_N` | `10` | Optional; 10 if not set |

To send a real email, set all the required ones and run `python -m link_digest`.
It is usually easier to let GitHub do that, as described below.

## Create a Gmail app password

An app password is a 16-letter password for one program. It lets this tool send
mail without knowing your real Google password, and you can cancel it any time.

1. Turn on [2-Step Verification](https://myaccount.google.com/signinoptions/twosv)
   for your Google account. App passwords are not available without it.
2. Go to <https://myaccount.google.com/apppasswords>.
3. Type a name such as `Link Digest` and choose **Create**.
4. Copy the password now, because Google shows it only once. Never put it in a
   file in this project.

Some work, school and Advanced Protection accounts do not allow app passwords.

## Set up the daily email on GitHub

1. In this repository on GitHub, open **Settings**, then **Secrets and
   variables**, then **Actions**.
2. On the **Secrets** tab, use **New repository secret** to add each of these:
   `SMTP_USER`, `SMTP_PASSWORD`, `EMAIL_TO`.
3. On the **Variables** tab, use **New repository variable** to add each of
   these: `BSKY_HANDLE`, `SMTP_HOST`, `SMTP_PORT`. You can also add
   `WINDOW_HOURS` and `TOP_N`.
4. Make sure this code is on the repository's default branch (`main`). GitHub
   only runs schedules, and only shows the manual button, for workflows there.

GitHub hides secrets and nobody can read them back, not even you. Variables are
for values that are not private.

### Start a run by hand

1. Open the **Actions** tab and choose **Daily digest** on the left.
2. Choose **Run workflow**, then the green **Run workflow** button.
3. A green tick means the email was sent. For a red cross, open the run and read
   the line that starts with `Error:`.

After that it runs daily at 11:17 UTC, which is 7:17 AM in New York in summer and
6:17 AM in winter. Runs can start late. In a public repository, GitHub pauses
schedules after 60 days without activity; the Actions tab has a button to turn
them back on.

## Check the code

```bash
pytest
```

```bash
ruff check .
```

`pytest` runs the tests and `ruff` looks for common mistakes. Tests use the sample
data in `tests/sample_data` and a fake mail server. They cannot reach the real
Bluesky or send email: any attempt to use the network fails the test.

## Which test checks what

These are the acceptance criteria from [SPEC.md](SPEC.md).

| # | Criterion | Tests |
|---|---|---|
| 1 | Follows are fetched across pages | `tests/test_bluesky.py::test_follows_are_fetched_across_multiple_pages` |
| 2 | Feeds are paged until the window ends; old posts are excluded | `tests/test_bluesky.py::test_feed_is_paged_until_window_ends_and_old_posts_excluded` |
| 3 | A new repost of an old post counts; an old pinned post does not, and does not stop paging | `tests/test_bluesky.py::test_new_repost_of_old_post_counts_for_the_reposter`<br>`tests/test_bluesky.py::test_old_pinned_post_is_skipped_and_does_not_stop_paging` |
| 4 | Links are found in all four places | `tests/test_links.py::test_link_found_in_link_card`<br>`tests/test_links.py::test_link_found_in_text`<br>`tests/test_links.py::test_link_found_in_card_inside_quote_with_media`<br>`tests/test_links.py::test_link_found_in_quoted_post` |
| 5 | One person sharing a link several times counts once | `tests/test_ranking.py::test_one_person_sharing_a_link_many_times_counts_once` |
| 6 | Links that differ only by tracking, `www.`, `http`/`https` or trailing slash are merged | `tests/test_links.py::test_links_differing_only_by_tracking_www_scheme_or_slash_are_merged` |
| 7 | YouTube links with different `v` are not merged | `tests/test_links.py::test_youtube_links_with_different_v_are_not_merged` |
| 8 | Ranking follows the three rules in order | `tests/test_ranking.py::test_ranking_uses_sharers_then_recency_then_url` |
| 9 | HTML in a title is escaped | `tests/test_render.py::test_html_in_title_is_escaped` |
| 10 | An empty day sends the "nothing today" email | `tests/test_program.py::test_empty_day_sends_nothing_today_email` |
| 11 | One failing account is skipped and counted; more than half failing is an error and sends nothing | `tests/test_program.py::test_failing_account_is_skipped_and_counted`<br>`tests/test_program.py::test_more_than_half_failing_exits_with_error_and_sends_nothing` |
| 12 | A 429 response is retried | `tests/test_bluesky.py::test_429_response_is_retried_and_obeys_retry_after` |
| 13 | `--dry-run` writes both files and sends nothing | `tests/test_program.py::test_dry_run_writes_both_files_and_sends_nothing` |
| 14 | A missing setting is named and no secret is printed | `tests/test_program.py::test_missing_setting_is_named_and_no_secret_is_printed` |

## Where things are

| File in `link_digest/` | Job |
|---|---|
| `cli.py` | Runs the steps in order and reports errors |
| `settings.py` | Reads the environment variables |
| `bluesky.py` | Fetches follows and posts, with retries |
| `links.py` | Finds links in a post and cleans them up |
| `ranking.py` | Counts sharers and picks the top links |
| `render.py` | Writes the email as text and HTML |
| `mailer.py` | Sends it |
