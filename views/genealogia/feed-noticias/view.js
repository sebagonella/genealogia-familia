/**
 * Feed de noticias, recortes de jornal, relatos orais e memorias diversas.
 * Uso: await dv.view("00_SISTEMA/05_VIEWS/genealogia/feed-noticias", { familia, pasta })
 */
const familiaFilter = String(input?.familia ?? "").trim().toLowerCase();
const pasta = input?.pasta ? String(input.pasta) : "30_AREAS/FAMILIA";

const SUBTIPOS_FEED = new Set([
  "noticia",
  "relato_oral",
  "materia_web",
  "carta",
  "fotografia",
  "curiosidade",
]);

function normStr(v) {
  return String(v ?? "").trim().toLowerCase();
}

function toIso(val) {
  if (!val) return "";
  if (typeof val.toFormat === "function") return val.toFormat("yyyy-MM-dd");
  const m = String(val).match(/(\d{4}-\d{2}-\d{2})/);
  return m ? m[1] : "";
}

const rows = [];
for (const p of dv.pages(`"${pasta}"`)) {
  if (normStr(p.status) === "arquivado") continue;
  if (normStr(p.cr_type) !== "source") continue;
  if (familiaFilter) {
    const fams = [].concat(p.familias ?? []).map(normStr);
    if (fams.length > 0 && !fams.includes(familiaFilter)) continue;
  }
  const sub = normStr(p.subtipo);
  const inNoticiasFolder = p.file.path.includes("/NOTICIAS/");
  if (!inNoticiasFolder && !SUBTIPOS_FEED.has(sub)) continue;

  rows.push({
    sortKey: toIso(p.data_ordenacao) || "0000-00-00",
    disp: p.data_exibicao || toIso(p.data_ordenacao) || "—",
    subtipo: p.subtipo || "noticia",
    origem: p.veiculo_ou_origem || p.acervo || "—",
    pessoas: p.pessoas || [],
    link: p.file.link,
  });
}

rows.sort((a, b) => b.sortKey.localeCompare(a.sortKey));

if (rows.length === 0) {
  dv.paragraph("*Nenhuma noticia ou relato registrado ainda.*");
} else {
  dv.paragraph(`*Total de registros no feed: ${rows.length}*`);
  dv.table(
    ["Data", "Tipo", "Veiculo / Origem", "Pessoas", "Nota"],
    rows.map((r) => [r.disp, r.subtipo, r.origem, r.pessoas, r.link])
  );
}
