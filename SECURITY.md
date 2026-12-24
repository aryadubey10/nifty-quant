# Security

## Reporting a problem

Please use [**Report a vulnerability**](https://github.com/aryadubey10/nifty-quant/security/advisories/new). It is private, so nobody else sees it until it is fixed. Don't open a public issue for a security problem. This is a one-person learning project, so please allow a week for a first answer. Only the newest version on `main` gets fixes.

**Never paste a token, an account number or an order file into an issue.** If you already did, cancel the token first, on your broker's site.

## What this program can and can't do

| It can | It can't |
|---|---|
| Download public price files from GitHub | Place, change or cancel an order. There is no code for it, and [a test](tests/test_cli.py) fails if any appears |
| Read prices from Upstox, if you give it a token | Do anything else with that token. Upstox's Analytics Token is read-only |
| Write files inside its own folder | Send your prices, settings or results anywhere |

The commands contact these hosts and no others: `raw.githubusercontent.com`, `api.upstox.com` and `assets.upstox.com`. The optional Kronos model also downloads its weights from `huggingface.co`.

The simulator page works offline. A Content Security Policy inside the page stops it from contacting any server, even if someone managed to put bad code into it.

## Keeping your own data private

- **Your token** goes in `.env`, which git ignores. It is never printed, not even in an error message.
- **Switch on the upload guard** once, after cloning:

  ```bash
  git config core.hooksPath ops/hooks
  ```

  Before each `git push` it reads every commit about to be uploaded. It stops the push if it finds a value from your `.env`, anything that looks like an access token, price data, or files about your virtual accounts. It looks inside every one of those commits, because a secret that was added and later deleted is still in the history.
- **On a Mac whose Desktop syncs with iCloud,** `.env` is copied to iCloud too. Files whose names end in `.nosync` are left out: `mv .env env.nosync && ln -s env.nosync .env`
- **If a token leaks,** revoke it at Upstox and make a new one. Deleting it from the code is not enough.

## Checks that run by themselves

Every change on GitHub runs all the tests on Linux and macOS, looks for private files, and is scanned by CodeQL. Dependabot reports known holes in the packages used. Package versions and their checksums are fixed in `uv.lock`, and each GitHub Action is fixed to an exact commit. The bundled chart library is identical to the official `lightweight-charts` 5.4.0 release.
