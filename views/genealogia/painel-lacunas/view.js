/**
 * Painel automatico de lacunas de pesquisa por pessoa.
 * Uso: await dv.view("00_SISTEMA/05_VIEWS/genealogia/painel-lacunas", { familia, pasta })
 */
const familiaFilter = String(input?.familia ?? "").trim().toLowerCase();
const pasta = input?.pasta ? String(input.pasta) : "30_AREAS/FAMILIA";

function normStr(v) {
  return String(v ?? "").trim().toLowerCase();
}

function hasVal(v) {
  if (Array.isArray(v)) return v.length > 0;
  return Boolean(v && String(v).trim() !== "");
}

const rows = [];
let totalPessoas = 0;

for (const p of dv.pages(`"${pasta}"`)) {
  if (normStr(p.status) === "arquivado") continue;
  if (normStr(p.cr_type) !== "person") continue;
  if (familiaFilter) {
    const fams = [].concat(p.familias ?? []).map(normStr);
    if (fams.length > 0 && !fams.includes(familiaFilter)) continue;
  }
  totalPessoas += 1;

  const lacunas = [];
  const precNasc = normStr(p.born_precision || "desconhecida");
  const precObito = normStr(p.died_precision || "desconhecida");
  if (!hasVal(p.born) && precNasc === "desconhecida") lacunas.push("Nascimento");
  if (!Boolean(p.vivo) && !hasVal(p.died) && precObito === "desconhecida") lacunas.push("Obito");
  if (!hasVal(p.father) && !hasVal(p.mother)) lacunas.push("Pais");
  if (!hasVal(p.fontes)) lacunas.push("Fontes");
  if (normStr(p.confianca) !== "comprovado") lacunas.push("Comprovacao");
  if (!hasVal(p.familysearch_id) && !hasVal(p.myheritage_id)) lacunas.push("ID FS/MH");

  if (lacunas.length > 0) {
    rows.push({
      qtd: lacunas.length,
      link: p.file.link,
      confianca: p.confianca || "hipotese",
      status: p.status || "revisar",
      lacunas: lacunas.join(", "),
    });
  }
}

rows.sort((a, b) => b.qtd - a.qtd);

dv.paragraph(
  `**Resumo:** ${totalPessoas} pessoa(s) cadastrada(s) | ${rows.length} com alguma lacuna em aberto.`
);

if (rows.length > 0) {
  dv.table(
    ["Pessoa", "Confianca", "Status", "Lacunas"],
    rows.map((r) => [r.link, r.confianca, r.status, r.lacunas])
  );
}
