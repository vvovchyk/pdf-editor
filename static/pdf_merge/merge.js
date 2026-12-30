(() => {
    const list = document.getElementById("pdf-files");
    const add = document.getElementById("add-pdf");

    function updateButtons() {
        const rows = Array.from(list.children);
        add.disabled = rows.length >= 20;
        rows.forEach((row, index) => {
            const buttons = row.querySelectorAll("button");
            buttons[0].disabled = index === 0;
            buttons[1].disabled = index === rows.length - 1;
            buttons[2].disabled = rows.length <= 2;
        });
    }

    function setup(row) {
        for (const [label, action] of [
            ["Move up", () => list.insertBefore(row, row.previousElementSibling)],
            ["Move down", () => list.insertBefore(row.nextElementSibling, row)],
            ["Remove", () => row.remove()]
        ]) {
            const button = document.createElement("button");
            button.type = "button";
            button.textContent = label;
            button.addEventListener("click", () => { action(); updateButtons(); });
            row.append(button);
        }
    }

    Array.from(list.children).forEach(setup);
    add.hidden = false;
    updateButtons();
    add.addEventListener("click", () => {
        if (list.children.length >= 20) return;
        const row = list.firstElementChild.cloneNode(true);
        row.querySelector("input").value = "";
        row.querySelectorAll("button").forEach(button => button.remove());
        setup(row);
        list.append(row);
        updateButtons();
    });
})();
