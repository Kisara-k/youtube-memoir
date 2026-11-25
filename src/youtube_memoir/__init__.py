"""YouTube Memoir: a local archive and insights for YouTube Takeout history."""


def main() -> int:
    from .cli import main as cli_main
    return cli_main()
