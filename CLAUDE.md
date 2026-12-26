# Rules for anyone (human or AI) changing this repo

- **Never set a post's `status` to `approved`, and never write `approved_via`.** Only Jason approves posts, with the
  Approve button on the review page (jasonricardothomas.github.io/ig-autopilot). New or hand-made posts are saved
  as `"status": "pending"` so they show up there for review. The publisher skips any approved post without
  `approved_via: "review"`.
- Don't reuse a topic covered in the last 30 days (`topic_cooldown_days` in config/settings.json); check
  data/posts headlines before hand-writing a post.
- Music in assets/audio is Meta Sound Collection: licensed for Facebook/Instagram only, never TikTok or YouTube.
