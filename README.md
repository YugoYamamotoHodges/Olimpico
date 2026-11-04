# Olimpico
A daily game inspired by Krillion.io. 7 daily prompts related to football, the rarer your answer is the further you advance down the field. Can you score an Olimpico?

## Hosting

The site is hosted on **Cloudflare Workers** (free plan) as plain static files. Settings live in `wrangler.jsonc`; `.assetsignore` keeps repo-only files (this README, configs) off the website. Prompts, answers and scores live in **Supabase**.

- **Push to `main`** → Cloudflare deploys playolimpico.com automatically.
- **Push to `dev`** (or any other branch) → Cloudflare builds a free preview link to test on before merging.
- Static file requests and bandwidth are free and unlimited; the free plan includes 3,000 build minutes a month (each deploy takes well under a minute).

**Daily prompts never need a deploy.** Schedule them in the Prompt Studio; the game reads them from Supabase, so they go live at midnight Eastern on their day without touching this repo.

## The old Netlify site

`olimpico.netlify.app` (the first link teammates got) still runs on Netlify's free plan, where every deploy costs 15 of 300 monthly credits. Its only job is forwarding old-link visitors, with their saved stats, to playolimpico.com (`MOVE_ON` near the top of `index.html`). After that's switched on, Netlify builds should be stopped (Site settings → Build & deploy → Stop builds). `netlify.toml` already skips Netlify deploys for pushes that only change README or config files.
