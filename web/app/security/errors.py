from flask import Response


ERROR_MESSAGES = {
    400: "Requete invalide.",
    401: "Authentification requise.",
    403: "Acces interdit.",
    404: "Page introuvable.",
    413: "Requete trop volumineuse.",
    429: "Trop de tentatives. Reessayez plus tard.",
    500: "Une erreur interne est survenue."
}


def register_error_handlers(app):

    def handle_error(error):

        status = error.code

        response = error.get_response()

        response.set_data(
            ERROR_MESSAGES.get(
                status,
                "Une erreur est survenue."
            )
        )

        response.content_type = (
            "text/plain; charset=utf-8"
        )

        return response

    for status in ERROR_MESSAGES:
        app.register_error_handler(
            status,
            handle_error
        )