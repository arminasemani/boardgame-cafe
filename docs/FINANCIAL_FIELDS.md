# مستند نقاط مالی سامانه (قیمت، پول، هزینه و مبالغ)

این مستند تمام بخش‌هایی از نرم‌افزار را که یک مقدار عددی مالی (قیمت، مبلغ، هزینه، بهای تمام‌شده، تخفیف، مالیات، پرداخت، مانده حساب، درآمد و...) نگهداری یا محاسبه می‌کنند فهرست می‌کند.

- **واحد پول ذخیره‌سازی (دیتابیس):** تومان (بدون تغییر)
- **واحد پول نمایشی قابل تنظیم:** تومان یا ریال — از تنظیمات (`app_settings.currency_mode`، پیش‌فرض `toman`). تبدیل در سمت فرانت انجام می‌شود: `۱ تومان = ۱۰ ریال`. ورودی/خروجی مبالغ در UI بر اساس همین واحد است ولی مقدار ارسالی/ذخیره‌شده همیشه تومان می‌ماند.
- **ماژول تبدیل ارز (فرانت):** `frontend/src/lib/currency.ts` (`toDisplay`, `toBase`, `formatNumber`, `formatPrice`, `currencyLabel`, `useCurrencyMode`) — `formatPrice` در `frontend/src/lib/utils.ts` از همین ماژول باز-صادر می‌شود.
- **نوع داده غالب:** `Float` در مدل‌های فروش/فاکتور و `Numeric(14,2)`/`Numeric(16,2)` در انبار
- **مقادیر پیش‌فرض:** `DEFAULT_HOURLY_RATE_PER_PERSON=80000` و `POINTS_AWARD_RATE` در `backend/app/core/config.py:36`

---

## ۱. مدل داده (دیتابیس)

### فروش و سفارش
| فیلد | مسیر | توضیح |
|---|---|---|
| `products.price` | `backend/app/models/order.py:31` | قیمت فروش هر آیتم منو |
| `orders.total_price` | `backend/app/models/order.py:76` | مبلغ کل سفارش |
| `orders.payment_status` | `backend/app/models/order.py:75` | وضعیت پرداخت سفارش (`unpaid`/`paid`) |
| `order_items.unit_price` | `backend/app/models/order.py:97` | قیمت واحد قلم سفارش |
| `order_items.price_at_time_of_invoice` | `backend/app/models/order.py:98` | اسنپ‌شات قیمت در زمان فاکتور |
| `order_items.total_price` | `backend/app/models/order.py:99` | مبلغ کل قلم سفارش |
| `order_items.is_paid` | `backend/app/models/order.py:101` | پرداخت‌شدگی قلم (تسویه جزئی) |

### نشست بازی، بازیکن و تسویه
| فیلد | مسیر | توضیح |
|---|---|---|
| `session_participants.applied_hourly_rate` | `backend/app/models/session.py:99` | نرخ ساعتی اعمال‌شده هر بازیکن |
| `session_participants.price_at_time_of_invoice` | `backend/app/models/session.py:100` | اسنپ‌شات نرخ در زمان فاکتور |
| `session_participants.total_charge` | `backend/app/models/session.py:101` | هزینه محاسبه‌شده بازیکن |
| `checkouts.game_fee` | `backend/app/models/session.py:201` | هزینه بازی در سند تسویه |
| `checkouts.orders_fee` | `backend/app/models/session.py:202` | هزینه سفارشات کافه |
| `checkouts.total_amount` | `backend/app/models/session.py:203` | جمع کل قبل از تخفیف |
| `checkouts.discount_amount` | `backend/app/models/session.py:204` | مبلغ تخفیف |
| `checkouts.final_amount` | `backend/app/models/session.py:205` | مبلغ نهایی پرداختی |
| `checkouts.payment_method` | `backend/app/models/session.py:210` | روش پرداخت |

