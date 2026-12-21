import threading
import webbrowser
import uvicorn

from app.core.config import settings


def _open_browser_later(url: str) -> None:
    webbrowser.open(url)


if __name__ == "__main__":
    url = f"http://{settings.HOST}:{settings.PORT}"
    if settings.OPEN_BROWSER:
        threading.Timer(1.2, _open_browser_later, args=(url,)).start()

    uvicorn.run(
        "app.main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=False,
    )