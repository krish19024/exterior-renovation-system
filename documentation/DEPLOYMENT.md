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

## Limits

The server limits sign-in attempts, uploads, AI requests and the number of projects, so that one visitor cannot block the others. The numbers are in `backend/app/services/limits.py`. They are counted in memory: run one server process, and expect the counts to start again after a restart.

Some limits count per visitor address, which the server learns from the proxy in front of it. The containers believe proxies on private networks only. If your proxy has a public address, add it to `FORWARDED_ALLOW_IPS`. Otherwise all visitors count as one and can block each other. Never use `*`, because then a visitor can invent an address.

## Fixed versions

The containers install exact versions: the base images and the GitHub action by hash, Python packages from `backend/requirements.lock`, website packages from `package-lock.json`. After changing `requirements.txt`, run `python tools/lock_requirements.py` from `backend/`. Update the image hashes from time to time to get security fixes.

## Stored data

The containers delete guests, with their projects and photos, 30 days after their last visit. Change `GUEST_DAYS`, or set it to 0 to keep everything. It is 0 when the app runs without a container. Registered users can delete their account themselves.

On a Space, projects, photos and accounts are deleted at every restart. Visitors should download their PDF. To keep data, attach a persistent disk and point `STORAGE_DIR` and `DATABASE_URL` at it.
