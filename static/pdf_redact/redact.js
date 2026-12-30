(() => {
    const file = document.getElementById("redact-file");
    const previous = document.getElementById("redact-prev");
    const next = document.getElementById("redact-next");
    const pageLabel = document.getElementById("redact-page");
    const preview = document.getElementById("redact-preview");
    const image = document.getElementById("redact-image");
    const overlay = document.getElementById("redact-overlay");
    const add = document.getElementById("redact-add");
    const undo = document.getElementById("redact-undo");
    const exportButton = document.getElementById("redact-export");
    const status = document.getElementById("redact-status");
    const inputs = ["left", "top", "width", "height"].map(name => document.getElementById(`redact-${name}`));
    const base = document.documentElement.dataset.appBase || "";
    let page = 1;
    let count = 0;
    let regions = [];
    let draft = null;
    let start = null;
    let busy = false;

    function message(text) {
        status.textContent = window.SACK_OF_HACKS_I18N?.translate(text) || text;
    }

    function updateControls() {
        file.disabled = busy;
        previous.disabled = busy || !count || page <= 1;
        next.disabled = busy || !count || page >= count;
        add.disabled = busy || !count;
        undo.disabled = busy || !regions.some(region => region.page === page);
        exportButton.disabled = busy || !count || !regions.length;
        pageLabel.textContent = count ? `${page} / ${count}` : "0 / 0";
    }

    function drawMarks() {
        overlay.replaceChildren();
        const marks = regions.filter(region => region.page === page);
        if (draft) marks.push(draft);
        for (const mark of marks) {
            const element = document.createElement("span");
            element.className = "redact-mark";
            element.style.left = `${mark.x0 * 100}%`;
            element.style.top = `${mark.y0 * 100}%`;
            element.style.width = `${(mark.x1 - mark.x0) * 100}%`;
            element.style.height = `${(mark.y1 - mark.y0) * 100}%`;
            overlay.append(element);
        }
    }

    function point(event) {
        const rect = overlay.getBoundingClientRect();
        return {
            x: Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width)),
            y: Math.max(0, Math.min(1, (event.clientY - rect.top) / rect.height))
        };
    }

    function box(a, b) {
        return { page, x0: Math.min(a.x, b.x), y0: Math.min(a.y, b.y),
            x1: Math.max(a.x, b.x), y1: Math.max(a.y, b.y) };
    }

    async function responseError(response) {
        const data = await response.json();
        throw new Error(data.error || "The PDF could not be processed.");
    }

    async function loadPage(number) {
        busy = true;
        updateControls();
        message("");
        preview.hidden = true;
        const data = new FormData();
        data.append("pdf", file.files[0]);
        data.append("page", String(number));
        try {
            const response = await fetch(`${base}/redact/preview`, { method: "POST", body: data });
            if (!response.ok) await responseError(response);
            const result = await response.json();
            const nextImage = new Image();
            nextImage.src = `data:image/png;base64,${result.image}`;
            await nextImage.decode();
            image.src = nextImage.src;
            page = number;
            count = result.pageCount;
            draft = null;
            drawMarks();
            await new Promise(resolve => requestAnimationFrame(resolve));
            preview.hidden = false;
        } catch (error) {
            preview.hidden = !count;
            message(error.message || "The PDF could not be processed.");
        } finally {
            busy = false;
            updateControls();
        }
    }

    file.addEventListener("change", () => {
        regions = [];
        count = 0;
        page = 1;
        preview.hidden = true;
        drawMarks();
        if (file.files.length && file.files[0].size > 25 * 1024 * 1024) {
            message("The PDF must be no larger than 25 MB.");
            updateControls();
        } else if (file.files.length) {
            loadPage(1);
        } else {
            message("");
            updateControls();
        }
    });
    previous.addEventListener("click", () => loadPage(page - 1));
    next.addEventListener("click", () => loadPage(page + 1));
    overlay.addEventListener("pointerdown", event => {
        if (busy || !count || event.button !== 0) return;
        start = point(event);
        overlay.setPointerCapture(event.pointerId);
    });
    overlay.addEventListener("pointermove", event => {
        if (!start) return;
        draft = box(start, point(event));
        drawMarks();
    });
    overlay.addEventListener("pointerup", event => {
        if (!start) return;
        const selected = box(start, point(event));
        start = null;
        draft = null;
        if (selected.x1 - selected.x0 < .003 || selected.y1 - selected.y0 < .003) {
            message("Mark a larger area.");
        } else {
            regions.push(selected);
            message("");
        }
        drawMarks();
        updateControls();
    });
    overlay.addEventListener("pointercancel", () => { start = null; draft = null; drawMarks(); });
    add.addEventListener("click", () => {
        const values = inputs.map(input => input.value === "" ? NaN : Number(input.value));
        const [left, top, width, height] = values;
        if (values.some(value => !Number.isFinite(value)) || left < 0 || top < 0 ||
            width <= 0 || height <= 0 || left + width > 100 || top + height > 100) {
            message("Enter a valid area within the page.");
            return;
        }
        regions.push({ page, x0: left / 100, y0: top / 100, x1: (left + width) / 100, y1: (top + height) / 100 });
        inputs.forEach(input => { input.value = ""; });
        message("");
        drawMarks();
        updateControls();
    });
    undo.addEventListener("click", () => {
        for (let index = regions.length - 1; index >= 0; index--) {
            if (regions[index].page === page) { regions.splice(index, 1); break; }
        }
        drawMarks();
        updateControls();
    });
    exportButton.addEventListener("click", async () => {
        busy = true;
        updateControls();
        message("");
        const data = new FormData();
        data.append("pdf", file.files[0]);
        data.append("regions", JSON.stringify(regions));
        try {
            const response = await fetch(`${base}/redact/export`, { method: "POST", body: data });
            if (!response.ok) await responseError(response);
            const url = URL.createObjectURL(await response.blob());
            const link = document.createElement("a");
            link.href = url;
            link.download = "redacted.pdf";
            link.click();
            setTimeout(() => URL.revokeObjectURL(url), 10000);
        } catch (error) {
            message(error.message || "The PDF could not be processed.");
        } finally {
            busy = false;
            updateControls();
        }
    });
})();
