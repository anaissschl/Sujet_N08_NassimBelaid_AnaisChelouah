const statusDialog = document.querySelector("dialog.admin-confirmation");

if (statusDialog) {
    const cancel = statusDialog.querySelector("[data-status-cancel]");
    const form = statusDialog.querySelector("form");
    const submit = form.querySelector('button[type="submit"]');

    if (typeof statusDialog.showModal === "function") {
        statusDialog.close();
        statusDialog.showModal();
        statusDialog.addEventListener("cancel", (event) => {
            event.preventDefault();
            cancel.click();
        });
    }

    form.addEventListener("submit", (event) => {
        if (submit.disabled) {
            event.preventDefault();
        } else {
            submit.disabled = true;
        }
    });
    window.addEventListener("pageshow", () => {
        submit.disabled = false;
    });
} else if (/^#account-action-\d+$/.test(window.location.hash)) {
    document.getElementById(window.location.hash.slice(1))?.focus();
}
