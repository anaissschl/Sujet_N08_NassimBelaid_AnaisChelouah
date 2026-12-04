"""Lancement HTTP sur la boucle locale, réservé au développement."""
import argparse
import os

from app import create_app


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=5001)
    parser.add_argument("--scenario", choices=("weak", "medium", "strong"),
                        help="Activer explicitement l'évaluation simulée.")
    args = parser.parse_args(argv)
    if not 1 <= args.port <= 65535:
        parser.error("Le port doit être compris entre 1 et 65535.")

    # Paramètres du processus local uniquement ; ne pas éditer .env.
    # load_dotenv() dans create_app ne remplace pas ces variables.
    os.environ.update({
        "SESSION_COOKIE_SECURE": "0",
        "SECULOG_ENV": "development",
        "EVALUATION_MOCK_ENABLED": "true" if args.scenario else "false",
        "EVALUATION_MOCK_SCENARIO": args.scenario or "medium",
        "RATELIMIT_STORAGE_URI": "memory://",
    })
    app = create_app()
    app.run(host="127.0.0.1", port=args.port, debug=False,
            use_reloader=False, use_debugger=False)


if __name__ == "__main__":
    main()
