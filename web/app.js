const state = { entities: [], links: [], byId: new Map() };

async function load() {
  const response = await fetch("../exports/web/hierarchy.json");
  const payload = await response.json();
  state.entities = payload.entities;
  state.links = payload.links;
  state.byId = new Map(state.entities.map((row) => [row.id, row]));
  renderTree();
  renderGrid();
}

function childrenOf(id) {
  return state.links.filter((link) => link.parent_id === id).map((link) => state.byId.get(link.child_id)).filter(Boolean);
}

function renderTree() {
  const root = document.getElementById("treeView");
  const projects = state.entities.filter((row) => row.entity_type === "project");
  root.innerHTML = "";
  const walk = (entity, depth) => {
    const row = document.createElement("div");
    row.className = "tree-row";
    row.style.paddingLeft = `${depth * 1.2}rem`;
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = `${entity.entity_type} ${entity.external_code} — ${entity.name}`;
    button.addEventListener("click", () => showEntity(entity.external_code));
    row.appendChild(button);
    root.appendChild(row);
    childrenOf(entity.id).forEach((child) => walk(child, depth + 1));
  };
  projects.forEach((project) => walk(project, 0));
}

function renderGrid() {
  const root = document.getElementById("gridView");
  const rows = state.entities.map((entity) => `
    <tr>
      <td>${entity.entity_type}</td>
      <td><button type="button" data-code="${entity.external_code}">${entity.external_code}</button></td>
      <td>${entity.name}</td>
      <td>${entity.status}</td>
    </tr>`).join("");
  root.innerHTML = `<table><thead><tr><th>Type</th><th>Code</th><th>Name</th><th>Status</th></tr></thead><tbody>${rows}</tbody></table>`;
  root.querySelectorAll("button").forEach((button) => {
    button.addEventListener("click", () => showEntity(button.dataset.code));
  });
}

function showEntity(code) {
  const entity = state.entities.find((row) => row.external_code === code);
  const detail = document.getElementById("detailView");
  if (!entity) {
    detail.textContent = `No entity found for ${code}`;
    return;
  }
  const attrs = entity.attributes || {};
  const attrRows = Object.entries(attrs).map(([key, value]) => `<dt>${key}</dt><dd>${typeof value === "object" ? JSON.stringify(value) : value}</dd>`).join("");
  const childRows = childrenOf(entity.id).map((child) => `<li><button type="button" data-code="${child.external_code}">${child.entity_type} ${child.external_code}</button></li>`).join("");
  detail.innerHTML = `
    <h2>${entity.name}</h2>
    <dl>
      <dt>Type</dt><dd>${entity.entity_type}</dd>
      <dt>Code</dt><dd>${entity.external_code}</dd>
      <dt>Status</dt><dd>${entity.status}</dd>
      <dt>Id</dt><dd>${entity.id}</dd>
      ${attrRows}
    </dl>
    <h3>Linked records</h3>
    <ul>${childRows || "<li>None</li>"}</ul>`;
  detail.querySelectorAll("button").forEach((button) => {
    button.addEventListener("click", () => showEntity(button.dataset.code));
  });
  detail.scrollIntoView({ behavior: "smooth", block: "start" });
}

document.getElementById("treeBtn").addEventListener("click", () => {
  document.getElementById("treeView").hidden = false;
  document.getElementById("gridView").hidden = true;
});
document.getElementById("gridBtn").addEventListener("click", () => {
  document.getElementById("treeView").hidden = true;
  document.getElementById("gridView").hidden = false;
});
document.getElementById("openBtn").addEventListener("click", () => {
  showEntity(document.getElementById("codeInput").value.trim());
});

load();
