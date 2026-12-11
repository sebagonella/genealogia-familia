/**
 * Linha do tempo familiar e comparada (multi-pessoa).
 * Uso: await dv.view("00_SISTEMA/05_VIEWS/genealogia/timeline-familia", { familia, pasta, pessoas })
 */
const cur = dv.current();
const familiaFilter = String(input?.familia ?? "").trim().toLowerCase();
const pasta = input?.pasta ? String(input.pasta) : "30_AREAS/FAMILIA";
const anoInicio = input?.anoInicio ?? cur?.ano_inicio ?? null;
const anoFim = input?.anoFim ?? cur?.ano_fim ?? null;
const rawPessoas = input?.pessoas ?? cur?.pessoas_comparadas ?? [];

function normStr(v) {
  return String(v ?? "")
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .trim()
    .toLowerCase();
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
      out.push({ path: item.path, name: normStr(name), raw: normStr(name) });
    } else {
      const s = String(item).replace(/^\[\[|\]\]$/g, "").split("|")[0].trim();
      if (!s) continue;
      const name = s.split("/").pop().replace(/\.md$/i, "");
      out.push({ path: s, name: normStr(name), raw: normStr(s) });
    }
  }
  return out;
}

const selectedTargets = extractTargets(rawPessoas);
const isFilteredByPerson = selectedTargets.length > 0;

function matchesSelectedPerson(p) {
  if (!isFilteredByPerson) return true;
  const pName = normStr(p.file.name);
  const pFull = normStr(p.nome_completo || "");
  return selectedTargets.some(
    (t) => t.path === p.file.path || t.name === pName || (pFull && t.raw === pFull)
  );
}

function matchesSelectedList(targets) {
  if (!isFilteredByPerson) return true;
  return targets.some((pt) =>
    selectedTargets.some(
      (st) => st.path === pt.path || st.name === pt.name || st.raw === pt.raw
    )
  );
}

const pages = dv.pages(`"${pasta}"`);
const items = [];

for (const p of pages) {
  if (normStr(p.status) === "arquivado") continue;
  if (familiaFilter) {
    const fams = [].concat(p.familias ?? []).map(normStr);
    if (fams.length > 0 && !fams.includes(familiaFilter)) continue;
  }

  const ctype = normStr(p.cr_type);
  if (ctype === "person") {
    if (!matchesSelectedPerson(p)) continue;
    const bIso = toIso(p.born);
    if (bIso || p.born_display) {
      items.push({
        sortKey: bIso || "9999-99-99",
        disp: p.born_display || bIso,
        tipo: "Nascimento",
        alvo: p.file.link,
        local: p.born_place || "—",
      });
    }
    const dIso = toIso(p.died);
    if (dIso || p.died_display) {
      items.push({
        sortKey: dIso || "9999-99-99",
        disp: p.died_display || dIso,
        tipo: "Obito",
        alvo: p.file.link,
        local: p.died_place || "—",
      });
    }
  } else if (ctype === "event" || (ctype === "source" && Boolean(p.incluir_timeline))) {
    const targets = extractTargets(p.pessoas);
    if (!matchesSelectedList(targets)) continue;
    const eIso = toIso(p.data_ordenacao);
    items.push({
      sortKey: eIso || "9999-99-99",
      disp: p.data_exibicao || eIso || "—",
      tipo: p.tipo_evento || p.subtipo || "Evento",
      alvo: p.file.link,
      local: p.local || "—",
    });
  }
}

const filtrados = items.filter((it) => {
  const yr = parseInt(String(it.sortKey).slice(0, 4), 10);
  if (Number.isNaN(yr) || yr === 9999) return true;
  if (anoInicio !== null && yr < Number(anoInicio)) return false;
  if (anoFim !== null && yr > Number(anoFim)) return false;
  return true;
});

filtrados.sort((a, b) => a.sortKey.localeCompare(b.sortKey) || String(a.tipo).localeCompare(String(b.tipo)));

if (isFilteredByPerson) {
  dv.paragraph(`*Modo comparado ativo — exibindo ${filtrados.length} marco(s) para ${selectedTargets.length} pessoa(s) selecionada(s).*`);
} else {
  dv.paragraph(`*Exibindo ${filtrados.length} marco(s) cronologico(s).*`);
}

if (filtrados.length === 0) {
  dv.paragraph("*Nenhum evento encontrado para o filtro selecionado.*");
} else {
  dv.table(
    ["Data", "Tipo", "Pessoa / Registro", "Local"],
    filtrados.map((it) => [it.disp, it.tipo, it.alvo, it.local])
  );
}
