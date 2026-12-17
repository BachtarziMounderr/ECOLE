/** Age in full years on `today` for an ISO date (yyyy-mm-dd); null if not a valid date. */
export function ageOn(birth: string, today = new Date()): number | null {
  const d = new Date(`${birth}T00:00:00`)
  if (!birth || Number.isNaN(d.getTime())) return null
  let age = today.getFullYear() - d.getFullYear()
  const beforeBirthday =
    today.getMonth() < d.getMonth() ||
    (today.getMonth() === d.getMonth() && today.getDate() < d.getDate())
  if (beforeBirthday) age -= 1
  return age
}

/** Algerian civil majority (DEC-040): below it, a guardian's consent is required. */
export const MAJORITY_AGE = 19
