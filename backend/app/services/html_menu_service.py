"""
Standalone Public HTML Café Menu Exporter.

Generates a single, self-contained, responsive, Persian RTL HTML file with
embedded CSS (zero external CDN or project dependencies):
- Prominent top banner with café name & current boardgame hourly pricing explanation.
- Active categories and active items ONLY (is_available == True).
- Safely escapes all user-entered text via html.escape().
"""
import html
from collections import OrderedDict
from typing import Any, Dict, List, Optional


_PERSIAN_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def _to_fa_digits(val: Any) -> str:
    return str(val).translate(_PERSIAN_DIGITS)


def _format_price_fa(price: float) -> str:
    p = float(price or 0.0)
    if p.is_integer():
        formatted = f"{int(p):,}"
    else:
        formatted = f"{p:,.2f}".rstrip("0").rstrip(".")
    return _to_fa_digits(formatted)


def generate_public_html_menu(
    *,
    cafe_name: str,
    products: List[Any],
    non_member_hourly_rate: float,
    member_hourly_rate: float,
    billing_interval_minutes: int = 30,
    max_billable_hours: Optional[float] = None,
    included_categories: Optional[List[str]] = None,
    normal_cafe_mode: bool = False,
) -> str:
    safe_cafe = html.escape((cafe_name or "کافه بردگیم").strip())

    allowed_cats = (
        {str(c).strip() for c in included_categories if str(c).strip()}
        if included_categories is not None
        else None
    )

    # Group active items only by category (respecting selected categories if specified)
    grouped: "OrderedDict[str, List[Any]]" = OrderedDict()
    for p in products:
        if not bool(getattr(p, "is_available", False)):
            continue
        cat = (getattr(p, "category", None) or "سایر").strip() or "سایر"
        if allowed_cats is not None and cat not in allowed_cats:
            continue
        grouped.setdefault(cat, []).append(p)

    # Boardgame pricing explanation banner
    rate_parts: List[str] = [
        f"نرخ ساعتی بردگیم (مهمان): <strong>{_format_price_fa(non_member_hourly_rate)} تومان</strong> به ازای هر نفر در ساعت"
    ]
    if member_hourly_rate and float(member_hourly_rate) != float(non_member_hourly_rate):
        rate_parts.append(
            f"نرخ ویژه اعضای باشگاه مشتریان: <strong>{_format_price_fa(member_hourly_rate)} تومان</strong> به ازای هر نفر در ساعت"
        )
    if billing_interval_minutes:
        rate_parts.append(
            f"بازه محاسبه زمان: هر <strong>{_to_fa_digits(int(billing_interval_minutes))} دقیقه</strong>"
        )
    if max_billable_hours and float(max_billable_hours) > 0:
        hrs_str = _to_fa_digits(int(max_billable_hours) if float(max_billable_hours).is_integer() else max_billable_hours)
        rate_parts.append(f"سقف محاسبه زمان بازی: حداکثر <strong>{hrs_str} ساعت</strong> برای هر نفر")

    pricing_items_html = "".join(f"<li>{part}</li>" for part in rate_parts)

    # Category nav chips & sections
    nav_html = ""
    sections_html = ""
    if not grouped:
        sections_html = """
        <div class="empty-state">
          در حال حاضر هیچ آیتم فعالی در منو ثبت نشده است.
        </div>
        """
    else:
        for idx, (cat_name, items) in enumerate(grouped.items(), start=1):
            anchor = f"cat-{idx}"
            safe_cat = html.escape(cat_name)
            nav_html += f'<a class="cat-chip" href="#{anchor}">{safe_cat}</a>'
            cards_html = ""
            for item in items:
                title = html.escape(str(getattr(item, "persian_name", None) or getattr(item, "name", "") or "").strip())
                desc_raw = (getattr(item, "description", None) or "").strip()
                desc_html = f'<p class="item-desc">{html.escape(desc_raw)}</p>' if desc_raw else ""
                price_str = _format_price_fa(float(getattr(item, "price", 0.0) or 0.0))
                cards_html += f"""
                <article class="menu-card">
                  <div class="card-top">
                    <h3 class="item-name">{title}</h3>
                    <div class="item-price">{price_str} <span class="unit">تومان</span></div>
                  </div>
                  {desc_html}
                </article>
                """
            sections_html += f"""
            <section class="category-section" id="{anchor}">
              <div class="section-header">
                <h2>{safe_cat}</h2>
                <span class="count">{_to_fa_digits(len(items))} مورد</span>
              </div>
              <div class="cards-grid">
                {cards_html}
              </div>
            </section>
            """

    return f"""<!DOCTYPE html>
<html lang="fa" dir="rtl">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>منوی کافه | {safe_cafe}</title>
  <style>
    :root {{
      --bg: #f8fafc;
      --surface: #ffffff;
      --text: #0f172a;
      --muted: #475569;
      --border: #e2e8f0;
      --accent: #b45309;
      --accent-soft: #fef3c7;
      --accent-dark: #78350f;
    }}
    * {{ box-sizing: border-box; }}
    html {{ scroll-behavior: smooth; }}
    body {{
      margin: 0;
      background: var(--bg);
      color: var(--text);
      font-family: 'Vazirmatn', 'Vazir', 'Tahoma', 'DejaVu Sans', system-ui, -apple-system, sans-serif;
      line-height: 1.7;
      direction: rtl;
    }}
    .container {{
      max-width: 960px;
      margin: 0 auto;
      padding: 20px 16px 48px;
    }}
    .hero {{
      background: linear-gradient(135deg, #1e293b 0%, #451a03 100%);
      color: #fff;
      border-radius: 22px;
      padding: 28px 24px;
      box-shadow: 0 12px 30px rgba(15, 23, 42, 0.14);
      margin-bottom: 20px;
    }}
    .hero h1 {{
      margin: 0 0 6px;
      font-size: clamp(1.5rem, 3.2vw, 2.1rem);
      font-weight: 900;
      letter-spacing: -0.02em;
    }}
    .hero-sub {{
      margin: 0 0 18px;
      color: #fde68a;
      font-size: 0.95rem;
      font-weight: 600;
    }}
    .pricing-box {{
      background: rgba(255, 255, 255, 0.1);
      border: 1px solid rgba(253, 230, 138, 0.35);
      border-radius: 16px;
      padding: 14px 18px;
    }}
    .pricing-title {{
      font-weight: 800;
      font-size: 0.95rem;
      color: #fde68a;
      margin: 0 0 8px;
    }}
    .pricing-list {{
      margin: 0;
      padding: 0 18px 0 0;
      font-size: 0.9rem;
      color: #f8fafc;
    }}
    .pricing-list li {{ margin-bottom: 4px; }}
    .cat-nav {{
      display: flex;
      flex-wrap: nowrap;
      overflow-x: auto;
      gap: 8px;
      padding: 6px 2px 14px;
      margin-bottom: 10px;
      -webkit-overflow-scrolling: touch;
    }}
    .cat-chip {{
      text-decoration: none;
      white-space: nowrap;
      background: var(--surface);
      color: var(--accent-dark);
      border: 1px solid var(--border);
      padding: 7px 14px;
      border-radius: 999px;
      font-size: 0.85rem;
      font-weight: 700;
      transition: background 0.15s, border-color 0.15s;
    }}
    .cat-chip:hover {{
      background: var(--accent-soft);
      border-color: #f59e0b;
    }}
    .category-section {{
      margin-bottom: 28px;
    }}
    .section-header {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      border-bottom: 2px solid var(--border);
      padding-bottom: 8px;
      margin-bottom: 14px;
    }}
    .section-header h2 {{
      margin: 0;
      font-size: 1.15rem;
      font-weight: 900;
      color: var(--text);
    }}
    .count {{
      font-size: 0.78rem;
      font-weight: 700;
      color: var(--accent-dark);
      background: var(--accent-soft);
      padding: 2px 10px;
      border-radius: 999px;
    }}
    .cards-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
      gap: 12px;
    }}
    .menu-card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 14px 16px;
      box-shadow: 0 2px 8px rgba(15, 23, 42, 0.04);
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      gap: 6px;
    }}
    .card-top {{
      display: flex;
      align-items: flex-start;
      justify-content: space-between;
      gap: 12px;
    }}
    .item-name {{
      margin: 0;
      font-size: 0.98rem;
      font-weight: 800;
      color: var(--text);
    }}
    .item-price {{
      white-space: nowrap;
      font-weight: 900;
      font-size: 0.95rem;
      color: var(--accent);
      background: #fffbeb;
      border: 1px solid #fde68a;
      padding: 2px 9px;
      border-radius: 10px;
    }}
    .item-price .unit {{
      font-size: 0.72rem;
      font-weight: 700;
      color: var(--accent-dark);
    }}
    .item-desc {{
      margin: 0;
      font-size: 0.82rem;
      color: var(--muted);
    }}
    .empty-state {{
      text-align: center;
      padding: 40px 20px;
      background: var(--surface);
      border: 1px dashed var(--border);
      border-radius: 18px;
      color: var(--muted);
      font-weight: 700;
    }}
    footer {{
      text-align: center;
      margin-top: 32px;
      font-size: 0.78rem;
      color: var(--muted);
    }}
    @media (max-width: 520px) {{
      .hero {{ padding: 20px 16px; }}
      .cards-grid {{ grid-template-columns: 1fr; }}
    }}
  </style>
</head>
<body>
  <div class="container">
    <header class="hero">
      <h1>{safe_cafe}</h1>
      <p class="hero-sub">{"منوی کافه" if normal_cafe_mode else "منوی کافه و تعرفه خدمات بردگیم"}</p>
      {"" if normal_cafe_mode else f'<div class="pricing-box"><div class="pricing-title">🎲 تعرفه و نحوه محاسبه هزینه بردگیم</div><ul class="pricing-list">{pricing_items_html}</ul></div>'}
    </header>

    {f'<nav class="cat-nav" aria-label="دسته‌بندی‌های منو">{nav_html}</nav>' if nav_html else ''}

    <main>
      {sections_html}
    </main>

    <footer>
      {safe_cafe} • تمامی قیمت‌ها به تومان است
    </footer>
  </div>
</body>
</html>
"""
