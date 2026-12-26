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

function money(value) {
  const num = Number(value);
  if (!Number.isFinite(num)) return "$0";
  return `$${num.toLocaleString("en-US", { maximumFractionDigits: 2 })}`;
}

function difficultyBadgeClass(level) {
  const norm = String(level || "").toLowerCase();
  if (norm === "easy") return "badge badge-low";
  if (norm === "hard") return "badge badge-high";
  return "badge badge-medium";
}

export function buildAgentPrompt(blueprint, toolName) {
  const existing =
    toolName === "Cursor"
      ? blueprint.agent_prompt?.cursor_prompt
      : blueprint.agent_prompt?.antigravity_prompt;
  if (existing && existing.trim()) return existing;

  const features = (blueprint.core_features || [])
    .map((f) => `- ${f.name}: ${f.description}`)
    .join("\n");
  const stack = (blueprint.free_stack || [])
    .map((s) => `- ${s.layer}: ${s.recommended_tool} (alternative: ${s.alternative})`)
    .join("\n");
  const tables = (blueprint.database_schema?.tables || [])
    .map((t) => `- ${t.name}: ${t.purpose || ""}`)
    .join("\n");
  const routes = (blueprint.api_routes || [])
    .map((r) => `- ${r.method} ${r.path} — ${r.purpose || ""}`)
    .join("\n");
  const steps = (blueprint.build_steps || [])
    .map((s) => `${s.step_number}. ${s.title}: ${s.details}`)
    .join("\n");

  return [
    `Build the MVP of "${blueprint.app_name || "this app"}" in ${toolName}.`,
    "",
    `Summary: ${blueprint.summary || ""}`,
    "",
    "Rules:",
    "- Use only the free and open-source stack below. No paid-only SaaS.",
    "- Build an original, inspired-by product. Do not copy any existing product's code, branding, logos, text, or images.",
    "- Build the MVP only; label any demo/sample data clearly.",
    "- Report the files changed, how to run it, and the checks you ran.",
    "",
    `Core features:\n${features}`,
    "",
    `Free stack:\n${stack}`,
    "",
    `Folder structure:\n${blueprint.folder_structure || ""}`,
    "",
    `Database tables:\n${tables || "- (design from the features above)"}`,
    "",
    `API routes:\n${routes || "- (design REST routes from the features above)"}`,
    "",
    `Build steps:\n${steps}`,
    "",
  ].join("\n");
}

