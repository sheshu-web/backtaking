import { slugifyAppName } from "./api.js";
import { copyText } from "./clipboard.js";

function el(tag, className, textContent) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (textContent !== undefined && textContent !== null) {
    node.textContent = String(textContent);
  }
  return node;
}

function clear(node) {
  while (node.firstChild) {
    node.removeChild(node.firstChild);
  }
}

function complexityBadgeClass(level) {
  const norm = String(level || "").toLowerCase();
  if (norm === "low") return "badge badge-low";
  if (norm === "high") return "badge badge-high";
  return "badge badge-medium";
}

function countTreeDirectories(treeText) {
  if (!treeText) return 0;
  return treeText
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter((line) => line && !line.startsWith("```") && /\/(\s*(?:#|\/\/).*)?$/.test(line))
    .length;
}

export function renderOverviewTab(container, blueprint) {
  clear(container);

  const clues = blueprint.source_meta?.detected_clues || [];
  if (clues.length > 0) {
    const cluesBox = el("div", "clues-box");
    const header = el("div", "sub-title", "Detected page clues");
    const list = el("div", "clues-list");
    for (const clue of clues) {
      list.appendChild(el("span", "tag", clue));
    }
    cluesBox.append(header, list);
    container.appendChild(cluesBox);
  }

  const features = Array.isArray(blueprint.core_features) ? blueprint.core_features : [];
  const sub = el("div", "sub-header");
  sub.append(
    el("h3", "sub-title", "Core features"),
    el("span", "sub-meta mono", `${features.length} mapped`)
  );
  container.appendChild(sub);

  if (features.length === 0) {
    container.appendChild(el("p", "muted-text", "No features returned."));
    return;
  }

  const wrap = el("div", "table-wrap");
  const table = el("table", "data-table");

  const thead = el("thead");
  const headRow = el("tr");
  for (const heading of ["Feature", "Description", "Complexity"]) {
    headRow.appendChild(el("th", "", heading));
  }
  thead.appendChild(headRow);

  const tbody = el("tbody");
  for (const feat of features) {
    const tr = el("tr");
    tr.appendChild(el("td", "cell-primary", feat.name || "Untitled"));
    tr.appendChild(el("td", "", feat.description || ""));
    const badgeTd = el("td");
    badgeTd.appendChild(el("span", complexityBadgeClass(feat.complexity), feat.complexity || "Medium"));
    tr.appendChild(badgeTd);
    tbody.appendChild(tr);
  }

  table.append(thead, tbody);
  wrap.appendChild(table);
  container.appendChild(wrap);
}

export function renderStackTab(container, blueprint) {
  clear(container);

  const stack = Array.isArray(blueprint.free_stack) ? blueprint.free_stack : [];
  const sub = el("div", "sub-header");
  sub.append(
    el("h3", "sub-title", "Free & open-source stack matrix"),
    el("span", "sub-meta mono", `${stack.length} layers · $0 OSS path`)
  );
  container.appendChild(sub);

  if (stack.length === 0) {
    container.appendChild(el("p", "muted-text", "No stack entries returned."));
    return;
  }

  const wrap = el("div", "table-wrap");
  const table = el("table", "data-table");

  const thead = el("thead");
  const headRow = el("tr");
  for (const heading of ["Layer", "Recommended Tool", "Why Free / OSS", "Alternative"]) {
    headRow.appendChild(el("th", "", heading));
  }
  thead.appendChild(headRow);

  const tbody = el("tbody");
  for (const item of stack) {
    const tr = el("tr");

    const layerTd = el("td");
    layerTd.appendChild(el("span", "layer-tag", item.layer || "Layer"));

    const toolTd = el("td", "cell-primary mono", item.recommended_tool || "");
    const whyTd = el("td", "", item.why_free || "");
    const altTd = el("td", "mono", item.alternative || "");

    tr.append(layerTd, toolTd, whyTd, altTd);
    tbody.appendChild(tr);
  }

  table.append(thead, tbody);
  wrap.appendChild(table);
  container.appendChild(wrap);
}

export function renderTreeTab(container, blueprint) {
  clear(container);

  const treeText = blueprint.folder_structure || "";
  const dirCount = countTreeDirectories(treeText);

  const sub = el("div", "sub-header");
  sub.append(
    el("h3", "sub-title", "Recommended project structure"),
    el("span", "sub-meta mono", `${dirCount} directories detected`)
  );
  container.appendChild(sub);

  const panel = el("div", "code-panel");
  const bar = el("div", "code-panel-bar");
  bar.appendChild(el("span", "", "folder_structure.txt"));

  const copyBtn = el("button", "copy-btn", "Copy tree");
  copyBtn.type = "button";
  copyBtn.addEventListener("click", () => copyText(treeText, copyBtn));
  bar.appendChild(copyBtn);

  const pre = el("pre", "code-block", treeText);
  panel.append(bar, pre);
  container.appendChild(panel);
}

export function renderStepsTab(container, blueprint, checkedSteps, onToggleStep) {
  clear(container);

  const steps = Array.isArray(blueprint.build_steps) ? blueprint.build_steps : [];
  const total = steps.length;
  const completed = steps.filter((s) => checkedSteps.has(s.step_number)).length;

  const sub = el("div", "sub-header");
  const countLabel = el("span", "sub-meta mono", `${completed} / ${total} completed`);
  sub.append(el("h3", "sub-title", "Implementation checklist"), countLabel);
  container.appendChild(sub);

  const progressBar = el("div", "steps-progress-bar");
  const progressFill = el("div", "steps-progress-fill");
  progressFill.style.width = total > 0 ? `${Math.round((completed / total) * 100)}%` : "0%";
  progressBar.appendChild(progressFill);
  container.appendChild(progressBar);

  if (total === 0) {
    container.appendChild(el("p", "muted-text", "No build steps returned."));
    return;
  }

  const list = el("ol", "steps-list");
  for (const step of steps) {
    const isChecked = checkedSteps.has(step.step_number);
    const card = el("li", `step-card${isChecked ? " is-checked" : ""}`);

    const head = el("div", "step-card-head");
    const checkboxId = `build-step-${step.step_number}`;
    const checkbox = el("input", "step-checkbox");
    checkbox.type = "checkbox";
    checkbox.id = checkboxId;
    checkbox.checked = isChecked;

    const numTag = el("span", "step-num", String(step.step_number).padStart(2, "0"));
    const titleLabel = el("label", "step-card-title", step.title || `Step ${step.step_number}`);
    titleLabel.htmlFor = checkboxId;

    checkbox.addEventListener("change", () => {
      onToggleStep(step.step_number, checkbox.checked);
      card.classList.toggle("is-checked", checkbox.checked);
      const nextDone = steps.filter((s) => checkedSteps.has(s.step_number)).length;
      countLabel.textContent = `${nextDone} / ${total} completed`;
      progressFill.style.width = total > 0 ? `${Math.round((nextDone / total) * 100)}%` : "0%";
    });

    head.append(checkbox, numTag, titleLabel);
    card.appendChild(head);

    if (step.details) {
      card.appendChild(el("p", "step-card-details", step.details));
    }

    const commands = Array.isArray(step.terminal_commands)
      ? step.terminal_commands.filter((cmd) => typeof cmd === "string" && cmd.trim())
      : [];

    if (commands.length > 0) {
      const cmdList = el("div", "cmd-list");
      for (const cmd of commands) {
        const row = el("div", "cmd-row");
        const code = el("code", "cmd-code");
        code.append(el("span", "cmd-prefix", "$"), document.createTextNode(cmd));

        const copyBtn = el("button", "copy-btn", "Copy");
        copyBtn.type = "button";
        copyBtn.addEventListener("click", () => copyText(cmd, copyBtn));

        row.append(code, copyBtn);
        cmdList.appendChild(row);
      }
      card.appendChild(cmdList);
    }

    list.appendChild(card);
  }

  container.appendChild(list);
}

export function renderExportTab(container, blueprint, onDownloadZip) {
  clear(container);

  const slug = slugifyAppName(blueprint.app_name);
  const filename = `${slug}-blueprint.zip`;
  const dirCount = countTreeDirectories(blueprint.folder_structure);

  const card = el("div", "export-summary-card");
  const info = el("div");
  info.append(
    el("div", "export-filename", filename),
    el(
      "div",
      "export-desc",
      `Includes ${slug}/README.md and empty starter folders parsed from the folder tree (${dirCount} directories detected).`
    )
  );

  const statusLine = el("div", "export-status is-hidden");
  info.appendChild(statusLine);

  const downloadBtn = el("button", "btn btn-primary", "Download .zip");
  downloadBtn.type = "button";
  downloadBtn.addEventListener("click", async () => {
    downloadBtn.disabled = true;
    downloadBtn.textContent = "Generating…";
    statusLine.classList.add("is-hidden");
    statusLine.classList.remove("is-error");
    try {
      const savedName = await onDownloadZip();
      statusLine.textContent = `Downloaded ${savedName}`;
      statusLine.classList.remove("is-hidden");
    } catch (err) {
      statusLine.textContent = err.message || "Failed to generate archive.";
      statusLine.classList.remove("is-hidden");
      statusLine.classList.add("is-error");
    } finally {
      downloadBtn.disabled = false;
      downloadBtn.textContent = "Download .zip";
    }
  });

  card.append(info, downloadBtn);
  container.appendChild(card);

  const sub = el("div", "sub-header");
  sub.append(
    el("h3", "sub-title", "Generated README.md preview"),
    el("span", "sub-meta mono", `${(blueprint.readme_markdown || "").length} chars`)
  );
  container.appendChild(sub);

  const panel = el("div", "code-panel");
  const bar = el("div", "code-panel-bar");
  bar.appendChild(el("span", "", `${slug}/README.md`));

  const copyBtn = el("button", "copy-btn", "Copy Markdown");
  copyBtn.type = "button";
  copyBtn.addEventListener("click", () => copyText(blueprint.readme_markdown || "", copyBtn));
  bar.appendChild(copyBtn);

  const pre = el("pre", "code-block readme-preview", blueprint.readme_markdown || "");
  panel.append(bar, pre);
  container.appendChild(panel);
}
