from flask import request


def register_security_headers(app):

    @app.after_request
    def add_security_headers(response):

        response.headers["X-Content-Type-Options"] = (
            "nosniff"
        )

        response.headers["X-Frame-Options"] = (
            "DENY"
        )

        response.headers["Referrer-Policy"] = (
            "same-origin" if request.is_secure else "no-referrer"
        )

        response.headers["Permissions-Policy"] = (
            "camera=(), microphone=(), geolocation=()"
        )

        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self'; "
            "style-src 'self'; "
            "img-src 'self' data:; "
            "font-src 'self'; "
            "connect-src 'self'; "
            "frame-ancestors 'none'; "
            "object-src 'none'; "
            "base-uri 'self'; "
            "form-action 'self';"
        )

        response.headers["Cache-Control"] = "no-store"

        if request.is_secure:
            response.headers[
                "Strict-Transport-Security"
            ] = "max-age=31536000"

        return response