function downloadText(filename, text) {
  const blob = new Blob([text], { type: "text/markdown;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function codePanel(title, text, copyLabel) {
  const panel = el("div", "code-panel");
  const bar = el("div", "code-panel-bar");
  bar.appendChild(el("span", "", title));
  const copyBtn = el("button", "copy-btn", copyLabel);
  copyBtn.type = "button";
  copyBtn.addEventListener("click", () => copyText(text, copyBtn));
  bar.appendChild(copyBtn);
  panel.append(bar, el("pre", "code-block", text));
  return panel;
}

function checklist(title, items) {
  const box = el("div", "insight-card");
  box.appendChild(el("h4", "insight-title", title));
  if (!items || items.length === 0) {
    box.appendChild(el("p", "muted-text", "No items returned."));
    return box;
  }
  const list = el("ul", "plain-list");
  for (const item of items) list.appendChild(el("li", "", item));
  box.appendChild(list);
  return box;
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

  // Cost comparison, difficulty, and security/legal warning
  const cost = blueprint.cost_comparison || {};
  const difficulty = blueprint.difficulty || {};
  const legal = blueprint.security_legal || {};
  const originalCost = Number(cost.original_estimated_monthly_cost_usd) || 0;
  const freeCost = Number(cost.free_version_monthly_cost_usd) || 0;
  const savings =
    Number(cost.estimated_monthly_savings_usd) || Math.max(0, originalCost - freeCost);

  const insights = el("div", "insights-grid");

  const costCard = el("div", "insight-card");
  costCard.appendChild(el("h4", "insight-title", "Free-stack score & cost"));
  const scoreLine = el("div", "score-line");
  scoreLine.append(
    el("span", "score-value mono", `${Number(cost.free_stack_score) || 0}/100`),
    el("span", "muted-text", "free-stack score")
  );
  costCard.appendChild(scoreLine);
  const costTable = el("table", "mini-table");
  const costBody = el("tbody");
  for (const [label, value] of [
    ["Original-style est. / month", money(originalCost)],
    ["Free version est. / month", money(freeCost)],
    ["Estimated savings / month", money(savings)],
  ]) {
    const tr = el("tr");
    tr.append(el("td", "", label), el("td", "mono cell-primary", value));
    costBody.appendChild(tr);
  }
  costTable.appendChild(costBody);
  costCard.appendChild(costTable);
  if (cost.cost_notes) costCard.appendChild(el("p", "muted-text", cost.cost_notes));
  if (Array.isArray(cost.assumptions) && cost.assumptions.length > 0) {
    const list = el("ul", "plain-list");
    for (const item of cost.assumptions) list.appendChild(el("li", "", item));
    costCard.appendChild(list);
  }
  insights.appendChild(costCard);

  const difficultyCard = el("div", "insight-card");
  difficultyCard.appendChild(el("h4", "insight-title", "Difficulty"));
  const diffLine = el("div", "score-line");
  diffLine.append(
    el("span", difficultyBadgeClass(difficulty.level), difficulty.level || "Medium"),
    el("span", "score-value mono", `${Number(difficulty.score) || 5}/10`)
  );
  difficultyCard.appendChild(diffLine);
  if (difficulty.reason) difficultyCard.appendChild(el("p", "", difficulty.reason));
  if (difficulty.estimated_time) {
    difficultyCard.appendChild(
      el("p", "muted-text", `Estimated MVP time: ${difficulty.estimated_time}`)
    );
  }
  insights.appendChild(difficultyCard);
  container.appendChild(insights);

  const warning = el("div", "legal-warning", "");
  warning.append(
    el("strong", "", "Security + legal: "),
    document.createTextNode(
      legal.warning ||
        "Build an original, inspired-by version. Do not copy the original product's code, branding, logos, text, images, or other protected material, and do not bypass access controls, paywalls, or terms of service."
    )
  );
  container.appendChild(warning);

  const checklists = el("div", "insights-grid");
  checklists.append(
    checklist("Security checklist", legal.security_checklist),
    checklist("Legal checklist", legal.legal_checklist)
  );
  container.appendChild(checklists);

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

export function renderDatabaseTab(container, blueprint) {
  clear(container);
  const schema = blueprint.database_schema || {};
  const tables = Array.isArray(schema.tables) ? schema.tables : [];

  const sub = el("div", "sub-header");
  sub.append(
    el("h3", "sub-title", "Database schema"),
    el("span", "sub-meta mono", `${tables.length} tables`)
  );
  container.appendChild(sub);

  if (tables.length === 0) {
    container.appendChild(
      el("p", "muted-text", "No database schema in this blueprint (older saved result). Re-run Analyze to generate one.")
    );
    return;
  }

  for (const table of tables) {
    const title = el("div", "sub-header");
    title.append(
      el("h4", "sub-title mono", table.name || "table"),
      el("span", "sub-meta", table.purpose || "")
    );
    container.appendChild(title);

    const wrap = el("div", "table-wrap insight-gap");
    const dataTable = el("table", "data-table");
    const thead = el("thead");
    const headRow = el("tr");
    for (const heading of ["Column", "Type", "Constraints"]) {
      headRow.appendChild(el("th", "", heading));
    }
    thead.appendChild(headRow);
    const tbody = el("tbody");
    for (const column of table.columns || []) {
      const tr = el("tr");
      tr.append(
        el("td", "cell-primary mono", column.name || ""),
        el("td", "mono", column.type || ""),
        el("td", "", column.constraints || "")
      );
      tbody.appendChild(tr);
    }
    dataTable.append(thead, tbody);
    wrap.appendChild(dataTable);
    container.appendChild(wrap);
  }

  if (Array.isArray(schema.relationships) && schema.relationships.length > 0) {
    container.appendChild(checklist("Relationships", schema.relationships));
  }

  const diagram =
    schema.mermaid_er_diagram ||
    [
      "erDiagram",
      ...tables.flatMap((table) => [
        `    ${table.name} {`,
        ...(table.columns || []).map(
          (column) => `        ${(column.type || "text").split(" ")[0]} ${column.name}`
        ),
        "    }",
      ]),
    ].join("\n");

  const diagramSub = el("div", "sub-header insight-gap-top");
  diagramSub.append(
    el("h3", "sub-title", "Mermaid ER diagram"),
    el("span", "sub-meta mono", "paste into a Mermaid renderer")
  );
  container.append(diagramSub, codePanel("schema.mmd", diagram, "Copy Mermaid"));
}

export function renderApiTab(container, blueprint) {
  clear(container);
  const routes = Array.isArray(blueprint.api_routes) ? blueprint.api_routes : [];

  const sub = el("div", "sub-header");
  sub.append(
    el("h3", "sub-title", "API routes"),
    el("span", "sub-meta mono", `${routes.length} routes`)
  );
  container.appendChild(sub);

  if (routes.length === 0) {
    container.appendChild(
      el("p", "muted-text", "No API routes in this blueprint (older saved result). Re-run Analyze to generate them.")
    );
    return;
  }

  const wrap = el("div", "table-wrap");
  const table = el("table", "data-table");
  const thead = el("thead");
  const headRow = el("tr");
  for (const heading of ["Method", "Path", "Purpose", "Auth", "Request", "Response"]) {
    headRow.appendChild(el("th", "", heading));
  }
  thead.appendChild(headRow);
  const tbody = el("tbody");
  for (const route of routes) {
    const tr = el("tr");
    const methodTd = el("td");
    methodTd.appendChild(el("span", "layer-tag", route.method || "GET"));
    tr.append(
      methodTd,
      el("td", "cell-primary mono", route.path || ""),
      el("td", "", route.purpose || ""),
      el("td", "", route.auth_required ? "Yes" : "No"),
      el("td", "", route.request_summary || ""),
      el("td", "", route.response_summary || "")
    );
    tbody.appendChild(tr);
  }
  table.append(thead, tbody);
  wrap.appendChild(table);
  container.appendChild(wrap);
}

export function renderPromptTab(container, blueprint) {
  clear(container);
  const slug = slugifyAppName(blueprint.app_name);

  const sub = el("div", "sub-header");
  sub.append(
    el("h3", "sub-title", "Antigravity / Cursor prompt export"),
    el("span", "sub-meta mono", "copy or download")
  );
  container.appendChild(sub);
  container.appendChild(
    el(
      "p",
      "muted-text insight-gap",
      "Paste one prompt into Google Antigravity or Cursor to build the MVP from this blueprint. Build inspired and original — do not copy the source product."
    )
  );

  for (const toolName of ["Google Antigravity", "Cursor"]) {
    const prompt = buildAgentPrompt(blueprint, toolName);
    const fileTool = toolName === "Cursor" ? "cursor" : "antigravity";
    const header = el("div", "sub-header");
    header.appendChild(el("h4", "sub-title", `${toolName} prompt`));
    const downloadBtn = el("button", "btn btn-secondary", "Download .md");
    downloadBtn.type = "button";
    downloadBtn.addEventListener("click", () =>
      downloadText(`${slug}-${fileTool}-prompt.md`, prompt)
    );
    header.appendChild(downloadBtn);
    container.append(header, codePanel(`${slug}-${fileTool}-prompt.md`, prompt, "Copy prompt"));
  }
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