### فاکتور و پرداخت
| فیلد | مسیر | توضیح |
|---|---|---|
| `invoices.subtotal` | `backend/app/models/invoice.py:23` | جمع جزء |
| `invoices.game_service_fee` | `backend/app/models/invoice.py:24` | هزینه خدمات بازی |
| `invoices.orders_fee` | `backend/app/models/invoice.py:25` | هزینه سفارشات کافه |
| `invoices.discount_amount` | `backend/app/models/invoice.py:26` | جمع تخفیف |
| `invoices.discount_target` | `backend/app/models/invoice.py:27` | هدف تخفیف (بردگیم/کافه/فاکتور) |
| `invoices.discount_type` | `backend/app/models/invoice.py:28` | نوع تخفیف (ثابت/درصدی) |
| `invoices.discount_value` | `backend/app/models/invoice.py:29` | مقدار تخفیف |
| `invoices.custom_discount_amount` | `backend/app/models/invoice.py:30` | تخفیف دستی |
| `invoices.membership_discount_amount` | `backend/app/models/invoice.py:31` | تخفیف عضویت |
| `invoices.final_amount` | `backend/app/models/invoice.py:33` | مبلغ نهایی فاکتور |
| `invoices.tax_enabled` | `backend/app/models/invoice.py:37` | فعال بودن مالیات |
| `invoices.tax_rate` | `backend/app/models/invoice.py:38` | درصد مالیات |
| `invoices.taxable_base` | `backend/app/models/invoice.py:39` | مبنای مشمول مالیات |
| `invoices.tax_amount` | `backend/app/models/invoice.py:40` | مبلغ مالیات |
| `invoices.payment_status` | `backend/app/models/invoice.py:20` | وضعیت پرداخت |
| `invoices.payment_method` | `backend/app/models/invoice.py:21` | روش پرداخت |
| `invoice_items.unit_price` | `backend/app/models/invoice.py:191` | قیمت واحد قلم فاکتور |
| `invoice_items.price_at_time_of_invoice` | `backend/app/models/invoice.py:192` | اسنپ‌شات قیمت |
| `invoice_items.total_price` | `backend/app/models/invoice.py:193` | مبلغ کل قلم فاکتور |
| `payments.amount` | `backend/app/models/invoice.py:226` | مبلغ هر پرداخت |
| `payments.payment_method` | `backend/app/models/invoice.py:227` | روش پرداخت |
| `payments.status` | `backend/app/models/invoice.py:228` | وضعیت پرداخت |

### خدمات بازی
| فیلد | مسیر | توضیح |
|---|---|---|
| `game_service_items.price` | `backend/app/models/game_service.py:14` | تعرفه/قیمت ورودی خدمت |
| `game_service_items.cafe_share_percent` | `backend/app/models/game_service.py:15` | درصد سهم کافه |
| `session_game_services.unit_price` | `backend/app/models/game_service.py:32` | قیمت واحد خدمت ثبت‌شده |
| `session_game_services.total_price` | `backend/app/models/game_service.py:33` | مبلغ کل خدمت |
| `session_game_services.is_paid` | `backend/app/models/game_service.py:34` | پرداخت‌شدگی خدمت |

### میز، مشتری و عضویت
| فیلد | مسیر | توضیح |
|---|---|---|
| `cafe_tables.custom_hourly_rate` | `backend/app/models/table.py:27` | نرخ ساعتی اختصاصی میز (تومان) |
| `membership_levels.min_spend` | `backend/app/models/customer.py:16` | حداقل خرید/هزینه اشتراک سطح |
| `membership_levels.discount_percent` | `backend/app/models/customer.py:17` | درصد تخفیف سطح عضویت |
| `customers.paid_membership_expires_at` | `backend/app/models/customer.py:37` | انقضای اشتراک پولی |
| `customers.total_spending` | `backend/app/models/customer.py:44` | مجموع هزینه کرد مشتری |

### پرسنل و حساب پرسنلی
| فیلد | مسیر | توضیح |
|---|---|---|
| `employees.account_balance` | `backend/app/models/employee.py:20` | مانده حساب پرسنلی |
| `staff_account_transactions.amount` | `backend/app/models/staff_account.py:20` | مبلغ تغییر حساب |
| `staff_account_transactions.old_balance` | `backend/app/models/staff_account.py:21` | مانده قبل |
| `staff_account_transactions.new_balance` | `backend/app/models/staff_account.py:22` | مانده بعد |
| `staff_account_transactions.difference` | `backend/app/models/staff_account.py:23` | اختلاف مبلغ |
| `staff_account_transactions.balance_after` | `backend/app/models/staff_account.py:24` | مانده پس از تراکنش |

