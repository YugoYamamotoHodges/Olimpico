# Olimpico
A daily game inspired by Krillion.io. 7 daily prompts related to football, the rarer your answer is the further you advance down the field. Can you score an Olimpico?

## Keeping it free on Netlify

Netlify's Free plan gives 300 credits a month, and **every deploy of `main` costs 15**. If the credits run out, deploys stop until the monthly reset.

**Daily prompts never need a deploy.** Schedule them in the Prompt Studio; the game reads them from Supabase, so they go live at midnight Eastern on their day without touching this repo.

**Code changes go on the `dev` branch, not `main`.**

1. Commit and push to `dev` as often as you like. That costs nothing.
2. The open pull request from `dev` → `main` gets a free **Deploy Preview** link from Netlify. Test on that link (phone included).
3. When a batch of changes is ready (aim for about once a week), merge the pull request. That is one production deploy: 15 credits.
4. Keep `dev` going for the next batch:
   ```
   git checkout dev
   git pull origin main
   ```

Pushes that only change `README.md`, `.gitignore` or `netlify.toml` are skipped automatically (see `netlify.toml`), so they cost nothing.

Check credit use any time in Netlify under **Usage & billing**.
