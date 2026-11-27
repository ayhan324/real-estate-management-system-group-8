document.querySelectorAll("form[data-confirm]").forEach((form) => {
    form.addEventListener("submit", (event) => {
        if (!window.confirm(form.dataset.confirm)) {
            event.preventDefault();
        }
    });
});

document.querySelectorAll("img[data-fallback]").forEach((image) => {
    function usePlaceholder() {
        image.src = image.dataset.fallback;
        image.alt = "";
    }

    if (image.getAttribute("src") !== image.dataset.fallback) {
        image.addEventListener("error", usePlaceholder, { once: true });
        if (image.complete && image.naturalWidth === 0) {
            usePlaceholder();
        }
    }
});
