/**
 * Linha do tempo individual reutilizavel (notas de PESSOAS/).
 * Uso: await dv.view("00_SISTEMA/05_VIEWS/genealogia/timeline-pessoa")
 */
const cur = dv.current();

function normStr(v) {
  return String(v ?? "").trim().toLowerCase();
}

function toIso(val) {
  if (!val) return "";
  if (typeof val.toFormat === "function") return val.toFormat("yyyy-MM-dd");
  const m = String(val).match(/(\d{4}-\d{2}-\d{2})/);
  return m ? m[1] : "";
}

function extractTargets(val) {
  if (!val) return [];
  const arr = Array.isArray(val) ? val : [val];
  const out = [];
  for (const item of arr) {
    if (!item) continue;
    if (typeof item === "object" && item.path) {
      const name = item.path.split("/").pop().replace(/\.md$/i, "");
      out.push({ path: item.path, name: normStr(name) });
    } else {
      const s = String(item).replace(/^\[\[|\]\]$/g, "").split("|")[0].trim();
      if (!s) continue;
      const name = s.split("/").pop().replace(/\.md$/i, "");
      out.push({ path: s, name: normStr(name) });
    }
  }
  return out;
}

function matchesCurrent(targets) {
  const curPath = cur.file.path;
  const curName = normStr(cur.file.name);
  return targets.some((t) => t.path === curPath || t.name === curName);
}

function parseYear(isoStr) {
  const m = String(isoStr || "").match(/^(\d{4})/);
  return m ? parseInt(m[1], 10) : null;
}

function calcAge(bornIso, bornPrec, evtIso, diedIso, isPostDeathEvent) {
  if (isPostDeathEvent) return "pos-obito";
  const by = parseYear(bornIso);
  const ey = parseYear(evtIso);
  if (by === null || ey === null) return "—";
  const dy = parseYear(diedIso);
  if (dy !== null && evtIso > diedIso) return "pos-obito";
  let age = ey - by;
  if (bornIso.length === 10 && evtIso.length === 10 && bornPrec === "exata") {
    if (evtIso.slice(5) < bornIso.slice(5)) age -= 1;
  }
  if (age < 0) return "—";
  const prefix = bornPrec === "exata" ? "" : "c. ";
  return `${prefix}${age} a.`;
}

const allFamilyPages = dv.pages('"30_AREAS/FAMILIA"');
const personsByKey = new Map();
for (const p of allFamilyPages) {
  if (normStr(p.cr_type) !== "person") continue;
  personsByKey.set(p.file.path, p);
  personsByKey.set(normStr(p.file.name), p);
}

function resolvePerson(target) {
  return personsByKey.get(target.path) || personsByKey.get(target.name) || null;
}

const bornIso = toIso(cur.born);
const diedIso = toIso(cur.died);
const bornPrec = normStr(cur.born_precision || "desconhecida");
const items = [];

if (bornIso || cur.born_display) {
  items.push({
    sortKey: bornIso || "9999-99-99",
    disp: cur.born_display || bornIso,
    idade: "0 a.",
    tipo: "Nascimento",
    desc: `Nascimento de ${cur.nome_completo || cur.file.name}`,
    local: cur.born_place || "—",
  });
}

if (diedIso || cur.died_display) {
  items.push({
    sortKey: diedIso || "9999-99-99",
    disp: cur.died_display || diedIso,
    idade: calcAge(bornIso, bornPrec, diedIso, "", false),
    tipo: "Obito",
    desc: `Obito de ${cur.nome_completo || cur.file.name}`,
    local: cur.died_place || "—",
  });
}

for (const p of allFamilyPages) {
  if (normStr(p.status) === "arquivado") continue;
  const ctype = normStr(p.cr_type);
  const isEvent = ctype === "event";
  const isTimelineSource = ctype === "source" && Boolean(p.incluir_timeline);
  if (!isEvent && !isTimelineSource) continue;
  if (!matchesCurrent(extractTargets(p.pessoas))) continue;

  const evtIso = toIso(p.data_ordenacao);
  const tipoEvt = p.tipo_evento || p.subtipo || "Evento";
  const isPost = normStr(tipoEvt).includes("missa") || normStr(tipoEvt).includes("sepult");
  items.push({
    sortKey: evtIso || "9999-99-99",
    disp: p.data_exibicao || evtIso || "—",
    idade: calcAge(bornIso, bornPrec, evtIso, diedIso, isPost),
    tipo: tipoEvt,
    desc: p.file.link,
    local: p.local || "—",
  });
}

for (const chTarget of extractTargets(cur.children)) {
  const ch = resolvePerson(chTarget);
  if (!ch || normStr(ch.status) === "arquivado") continue;
  const chBorn = toIso(ch.born);
  if (!chBorn && !ch.born_display) continue;
  items.push({
    sortKey: chBorn || "9999-99-99",
    disp: ch.born_display || chBorn,
    idade: calcAge(bornIso, bornPrec, chBorn, diedIso, false),
    tipo: "[Familia] Nascimento filho(a)",
    desc: ch.file.link,
    local: ch.born_place || "—",
  });
}

const parentRoles = [
  { label: "pai", targets: extractTargets(cur.father) },
  { label: "mae", targets: extractTargets(cur.mother) },
  { label: "conjuge", targets: extractTargets(cur.spouse) },
];
for (const group of parentRoles) {
  for (const tgt of group.targets) {
    const rel = resolvePerson(tgt);
    if (!rel || normStr(rel.status) === "arquivado") continue;
    const relDied = toIso(rel.died);
    if (!relDied && !rel.died_display) continue;
    items.push({
      sortKey: relDied || "9999-99-99",
      disp: rel.died_display || relDied,
      idade: calcAge(bornIso, bornPrec, relDied, diedIso, false),
      tipo: `[Familia] Obito (${group.label})`,
      desc: rel.file.link,
      local: rel.died_place || "—",
    });
  }
}

items.sort((a, b) => a.sortKey.localeCompare(b.sortKey) || String(a.tipo).localeCompare(String(b.tipo)));

if (items.length === 0) {
  dv.paragraph("*Nenhum marco temporal registrado ainda para esta pessoa.*");
} else {
  dv.table(
    ["Data", "Idade", "Tipo", "Evento / Registro", "Local"],
    items.map((it) => [it.disp, it.idade, it.tipo, it.desc, it.local])
  );
}
