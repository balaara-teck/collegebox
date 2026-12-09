(() => {
    if (localStorage.getItem("nightMode") === "true") {
        document.documentElement.classList.add("dark");
    }
})();
