"""Optional: fetch the AI models ahead of time. Run from backend/: python -m app.scripts.download_models"""

import sys

from app.services.ai_models import MODELS, ModelUnavailable, fetch

if __name__ == "__main__":
    failed = False
    for name in MODELS:
        try:
            print(f"ok      {name:12} {fetch(name)}")
        except ModelUnavailable as e:
            failed = True
            print(f"FAILED  {name:12} {e}")
    sys.exit(failed)
