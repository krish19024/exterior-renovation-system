# Deployment

The `Dockerfile` in the repository root builds one container with the website, the API and the AI models. It listens on port 7860, or on `PORT` if that is set, and it must be served over HTTPS.

**Memory:** AI detection used up to 2.8 GB in our test. Choose a host with at least 4 GB. No API key is needed.

## Hugging Face Spaces

A Docker Space needs a Hugging Face PRO account (9 USD a month in December 2026). The basic CPU hardware, with 2 cores and 16 GB of memory, has no extra charge.

1. Sign in at <https://huggingface.co> and subscribe to PRO.
2. Open <https://huggingface.co/new-space>. Name it `facade-planner`, choose **Docker**, then **Blank**, then **CPU basic**, then **Public**. Create the Space.
3. Open **Files**. Create `Dockerfile` and paste in [deploy/huggingface/Dockerfile](../deploy/huggingface/Dockerfile).
4. Edit `README.md` and replace everything with [deploy/huggingface/README.md](../deploy/huggingface/README.md), including the lines between the `---` marks.
5. Wait until the status changes from **Building** to **Running**. Follow the progress under **Logs**.
6. Open `https://YOUR-USERNAME-facade-planner.hf.space`. **Share this address**, not the huggingface.co page. Browsers block the session cookie inside that page, so there the app only shows a link to open it in its own tab.

The Space takes the code from the `main` branch on GitHub. After changing the code, use **Settings > Factory rebuild**.

## Any Docker host

```bash
docker build -t facade-planner .
docker run -p 7860:7860 facade-planner
```

Then open <http://localhost:7860>.

## Stored data

On a Space, projects, photos and accounts are deleted at every restart. Visitors should download their PDF. To keep data, attach a persistent disk and point `STORAGE_DIR` and `DATABASE_URL` at it.
