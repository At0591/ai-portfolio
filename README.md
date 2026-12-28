# AI projects

[![tests](https://github.com/At0591/ai-portfolio/actions/workflows/tests.yml/badge.svg)](https://github.com/At0591/ai-portfolio/actions/workflows/tests.yml)

I run a biryani kitchen in Mumbai and co-founded a photo editing project called PixelPolish. These are the AI tools I built for them, with the tests and the mistakes they found.

| Project | What it does | Where it stands |
|---|---|---|
| [Menu assistant](02-dbr-menu-assistant/) | Answers customers from my kitchen's real menu, checks every price and adds up the order | A version is live at [dumbiryanirasoi.in](https://www.dumbiryanirasoi.in/#ask) |
| [Sales agent](01-ai-sales-agent/) | Reads a business's website, scores the fit and drafts an email for a person to approve | Works. No email from it has been sent yet |
| [Writing checks](03-writing-checks/) | Catches grammar slips and stiff writing in my public text | I use it before I publish |

My Android alarm app, [KindRise](https://github.com/At0591/morning-ritual), has its own repository.

## Setup

Python 3.10 or newer.

```bash
py -m venv %USERPROFILE%\.venvs\ai-portfolio
%USERPROFILE%\.venvs\ai-portfolio\Scripts\pip install -r 01-ai-sales-agent\requirements.txt
%USERPROFILE%\.venvs\ai-portfolio\Scripts\pip install -r 02-dbr-menu-assistant\requirements.txt
```

The projects use [OpenRouter](https://openrouter.ai/keys) for the LLM. Set `OPENROUTER_API_KEY` as an environment variable, or put it in a `.env` file inside the project folder. The `.env` file is listed in `.gitignore`, so it will not be committed.
