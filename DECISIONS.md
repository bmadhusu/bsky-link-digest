# Decisions

Choices made where [SPEC.md](SPEC.md) was unclear or silent. The only runtime
dependency is `httpx`, as the spec asks.

## Reading Bluesky

- **Replies count as posts.** The feed includes them by default, and a link in a
  reply is still a link someone shared.
- **Quotes are followed one level deep.** If a post quotes a post that quotes a
  post, only the first quoted post is searched. The quote's text links count as
  well as its card. The same applies when someone reposts a post that quotes
  another one.
- **Paging stops after the page that contains an old post**, and the rest of that
  page is still checked, because feed order and `indexedAt` can differ slightly.
- **Unknown feed items are skipped**, such as a new kind of `reason`. They do not
  end the window.
- **A half-read account counts as failed.** If page 2 fails, page 1 is dropped too,
  so the "could not be read" number is honest.
- **Exactly half failing still sends.** The spec says "more than half" is an error.
- **Following nobody is not an error.** It gives a "nothing today" email.
- **Timeouts and dropped connections are retried** like a 5xx response.
- **Waits are 1, 2, then 4 seconds.** `Retry-After` replaces the wait when present.
  If it asks for more than 2 minutes, that request fails instead, so we neither
  ignore the server nor hang the job.
- **Threads, not `async`.** Five worker threads give the five-at-a-time limit with
  code that is easier to follow.

## Links

- **The cleaned-up address is only for comparing.** The email links to an address
  someone really shared, minus tracking parameters, because some sites break
  without `www.` or a `#fragment`. An `https` version is preferred, then the
  most recent.
- **Only `bsky.app` and `www.bsky.app` are ignored.** Other subdomains, such as
  `docs.bsky.app`, are ordinary websites.
- **Parameter order matters.** `?a=1&b=2` and `?b=2&a=1` are not merged.
- **Default ports are dropped** when comparing (`:80` for `http`, `:443` for
  `https`).
- **Titles come from link cards only.** If people's cards differ, the most recent
  title wins.

## The email

- **The date in the subject is in UTC.** At the scheduled time this is the same
  date in New York.
- **Handles are listed most recent sharer first**, and "and 2 more" follows if
  there are more than five.
- **The Bluesky link goes to the most recent share.** For a repost it is the
  original post, because a repost has no page of its own.
- **The sender is `SMTP_USER`.** There is no separate "from" setting.
- **Port 465 is encrypted from the start; any other port uses STARTTLS.** The tool
  never sends the password without encryption.

## Settings and logs

- **Blank settings count as missing**, because GitHub passes unset ones as blank.
- **Settings that are not secret are GitHub Variables**, not Secrets, so you can
  see and edit them.
- **Logs show only counts and setting names.** Mail errors show just the type of
  error, because the full message can contain email addresses. Unexpected errors
  show the file and line for the same reason.
