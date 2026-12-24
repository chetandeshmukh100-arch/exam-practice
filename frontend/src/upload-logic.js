// Quick checks before sending files. The server repeats every check; these just save a round trip.
export const LIMITS = { fileBytes: 20 * 1024 * 1024, totalBytes: 50 * 1024 * 1024, files: 30 };
const OK_EXT = /\.(pdf|jpe?g|png)$/i;

export const cleanKey = (text) => text.replace(/\s+/g, "").toUpperCase();

export function validateUpload({ files, key, count, letters = "ABCDE" }) {
  const problems = [];
  if (!files.length) problems.push("Choose at least one file.");
  if (files.length > LIMITS.files) problems.push(`Choose at most ${LIMITS.files} files.`);
  let total = 0;
  for (const f of files) {
    total += f.size;
    if (!OK_EXT.test(f.name)) problems.push(`${f.name}: only PDF, JPG and PNG files are accepted.`);
    if (f.size > LIMITS.fileBytes) problems.push(`${f.name}: larger than 20 MB.`);
  }
  if (total > LIMITS.totalBytes) problems.push("The files are larger than 50 MB in total.");
  const k = cleanKey(key);
  if (!Number.isInteger(count) || count < 1 || count > 100) problems.push("Enter the number of questions (1 to 100).");
  else if (k.length > 0 && k.length !== count) problems.push(`The answer key has ${k.length} answers but the paper has ${count} questions.`);
  if ([...k].some((c) => !letters.includes(c))) problems.push(`The answer key may only use ${letters.split("").join(", ")}.`);
  return problems;
}