### انبار و بهای تمام‌شده
| فیلد | مسیر | توضیح |
|---|---|---|
| `inventory_items.average_unit_cost` | `backend/app/models/inventory.py:27` | میانگین موزون بهای واحد (WAC) |
| `inventory_items.total_inventory_value` | `backend/app/models/inventory.py:30` | ارزش کل موجودی |
| `stock_receipts.total_cost` | `backend/app/models/inventory.py:64` | مبلغ کل خرید |
| `stock_receipt_lines.total_cost` | `backend/app/models/inventory.py:94` | مبلغ کل قلم خرید |
| `stock_receipt_lines.effective_unit_cost` | `backend/app/models/inventory.py:97` | بهای واحد مؤثر |
| `inventory_transactions.unit_cost_snapshot` | `backend/app/models/inventory.py:123` | اسنپ‌شات بهای واحد |
| `inventory_transactions.total_value_snapshot` | `backend/app/models/inventory.py:124` | اسنپ‌شات ارزش کل |
| `shopping_list_entries.estimated_cost` | `backend/app/models/inventory.py:219` | برآورد هزینه خرید |
| `inventory_batches.purchase_cost_per_unit` | `backend/app/models/inventory.py:241` | بهای خرید هر واحد |
| `inventory_batches.total_purchase_cost` | `backend/app/models/inventory.py:242` | کل بهای خرید بچ |
| `inventory_batch_allocations.unit_cost` | `backend/app/models/inventory.py:280` | بهای واحد تخصیص بچ |
| `inventory_batch_allocations.total_cost` | `backend/app/models/inventory.py:281` | کل بهای تخصیص بچ |

### روش پرداخت و تنظیمات
| فیلد | مسیر | توضیح |
|---|---|---|
| `payment_methods.name/code` | `backend/app/models/payment_method.py:9` | روش‌های پرداخت (کارت/نقد/انتقال/پوز) |
| `app_settings` کلیدهای مالی | `backend/app/services/billing_service.py:12` | نرخ ساعتی، تخفیف عضویت، مالیات، سهم تیم، بازه رند، سقف ساعت، امتیاز |

---

## ۲. منطق محاسبات (سرویس‌ها)

| بخش | مسیر | توضیح |
|---|---|---|
| نرخ ساعتی و سقف ساعت | `backend/app/services/billing_service.py:12` | خواندن نرخ عضو/غیرعضو/عمومی |
| محاسبه هزینه بازیکن | `backend/app/services/billing_service.py:181` | رند زمان، بخشش، سقف ساعت و هزینه |
| تنظیمات مالیات | `backend/app/services/billing_service.py:145` | فعال بودن، درصد و عنوان مالیات |
| سهم تیم بردگیم | `backend/app/services/billing_service.py:104` | درصد سهم کافه/بازی |
| تخفیف تسویه | `backend/app/services/discount_service.py:38` | تخفیف روی بردگیم/کافه/فاکتور (ثابت یا درصدی) |
| تخصیص پرداخت | `backend/app/services/payment_allocation_service.py:66` | اعتبارسنجی پرداخت ترکیبی |
| ثبت پرداخت و حساب پرسنل | `backend/app/services/payment_allocation_service.py:215` | ثبت `payments` و شارژ حساب |
| خلاصه روش پرداخت | `backend/app/services/payment_allocation_service.py:288` | برچسب‌های فارسی پرداخت |
| تسویه جزئی سفارش | `backend/app/services/order_grouping_service.py:303` | تسویه گروهی/جزئی اقلام |
| تسویه فردی بازیکن | `backend/app/services/session_service.py:811` | تسویه زودهنگام یک بازیکن |
| بهای دستور پخت | `backend/app/services/inventory_service.py:572` | محاسبه هزینه مواد اولیه |
| رندر مبلغ فاکتور | `backend/app/services/invoice_renderer.py:25` | نمایش مبالغ در HTML فاکتور |
| رندر رسید | `backend/app/services/receipt_renderer.py` | چاپ مبالغ روی رسید |
| منوی HTML | `backend/app/services/html_menu_service.py:22` | فرمت قیمت و نرخ در منو |
| ارسال مبلغ به پوز | `backend/app/services/kitchen_printer_service.py:1175` | ارسال مبلغ به دستگاه پوز |
| خروجی اکسل مالی | `backend/app/services/excel_export_service.py` | گزارش‌های اکسل فروش/مالی |

---

## ۳. اندپوینت‌های API

