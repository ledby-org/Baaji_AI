"""Everything in one container, for any host that runs Docker images (Google Cloud Run, an AWS or other GPU server).
Needs BAAJI_KEEP_KEY; set BAAJI_GPU=1 if there is a GPU. Listens on $PORT, 8080 if not set."""
import os

import uvicorn

from .engine import Engine
from .web import create_web

if __name__ == "__main__":
    uvicorn.run(create_web(Engine()), host="0.0.0.0", port=int(os.environ.get("PORT", 8080)), log_level="warning",
                proxy_headers=True, forwarded_allow_ips="*")
