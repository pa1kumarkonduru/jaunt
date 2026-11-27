def main() -> None:
    """Start the local navigation application from the repository checkout."""
    import uvicorn

    from src.common.config import settings

    uvicorn.run(
        "src.api.app:app",
        host=settings.host,
        port=settings.port,
        log_level=settings.log_level.lower(),
    )