| بخش | مسیر | توضیح |
|---|---|---|
| تنظیمات مالی | `backend/app/api/v1/settings.py:53` | خواندن نرخ/مالیات/سهم |
| ذخیره تنظیمات مالی | `backend/app/api/v1/settings.py:97` | به‌روزرسانی نرخ/مالیات/سهم |
| پیش‌نمایش تسویه نشست | `backend/app/api/v1/sessions.py:233` | محاسبه پیش از تسویه |
| تسویه نشست | `backend/app/api/v1/sessions.py:245` | صدور فاکتور |
| تسویه فردی بازیکن | `backend/app/api/v1/sessions.py:963` | تسویه زودهنگام |
| پیش‌نمایش تسویه میز | `backend/app/api/v1/tables.py:1028` | محاسبه پیش‌فاکتور |
| تسویه میز | `backend/app/api/v1/tables.py:1250` | تسویه نهایی میز |
| تغییر نرخ ساعتی میز | `backend/app/api/v1/tables.py:652` | نرخ اختصاصی میز |
| پرداخت سفارش | `backend/app/api/v1/orders.py:309` | تسویه سفارش مستقل |
| فاکتور دستی | `backend/app/api/v1/invoices.py:293` | ثبت فاکتور با قیمت دلخواه |
| ابطال فاکتور | `backend/app/api/v1/invoices.py:1336` | کسر از درآمد |
| چاپ/PDF فاکتور | `backend/app/api/v1/invoices.py:1771` | خروجی مالی |
| خدمات بازی روی میز | `backend/app/api/v1/game_services.py:205` | ثبت تعرفه خدمت |
| مدیریت قیمت محصول | `backend/app/api/v1/products.py:51` | ویرایش قیمت منو |
| روش‌های پرداخت | `backend/app/api/v1/payment_methods.py:44` | مدیریت روش پرداخت |
| تعدیل مانده پرسنل | `backend/app/api/v1/staff_accounts.py:144` | تغییر حساب پرسنلی |
| گزارش مالی | `backend/app/api/v1/reports.py:854` | درآمد روزانه/ماهانه/میانگین |
| گزارش اقلام کافه | `backend/app/api/v1/reports.py:1008` | فروش و درآمد اقلام |
| ثبت خرید انبار | `backend/app/api/v1/inventory.py:606` | مبلغ خرید و WAC |
| لیست خرید | `backend/app/api/v1/inventory.py:862` | برآورد هزینه |
| گزارش ارزش موجودی | `backend/app/api/v1/inventory.py:1073` | ارزش ریالی انبار |
| سوابق تسویه | `backend/app/api/v1/checkouts.py:16` | تاریخچه تسویه‌ها |
| تسویه POS | `backend/app/api/v1/pos_html.py:821` | تسویه از رابط POS |

---

## ۴. رابط کاربری (صفحات و کامپوننت‌ها)

