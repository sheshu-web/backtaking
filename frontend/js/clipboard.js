export async function copyText(text, buttonEl) {
  const originalLabel = buttonEl ? buttonEl.dataset.originalLabel || buttonEl.textContent : "";
  if (buttonEl && !buttonEl.dataset.originalLabel) {
    buttonEl.dataset.originalLabel = originalLabel;
  }

  let ok = false;
  if (navigator.clipboard && window.isSecureContext) {
    try {
      await navigator.clipboard.writeText(text);
      ok = true;
    } catch {
      ok = false;
    }
  }

  if (!ok) {
    try {
      const textarea = document.createElement("textarea");
      textarea.value = text;
      textarea.setAttribute("readonly", "");
      textarea.style.position = "fixed";
      textarea.style.opacity = "0";
      document.body.appendChild(textarea);
      textarea.select();
      ok = document.execCommand("copy");
      textarea.remove();
    } catch {
      ok = false;
    }
  }

  if (buttonEl) {
    if (ok) {
      buttonEl.textContent = "Copied";
      buttonEl.classList.add("is-copied");
    } else {
      buttonEl.textContent = "Failed";
    }
    window.clearTimeout(buttonEl._copyTimer);
    buttonEl._copyTimer = window.setTimeout(() => {
      buttonEl.textContent = buttonEl.dataset.originalLabel || "Copy";
      buttonEl.classList.remove("is-copied");
    }, 1500);
  }

  return ok;
}
