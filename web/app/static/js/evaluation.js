"use strict";

const evaluationForm = document.querySelector("[data-evaluation-form]");
const evaluationSubmit = evaluationForm.querySelector("[data-evaluation-submit]");
const evaluationLabel = evaluationSubmit.querySelector("[data-evaluation-label]");
const evaluationLoading = evaluationSubmit.querySelector("[data-evaluation-loading]");
const evaluationResult = document.querySelector("[data-evaluation-result]");

function setEvaluationPending(pending) {
    evaluationSubmit.disabled = pending;
    evaluationLabel.hidden = pending;
    evaluationLoading.hidden = !pending;
    evaluationForm.setAttribute("aria-busy", String(pending));
}

evaluationForm.addEventListener("submit", (event) => {
    if (evaluationSubmit.disabled) {
        event.preventDefault();
        return;
    }
    if (!event.defaultPrevented && evaluationForm.checkValidity()) {
        setEvaluationPending(true);
    }
});

window.addEventListener("pageshow", (event) => {
    setEvaluationPending(false);
    const navigation = performance.getEntriesByType("navigation")[0];
    if (!evaluationResult || event.persisted || navigation?.type === "back_forward"
        || document.activeElement !== document.body) {
        return;
    }

    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    document.getElementById("evaluation-result-title").focus({ preventScroll: true });
    evaluationResult.scrollIntoView({ behavior: reducedMotion ? "instant" : "smooth", block: "start" });
});