| بخش | مسیر | توضیح |
|---|---|---|
| داشبورد | `frontend/src/app/page.tsx:302` | فروش امروز، فروش کافه/بازی، سهم تیم |
| میزها | `frontend/src/app/tables/page.tsx:566` | نرخ ساعتی و جمع سفارشات تسویه‌نشده |
| تغییر قیمت بازی میز | `frontend/src/app/tables/page.tsx:1284` | مودال نرخ اختصاصی |
| سفارشات | `frontend/src/app/orders/page.tsx:334` | جمع سبد و مبلغ سفارش |
| مدیریت قیمت منو | `frontend/src/app/orders/page.tsx:631` | افزودن/ویرایش قیمت محصول |
| فاکتورها | `frontend/src/app/invoices/page.tsx:1724` | جمع فروش، تخفیف، مالیات، مبلغ نهایی |
| جزئیات فاکتور | `frontend/src/app/invoices/page.tsx:2512` | تفکیک هزینه بازی/کافه و مالیات |
| خدمات بازی | `frontend/src/app/game-services/page.tsx:212` | تعرفه و سهم کافه/برگزارکننده |
| مشتریان | `frontend/src/app/customers/page.tsx:460` | مجموع هزینه و تخفیف سطح |
| سطوح عضویت | `frontend/src/app/customers/page.tsx:694` | هزینه اشتراک/حداقل خرید |
| کارمندان | `frontend/src/app/employees/page.tsx:1236` | مانده حساب پرسنلی |
| حساب پرسنل | `frontend/src/app/staff-accounts/page.tsx:139` | دفتر کل و تعدیل مانده |
| تنظیمات نرخ | `frontend/src/app/settings/page.tsx:728` | نرخ ساعتی و بازه رند |
| تنظیمات مالیات | `frontend/src/app/settings/page.tsx:842` | درصد و عنوان مالیات |
| سهم تیم بردگیم | `frontend/src/app/settings/page.tsx:924` | ضریب سهم کافه/بازی |
| روش‌های پرداخت | `frontend/src/app/settings/page.tsx:1167` | مدیریت روش‌های تسویه |
| سطوح باشگاه | `frontend/src/app/settings/page.tsx:1947` | هزینه اشتراک و تخفیف |
| ارزش موجودی | `frontend/src/app/inventory/page.tsx:128` | ارزش ریالی انبار |
| خریدهای انبار | `frontend/src/app/inventory/receipts/page.tsx:250` | مبلغ خرید و بهای واحد |
| دستور پخت | `frontend/src/app/inventory/recipes/page.tsx:263` | هزینه مواد اولیه و سود ناخالص |
| لیست خرید | `frontend/src/app/inventory/shopping-list/page.tsx:254` | برآورد هزینه |
| گزارش انبار | `frontend/src/app/inventory/reports/page.tsx:499` | ارزش ریالی موجودی و مصارف |
| کاردکس | `frontend/src/app/inventory/transactions/page.tsx:223` | بهای واحد و ارزش تراکنش |
| گزارش‌ها | `frontend/src/app/reports/page.tsx:277` | درآمد و شاخص‌های مالی |
| میانگین هزینه مشتری | `frontend/src/app/reports/page.tsx:319` | میانگین مبلغ هر فاکتور/مشتری |
| فروش اقلام کافه | `frontend/src/app/reports/page.tsx:622` | قیمت واحد و مجموع درآمد |
| پشتیبان‌گیری | `frontend/src/app/backup/page.tsx:186` | شامل پرداخت‌ها و روش‌های پرداخت |
| مودال تسویه | `frontend/src/components/CheckoutModal.tsx:38` | پرداخت تک/ترکیبی/حساب پرسنلی، تخفیف، مالیات |
| POS داخلی | `backend/app/api/v1/pos_html.py:1460` | نمایش جمع میز و قیمت اقلام |

---

## ۵. بخش‌های بدون مقدار مالی مستقیم

این بخش‌ها فیلد پولی مستقیم ندارند و صرفاً به‌صورت غیرمستقیم با مالیات/پرداخت در ارتباط‌اند:

- `reservations` — فقط زمان، میز و تعداد نفرات
- `boardgames` — فقط موجودی و مدت بازی
- `shelves` — فقط جایگاه فیزیکی
- `printers` — فقط پیکربندی چاپ
- `users` — فقط دسترسی
- `audit` — فقط ثبت رویدادها (شامل رویدادهای مالی)

---

## ۶. نکات نگهداری

- هر تغییر در نرخ‌ها یا درصدها باید هم در `billing_service` و هم در `settings` (API و UI) همگام بماند.
- مقادیر پولی فاکتور باید در زمان صدور **اسنپ‌شات** شوند (`price_at_time_of_invoice`) تا تغییر قیمت منو روی فاکتورهای قبلی اثر نگذارد.
- تخفیف‌ها همیشه روی «مبنای هدف» (`discount_target`) اعمال می‌شوند و مبنای مالیات پس از تخفیف محاسبه می‌شود.
- مبالغ انبار با `Numeric` ذخیره می‌شوند تا خطای گردکردن اعشاری رخ ندهد؛ مبالغ فروش با `Float` و گردکردن به تومان.
- واحد پول نمایشی (`currency_mode`) روی فرمت نمایش و ورودی‌های UI، رندرهای چاپی سمت بک‌اند (فاکتور، پیش‌فاکتور و رسید حرارتی)، خروجی اکسل و پیش‌نمایش قالب چاپ اثر دارد؛ مقدار ذخیره‌شده در دیتابیس و ارسال به API همیشه تومان است.
- ارسال مبلغ به دستگاه پوز (`send_to_pos_tcp`) **همیشه بر پایه ریال** است (۱ تومان = ۱۰ ریال)، مستقل از واحد نمایشی انتخاب‌شده.
- تنها موردی که هنوز بر پایه تومان مانده، منوی دیجیتال (`backend/app/services/html_menu_service.py`) است.
