"""Entrada do Render. O modo proxy usa somente HTTP e SHARED_SECRET."""
import os

if os.environ.get("API_MODE", "proxy").lower() == "proxy":
    from render_proxy import create_proxy
    app = create_proxy()
else:
    from app import app
