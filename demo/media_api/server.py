"""Start the configured Media API; tests importing app do not load local secrets."""

import argparse
from pathlib import Path


def main():
    import uvicorn
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parents[2] / ".env", override=False)
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8010)
    args = parser.parse_args()
    uvicorn.run("demo.media_api.app:app", host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
