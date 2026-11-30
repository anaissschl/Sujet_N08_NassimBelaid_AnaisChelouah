"use strict";

document.addEventListener("DOMContentLoaded", () => {

    const buttons = document.querySelectorAll(
        "[data-password-toggle]"
    );

    buttons.forEach((button) => {

        button.addEventListener("click", () => {

            const inputId = button.getAttribute(
                "aria-controls"
            );

            const input = document.getElementById(inputId);

            if (!(input instanceof HTMLInputElement)) {
                return;
            }

            const showPassword = input.type === "password";

            input.type = showPassword
                ? "text"
                : "password";

            button.textContent = showPassword
                ? "Masquer"
                : "Afficher";

            button.setAttribute(
                "aria-pressed",
                String(showPassword)
            );

        });

    });

});