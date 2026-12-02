from fastapi import APIRouter
from app.api.v1 import (
    auth, users, boardgames, shelves, tables, sessions,
    reservations, customers, products, orders, employees,
    reports, audit, checkouts, settings, invoices, backup,
    inventory, game_services, printers, kitchen_tickets,
    table_groups, payment_methods, license, staff_accounts
)

api_router = APIRouter()

api_router.include_router(auth.router, prefix="/auth", tags=["Authentication"])
api_router.include_router(license.router, prefix="/license", tags=["License"])
api_router.include_router(users.router, prefix="/users", tags=["Users"])
api_router.include_router(tables.router, prefix="/tables", tags=["Tables"])
api_router.include_router(table_groups.router, prefix="/table-groups", tags=["Table Groups / Tabs"])
api_router.include_router(boardgames.router, prefix="/boardgames", tags=["Boardgames"])
api_router.include_router(shelves.router, prefix="/shelves", tags=["Shelves & Locations"])
api_router.include_router(sessions.router, prefix="/sessions", tags=["Game Sessions & Checkout"])
api_router.include_router(reservations.router, prefix="/reservations", tags=["Reservations"])
api_router.include_router(customers.router, prefix="/customers", tags=["Customers & CRM"])
api_router.include_router(products.router, prefix="/products", tags=["Cafe Products"])
api_router.include_router(orders.router, prefix="/orders", tags=["Cafe Orders"])
api_router.include_router(employees.router, prefix="/employees", tags=["Employees & Shifts"])
api_router.include_router(reports.router, prefix="/reports", tags=["Analytics & Reports"])
api_router.include_router(audit.router, prefix="/audit", tags=["Audit Logs"])
api_router.include_router(checkouts.router, prefix="/checkouts", tags=["Checkouts"])
api_router.include_router(invoices.router, prefix="/invoices", tags=["Invoices & Billings"])
api_router.include_router(settings.router, prefix="/settings", tags=["System Settings"])
api_router.include_router(backup.router, prefix="/backup", tags=["Backup & Restore"])
api_router.include_router(inventory.router, prefix="/inventory", tags=["Inventory & Recipes"])
api_router.include_router(game_services.router, prefix="/game-services", tags=["Game Services & Events"])
api_router.include_router(printers.router, prefix="/printers", tags=["Kitchen Printers"])
api_router.include_router(kitchen_tickets.router, prefix="/kitchen-tickets", tags=["Kitchen Tickets"])
api_router.include_router(payment_methods.router, prefix="/payment-methods", tags=["Payment Methods"])
api_router.include_router(staff_accounts.router, prefix="/staff-accounts", tags=["Staff Accounts"])
