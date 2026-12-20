# The remote control site

The page people open with a remote control link, and the relay that passes their messages to the program. It runs on the **free
plan of Cloudflare Workers**: no domain and no card needed. The program uses the author's copy by default, so you only need this
folder if you want to run your own.

| File | What it is |
|---|---|
| `public/` | The page (static files, no dependencies). Its headers are in `_headers` |
| `src/worker.js` | The relay: one Durable Object per link, with one host (the program) and up to 8 guests (pages) |
| `wrangler.jsonc` | The Cloudflare configuration |

## What the relay knows

It passes text messages and keeps nothing: no database, no logs of who connects. The secret of a link is in the part after the `#`,
which browsers do not send to the server, so the relay cannot make up, change or repeat a command: the program checks the signature
of every one of them. It does see the messages going by (the name a person typed, the power and the duration). Whoever runs a copy of
the site also decides what page it serves, so use a site you trust. The limits are never on the site: they are in the program
([`coyote_vrc/remote.py`](../coyote_vrc/remote.py)).

## Run your own

You need [Node.js](https://nodejs.org/) and a free Cloudflare account.

```
cd remote
npm install
npm run dev                 # try it on this computer: http://127.0.0.1:8787
npx wrangler login          # opens the browser
npm run deploy              # prints the address, https://coyote-remote.<your name>.workers.dev
```

Then close the program and put the address in `remote_url` in its `settings.json` (`%APPDATA%\CoyoteVRChat`). To check a site from end
to end with a simulated Coyote (from the folder of the program):

```
python tools/test_remote_site.py https://coyote-remote.<your name>.workers.dev
```

The free plan allows 100,000 requests a day (20 messages of a page count as one); above that the site stops until the next day.
