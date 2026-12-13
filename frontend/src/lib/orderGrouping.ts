export interface DisplayInvoiceItemLike {
  id?: number;
  item_type?: string;
  product_id?: number | null;
  title?: string;
  product_name?: string;
  quantity?: number;
  unit_price?: number;
  total_price?: number;
  notes?: string | null;
}

export interface GroupedDisplayInvoiceItem {
  key: string;
  id?: number;
  item_type: string;
  product_id?: number | null;
  title: string;
  quantity: number;
  unit_price: number;
  total_price: number;
  notes?: string | null;
}

export function normalizeItemNote(note?: string | null): string | null {
  if (!note) return null;
  const cleaned = String(note).trim().replace(/\s+/g, ' ');
  return cleaned.length > 0 ? cleaned : null;
}

/**
 * Groups compatible product line items for on-screen invoices, pre-invoices,
 * partial-settlement receipts, and invoice history WITHOUT mutating backend records.
 * Separate lines are preserved whenever product_id/title, unit_price, or notes differ.
 */
export function groupDisplayInvoiceItems(
  items: DisplayInvoiceItemLike[] | undefined | null
): GroupedDisplayInvoiceItem[] {
  const result: GroupedDisplayInvoiceItem[] = [];
  const idxByKey = new Map<string, number>();

  for (const raw of items || []) {
    const qty = Number(raw.quantity ?? 1);
    if (!Number.isFinite(qty) || qty <= 0) continue;

    const itemType = raw.item_type || 'product';
    const title = String(raw.title || raw.product_name || 'آیتم کافه').trim();
    const total = Number(raw.total_price ?? 0);
    const unitPrice =
      raw.unit_price !== undefined && raw.unit_price !== null
        ? Number(raw.unit_price)
        : qty > 0
        ? total / qty
        : total;
    const roundedUnit = Math.round(unitPrice * 100) / 100;
    const normNote = normalizeItemNote(raw.notes);

    if (itemType === 'game_service') {
      result.push({
        key: `gs-${raw.id ?? result.length}`,
        id: raw.id,
        item_type: 'game_service',
        product_id: raw.product_id ?? null,
        title,
        quantity: qty,
        unit_price: roundedUnit,
        total_price: Math.round(total * 100) / 100,
        notes: normNote,
      });
      continue;
    }

    const groupKey = `${raw.product_id ?? 'none'}|${title}|${roundedUnit.toFixed(2)}|${normNote || ''}`;
    const existingIdx = idxByKey.get(groupKey);
    if (existingIdx !== undefined) {
      const existing = result[existingIdx];
      existing.quantity = Math.round((existing.quantity + qty) * 10000) / 10000;
      existing.total_price = Math.round((existing.total_price + total) * 100) / 100;
    } else {
      idxByKey.set(groupKey, result.length);
      result.push({
        key: groupKey,
        id: raw.id,
        item_type: itemType,
        product_id: raw.product_id ?? null,
        title,
        quantity: qty,
        unit_price: roundedUnit,
        total_price: Math.round(total * 100) / 100,
        notes: normNote,
      });
    }
  }

  return result;
}

/**
 * Clamps a requested partial-settlement quantity to a valid integer in [0, maxQty].
 */
export function clampSettlementQuantity(value: number, maxQty: number): number {
  const safeMax = Math.max(0, Math.floor(Number(maxQty) || 0));
  if (!Number.isFinite(value)) return 0;
  const intVal = Math.floor(value);
  return Math.max(0, Math.min(safeMax, intVal));
}
