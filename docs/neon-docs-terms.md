# Using Neon's docs in Mnemo: what the terms say

Checked on 12 Dec 2026. This is a summary of public pages, not legal advice.

## What we found

| Source | What it says |
| --- | --- |
| neon.com footer | "© Neon 2026. All rights reserved." No open-source or Creative Commons license for the docs. |
| `neondatabase/website` on GitHub (docs source) | No LICENSE file. |
| [neon.com/terms-of-service](https://neon.com/terms-of-service) | A product schedule under the Databricks Master Cloud Services Agreement. Covers the Neon platform, not reuse of docs content. |
| [Databricks Terms of Use](https://www.databricks.com/legal/terms-of-use) | Covers Databricks-branded sites "and any other pages that link to these Terms". It grants no license to site content and restricts copying, collecting, displaying and building databases of content. We could not confirm whether neon.com/docs links to it. |
| [neon.com/robots.txt](https://neon.com/robots.txt) | `Allow: /` and `Content-Signal: ai-train=yes, search=yes, ai-input=yes`. |
| [LLM-friendly docs guide](https://neon.com/docs/community/llms-markdown-guide) | Neon serves every docs page as Markdown (append `.md`) plus `llms.txt`, "so that LLMs, API clients, and scripts can consume it easily". |

## What Mnemo does because of this

1. **No copies of Neon's docs in this repo.** The repo holds only a list of page URLs.
2. **Docs are used as AI input at answer time**, which is what `ai-input=yes` signals. Pages are fetched from Neon's official `.md` endpoints and cached in server memory. They are not stored in a database. (This replaces the earlier idea of indexing them in Postgres.)
3. **Short excerpts only, always linked** to the source page on neon.com, with a credit line: "Answers grounded in the Neon documentation (neon.com/docs). © Neon. Mnemo is not affiliated with Neon."
4. **No Neon logo or branding** that suggests endorsement.

## Open item

We could write to Neon (DevRel) and ask for permission to use the docs this way in a public hackathon demo. Nice to have, not a blocker for building.
