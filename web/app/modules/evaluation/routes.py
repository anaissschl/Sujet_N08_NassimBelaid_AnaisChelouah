from flask import render_template, request

from ...extensions import limiter
from ...security.permissions import authenticated_required
from . import evaluation_bp
from .forms import MAX_PASSWORD_LENGTH, PasswordEvaluationForm
from .services import EvaluationUnavailableError, evaluate_password, is_evaluation_simulated


_STRENGTH_DISPLAY = {
    "weak": ("Faible", "strength-weak", 1),
    "medium": ("Moyen", "strength-medium", 2),
    "strong": ("Fort", "strength-strong", 3),
}


def _get_strength_display(result):
    if not isinstance(result, dict):
        return None

    strength = result.get("strength")
    recommendations = result.get("recommendations")
    if not isinstance(strength, str) or strength not in _STRENGTH_DISPLAY:
        return None
    if not isinstance(recommendations, list) or not all(
        isinstance(item, str) for item in recommendations
    ):
        return None

    return _STRENGTH_DISPLAY[strength]


@evaluation_bp.route("/", methods=["GET", "POST"])
@limiter.limit("30 per minute", methods=["POST"], override_defaults=False)
@authenticated_required
def index():
    form = PasswordEvaluationForm()
    valid_submission = form.validate_on_submit()
    status = 400 if request.method == "POST" and not valid_submission else 200
    evaluation_result = None
    strength_display = None
    service_error = None
    simulated = False

    try:
        simulated = is_evaluation_simulated()
        if valid_submission:
            result = evaluate_password(form.password.data)
            strength_display = _get_strength_display(result)
            if strength_display is None:
                raise ValueError("Invalid evaluation result.")
            evaluation_result = result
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
