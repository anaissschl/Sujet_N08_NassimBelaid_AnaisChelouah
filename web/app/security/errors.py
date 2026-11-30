from flask import render_template


ERROR_MESSAGES = {
    400: "Requête invalide.",
    401: "Authentification requise.",
    403: "Accès interdit.",
    404: "Page introuvable.",
    413: "Requête trop volumineuse.",
    429: "Trop de tentatives. Réessayez plus tard.",
    500: "Une erreur interne est survenue."
}


def register_error_handlers(app):

    def handle_error(error):

        status = error.code
        response = error.get_response()

        message = ERROR_MESSAGES.get(
            status,
            "Une erreur est survenue."
        )

        # Réponse minimale de secours
        response.set_data(message)
        response.content_type = "text/plain; charset=utf-8"

        try:
            response.set_data(
                render_template(
                    "errors/error.html",
                    status=status,
                    message=message
                )
            )

            response.content_type = "text/html; charset=utf-8"

        except Exception:
            # Conserver la réponse minimale si
            # le rendu du template échoue.
            pass

        return response

    for status in ERROR_MESSAGES:
        app.register_error_handler(
            status,
            handle_error
        )