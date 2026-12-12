/**
 * Shared Indian Rupee (INR) formatting utilities.
 * Stores/accepts integer paise by default for paise-exact display.
 */

export function formatINR(paise: number | null | undefined): string {
  if (paise == null || Number.isNaN(paise)) return "₹0.00";
  const sign = paise < 0 ? "-" : "";
  const absRupees = Math.abs(paise) / 100;
  const formatted = absRupees.toLocaleString("en-IN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  return `${sign}₹${formatted}`;
}

export function formatINRCompact(paise: number | null | undefined): string {
  if (paise == null || Number.isNaN(paise)) return "₹0.00";
  const sign = paise < 0 ? "-" : "";
  const rupees = Math.abs(paise) / 100;
  if (rupees >= 10_000_000) {
    return `${sign}₹${(rupees / 10_000_000).toFixed(1)} Cr`;
  }
  if (rupees >= 100_000) {
    return `${sign}₹${(rupees / 100_000).toFixed(1)} L`;
  }
  if (rupees >= 1_000) {
    return `${sign}₹${(rupees / 1_000).toFixed(1)} K`;
  }
  return formatINR(paise);
}
