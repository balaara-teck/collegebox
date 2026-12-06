(() => {
    const toggle = document.getElementById("q-quix-theme-toggle");
    if (!toggle) return;

    const updateThemeControl = () => {
        const isDark = document.documentElement.classList.contains("dark");
        toggle.setAttribute("aria-pressed", String(isDark));
        toggle.setAttribute("aria-label", isDark ? "Switch to light mode" : "Switch to dark mode");
        toggle.innerHTML = `<i class="fa-solid ${isDark ? "fa-sun" : "fa-moon"}" aria-hidden="true"></i>`;
    };

    updateThemeControl();
    toggle.addEventListener("click", () => {
        const isDark = !document.documentElement.classList.contains("dark");
        document.documentElement.classList.toggle("dark", isDark);
        document.body.classList.toggle("dark", isDark);
        localStorage.setItem("nightMode", String(isDark));
        updateThemeControl();
    });
})();
