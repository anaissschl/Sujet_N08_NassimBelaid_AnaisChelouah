from flask import render_template, request

from ...extensions import limiter
from ...security.permissions import authenticated_required
from . import evaluation_bp
from .forms import MAX_PASSWORD_LENGTH, PasswordEvaluationForm
from .services import (
    EvaluationUnavailableError,
    evaluate_password,
    is_evaluation_simulated,
    recommendations_are_approved,
)


_STRENGTH_DISPLAY = {
    "weak": ("Faible", "strength-weak", 1),
    "medium": ("Moyen", "strength-medium", 2),
    "strong": ("Fort", "strength-strong", 3),
}


def _get_displayable_result(result):
    if not isinstance(result, dict):
        raise ValueError("Invalid evaluation result.")

    strength = result.get("strength")
    recommendations = result.get("recommendations")
    if type(strength) is not str or strength not in _STRENGTH_DISPLAY:
        raise ValueError("Invalid evaluation strength.")
    if not isinstance(recommendations, list):
        raise ValueError("Invalid evaluation recommendations.")
    recommendations = list(recommendations)
    if any(type(item) is not str for item in recommendations) or not recommendations_are_approved(strength, recommendations):
        raise ValueError("Invalid evaluation recommendations.")

    return {"strength": strength, "recommendations": recommendations}, _STRENGTH_DISPLAY[strength]


@evaluation_bp.route("/", methods=["GET", "POST"])
@limiter.limit("30 per minute", methods=["POST"], override_defaults=False)
@authenticated_required
def index():
    form = PasswordEvaluationForm()
    status = 200
    evaluation_result = None
    strength_display = None
    service_error = None
    simulated = False

    try:
        valid_submission = form.validate_on_submit()
        if request.method == "POST" and not valid_submission:
            status = 400
        simulated = is_evaluation_simulated()
        if valid_submission:
            evaluation_result, strength_display = _get_displayable_result(
                evaluate_password(form.password.data)
            )
    except EvaluationUnavailableError:
        status = 503
        service_error = "Le service d’évaluation est actuellement indisponible."
    except Exception:
        status = 500
        service_error = "Une erreur est survenue pendant l’évaluation. Réessayez plus tard."
    finally:
        form.password.data = None
        form.password.raw_data = None

    return render_template(
        "evaluation/index.html",
        form=form,
        max_password_length=MAX_PASSWORD_LENGTH,
        evaluation_result=evaluation_result,
        strength_display=strength_display,
        simulated=simulated,
        service_error=service_error,
    ), status
